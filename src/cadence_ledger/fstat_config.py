"""Shared paths, settings, and atomic TOML persistence for ledger and cadence."""

from __future__ import annotations

import json
import os
import tempfile
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

CONFIG_DIR = Path.home() / ".config/cadence-ledger"
CONFIG_PATH = CONFIG_DIR / "config.toml"
POMODORO_CONFIG_PATH = CONFIG_DIR / "pomodoro.toml"
DATA_DIR = Path.home() / ".local/share/cadence-ledger"
HISTORY_DB_PATH = DATA_DIR / "history.db"
CADENCE_LIVE_FILE = Path("/tmp/cadence-ledger.txt")
CADENCE_RUNNING_FILE = Path("/tmp/cadence-ledger.running")
CADENCE_LOCK_FILE = (
    Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "cadence-ledger.lock"
)

DEFAULT_DAILY_GOAL_MINUTES = 180
DAILY_GOAL_MIN = 1
DAILY_GOAL_MAX = 1440

WORK_MIN = 1
WORK_MAX = 240
BREAK_MIN = 1
BREAK_MAX = 240
SESSIONS_MIN = 1
SESSIONS_MAX = 12

PRESET_ORDER = ("pomodoro", "deep_work")


class ConfigError(ValueError):
    """User-facing settings validation error."""


@dataclass(frozen=True)
class PomodoroPreset:
    name: str
    work_minutes: int = 25
    short_break_minutes: int = 5
    long_break_minutes: int = 15
    sessions_before_long_break: int = 4


@dataclass
class PomodoroSettings:
    active_preset: str = "pomodoro"
    show_notifications: bool = True
    presets: dict[str, PomodoroPreset] = field(default_factory=dict)


def default_presets() -> dict[str, PomodoroPreset]:
    return {
        "pomodoro": PomodoroPreset("pomodoro", 25, 5, 15, 4),
        "deep_work": PomodoroPreset("deep_work", 50, 10, 30, 4),
    }


def default_pomodoro_settings() -> PomodoroSettings:
    return PomodoroSettings(
        active_preset="pomodoro",
        show_notifications=True,
        presets=default_presets(),
    )


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        finally:
            raise


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_daily_goal(minutes: object) -> int:
    if not _is_int(minutes):
        raise ConfigError("Daily goal must be a whole number of minutes.")
    value = int(minutes)
    if not DAILY_GOAL_MIN <= value <= DAILY_GOAL_MAX:
        raise ConfigError(
            f"Daily goal must be between {DAILY_GOAL_MIN} and {DAILY_GOAL_MAX} minutes."
        )
    return value


def validate_preset(preset: PomodoroPreset) -> PomodoroPreset:
    name = preset.name.strip() if isinstance(preset.name, str) else ""
    if not name:
        raise ConfigError("Preset name cannot be empty.")

    def bounded(value: object, label: str, low: int, high: int) -> int:
        if not _is_int(value):
            raise ConfigError(f"{label} must be a whole number.")
        number = int(value)
        if not low <= number <= high:
            raise ConfigError(f"{label} must be between {low} and {high}.")
        return number

    return PomodoroPreset(
        name=name,
        work_minutes=bounded(preset.work_minutes, "Work minutes", WORK_MIN, WORK_MAX),
        short_break_minutes=bounded(
            preset.short_break_minutes,
            "Short break minutes",
            BREAK_MIN,
            BREAK_MAX,
        ),
        long_break_minutes=bounded(
            preset.long_break_minutes,
            "Long break minutes",
            BREAK_MIN,
            BREAK_MAX,
        ),
        sessions_before_long_break=bounded(
            preset.sessions_before_long_break,
            "Sessions before long break",
            SESSIONS_MIN,
            SESSIONS_MAX,
        ),
    )


def validate_pomodoro_settings(settings: PomodoroSettings) -> PomodoroSettings:
    if not settings.presets:
        raise ConfigError("At least one pomodoro preset is required.")
    clean: dict[str, PomodoroPreset] = {}
    for raw_name, preset in settings.presets.items():
        name = raw_name.strip() if isinstance(raw_name, str) else ""
        if not name:
            raise ConfigError("Preset name cannot be empty.")
        clean[name] = validate_preset(replace(preset, name=name))
    if settings.active_preset not in clean:
        raise ConfigError("Active preset must be one of the configured presets.")
    if not isinstance(settings.show_notifications, bool):
        raise ConfigError("Notifications must be on or off.")
    return PomodoroSettings(
        active_preset=settings.active_preset,
        show_notifications=settings.show_notifications,
        presets=clean,
    )


def load_daily_goal_minutes(path: Path = CONFIG_PATH) -> int:
    try:
        with open(path, "rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError):
        return DEFAULT_DAILY_GOAL_MINUTES
    value = data.get("daily_goal_minutes")
    try:
        return validate_daily_goal(value)
    except ConfigError:
        return DEFAULT_DAILY_GOAL_MINUTES


def save_daily_goal_minutes(minutes: int, path: Path = CONFIG_PATH) -> int:
    value = validate_daily_goal(minutes)
    _atomic_write(
        path,
        "# ledger user settings (edited in ledger with c)\n"
        f"daily_goal_minutes = {value}\n",
    )
    return value


def _merge_preset(name: str, raw: object, base: PomodoroPreset | None) -> PomodoroPreset | None:
    if not isinstance(raw, dict):
        return base
    seed = base or PomodoroPreset(name=name)
    candidate = replace(
        seed,
        name=name,
        work_minutes=raw.get("work_minutes", seed.work_minutes),
        short_break_minutes=raw.get("short_break_minutes", seed.short_break_minutes),
        long_break_minutes=raw.get("long_break_minutes", seed.long_break_minutes),
        sessions_before_long_break=raw.get(
            "sessions_before_long_break", seed.sessions_before_long_break
        ),
    )
    try:
        return validate_preset(candidate)
    except ConfigError:
        return base


def load_pomodoro_settings(path: Path = POMODORO_CONFIG_PATH) -> PomodoroSettings:
    settings = default_pomodoro_settings()
    try:
        with open(path, "rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError):
        return settings
    raw_presets = data.get("presets")
    if isinstance(raw_presets, dict):
        for raw_name, raw in raw_presets.items():
            if not isinstance(raw_name, str):
                continue
            name = raw_name.strip()
            if not name:
                continue
            merged = _merge_preset(name, raw, settings.presets.get(name))
            if merged is not None:
                settings.presets[name] = merged
    active = data.get("active_preset")
    if isinstance(active, str) and active in settings.presets:
        settings.active_preset = active
    notifications = data.get("show_notifications")
    if isinstance(notifications, bool):
        settings.show_notifications = notifications
    return settings


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def dump_pomodoro_settings(settings: PomodoroSettings) -> str:
    clean = validate_pomodoro_settings(settings)
    lines = [
        "# cadence pomodoro settings (editable in cadence Pomodoro settings with c)",
        f"active_preset = {_toml_string(clean.active_preset)}",
        f"show_notifications = {'true' if clean.show_notifications else 'false'}",
    ]
    order = [name for name in PRESET_ORDER if name in clean.presets]
    order.extend(name for name in clean.presets if name not in order)
    for name in order:
        preset = clean.presets[name]
        lines.extend(
            [
                "",
                f"[presets.{name}]",
                f"work_minutes = {preset.work_minutes}",
                f"short_break_minutes = {preset.short_break_minutes}",
                f"long_break_minutes = {preset.long_break_minutes}",
                f"sessions_before_long_break = {preset.sessions_before_long_break}",
            ]
        )
    return "\n".join(lines) + "\n"


def save_pomodoro_settings(
    settings: PomodoroSettings, path: Path = POMODORO_CONFIG_PATH
) -> PomodoroSettings:
    clean = validate_pomodoro_settings(settings)
    _atomic_write(path, dump_pomodoro_settings(clean))
    return clean
