"""Modal overlay for editing the daily water goal in 250 ml steps."""

from __future__ import annotations

from collections.abc import Callable

from rich.text import Text
from textual import events
from textual.screen import ModalScreen

from .fstat_ui import (
    BG,
    FG,
    MUTED,
    S_BLUE,
    S_ORANGE,
    S_VAL,
    cat,
    fit,
    page_frame,
)
from .fstat_water import (
    WATER_GOAL_MAX_ML,
    WATER_GOAL_MIN_ML,
    WATER_STEP_ML,
    fmt_litres,
)


class WaterGoalSettingsScreen(ModalScreen[bool]):
    CSS = f"""
    WaterGoalSettingsScreen {{
        background: {BG};
        color: {FG};
    }}
    """

    def __init__(
        self,
        initial_goal_ml: int,
        save_callback: Callable[[int], str | None],
    ) -> None:
        super().__init__()
        self.goal_ml = initial_goal_ml
        self.error: str | None = None
        self._save_callback = save_callback

    def _render_too_small(self, width: int, height: int) -> Text:
        lines = [
            fit(Text("📐 Resize terminal to at least 90×26", style=S_VAL), width, "center"),
            fit(Text(""), width),
            fit(Text(f"current {width}×{height}", style=MUTED), width, "center"),
        ]
        top = max(0, (height - len(lines)) // 2)
        out = [fit(Text(""), width) for _ in range(top)]
        out.extend(lines)
        while len(out) < height:
            out.append(fit(Text(""), width))
        return Text("\n").join(out[:height])

    def _adjust(self, delta_ml: int) -> None:
        self.goal_ml = max(
            WATER_GOAL_MIN_ML,
            min(WATER_GOAL_MAX_ML, self.goal_ml + delta_ml),
        )
        self.error = None
        self.refresh()

    def render(self) -> Text:
        width, height = self.size.width, self.size.height
        if width <= 0 or height <= 0:
            return Text("")
        if width < 90 or height < 26:
            return self._render_too_small(width, height)
        inner_w = width - 4
        block: list[Text] = [
            Text("💧 WATER GOAL", style=S_VAL),
            Text(""),
            Text("Daily water goal (250 ml steps)", style=MUTED),
            cat(
                Text("[ ", style=S_BLUE),
                Text(fmt_litres(self.goal_ml), style=f"bold {FG}"),
                Text(" ]", style=S_BLUE),
            ),
            Text(""),
            Text("−/+ or ←/→ adjust · Enter save · Esc cancel", style=MUTED),
        ]
        if self.error:
            block.append(Text(""))
            block.append(
                cat(Text("● ", style=S_ORANGE), Text(self.error, style=S_ORANGE))
            )
        centered = [fit(line, inner_w, "center") for line in block]
        top = max(1, (height - len(centered)) // 2)
        lines: list[Text] = [Text("") for _ in range(top)]
        lines.extend(centered)
        return page_frame(lines, width, height)

    def on_key(self, event: events.Key) -> None:
        if event.key == "escape":
            self.dismiss(False)
        elif event.key == "enter":
            self._submit()
        elif (
            event.key in ("plus", "kp_plus", "right")
            or event.character == "+"
        ):
            self._adjust(WATER_STEP_ML)
        elif (
            event.key in ("minus", "kp_minus", "left")
            or event.character == "-"
        ):
            self._adjust(-WATER_STEP_ML)
        event.stop()
        event.prevent_default()

    def _submit(self) -> None:
        error = self._save_callback(self.goal_ml)
        if error:
            self.error = error
            self.refresh()
            return
        self.dismiss(True)
