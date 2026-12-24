"""Daily page: per-day checklist, inline editing, and reorder."""

from __future__ import annotations

from rich.text import Text

from .fstat_ui import (
    BLUE,
    DIM,
    FG,
    GREEN,
    MUTED,
    S_BLUE,
    S_FG,
    S_GREEN,
    S_LIVE,
    S_MUTED,
    S_ORANGE,
    S_VAL,
    Page,
    cat,
    fit,
    fmt_day_long,
    fmt_dm,
    fractional_gauge,
    page_frame,
    prompt_lines,
    section_title,
    spread,
)

PROMPT_PREFIX = {
    "add": "Add task: ",
    "rename": "Rename task: ",
}


class DailyPage(Page):
    def extra_error(self, st) -> tuple[str, str] | None:
        if st.daily_error:
            return st.daily_error, "Couldn't load daily tasks"
        return None

    def required_state(self, st) -> bool:
        return st.snapshot is not None and st.daily is not None

    def render_body(self, st, snap, W: int, H: int) -> Text:
        daily = st.daily

        today = snap.today
        day = st.daily_day or today
        day = min(day, today)
        is_today = day == today
        items = daily.on(day)
        done = sum(1 for task in items if task.done)
        total = len(items)
        reordering = st.daily_editor.reorder_ids is not None

        # ---- date header with today/read-only marker + done summary
        head = cat(
            Text("🗓️ ", style=None),
            Text(fmt_day_long(day), style=S_VAL),
            Text("  ·  today", style=S_LIVE) if is_today else Text("  ·  read-only", style=S_MUTED),
        )
        if total:
            meta = Text(
                f"{done} / {total} done",
                style=S_GREEN if done == total else S_VAL,
            )
        else:
            meta = Text("0 / 0 done", style=S_MUTED)
        header = spread(head, meta, W)

        # ---- full-width fractional progress bar
        ratio = (done / total) if total else 0.0
        bar_style = S_GREEN if total and done == total else S_BLUE
        bar = fit(fractional_gauge(ratio, W, bar_style, track_style=DIM), W)

        if reordering:
            annotation = "reordering · Enter save"
        elif not is_today:
            annotation = "read-only"
        elif items:
            annotation = "↑/↓ pick"
        else:
            annotation = ""

        top: list[Text] = [
            Text(""),
            header,
            bar,
            Text(""),
            section_title("📝 TASKS", annotation, W),
        ]

        # ---- feedback / inline prompt (below list, above footer)
        feedback: list[Text] = []
        if st.daily_editor.edit_mode is not None:
            feedback = prompt_lines(
                PROMPT_PREFIX.get(st.daily_editor.edit_mode, "Task: "),
                st.daily_editor.edit_draft,
                st.daily_editor.edit_error,
                W,
            )
        elif st.daily_editor.notice:
            if st.daily_editor.notice_error:
                notice = cat(
                    Text("● ", style=S_ORANGE),
                    Text(st.daily_editor.notice, style=S_ORANGE),
                )
            else:
                notice = Text(st.daily_editor.notice, style=MUTED)
            feedback = [fit(notice, W, ellipsis=True)]

        budget = max(1, H - len(top) - len(feedback))

        if reordering:
            by_id = {task.id: task for task in items}
            ordered = [
                by_id[task_id]
                for task_id in st.daily_editor.reorder_ids
                if task_id in by_id
            ]
            shown = {task.id for task in ordered}
            ordered.extend(task for task in items if task.id not in shown)
            display = ordered
            selected_id: int | None = st.daily_editor.reorder_id
        else:
            display = items
            selected_id = st.daily_editor.selected_id if is_today else None
        if selected_id not in {task.id for task in display}:
            selected_id = None

        list_lines: list[Text] = []
        if display:
            anchor_idx = next(
                (i for i, task in enumerate(display) if task.id == selected_id), 0
            )
            if len(display) > budget:
                start = min(
                    max(0, anchor_idx - budget // 2), len(display) - budget
                )
                if anchor_idx < start:
                    start = anchor_idx
                elif anchor_idx >= start + budget:
                    start = anchor_idx - budget + 1
                window = list(enumerate(display))[start:start + budget]
            else:
                window = list(enumerate(display))
            for _pos, task in window:
                selected = (
                    is_today and selected_id is not None and task.id == selected_id
                )
                if reordering and selected:
                    cursor = Text("↕ ", style=S_BLUE)
                elif selected:
                    cursor = Text("▸ ", style=S_BLUE)
                else:
                    cursor = Text("  ")
                mark = "[x]" if task.done else "[ ]"
                if selected:
                    mark_style = f"bold underline {GREEN if task.done else FG}"
                    name_style = f"bold underline {BLUE}"
                else:
                    mark_style = S_GREEN if task.done else S_MUTED
                    name_style = S_FG
                carried = Text("  ↪", style=S_MUTED) if task.carried else Text("")
                row = cat(
                    cursor,
                    Text(mark, style=mark_style),
                    Text(" "),
                    Text(task.name, style=name_style),
                    carried,
                )
                list_lines.append(fit(row, W, ellipsis=True))
        else:
            if is_today:
                empty = [
                    Text("🌱 No tasks for today", style=S_VAL),
                    Text("Press a to add your first task.", style=MUTED),
                ]
            else:
                empty = [
                    Text(f"🌱 No tasks on {fmt_dm(day)}.", style=S_VAL),
                    Text("Past days are read-only — ←/→ moves day.", style=MUTED),
                ]
            list_lines = [fit(line, W, ellipsis=True) for line in empty[:budget]]
        while len(list_lines) < budget:
            list_lines.append(Text(""))

        lines = top + list_lines[:budget] + feedback
        return page_frame(lines, self.size.width, H)
