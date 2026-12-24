"""Monthly goals page: per-month checklist with reorder and inline editing."""

from __future__ import annotations

from rich.text import Text

from .fstat_calendar_model import MONTHS_FULL
from .fstat_ui import (
    BLUE,
    DIM,
    FG,
    GREEN,
    MUTED,
    S_BLUE,
    S_FG,
    S_GREEN,
    S_HEAD,
    S_MUTED,
    S_ORANGE,
    S_VAL,
    Page,
    cat,
    fit,
    fractional_gauge,
    page_frame,
    prompt_lines,
    section_title,
    spread,
)

PROMPT_PREFIX = {
    "add": "Add goal: ",
    "rename": "Rename goal: ",
}
LEGEND_ROWS = (
    ("no !", "small task"),
    ("!", "slightly longer"),
    ("!!", "takes time"),
    ("!!!", "bigger task"),
)


def legend_lines(width: int) -> list[Text]:
    """Muted four-line key aligned as a block against the right content edge."""
    label_w = max(Text(label).cell_len for label, _ in LEGEND_ROWS)
    cores: list[Text] = []
    block_w = 0
    for label, desc in LEGEND_ROWS:
        label_pad = " " * (label_w - Text(label).cell_len + 2)
        core = cat(
            Text(label, style=S_HEAD),
            Text(label_pad),
            Text(desc, style=MUTED),
        )
        cores.append(core)
        block_w = max(block_w, core.cell_len)
    lead = max(0, width - block_w)
    return [fit(cat(Text(" " * lead), core), width) for core in cores]


class MonthlyPage(Page):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._prev_hit: tuple[int, int, int] | None = None
        self._next_hit: tuple[int, int, int] | None = None

    def _clear_hits(self) -> None:
        self._prev_hit = None
        self._next_hit = None

    def on_click(self, event) -> None:
        if self.app.input_blocked():
            return
        for hit, delta in ((self._prev_hit, -1), (self._next_hit, 1)):
            if hit is None:
                continue
            x0, x1, y = hit
            if event.y == y and x0 <= event.x < x1:
                self.app._shift_todo_month(delta)
                return

    def prepare_render(self) -> None:
        self._clear_hits()

    def extra_error(self, st) -> tuple[str, str] | None:
        if st.habits_error:
            return st.habits_error, "Couldn't load monthly goals"
        return None

    def required_state(self, st) -> bool:
        return st.snapshot is not None and st.habits is not None

    def render_body(self, st, snap, W: int, H: int) -> Text:
        habits = st.habits

        today = snap.today
        year, month = self.app._todo_ym()
        items = habits.monthly_on(year, month)
        done = sum(1 for todo in items if todo.done)
        total = len(items)
        reordering = st.todo_editor.reorder_ids is not None
        month_label = f"{MONTHS_FULL[month - 1]} {year}"

        # ---- month header with clickable arrows and right progress summary
        title = Text(f"🗓️ {MONTHS_FULL[month - 1]} {year}", style=S_VAL)
        left = cat(
            Text("‹", style=S_BLUE),
            Text("  "),
            title,
            Text("  "),
            Text("›", style=S_BLUE),
        )
        prev_x = 0
        next_x = left.cell_len - 1
        if (year, month) == (today.year, today.month):
            left.append(Text("  ·  this month", style=S_BLUE))
        if total:
            pct = done * 100 // total
            summary_txt = f"{done} / {total} done · {pct}%"
            summary_style = S_GREEN if done == total else S_VAL
        else:
            summary_txt = "0 / 0 done"
            summary_style = S_MUTED
        summary = Text(summary_txt, style=summary_style)
        header = spread(left, summary, W)
        self._prev_hit = (2 + prev_x, 2 + prev_x + 1, 1)
        self._next_hit = (2 + next_x, 2 + next_x + 1, 1)

        # ---- full-width progress bar
        ratio = (done / total) if total else 0.0
        bar_style = S_GREEN if total and done == total else S_BLUE
        bar = fit(
            fractional_gauge(ratio, W, bar_style, track_style=DIM),
            W,
        )

        if reordering:
            annotation = "reordering · Enter save"
        else:
            annotation = "↑/↓ pick"
        top: list[Text] = [
            Text(""),
            header,
            bar,
            Text(""),
            section_title("🎯 MONTHLY GOALS", annotation, W),
        ]

        # ---- feedback / inline prompt
        feedback: list[Text] = []
        if st.todo_editor.edit_mode is not None:
            feedback = prompt_lines(
                PROMPT_PREFIX.get(st.todo_editor.edit_mode, "Goal: "),
                st.todo_editor.edit_draft,
                st.todo_editor.edit_error,
                W,
            )
        elif st.todo_editor.notice:
            if st.todo_editor.notice_error:
                notice = cat(
                    Text("● ", style=S_ORANGE),
                    Text(st.todo_editor.notice, style=S_ORANGE),
                )
            else:
                notice = Text(st.todo_editor.notice, style=MUTED)
            feedback = [fit(notice, W, ellipsis=True)]

        if feedback:
            bottom_lines = feedback
        elif H - len(top) >= len(LEGEND_ROWS):
            bottom_lines = legend_lines(W)
        else:
            bottom_lines = []
        if bottom_lines:
            budget = max(1, H - len(top) - len(bottom_lines))
        else:
            budget = max(1, H - len(top))

        if reordering:
            by_id = {todo.id: todo for todo in items}
            ordered = [
                by_id[todo_id]
                for todo_id in st.todo_editor.reorder_ids
                if todo_id in by_id
            ]
            shown = {todo.id for todo in ordered}
            ordered.extend(todo for todo in items if todo.id not in shown)
            display = ordered
            selected_id: int | None = st.todo_editor.reorder_id
        else:
            display = items
            selected_id = st.todo_editor.selected_id
        if selected_id not in {todo.id for todo in display}:
            selected_id = None

        list_lines: list[Text] = []
        if display:
            anchor_idx = next(
                (i for i, todo in enumerate(display) if todo.id == selected_id), 0
            )
            if len(display) > budget:
                start = min(
                    max(0, anchor_idx - budget // 2), len(display) - budget
                )
                if anchor_idx < start:
                    start = anchor_idx
                elif anchor_idx >= start + budget:
                    start = anchor_idx - budget + 1
                window = list(enumerate(display))[start : start + budget]
            else:
                window = list(enumerate(display))
            for _pos, todo in window:
                selected = selected_id is not None and todo.id == selected_id
                if reordering and selected:
                    cursor = Text("↕ ", style=S_BLUE)
                elif selected:
                    cursor = Text("▸ ", style=S_BLUE)
                else:
                    cursor = Text("  ")
                mark = "[x]" if todo.done else "[ ]"
                if selected:
                    mark_style = (
                        f"bold underline {GREEN if todo.done else FG}"
                    )
                    name_style = f"bold underline {BLUE}"
                else:
                    mark_style = S_GREEN if todo.done else S_MUTED
                    name_style = S_FG
                row = cat(
                    cursor,
                    Text(mark, style=mark_style),
                    Text(" "),
                    Text(todo.name, style=name_style),
                )
                list_lines.append(fit(row, W, ellipsis=True))
        else:
            empty = [
                Text("🌱 No monthly goals yet", style=S_VAL),
                Text(
                    f"Press a to add your first goal for {month_label}.",
                    style=MUTED,
                ),
            ]
            list_lines = [fit(line, W, ellipsis=True) for line in empty[:budget]]
        while len(list_lines) < budget:
            list_lines.append(Text(""))

        lines = top + list_lines + bottom_lines
        return page_frame(lines, self.size.width, H)
