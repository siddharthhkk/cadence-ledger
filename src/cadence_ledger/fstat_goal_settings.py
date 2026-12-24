"""Modal overlay for editing ledger's daily focus goal."""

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


class GoalSettingsScreen(ModalScreen[bool]):
    CSS = f"""
    GoalSettingsScreen {{
        background: {BG};
        color: {FG};
    }}
    """

    def __init__(
        self,
        initial_minutes: int,
        save_callback: Callable[[int], str | None],
    ) -> None:
        super().__init__()
        self.draft = str(initial_minutes)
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

    def render(self) -> Text:
        width, height = self.size.width, self.size.height
        if width <= 0 or height <= 0:
            return Text("")
        if width < 90 or height < 26:
            return self._render_too_small(width, height)
        inner_w = width - 4
        block: list[Text] = [
            Text("🎯 DAILY GOAL", style=S_VAL),
            Text(""),
            Text("Daily focus goal (minutes)", style=MUTED),
            cat(
                Text("[ ", style=S_BLUE),
                Text(self.draft, style=f"bold {FG}"),
                Text("█", style=S_BLUE),
                Text(" ] minutes", style=MUTED),
            ),
            Text(""),
            Text("Enter save · Esc cancel", style=MUTED),
        ]
        if self.error:
            block.append(Text(""))
            block.append(cat(Text("● ", style=S_ORANGE), Text(self.error, style=S_ORANGE)))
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
        elif event.key == "backspace":
            if self.draft:
                self.draft = self.draft[:-1]
                self.error = None
                self.refresh()
        elif event.is_printable and event.character is not None and event.character.isdigit():
            if len(self.draft) < 4:
                self.draft += event.character
                self.error = None
                self.refresh()
        event.stop()
        event.prevent_default()

    def _submit(self) -> None:
        raw = self.draft.strip()
        if not raw.isdigit():
            self.error = "Daily goal must be a whole number of minutes."
            self.refresh()
            return
        error = self._save_callback(int(raw))
        if error:
            self.error = error
            self.refresh()
            return
        self.dismiss(True)
