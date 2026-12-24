"""Habits page: binary daily checklist, inline editing, and 7-day strip."""

from __future__ import annotations

from datetime import date, timedelta

from rich.text import Text

from .fstat_ui import (
    BLUE,
    DIM,
    FG,
    GREEN,
    HAIR,
    MUTED,
    S_BLUE,
    S_DIM,
    S_FG,
    S_GREEN,
    S_HEAD,
    S_LIVE,
    S_MUTED,
    S_ORANGE,
    S_VAL,
    Page,
    cat,
    fit,
    fmt_day_long,
    fmt_day_short,
    fmt_dm,
    fractional_gauge,
    overlay,
    page_frame,
    prompt_lines,
    render_cells,
    section_title,
    spread,
)
from .fstat_water import (
    WATER_STEP_ML,
    fmt_litres,
    fmt_litres_value,
    water_percent,
)

WD_SHORT = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
PROMPT_PREFIX = {
    "add": "Add habit: ",
    "rename": "Rename habit: ",
    "main_add": "Add main habit: ",
    "main_rename": "Rename main: ",
}


def selected_index(active: list, selected_id: int | None) -> int:
    """Index of the selected id in active habits, or 0 (or -1 when empty)."""
    for i, habit in enumerate(active):
        if habit.id == selected_id:
            return i
    return 0 if active else -1


def habit_day_state(habits, day: date) -> tuple[int, int] | None:
    """(done, total) for a day with active habits, or None when zero active."""
    done, total = habits.done_on(day)
    return (done, total) if total else None


def history_strip(habits, today: date, selected_day: date, width: int) -> list[Text]:
    """Three lines: heading, weekday labels, and done/total values for 7 days."""
    start = selected_day - timedelta(days=6)
    n_days = 7
    range_text = f"{fmt_dm(start)} – {fmt_dm(selected_day)}"
    lines = [
        section_title(
            "📅 LAST 7 DAYS",
            range_text,
            width,
        )
    ]
    label_cells = [(" ", None)] * max(0, width)
    value_cells = [(" ", None)] * max(0, width)
    for i in range(n_days):
        day = start + timedelta(days=i)
        x0 = i * width // n_days
        x1 = (i + 1) * width // n_days
        cw = x1 - x0
        if cw <= 0:
            continue
        label = f"{WD_SHORT[day.weekday()]} {day.day}"
        if day == today:
            label = f"[{label}]"
        if day == selected_day:
            label = "▸" + label
            label_style = f"bold underline {BLUE}"
        elif day == today:
            label_style = f"bold {FG}"
        else:
            label_style = MUTED
        if len(label) > cw:
            label = label[:cw]
        lx = x0 + max(0, (cw - len(label)) // 2)
        overlay(label_cells, lx, label, label_style)

        state = habit_day_state(habits, day)
        if state is None:
            value = "—"
            value_style = DIM
        else:
            done, total = state
            value = f"{done}/{total}"
            value_style = f"bold {GREEN}" if done == total else FG
            if day == selected_day:
                value_style = f"underline {value_style}"
        if len(value) > cw:
            value = value[:cw]
        vx = x0 + max(0, (cw - len(value)) // 2)
        overlay(value_cells, vx, value, value_style)
    lines.append(render_cells(label_cells))
    lines.append(render_cells(value_cells))
    return lines


def main_row(habits, main, day: date, selected: bool, width: int) -> Text:
    """Single main-habit tick/untick row fitted to width."""
    active = day >= main.created_on
    checked = habits.is_main_checked(main.id, day)
    cursor = Text("▸ ", style=S_BLUE) if selected else Text("  ")
    if not active:
        mark = Text("[·]", style=S_DIM)
    else:
        if selected:
            mark_style = f"bold underline {GREEN if checked else FG}"
        else:
            mark_style = S_GREEN if checked else S_MUTED
        mark = Text("[x]" if checked else "[ ]", style=mark_style)
    if selected:
        name_style = f"bold underline {BLUE}"
    elif active:
        name_style = S_FG
    else:
        name_style = S_MUTED
    row = cat(cursor, mark, Text(" "), Text(main.name, style=name_style))
    return fit(row, width, ellipsis=True)


def water_block(
    water,
    day: date,
    today: date,
    width: int,
) -> tuple[list[Text], dict[str, tuple[int, int, int]]]:
    """Three-row water section (spacer, heading, controls) plus inner hitboxes."""
    if water is None:
        error = fit(
            cat(
                Text("● ", style=S_ORANGE),
                Text("Couldn't load water log — press r to retry", style=S_ORANGE),
            ),
            width,
            ellipsis=True,
        )
        return [Text(""), section_title("💧 WATER", "unavailable", width), error], {}
    editable = day == today
    amount = water.amount_for(day)
    goal = water.goal_for(day, today)
    met = goal > 0 and amount >= goal
    pct = water_percent(amount, goal)
    readout_t = Text(
        f"{fmt_litres_value(amount)} / {fmt_litres(goal)} · {pct}%",
        style=S_GREEN if met else S_VAL,
    )
    hint = "w edit" if editable else "read-only"
    left_t = Text("💧 WATER", style=S_HEAD)
    right_t = cat(readout_t, Text(f"  ·  {hint}", style=S_MUTED))
    heading = spread(left_t, right_t, width)
    gap = max(1, width - left_t.cell_len - right_t.cell_len)
    goal_x0 = left_t.cell_len + gap
    goal_x1 = min(width, goal_x0 + readout_t.cell_len)

    control_style = S_BLUE if editable else S_DIM
    minus = Text(" − ", style=control_style)
    plus = Text(" + ", style=control_style)
    gauge_w = max(1, width - minus.cell_len - plus.cell_len)
    ratio = (amount / goal) if goal > 0 else 0.0
    gauge = fractional_gauge(
        ratio,
        gauge_w,
        S_GREEN if met else S_BLUE,
        track_style=DIM,
    )
    controls = fit(cat(minus, gauge, plus), width)
    hits = {
        "minus": (0, minus.cell_len, 2),
        "plus": (width - plus.cell_len, width, 2),
        "goal": (goal_x0, goal_x1, 1),
    }
    return [Text(""), heading, controls], hits


class HabitsPage(Page):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._water_hits: dict[str, tuple[int, int, int]] = {}

    def _clear_water_hits(self) -> None:
        self._water_hits = {}

    def on_click(self, event) -> None:
        if self.app.input_blocked():
            return
        for key, delta in (("minus", -WATER_STEP_ML), ("plus", WATER_STEP_ML)):
            hit = self._water_hits.get(key)
            if hit is None:
                continue
            x0, x1, y = hit
            if event.y == y and x0 <= event.x < x1:
                self.app._water_adjust(delta)
                return
        hit = self._water_hits.get("goal")
        if hit is not None:
            x0, x1, y = hit
            if event.y == y and x0 <= event.x < x1:
                self.app._water_open_goal()
                return

    def prepare_render(self) -> None:
        self._clear_water_hits()

    def extra_error(self, st) -> tuple[str, str] | None:
        if st.habits_error:
            return st.habits_error, "Couldn't load habits"
        return None

    def required_state(self, st) -> bool:
        return st.snapshot is not None and st.habits is not None

    def render_body(self, st, snap, W: int, H: int) -> Text:
        habits = st.habits

        today = snap.today
        day = st.habit_day or today
        if day > today:
            day = today
        active = habits.active_on(day)
        done, total = habits.done_on(day)
        reordering = st.habit_editor.reorder_ids is not None
        main_habits = habits.main_habits
        main_ids = [main.id for main in main_habits]

        # ---- selected-day header + done/total summary (regular habits only)
        head = cat(
            Text(fmt_day_long(day), style=S_VAL),
            Text("  ·  today", style=S_LIVE) if day == today else Text(""),
        )
        if total:
            meta = Text(
                f"{done} / {total} done",
                style=S_GREEN if done == total else S_VAL,
            )
        else:
            meta = Text("no active habits", style=S_MUTED)
        header = spread(head, meta, W)

        selected_main_id = None if reordering else st.habit_editor.main_selected_id
        if selected_main_id not in main_ids:
            selected_main_id = None
        main_annotation = "" if reordering else "m add"
        max_main_rows = max(1, H - 16)
        if len(main_habits) > max_main_rows:
            visible_count = max(1, max_main_rows - 1)
            if selected_main_id in main_ids:
                idx = main_ids.index(selected_main_id)
                start = min(
                    max(0, idx - visible_count // 2),
                    len(main_habits) - visible_count,
                )
            else:
                start = 0
            window = main_habits[start:start + visible_count]
            hidden = len(main_habits) - len(window)
            main_lines = [
                main_row(habits, main, day, main.id == selected_main_id, W)
                for main in window
            ]
            main_lines.append(
                fit(
                    Text(f"… +{hidden} more main habits", style=S_MUTED),
                    W,
                    ellipsis=True,
                )
            )
        elif main_habits:
            main_lines = [
                main_row(habits, main, day, main.id == selected_main_id, W)
                for main in main_habits
            ]
        else:
            main_lines = [
                fit(
                    Text("—  No main habits yet · press m to add", style=S_MUTED),
                    W,
                    ellipsis=True,
                )
            ]
        main_section = [
            section_title("• MAIN HABITS", main_annotation, W),
            *main_lines,
            Text(""),
        ]

        # ---- regular rows (reorder draft order while reordering)
        if reordering:
            by_id = {habit.id: habit for habit in active}
            ordered = [
                by_id[habit_id]
                for habit_id in st.habit_editor.reorder_ids
                if habit_id in by_id
            ]
            shown = {habit.id for habit in ordered}
            ordered.extend(habit for habit in active if habit.id not in shown)
            active_display = ordered
            selected_regular_id: int | None = st.habit_editor.reorder_id
        else:
            active_display = active
            selected_regular_id = (
                None if selected_main_id is not None else st.habit_editor.selected_id
            )
        if selected_regular_id not in {habit.id for habit in active_display}:
            selected_regular_id = None

        if reordering:
            habits_annotation = "reordering · Enter save"
        elif active:
            habits_annotation = "↑/↓ pick"
        else:
            habits_annotation = ""

        top: list[Text] = [
            Text(""),
            header,
            Text(""),
            *main_section,
            section_title("✅ HABITS", habits_annotation, W),
        ]

        # ---- feedback/prompt area (above the strip)
        feedback: list[Text] = []
        if st.habit_editor.edit_mode is not None:
            feedback = prompt_lines(
                PROMPT_PREFIX.get(st.habit_editor.edit_mode, "Habit: "),
                st.habit_editor.edit_draft,
                st.habit_editor.edit_error,
                W,
            )
        elif st.habit_editor.notice:
            if st.habit_editor.notice_error:
                notice = cat(
                    Text("● ", style=S_ORANGE),
                    Text(st.habit_editor.notice, style=S_ORANGE),
                )
            else:
                notice = Text(st.habit_editor.notice, style=MUTED)
            feedback = [fit(notice, W, ellipsis=True)]

        strip = history_strip(habits, today, day, W)
        separator = fit(Text("─" * W, style=HAIR), W)
        water_lines, water_rel_hits = water_block(st.water, day, today, W)
        budget = max(
            1,
            H
            - len(top)
            - len(feedback)
            - len(water_lines)
            - 1
            - len(strip),
        )

        list_lines: list[Text] = []
        if active_display:
            anchor = (
                selected_regular_id
                if selected_regular_id is not None
                else st.habit_editor.selected_id
            )
            idx = selected_index(active_display, anchor)
            if len(active_display) > budget:
                start = min(max(0, idx - budget // 2), len(active_display) - budget)
                if idx < start:
                    start = idx
                elif idx >= start + budget:
                    start = idx - budget + 1
                window = list(enumerate(active_display))[start:start + budget]
            else:
                window = list(enumerate(active_display))
            for _pos, habit in window:
                selected = (
                    selected_regular_id is not None
                    and habit.id == selected_regular_id
                )
                checked = habits.is_checked(habit.id, day)
                if reordering and selected:
                    cursor = Text("↕ ", style=S_BLUE)
                elif selected:
                    cursor = Text("▸ ", style=S_BLUE)
                else:
                    cursor = Text("  ")
                mark = "[x]" if checked else "[ ]"
                if selected:
                    mark_style = f"bold underline {GREEN if checked else FG}"
                    name_style = f"bold underline {BLUE}"
                else:
                    mark_style = S_GREEN if checked else S_MUTED
                    name_style = S_FG
                linked_mark = (
                    Text("  🎯", style=S_MUTED) if habit.goal_linked else Text("")
                )
                row = cat(
                    cursor,
                    Text(mark, style=mark_style),
                    Text(" "),
                    Text(habit.name, style=name_style),
                    linked_mark,
                )
                list_lines.append(fit(row, W, ellipsis=True))
        else:
            if not habits.habits:
                empty = [
                    Text("🌱 No habits yet", style=S_VAL),
                    Text("Press a to add your first habit — it starts today.", style=MUTED),
                ]
            elif day == today:
                empty = [
                    Text("🌱 No active habits today.", style=S_VAL),
                    Text("Removed habits stay in history on earlier days — ←/→ to look back.", style=MUTED),
                ]
            else:
                empty = [
                    Text(f"🌱 No habits active on {fmt_day_short(day)}.", style=S_VAL),
                    Text("They may have started later or been removed earlier — ←/→ moves day.", style=MUTED),
                ]
            list_lines = [fit(line, W, ellipsis=True) for line in empty[:budget]]
        while len(list_lines) < budget:
            list_lines.append(Text(""))

        shown_list = list_lines[:budget]
        water_y = len(top) + len(shown_list) + len(feedback)
        self._water_hits = {
            key: (2 + x0, 2 + x1, water_y + y)
            for key, (x0, x1, y) in water_rel_hits.items()
        }
        lines = top + shown_list + feedback + water_lines + [separator] + strip
        return page_frame(lines, self.size.width, H)
