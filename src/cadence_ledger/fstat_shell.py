"""App chrome for the focus ledger: hairlines, header, footer, overlay."""

from __future__ import annotations

from rich.text import Text
from textual import events
from textual.widget import Widget

from .fstat_pages import NAV
from .fstat_ui import (
    BG,
    BLUE,
    FG,
    HAIR,
    MUTED,
    S_KEY,
    S_ORANGE,
    S_VAL,
    cat,
    fit,
    fmt_day_long,
)

TAGLINE_MIN_WIDTH = 104


class Hairline(Widget):
    can_focus = False
    DEFAULT_CSS = "Hairline { height: 1; background: %s; }" % BG

    def on_resize(self, event: events.Resize) -> None:
        self.refresh()

    def render(self) -> Text:
        w = self.size.width
        return Text("─" * max(0, w), style=HAIR)


class HeaderBar(Widget):
    can_focus = False
    DEFAULT_CSS = "HeaderBar { height: 2; background: %s; }" % BG

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._nav_hits: list[tuple[int, int, int]] = []

    def on_resize(self, event: events.Resize) -> None:
        self.refresh()

    def render(self) -> Text:
        app = self.app
        st = app.state
        w = self.size.width
        if w <= 0:
            return Text("")
        # Row 0: wordmark (+ tagline when wide enough), page nav right.
        left_parts = [
            Text("✦ ", style=S_ORANGE),
            Text("LEDGER", style=f"bold {FG}"),
        ]
        if w >= TAGLINE_MIN_WIDTH:
            left_parts.append(Text("   focus ledger", style=MUTED))
        left0 = cat(*left_parts)
        gap = "   "
        nav_parts = []
        for i, name in enumerate(NAV):
            style = f"bold {BLUE} underline" if i == st.page else MUTED
            nav_parts.append((name, style, Text(name).cell_len))
        nav_w = sum(nw for _, _, nw in nav_parts) + Text(gap).cell_len * (len(nav_parts) - 1)
        nav_start = max(2 + left0.cell_len + 2, w - 2 - nav_w)
        row0 = Text("  ") + left0
        if row0.cell_len < nav_start:
            row0.append(" " * (nav_start - row0.cell_len))
        elif row0.cell_len > nav_start:
            row0 = fit(row0, nav_start)
        gap_w = Text(gap).cell_len
        self._nav_hits = []
        x = nav_start
        for i, (name, style, name_w) in enumerate(nav_parts):
            self._nav_hits.append((x, x + name_w, i))
            row0.append(name, style=style)
            x += name_w
            if i < len(nav_parts) - 1:
                row0.append(gap)
                x += gap_w
        row0 = fit(row0, w)

        # Row 1: date left, live cadence timer chip right.
        snap = st.snapshot
        date_txt = fmt_day_long(snap.today) if snap is not None else ""
        if snap is not None:
            row1 = cat(Text("  "), Text("🗓️ ", style=None), Text(date_txt, style=MUTED))
        else:
            row1 = Text("  ")
        if st.error:
            chip = cat(Text("⚠️ ", style=S_ORANGE), Text("data error — press r", style=MUTED))
        elif st.live:
            pomodoro_live = st.live.count(":") == 1
            live_style = self.app.live_style()
            chip = cat(
                Text("🍅 " if pomodoro_live else "⏱️ ", style=live_style),
                Text("pomodoro " if pomodoro_live else "stopwatch ", style=MUTED),
                Text(st.live, style=live_style),
            )
        else:
            chip = None
        if chip is not None:
            right_start = w - 2 - chip.cell_len
            if right_start > row1.cell_len + 1:
                row1.append(" " * (right_start - row1.cell_len))
                row1.append(chip)
        return cat(fit(row0, w), "\n", fit(row1, w))

    def on_click(self, event: events.Click) -> None:
        if event.y != 0 or self.app.input_blocked():
            return
        for x0, x1, page in self._nav_hits:
            if x0 <= event.x < x1:
                self.app.goto_page(page)
                return


class FooterBar(Widget):
    can_focus = False
    DEFAULT_CSS = "FooterBar { height: 1; background: %s; }" % BG

    def on_resize(self, event: events.Resize) -> None:
        self.refresh()

    def render(self) -> Text:
        w = self.size.width
        if w <= 0:
            return Text("")
        hints = self.app.footer_hints()

        def build(gap: str) -> Text:
            out = Text()
            for i, (key, label) in enumerate(hints):
                if i:
                    out.append(gap)
                out.append(key, style=S_KEY)
                out.append(" " + label, style=MUTED)
            return out

        line = cat("  ", build("  "))
        if line.cell_len > w:
            line = cat("  ", build(" "))
        return fit(line, w)


class TooSmall(Widget):
    can_focus = False

    def on_resize(self, event: events.Resize) -> None:
        self.refresh()

    def render(self) -> Text:
        w, h = self.size.width, self.size.height
        if w <= 0 or h <= 0:
            return Text("")
        phrase = "Resize terminal to at least 90×26"
        title = "📐 " + phrase if Text("📐 " + phrase).cell_len <= w else phrase
        lines = [
            Text(title, style=S_VAL),
            Text(""),
            Text(f"current {max(0, w)}×{max(0, h)}", style=MUTED),
        ]
        blank = fit(Text(""), max(0, w))
        foot = [
            fit(Text("─" * max(0, w), style=HAIR), max(0, w)),
            fit(cat(Text("  "), Text("q", style=S_KEY), Text(" quit", style=MUTED)), max(0, w)),
        ] if h >= 2 else []
        body_h = h - len(foot)
        top = max(0, (body_h - len(lines)) // 2)
        out: list[Text] = [blank.copy() for _ in range(top)]
        for ln in lines:
            if len(out) < body_h:
                out.append(fit(ln, max(0, w), "center"))
        while len(out) < body_h:
            out.append(blank.copy())
        for ln in foot:
            out.append(ln)
        return Text("\n").join(out[:h])
