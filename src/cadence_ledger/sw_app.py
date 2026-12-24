"""Terminal controller for cadence: stopwatch and pomodoro modes."""

from __future__ import annotations

import fcntl
import math
import os
import re
import select
import shutil
import signal
import sqlite3
import subprocess
import sys
import termios
import time
import tty
from dataclasses import replace
from datetime import datetime

from . import fstat_config
from . import fstat_history
from . import sw_engine as engine_mod
from . import sw_render
from .fstat_theme import RED

LABEL_RE = re.compile(r"^[A-Za-z0-9 _./+-]$")
MIN_COLS = 90
MIN_LINES = 26
SIDECAR = fstat_config.CADENCE_LIVE_FILE
RUNNING_MARKER = fstat_config.CADENCE_RUNNING_FILE

ENTER = "\x1b[?1049h\x1b[?25l\x1b[2J"
LEAVE = "\x1b[?1049l\x1b[?25h"
COLORS = {
    "green": sw_render.GREEN,
    "orange": sw_render.ORANGE,
    "red": RED,
}


def _acquire_instance_lock() -> int | None:
    """Return the lock fd, None if another cadence runs, or -1 if locking fails."""
    try:
        fd = os.open(fstat_config.CADENCE_LOCK_FILE, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        return -1
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def _write_message(color: str, text: str) -> None:
    os.write(
        sys.stdout.fileno(),
        f"\x1b[38;2;{sw_render.rgb(color)};1m{text}\x1b[m\n".encode(),
    )


def _send_notification(title: str, body: str) -> None:
    if shutil.which("notify-send") is None:
        return
    try:
        subprocess.run(
            ["notify-send", title, body],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        pass


class CadenceApp:
    def __init__(self) -> None:
        self.settings = fstat_config.load_pomodoro_settings()
        self.daily_goal_minutes = fstat_config.load_daily_goal_minutes()
        fstat_history.ensure_schema()
        self.stats = fstat_history.load_stats()
        self.engine = engine_mod.CadenceEngine(self.settings)
        self._goal_anim: float | None = None
        self.prompt_mode = False
        self.label = ""
        self.settings_open = False
        self.settings_draft: fstat_config.PomodoroSettings | None = None
        self.settings_selected = 0
        self.settings_edit_field: str | None = None
        self.settings_edit_text = ""
        self.settings_error: str | None = None
        self.notice: str | None = None
        self.signal_code: int | None = None
        self._orig_termios = None
        self._input_fd = sys.stdin.fileno()
        self._cleaned = False
        self._final_code = 0
        self._final_message: tuple[str, str] | None = None
        self._done = False
        self._too_small = False
        self._running_marker: bool | None = None

    # ------------------------------------------------------------- terminal --
    def _enter_terminal(self) -> None:
        self._orig_termios = termios.tcgetattr(self._input_fd)
        tty.setcbreak(self._input_fd)
        self._write(ENTER)

    def _cleanup_terminal(self) -> None:
        if self._cleaned:
            return
        self._cleaned = True
        if self._orig_termios is not None:
            try:
                termios.tcsetattr(self._input_fd, termios.TCSADRAIN, self._orig_termios)
            except termios.error:
                pass
        try:
            self._write(LEAVE)
        except OSError:
            pass
        for path in (SIDECAR, RUNNING_MARKER):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    @staticmethod
    def _write(data: str) -> None:
        os.write(sys.stdout.fileno(), data.encode("utf-8"))

    def _on_signal(self, signum, _frame) -> None:
        if signum == signal.SIGTERM:
            self.signal_code = 143
        elif signum == signal.SIGHUP:
            self.signal_code = 129
        else:
            self.signal_code = 130

    def _term_size(self) -> tuple[int, int]:
        try:
            size = os.get_terminal_size(sys.stdout.fileno())
            if size.columns > 0 and size.lines > 0:
                return size.columns, size.lines
        except OSError:
            pass
        return 80, 24

    def _read_key(self, timeout: float) -> str | None:
        try:
            ready, _, _ = select.select([self._input_fd], [], [], timeout)
        except InterruptedError:
            return None
        if not ready:
            return None
        raw = os.read(self._input_fd, 1)
        if not raw:
            return "q"
        if raw == b"\x1b":
            ready2, _, _ = select.select([self._input_fd], [], [], 0.03)
            if not ready2:
                return "esc"
            seq = os.read(self._input_fd, 1)
            if seq in (b"[", b"O"):
                ready3, _, _ = select.select([self._input_fd], [], [], 0.03)
                if not ready3:
                    return "esc"
                final = os.read(self._input_fd, 1)
                return {
                    b"A": "up",
                    b"B": "down",
                    b"C": "right",
                    b"D": "left",
                }.get(final, "esc")
            return "esc"
        if raw in (b"\r", b"\n"):
            return "enter"
        if raw in (b"\x7f", b"\x08"):
            return "backspace"
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return None

    # --------------------------------------------------------------- helpers --
    def _date_text(self) -> str:
        return datetime.now().strftime("%a %-d %b %Y")

    def _sidecar_text(self, now: float) -> str:
        if self.engine.mode == engine_mod.MODE_STOPWATCH:
            elapsed = self.engine.stopwatch_elapsed(now)
            return f"{elapsed // 3600:02d}:{(elapsed % 3600) // 60:02d}:{elapsed % 60:02d}"
        remaining = self.engine.pomodoro_remaining(now)
        return f"{remaining // 60:02d}:{remaining % 60:02d}"

    def _timer_running(self) -> bool:
        if self.engine.mode == engine_mod.MODE_STOPWATCH:
            return self.engine.stopwatch_running
        return self.engine.phase_running

    def _sync_running_marker(self) -> None:
        running = self._timer_running()
        if running == self._running_marker:
            return
        try:
            if running:
                RUNNING_MARKER.write_text("running\n", encoding="utf-8")
            else:
                RUNNING_MARKER.unlink(missing_ok=True)
        except OSError:
            return
        self._running_marker = running

    def _write_sidecar(self, now: float) -> None:
        try:
            SIDECAR.write_text(self._sidecar_text(now), encoding="utf-8")
        except OSError:
            pass
        self._sync_running_marker()

    def _finish(
        self,
        code: int,
        message: tuple[str, str] | None = None,
    ) -> None:
        self._final_code = code
        self._final_message = message
        self._done = True

    def _notify(self, title: str, body: str) -> None:
        _send_notification(title, body)

    # ---------------------------------------------------------- key handling --
    def _handle_key(self, key: str, now: float) -> None:
        if self._too_small:
            if key in ("q", "Q", "c", "C"):
                if self.engine.mode == engine_mod.MODE_STOPWATCH:
                    elapsed = self.engine.stopwatch_elapsed(now)
                    time_str = f"{elapsed // 3600:02d}:{(elapsed % 3600) // 60:02d}:{elapsed % 60:02d}"
                else:
                    remaining = self.engine.pomodoro_remaining(now)
                    time_str = f"{remaining // 60:02d}:{remaining % 60:02d}"
                self._finish(0, ("orange", f"Exited cadence without saving ({time_str})."))
            return
        if self.settings_open:
            self._handle_settings_key(key)
            return
        if self.prompt_mode:
            self._handle_prompt_key(key)
            return
        self._handle_normal_key(key, now)

    def _handle_prompt_key(self, key: str) -> None:
        if key == "esc":
            self.prompt_mode = False
            self.label = ""
        elif key == "enter":
            self._save_stopwatch()
        elif key == "backspace":
            self.label = self.label[:-1]
        elif len(key) == 1 and LABEL_RE.match(key) and len(self.label) < 40:
            self.label += key

    def _handle_normal_key(self, key: str, now: float) -> None:
        mode = self.engine.mode
        if mode == engine_mod.MODE_STOPWATCH:
            if key in ("q", "Q", "c", "C"):
                elapsed = self.engine.stopwatch_elapsed(now)
                time_str = f"{elapsed // 3600:02d}:{(elapsed % 3600) // 60:02d}:{elapsed % 60:02d}"
                self._finish(0, ("orange", f"Exited cadence without saving ({time_str})."))
                return
            if key in ("m", "M"):
                self.engine.switch_mode(now)
                self.notice = None
                return
            if key in (" ", "p", "P"):
                self.engine.toggle_running(now)
                return
            if key in ("+", "="):
                self.engine.adjust_minutes(1, now)
                return
            if key in ("-", "_"):
                self.engine.adjust_minutes(-1, now)
                return
            if key in ("r", "R"):
                self.engine.reset(now)
                return
            if key in ("s", "S"):
                if self.engine.stopwatch_running:
                    self.engine.toggle_running(now)
                elapsed = self.engine.stopwatch_elapsed(now)
                if elapsed < 20:
                    self._finish(
                        0,
                        ("orange", f"⚠ Session shorter than 20s ({elapsed} s) — sessions under 20s are not saved."),
                    )
                    return
                self.prompt_mode = True
                self.label = ""
                return
            return

        # Pomodoro normal mode
        self.notice = None
        if key in ("q", "Q"):
            remaining = self.engine.pomodoro_remaining(now)
            time_str = f"{remaining // 60:02d}:{remaining % 60:02d}"
            self._finish(0, ("orange", f"Exited cadence without saving current phase ({time_str})."))
            return
        if key in ("m", "M"):
            self.engine.switch_mode(now)
            return
        if key in ("c", "C"):
            self._open_settings(now)
            return
        if key == " ":
            self.engine.toggle_running(now)
            return
        if key in ("+", "="):
            self.engine.adjust_minutes(1, now)
            return
        if key in ("-", "_"):
            self.engine.adjust_minutes(-1, now)
            return
        if key in ("r", "R"):
            self.engine.reset(now)
            return
        if key in ("n", "N"):
            self.engine.skip_phase(now)
            return
        if key in ("p", "P"):
            new_name = self.engine.switch_preset(1)
            if new_name is not None:
                self.settings = self.engine.pomodoro_settings
                try:
                    self.settings = fstat_config.save_pomodoro_settings(self.settings)
                except (fstat_config.ConfigError, OSError) as exc:
                    self.notice = str(exc)
            return

    # -------------------------------------------------------------- settings --
    def _draft_copy(self, settings: fstat_config.PomodoroSettings) -> fstat_config.PomodoroSettings:
        return fstat_config.PomodoroSettings(
            active_preset=settings.active_preset,
            show_notifications=settings.show_notifications,
            presets={name: replace(preset) for name, preset in settings.presets.items()},
        )

    def _preset_names(self, settings: fstat_config.PomodoroSettings) -> list[str]:
        names = [name for name in fstat_config.PRESET_ORDER if name in settings.presets]
        names.extend(name for name in settings.presets if name not in names)
        return names

    def _open_settings(self, now: float) -> None:
        if self.engine.phase_running:
            self.engine.toggle_running(now)
        self.settings_draft = self._draft_copy(self.settings)
        self.settings_open = True
        self.settings_selected = 0
        self.settings_edit_field = None
        self.settings_edit_text = ""
        self.settings_error = None
        self.notice = None

    def _close_settings(self) -> None:
        self.settings_open = False
        self.settings_draft = None
        self.settings_edit_field = None
        self.settings_edit_text = ""
        self.settings_error = None

    def _settings_field_bounds(self, field: str) -> tuple[int, int, str]:
        if field == "work":
            return fstat_config.WORK_MIN, fstat_config.WORK_MAX, "work_minutes"
        if field == "short_break":
            return (
                fstat_config.BREAK_MIN,
                fstat_config.BREAK_MAX,
                "short_break_minutes",
            )
        if field == "long_break":
            return (
                fstat_config.BREAK_MIN,
                fstat_config.BREAK_MAX,
                "long_break_minutes",
            )
        return (
            fstat_config.SESSIONS_MIN,
            fstat_config.SESSIONS_MAX,
            "sessions_before_long_break",
        )

    def _handle_settings_key(self, key: str) -> None:
        draft = self.settings_draft
        if draft is None:
            self._close_settings()
            return
        if self.settings_edit_field is not None:
            self._handle_settings_edit_key(key, draft)
            return
        field = sw_render.SETTINGS_FIELDS[self.settings_selected][0]
        if key == "esc":
            self._close_settings()
            return
        if key == "up":
            self.settings_selected = (self.settings_selected - 1) % len(sw_render.SETTINGS_FIELDS)
            self.settings_error = None
            return
        if key == "down":
            self.settings_selected = (self.settings_selected + 1) % len(sw_render.SETTINGS_FIELDS)
            self.settings_error = None
            return
        if key == "enter":
            if field == "preset":
                self._rotate_draft_preset(draft, 1)
            elif field == "notifications":
                draft.show_notifications = not draft.show_notifications
            else:
                preset = draft.presets.get(draft.active_preset)
                if preset is not None:
                    self.settings_edit_field = field
                    self.settings_edit_text = str(getattr(preset, self._settings_field_bounds(field)[2]))
                    self.settings_error = None
            return
        if key in ("left", "right"):
            delta = -1 if key == "left" else 1
            if field == "preset":
                self._rotate_draft_preset(draft, delta)
            elif field == "notifications":
                draft.show_notifications = not draft.show_notifications
            else:
                low, high, attr = self._settings_field_bounds(field)
                preset = draft.presets.get(draft.active_preset)
                if preset is not None:
                    value = max(low, min(high, getattr(preset, attr) + delta))
                    draft.presets[draft.active_preset] = replace(preset, **{attr: value})
            self.settings_error = None
            return
        if key in ("s", "S"):
            try:
                clean = fstat_config.save_pomodoro_settings(draft)
            except (fstat_config.ConfigError, OSError) as exc:
                self.settings_error = str(exc)
                return
            self.settings = clean
            self.engine.apply_settings(clean)
            self._close_settings()
            return

    def _rotate_draft_preset(self, draft: fstat_config.PomodoroSettings, delta: int) -> None:
        names = self._preset_names(draft)
        if not names:
            return
        current = draft.active_preset if draft.active_preset in names else names[0]
        index = names.index(current)
        draft.active_preset = names[(index + delta) % len(names)]

    def _handle_settings_edit_key(self, key: str, draft: fstat_config.PomodoroSettings) -> None:
        if key == "esc":
            self.settings_edit_field = None
            self.settings_edit_text = ""
            self.settings_error = None
            return
        if key == "backspace":
            self.settings_edit_text = self.settings_edit_text[:-1]
            self.settings_error = None
            return
        if key == "enter":
            field = self.settings_edit_field
            if field is None:
                return
            raw = self.settings_edit_text.strip()
            if not raw.isdigit():
                self.settings_error = "Enter a whole number."
                return
            value = int(raw)
            low, high, attr = self._settings_field_bounds(field)
            if not low <= value <= high:
                self.settings_error = f"Value must be between {low} and {high}."
                return
            preset = draft.presets.get(draft.active_preset)
            if preset is None:
                self.settings_error = "Preset is missing."
                return
            try:
                checked = fstat_config.validate_preset(replace(preset, **{attr: value}))
            except fstat_config.ConfigError as exc:
                self.settings_error = str(exc)
                return
            draft.presets[draft.active_preset] = checked
            self.settings_edit_field = None
            self.settings_edit_text = ""
            self.settings_error = None
            return
        if len(key) == 1 and key.isdigit() and len(self.settings_edit_text) < 4:
            self.settings_edit_text += key
            self.settings_error = None

    # --------------------------------------------------------------- actions --
    def _save_stopwatch(self) -> None:
        now = int(time.time())
        elapsed = self.engine.stopwatch_elapsed(float(now))
        started = self.engine.stopwatch_started_at_epoch
        if started <= 0:
            started = now - elapsed
        elapsed = max(0, elapsed)
        time_str = f"{elapsed // 3600:02d}:{(elapsed % 3600) // 60:02d}:{elapsed % 60:02d}"
        try:
            self.daily_goal_minutes = fstat_config.load_daily_goal_minutes()
            fstat_history.record_session(
                session_type="Work",
                planned_duration=elapsed,
                completed_duration=elapsed,
                end_epoch=now,
                label=self.label,
                started_at_epoch=started,
                source="stopwatch",
                daily_goal_minutes=self.daily_goal_minutes,
            )
        except (sqlite3.Error, OSError, ValueError):
            self._finish(1, ("red", "✖ Could not save session — database write failed."))
            return
        stats = fstat_history.load_stats()
        self.stats = stats
        new_today_h = stats.today_saved_secs // 3600
        new_today_m = (stats.today_saved_secs % 3600) // 60
        saved_label = f" [label: {self.label}]" if self.label else ""
        message = (
            f"✔ Saved {time_str} ({elapsed} s){saved_label} to ledger! "
            f"Focused Today: {new_today_h}h {new_today_m}m."
        )
        self._finish(0, ("green", message))
        self._notify("cadence", message)

    def _handle_completion(self, completion: engine_mod.PhaseCompletion) -> None:
        session_type = engine_mod.PHASE_SESSION_TYPES[completion.phase]
        try:
            if completion.phase == engine_mod.PHASE_WORK:
                self.daily_goal_minutes = fstat_config.load_daily_goal_minutes()
                fstat_history.record_session(
                    session_type=session_type,
                    planned_duration=completion.duration_seconds,
                    completed_duration=completion.duration_seconds,
                    end_epoch=completion.end_epoch,
                    label=self.engine.preset.name,
                    source="pomodoro",
                    daily_goal_minutes=self.daily_goal_minutes,
                )
            else:
                fstat_history.record_session(
                    session_type=session_type,
                    planned_duration=completion.duration_seconds,
                    completed_duration=completion.duration_seconds,
                    end_epoch=completion.end_epoch,
                    source="pomodoro",
                )
        except (sqlite3.Error, OSError, ValueError):
            self.notice = "Could not save session — database write failed."
            return
        self.notice = None
        self.stats = fstat_history.load_stats()
        if not self.settings.show_notifications:
            return
        next_name = {
            engine_mod.PHASE_WORK: "Focus",
            engine_mod.PHASE_SHORT_BREAK: "Short break",
            engine_mod.PHASE_LONG_BREAK: "Long break",
        }.get(completion.next_phase, "Next phase")
        if completion.phase == engine_mod.PHASE_WORK:
            body = (
                f"Work session complete ({completion.duration_seconds // 60}m) — "
                f"{next_name} starting."
            )
        else:
            label = "Short break" if completion.phase == engine_mod.PHASE_SHORT_BREAK else "Long break"
            body = f"{label} complete — {next_name} starting."
        self._notify("cadence", body)

    # ------------------------------------------------------------------ run --
    def _advance_goal_fraction(self, now: float) -> float:
        goal_secs = max(0, int(self.daily_goal_minutes) * 60)
        if self.engine.mode == engine_mod.MODE_STOPWATCH:
            live_today = max(
                0, self.stats.today_saved_secs + self.engine.stopwatch_elapsed(now)
            )
        else:
            elapsed = 0
            if self.engine.phase == engine_mod.PHASE_WORK:
                elapsed = max(
                    0, self.engine.phase_total - self.engine.pomodoro_remaining(now)
                )
            live_today = max(0, self.stats.today_saved_secs + elapsed)
        target = (
            min(1.0, max(0.0, live_today / goal_secs)) if goal_secs > 0 else 0.0
        )
        if self._goal_anim is None:
            self._goal_anim = target
        else:
            delta = target - self._goal_anim
            if abs(delta) < 0.0005:
                self._goal_anim = target
            else:
                self._goal_anim += delta * 0.35
        return self._goal_anim

    def _render(self, cols: int, lines: int, now: float) -> str:
        date_text = self._date_text()
        if self.settings_open and self.settings_draft is not None:
            return sw_render.render_settings(
                cols=cols,
                lines=lines,
                date_text=date_text,
                draft=self.settings_draft,
                selected_index=self.settings_selected,
                editing_field=self.settings_edit_field,
                edit_text=self.settings_edit_text,
                error=self.settings_error,
            )
        goal_fraction = self._advance_goal_fraction(now)
        pulse = (math.sin(now * 2 * math.pi / 1.2) + 1) / 2
        colon_on = (now % 1.0) < 0.55
        if self.engine.mode == engine_mod.MODE_STOPWATCH:
            return sw_render.render_stopwatch(
                cols=cols,
                lines=lines,
                date_text=date_text,
                elapsed_seconds=self.engine.stopwatch_elapsed(now),
                running=self.engine.stopwatch_running,
                prompt_mode=self.prompt_mode,
                label=self.label,
                today_saved_secs=self.stats.today_saved_secs,
                today_sessions=self.stats.today_sessions,
                alltime_saved_secs=self.stats.alltime_saved_secs,
                streak=self.stats.streak,
                daily_goal_minutes=self.daily_goal_minutes,
                goal_fraction=goal_fraction,
                pulse=pulse,
                colon_on=colon_on,
            )
        cycle_current, cycle_total = self.engine.pomodoro_cycle()
        return sw_render.render_pomodoro(
            cols=cols,
            lines=lines,
            date_text=date_text,
            remaining_seconds=self.engine.pomodoro_remaining(now),
            phase_total=self.engine.phase_total,
            phase=self.engine.phase,
            running=self.engine.phase_running,
            preset=self.engine.preset,
            cycle_current=cycle_current,
            cycle_total=cycle_total,
            today_saved_secs=self.stats.today_saved_secs,
            today_sessions=self.stats.today_sessions,
            alltime_saved_secs=self.stats.alltime_saved_secs,
            streak=self.stats.streak,
            daily_goal_minutes=self.daily_goal_minutes,
            notice=self.notice,
            cycle_done=self.engine.completed_in_cycle,
            goal_fraction=goal_fraction,
            pulse=pulse,
            colon_on=colon_on,
        )

    def _loop(self) -> None:
        last_frame = ""
        signal.signal(signal.SIGINT, self._on_signal)
        signal.signal(signal.SIGTERM, self._on_signal)
        signal.signal(signal.SIGHUP, self._on_signal)
        while True:
            if self.signal_code is not None:
                self._finish(self.signal_code)
                return
            now = time.time()
            self.daily_goal_minutes = fstat_config.load_daily_goal_minutes()
            completions = self.engine.tick(now)
            for completion in completions:
                self._handle_completion(completion)
            self._write_sidecar(now)
            cols, lines = self._term_size()
            self._too_small = cols < MIN_COLS or lines < MIN_LINES
            if self._too_small:
                frame = sw_render.render_resize(cols, lines)
            else:
                frame = self._render(cols, lines, now)
            if frame != last_frame:
                self._write(frame)
                last_frame = frame
            key = self._read_key(0.2)
            if key is not None:
                self._handle_key(key, time.time())
            if self._done:
                return

    def run(self) -> int:
        try:
            self._enter_terminal()
            self._loop()
        except (OSError, sqlite3.Error) as exc:
            self._finish(1, ("red", f"✖ cadence failed: {exc}"))
        finally:
            self._cleanup_terminal()
        if self._final_message is not None:
            color_name, text = self._final_message
            _write_message(COLORS.get(color_name, sw_render.FG), text)
        return self._final_code


def main() -> int:
    lock_fd = _acquire_instance_lock()
    if lock_fd is None:
        message = "cadence is already running — close it first."
        _write_message(COLORS["orange"], message)
        _send_notification("cadence", message)
        return 0
    try:
        return CadenceApp().run()
    finally:
        if lock_fd >= 0:
            os.close(lock_fd)


if __name__ == "__main__":
    raise SystemExit(main())
