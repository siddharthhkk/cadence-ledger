"""Pure timer state machine for cadence: stopwatch and pomodoro modes."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .fstat_config import PomodoroPreset, PomodoroSettings, PRESET_ORDER

MODE_STOPWATCH = "stopwatch"
MODE_POMODORO = "pomodoro"

PHASE_WORK = "work"
PHASE_SHORT_BREAK = "short_break"
PHASE_LONG_BREAK = "long_break"

PHASE_SESSION_TYPES = {
    PHASE_WORK: "Work",
    PHASE_SHORT_BREAK: "Short Break",
    PHASE_LONG_BREAK: "Long Break",
}


@dataclass(frozen=True)
class PhaseCompletion:
    phase: str
    duration_seconds: int
    end_epoch: int
    next_phase: str


class CadenceEngine:
    def __init__(self, pomodoro: PomodoroSettings) -> None:
        self.pomodoro_settings = pomodoro
        self.mode = MODE_STOPWATCH

        # Stopwatch state (seconds; timestamps are wall-clock epochs)
        self.stopwatch_accumulated = 0
        self.stopwatch_running = False
        self.stopwatch_last_start = 0.0
        self.stopwatch_started_at_epoch = 0

        # Pomodoro state
        self.phase = PHASE_WORK
        self.phase_total = 0
        self.phase_remaining = 0
        self.phase_running = False
        self.phase_started_at = 0.0
        self.completed_in_cycle = 0
        self._reset_pomodoro_state()

    # ------------------------------------------------------------ settings --
    @property
    def preset(self) -> PomodoroPreset:
        preset = self.pomodoro_settings.presets.get(self.pomodoro_settings.active_preset)
        if preset is not None:
            return preset
        first = next(iter(self.pomodoro_settings.presets.values()), None)
        return first or PomodoroPreset("pomodoro")

    def _phase_total_for(self, phase: str) -> int:
        preset = self.preset
        if phase == PHASE_SHORT_BREAK:
            minutes = preset.short_break_minutes
        elif phase == PHASE_LONG_BREAK:
            minutes = preset.long_break_minutes
        else:
            minutes = preset.work_minutes
        return max(60, int(minutes) * 60)

    def _reset_pomodoro_state(self) -> None:
        self.phase = PHASE_WORK
        self.phase_total = self._phase_total_for(PHASE_WORK)
        self.phase_remaining = self.phase_total
        self.phase_running = False
        self.phase_started_at = 0.0
        self.completed_in_cycle = 0

    def apply_settings(self, settings: PomodoroSettings) -> bool:
        """Apply new settings; reset the cycle if timing or active preset changed."""
        old_preset = replace(self.preset)
        old_active = self.pomodoro_settings.active_preset
        self.pomodoro_settings = settings
        timing_changed = (
            settings.active_preset != old_active
            or self.preset != old_preset
        )
        if timing_changed:
            self._reset_pomodoro_state()
        return timing_changed

    # ----------------------------------------------------------- stopwatch --
    def stopwatch_elapsed(self, now: float) -> int:
        if not self.stopwatch_running:
            return max(0, self.stopwatch_accumulated)
        return max(0, self.stopwatch_accumulated + int(now - self.stopwatch_last_start))

    # ------------------------------------------------------------ pomodoro --
    def pomodoro_remaining(self, now: float) -> int:
        if not self.phase_running:
            return max(0, self.phase_remaining)
        elapsed = int(now - self.phase_started_at)
        return max(0, self.phase_remaining - elapsed)

    def pomodoro_cycle(self) -> tuple[int, int]:
        total = max(1, self.preset.sessions_before_long_break)
        if self.phase == PHASE_WORK:
            current = min(total, self.completed_in_cycle + 1)
        else:
            current = min(total, self.completed_in_cycle)
        return current, total

    # ---------------------------------------------------------- transitions --
    def switch_mode(self, now: float) -> str:
        if self.mode == MODE_STOPWATCH:
            if self.stopwatch_running:
                self.stopwatch_accumulated = self.stopwatch_elapsed(now)
                self.stopwatch_running = False
                self.stopwatch_last_start = 0.0
            self.mode = MODE_POMODORO
        else:
            if self.phase_running:
                self.phase_remaining = self.pomodoro_remaining(now)
                self.phase_running = False
                self.phase_started_at = 0.0
            self.mode = MODE_STOPWATCH
        return self.mode

    def toggle_running(self, now: float) -> None:
        if self.mode == MODE_STOPWATCH:
            if self.stopwatch_running:
                self.stopwatch_accumulated = self.stopwatch_elapsed(now)
                self.stopwatch_running = False
                self.stopwatch_last_start = 0.0
            else:
                if self.stopwatch_accumulated == 0 and self.stopwatch_started_at_epoch <= 0:
                    self.stopwatch_started_at_epoch = int(now)
                self.stopwatch_last_start = now
                self.stopwatch_running = True
            return
        if self.phase_running:
            self.phase_remaining = self.pomodoro_remaining(now)
            self.phase_running = False
            self.phase_started_at = 0.0
        else:
            if self.phase_remaining <= 0:
                self.phase_remaining = self.phase_total
            self.phase_started_at = now
            self.phase_running = True

    def reset(self, now: float) -> None:
        if self.mode == MODE_STOPWATCH:
            self.stopwatch_accumulated = 0
            self.stopwatch_running = False
            self.stopwatch_last_start = 0.0
            self.stopwatch_started_at_epoch = 0
            return
        self.phase_running = False
        self.phase_started_at = 0.0
        self.phase_total = self._phase_total_for(self.phase)
        self.phase_remaining = self.phase_total

    def adjust_minutes(self, delta: int, now: float) -> None:
        if self.mode == MODE_STOPWATCH:
            self.stopwatch_accumulated = max(
                0, self.stopwatch_accumulated + int(delta) * 60
            )
            return
        remaining = self.pomodoro_remaining(now)
        new_total = max(60, self.phase_total + int(delta) * 60)
        new_remaining = max(0, min(new_total, remaining + int(delta) * 60))
        self.phase_total = new_total
        self.phase_remaining = new_remaining
        if self.phase_running:
            self.phase_started_at = now

    def skip_phase(self, now: float) -> str:
        if self.mode != MODE_POMODORO:
            return self.mode
        was_running = self.phase_running
        if self.phase == PHASE_WORK:
            next_phase = PHASE_SHORT_BREAK
        elif self.phase == PHASE_SHORT_BREAK:
            next_phase = PHASE_WORK
        else:
            self.completed_in_cycle = 0
            next_phase = PHASE_WORK
        self.phase = next_phase
        self.phase_total = self._phase_total_for(next_phase)
        self.phase_remaining = self.phase_total
        self.phase_running = was_running
        self.phase_started_at = now if was_running else 0.0
        return next_phase

    def switch_preset(self, direction: int = 1) -> str | None:
        if self.mode != MODE_POMODORO or self.phase_running:
            return None
        names = [name for name in PRESET_ORDER if name in self.pomodoro_settings.presets]
        names.extend(
            name for name in self.pomodoro_settings.presets if name not in names
        )
        if len(names) < 2:
            return None
        current = self.pomodoro_settings.active_preset
        index = names.index(current) if current in names else 0
        new_name = names[(index + direction) % len(names)]
        self.pomodoro_settings.active_preset = new_name
        self._reset_pomodoro_state()
        return new_name

    def tick(self, now: float) -> list[PhaseCompletion]:
        if self.mode != MODE_POMODORO or not self.phase_running:
            return []
        if self.pomodoro_remaining(now) > 0:
            return []
        completed_phase = self.phase
        completed_total = self.phase_total
        if completed_phase == PHASE_WORK:
            self.completed_in_cycle += 1
            limit = max(1, self.preset.sessions_before_long_break)
            next_phase = (
                PHASE_LONG_BREAK if self.completed_in_cycle >= limit else PHASE_SHORT_BREAK
            )
        elif completed_phase == PHASE_SHORT_BREAK:
            next_phase = PHASE_WORK
        else:
            self.completed_in_cycle = 0
            next_phase = PHASE_WORK
        self.phase = next_phase
        self.phase_total = self._phase_total_for(next_phase)
        self.phase_remaining = self.phase_total
        self.phase_running = True
        self.phase_started_at = now
        return [
            PhaseCompletion(
                phase=completed_phase,
                duration_seconds=completed_total,
                end_epoch=int(now),
                next_phase=next_phase,
            )
        ]
