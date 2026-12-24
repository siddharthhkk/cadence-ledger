"""Calendar page: persistent month grid with month summary or day panel."""

from __future__ import annotations

import calendar
from datetime import date

from rich.text import Text
from textual import events

from .fstat_calendar_model import (
    MONTHS_FULL,
    TrackerFact,
    day_facts,
    month_facts,
)
from .fstat_theme import HEAT_FUTURE, HEAT_LEVELS, HEAT_SWATCH
from .fstat_ui import (
    DIM,
    GREEN,
    HAIR,
    MO,
    MUTED,
    ORANGE,
    S_BLUE,
    S_FG,
    S_GREEN,
    S_HEAD,
    S_LABEL,
    S_LIVE,
    S_MUTED,
    S_VAL,
    Page,
    cat,
    day_window_minutes,
    fit,
    fmt_day_long,
    fmt_duration,
    fmt_goal_short,
    fmt_range_hm,
    fractional_gauge,
    goal_seconds,
    hero_rows,
    hero_time_str,
    is_work,
    overlay,
    page_frame,
    plural,
    render_cells,
    render_error,
    section_title,
    source_tag,
    spread,
)

WD2 = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
CAL_LEVELS = HEAT_LEVELS
CAL_FUTURE = HEAT_FUTURE
CAL_SWATCH = HEAT_SWATCH

MIN_SESSION_ROWS = 3


def month_columns(width: int) -> tuple[int, int, int]:
    """(tile width, grid width, right panel width) for the Calendar page."""
    cell_w = 6 if width >= 104 else 5
    grid_w = 7 * cell_w + 12
    rpw = width - grid_w - 4
    if rpw < 24:
        cell_w = 5
        grid_w = 7 * cell_w + 12
        rpw = width - grid_w - 4
    return cell_w, grid_w, rpw


def panel_timeline_rows(height: int) -> int:
    if height <= 21:
        return 1
    if height <= 24:
        return 2
    return 3


def _pack_habit_rows(
    items: list[Text], width: int, gap: str = "   ", max_rows: int | None = None
) -> tuple[list[Text], int]:
    rows: list[Text] = []
    current = Text()
    shown = 0
    for item in items:
        piece = item.copy()
        if piece.cell_len > width:
            piece = fit(piece, width, ellipsis=True)
        needed = (len(gap) if current.cell_len else 0) + piece.cell_len
        if current.cell_len and current.cell_len + needed > width:
            rows.append(fit(current, width, ellipsis=True))
            current = Text()
        if not current.cell_len and max_rows is not None and len(rows) >= max_rows:
            break
        if current.cell_len:
            current.append(gap)
        current.append(piece)
        shown += 1
    if current.cell_len:
        rows.append(fit(current, width, ellipsis=True))
    return rows, shown


def pack_habit_items(
    items: list[Text], width: int, gap: str = "   ", max_rows: int | None = None
) -> list[Text]:
    """Flow compact habit items into padded rows; cap with an explicit +N more row."""
    if not items or (max_rows is not None and max_rows <= 0):
        return []
    all_rows, shown = _pack_habit_rows(items, width, gap)
    if max_rows is None or len(all_rows) <= max_rows:
        return all_rows
    if max_rows == 1:
        return [fit(Text(f"+{len(items)} more", style=MUTED), width, ellipsis=True)]
    rows, shown = _pack_habit_rows(items, width, gap, max_rows - 1)
    rows.append(fit(Text(f"+{len(items) - shown} more", style=MUTED), width, ellipsis=True))
    return rows


def habit_progress_mark(habits, day: date, today: date) -> tuple[str, bool] | None:
    """(done/total, all_done) for a tile, or None for future/zero-active days."""
    if habits is None or day > today:
        return None
    done, total = habits.done_on(day)
    if total <= 0:
        return None
    return f"{done}/{total}", done == total


def cal_level(seconds: int, goal_sec: int) -> int:
    if seconds <= 0:
        return 0
    if goal_sec <= 0:
        return 4
    ratio = seconds / goal_sec
    if ratio < 0.5:
        return 1
    if ratio < 1.0:
        return 2
    if ratio < 1.5:
        return 3
    return 4


class CalendarPage(Page):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._prev_hit: tuple[int, int, int] | None = None
        self._next_hit: tuple[int, int, int] | None = None
        self._tile_hits: list[tuple[int, int, int, int, date]] = []
        self._todo_block_hit: tuple[int, int, int, int, int, int] | None = None

    def _clear_hits(self) -> None:
        self._prev_hit = None
        self._next_hit = None
        self._tile_hits = []
        self._todo_block_hit = None

    def on_resize(self, event: events.Resize) -> None:
        self.clamp_scroll()
        self.refresh()

    # -- scrolling used by app actions and mouse wheel in day detail
    def _day_habits(
        self, day: date, width: int, max_rows: int | None
    ) -> tuple[str, list[Text]]:
        """Heading summary plus compact read-only habit/main rows for day detail."""
        habits = self.app.state.habits
        if habits is None:
            return "unavailable", [
                fit(
                    Text("Habits unavailable — press r to retry", style=MUTED),
                    width,
                    ellipsis=True,
                )
            ]
        done, total = habits.done_on(day)
        summary = f"{done}/{total}"
        main_items: list[Text] = []
        for main in habits.main_active_on(day):
            checked = habits.is_main_checked(main.id, day)
            main_items.append(
                cat(
                    Text("• ", style=S_MUTED),
                    Text(
                        "[x]" if checked else "[ ]",
                        style=S_GREEN if checked else S_MUTED,
                    ),
                    Text(" "),
                    Text(main.name, style=S_FG),
                )
            )
        active = habits.active_on(day)
        regular_items: list[Text] = []
        for habit in active:
            checked = habits.is_checked(habit.id, day)
            regular_items.append(
                cat(
                    Text(
                        "[x]" if checked else "[ ]",
                        style=S_GREEN if checked else S_MUTED,
                    ),
                    Text(" "),
                    Text(habit.name, style=S_FG),
                    Text("  🎯", style=S_MUTED) if habit.goal_linked else Text(""),
                )
            )
        if max_rows is not None and max_rows <= 0:
            return summary, []
        if not main_items and not regular_items:
            return summary, [
                fit(
                    Text("🌱 No habits active on this day", style=MUTED),
                    width,
                    ellipsis=True,
                )
            ]
        if not main_items:
            return summary, pack_habit_items(
                regular_items, width, max_rows=max_rows
            )
        if not regular_items:
            return summary, pack_habit_items(main_items, width, max_rows=max_rows)
        if max_rows is None:
            return summary, (
                pack_habit_items(main_items, width)
                + pack_habit_items(regular_items, width)
            )
        main_budget = max(1, max_rows - 1)
        main_rows = pack_habit_items(main_items, width, max_rows=main_budget)
        regular_budget = max(0, max_rows - len(main_rows))
        regular_rows = (
            pack_habit_items(regular_items, width, max_rows=regular_budget)
            if regular_budget > 0
            else []
        )
        return summary, main_rows + regular_rows

    def _visible_sessions(self) -> int:
        W0, H = self.size.width, self.size.height
        W = W0 - 4
        if W < 50 or H < 10:
            return 0
        st = self.app.state
        snap = st.snapshot
        if snap is None:
            return 0
        _, _, rpw = month_columns(W)
        if rpw < 16:
            return 0
        day = st.selected_day or snap.today
        if day > snap.today:
            day = snap.today
        _, vis = self._day_panel(snap, day, rpw, H)
        return vis

    def clamp_scroll(self) -> None:
        st = self.app.state
        snap = st.snapshot
        if snap is None or not st.cal_open:
            return
        day = st.selected_day or snap.today
        if day > snap.today:
            day = snap.today
        n_day = sum(1 for s in snap.sessions if s.end.date() == day)
        vis = self._visible_sessions()
        st.cal_scroll = max(0, min(max(0, n_day - vis), st.cal_scroll))

    def scroll_sessions(self, delta: int) -> None:
        st = self.app.state
        snap = st.snapshot
        if snap is None or not st.cal_open or self.app.input_blocked():
            return
        day = st.selected_day or snap.today
        if day > snap.today:
            day = snap.today
        vis = self._visible_sessions()
        if vis <= 0:
            st.cal_scroll = 0
            return
        n_day = sum(1 for s in snap.sessions if s.end.date() == day)
        max_s = max(0, n_day - vis)
        new_scroll = max(0, min(max_s, st.cal_scroll + delta))
        if new_scroll != st.cal_scroll:
            st.cal_scroll = new_scroll
            self.refresh()

    def on_mouse_scroll_down(self, event: events.MouseScrollDown) -> None:
        if self.app.state.cal_open and not self.app.input_blocked():
            self.scroll_sessions(3)
            event.stop()

    def on_mouse_scroll_up(self, event: events.MouseScrollUp) -> None:
        if self.app.state.cal_open and not self.app.input_blocked():
            self.scroll_sessions(-3)
            event.stop()

    def on_click(self, event: events.Click) -> None:
        if self.app.input_blocked():
            return
        for hit, delta in ((self._prev_hit, -1), (self._next_hit, 1)):
            if hit is None:
                continue
            x0, x1, y = hit
            if event.y == y and x0 <= event.x < x1:
                self.app.shift_month(delta)
                return
        block = self._todo_block_hit
        if block is not None:
            x0, x1, y0, y1, year, month = block
            if x0 <= event.x < x1 and y0 <= event.y < y1:
                self.app.open_monthly_page(year, month)
                return
        for x0, x1, y0, y1, day in self._tile_hits:
            if x0 <= event.x < x1 and y0 <= event.y < y1:
                self.app.open_day(day)
                return

    # -- rendering
    def prepare_render(self) -> None:
        self._clear_hits()

    def min_size(self) -> tuple[int, int]:
        return (50, 10)

    def required_state(self, st) -> bool:
        return st.snapshot is not None

    def render_body(self, st, snap, W: int, H: int) -> Text:
        return self._render_month(snap, self.size.width, W, H)

    def _render_month(self, snap, W0: int, W: int, H: int) -> Text:
        st = self.app.state
        today = snap.today
        df = snap.daily_focus
        habits = st.habits
        pad = 2
        cy = st.cal_year or today.year
        cm = st.cal_month or today.month
        selected = st.selected_day or today
        if selected > today:
            selected = today
        first = date(cy, cm, 1)
        ndays = calendar.monthrange(cy, cm)[1]
        lead = first.weekday()
        weeks = (lead + ndays + 6) // 7

        cell_h = 3 if H >= 22 else 2
        cell_w, grid_w, rpw = month_columns(W)
        if rpw < 16:
            return render_error(W0, H, "terminal too narrow for calendar")

        reserve_todo = 3 if H >= 12 else 0
        avail = H - 4 - reserve_todo
        gapy = 1
        while cell_h > 2 and weeks * cell_h + (weeks - 1) > avail:
            cell_h -= 1
        if weeks * cell_h + (weeks - 1) > avail:
            gapy = 0

        gapx = 2
        left: list[Text] = [Text("")]
        prev_x_inner = 0
        title = Text(f"🗓️ {MONTHS_FULL[cm - 1]} {cy}", style=S_VAL)
        head = cat(
            Text("‹", style=S_BLUE),
            Text("  "),
            title,
            Text("  "),
            Text("›", style=S_BLUE),
        )
        next_x_inner = head.cell_len - Text("›").cell_len
        left.append(fit(head, grid_w))
        self._prev_hit = (pad + prev_x_inner, pad + prev_x_inner + 1, 1)
        self._next_hit = (pad + next_x_inner, pad + next_x_inner + 1, 1)

        wk_cells = [(" ", None)] * grid_w
        for i, lab in enumerate(WD2):
            x0 = i * (cell_w + gapx)
            overlay(wk_cells, x0 + max(0, (cell_w - 2) // 2), lab, MUTED)
        left.append(render_cells(wk_cells))
        left.append(Text(""))

        grid_y0 = 4
        total_rows = weeks * cell_h + max(0, weeks - 1) * gapy
        for _ in range(total_rows):
            left.append(Text(""))
        # tile specs: (x0, y_tile, bg, fg, text, is_today, is_selected, mark)
        # mark is None or (done/total text, all_done, foreground color)
        specs = []
        self._tile_hits = []
        for w in range(weeks):
            for col in range(7):
                daynum = w * 7 + col - lead + 1
                if daynum < 1 or daynum > ndays:
                    continue
                d = date(cy, cm, daynum)
                focus = int(df.get(d, 0) or 0)
                g = goal_seconds(snap, d)
                lvl = cal_level(focus, g)
                is_today = d == today
                is_future = d > today
                if is_future:
                    bg, fg = CAL_FUTURE
                else:
                    bg, fg = CAL_LEVELS[lvl]
                is_selected = (not is_future) and d == selected
                txt = f"[{daynum:2d}]" if is_today else f"{daynum:2d}"
                mark = habit_progress_mark(habits, d, today)
                mark_info = None
                if mark is not None:
                    mark_text, all_done = mark
                    mark_fg = fg if lvl > 0 else MUTED
                    mark_info = (mark_text, all_done, mark_fg)
                x0 = col * (cell_w + gapx)
                yt = grid_y0 + w * (cell_h + gapy)
                specs.append((x0, yt, bg, fg, txt, is_today, is_selected, mark_info))
                if not is_future:
                    self._tile_hits.append((pad + x0, pad + x0 + cell_w, yt, yt + cell_h, d))
        for gy in range(grid_y0, grid_y0 + total_rows):
            cells = [(" ", None)] * grid_w
            left[gy] = cells
        num_off = 1 if cell_h >= 3 else 0
        mark_row = cell_h - 1
        for x0, yt, bg, fg, txt, is_today, is_selected, mark_info in specs:
            bg_style = f"on {bg}"
            for rr in range(cell_h):
                y = yt + rr
                if y >= len(left):
                    continue
                cells = left[y]
                for cx in range(cell_w):
                    pos = x0 + cx
                    if 0 <= pos < grid_w:
                        cells[pos] = (" ", bg_style)
                if rr == num_off:
                    if is_selected:
                        overlay(cells, x0, "▸", f"bold {fg} on {bg}")
                        lx = x0 + 1 + max(0, (cell_w - 1 - len(txt)) // 2)
                        nstyle = f"bold underline {fg} on {bg}"
                    else:
                        lx = x0 + max(0, (cell_w - len(txt)) // 2)
                        nstyle = f"{'bold ' if is_today else ''}{fg} on {bg}"
                    overlay(cells, lx, txt, nstyle)
                elif rr == mark_row and mark_info is not None:
                    mark_text, all_done, mark_fg = mark_info
                    mark_text = mark_text[:cell_w]
                    mx = x0 + max(0, (cell_w - len(mark_text)) // 2)
                    mstyle = f"{'bold underline ' if all_done else ''}{mark_fg} on {bg}"
                    overlay(cells, mx, mark_text, mstyle)
        # convert grid rows
        for gy in range(grid_y0, grid_y0 + total_rows):
            if gy < len(left):
                left[gy] = render_cells(left[gy]) if isinstance(left[gy], list) else left[gy]
        if reserve_todo:
            if habits is not None:
                done, total = habits.monthly_progress(cy, cm)
            else:
                done, total = 0, 0
            if total:
                pct = done * 100 // total
                meta = f"{done} / {total} done · {pct}%"
                meta_style = S_GREEN if done == total else S_VAL
            else:
                meta = "0 / 0 done"
                meta_style = S_MUTED
            label = Text("🎯 MONTHLY GOALS", style=S_HEAD)
            meta_t = Text(meta, style=meta_style)
            block_head = spread(label, meta_t, grid_w)
            ratio = (done / total) if total else 0.0
            bar_style = S_GREEN if total and done == total else S_BLUE
            block_bar = fit(
                fractional_gauge(ratio, grid_w, bar_style, track_style=DIM),
                grid_w,
            )
            block_gap_y = len(left)
            left.append(Text(""))
            left.append(block_head)
            block_bar_y = len(left)
            left.append(block_bar)
            self._todo_block_hit = (
                pad,
                pad + grid_w,
                block_gap_y,
                block_bar_y + 1,
                cy,
                cm,
            )
        # trim/pad left
        left = left[:H]
        while len(left) < H:
            left.append(Text(""))

        # ---- right panel: month overview or selected-day detail
        if st.cal_open:
            day = st.selected_day or today
            right, _ = self._day_panel(snap, day, rpw, H)
        else:
            right = self._month_panel(snap, cy, cm, rpw, H)

        # ---- compose inner lines
        inner: list[Text] = []
        for y in range(H):
            lft = fit(left[y], grid_w)
            div = Text("│", style=HAIR) if y >= 1 else Text(" ")
            rgt = right[y] if y < len(right) else Text("")
            inner.append(cat(lft, Text(" "), div, Text(" "), fit(rgt, rpw)))
        return page_frame(inner, W0, H)

    def _month_panel(
        self, snap, cy: int, cm: int, rpw: int, height: int | None = None
    ) -> list[Text]:
        st = self.app.state
        facts = month_facts(snap, st.habits, st.water, st.water_error, cy, cm)
        goal_today_short = fmt_goal_short(facts.goal_today_seconds)
        style_for = {"green": S_GREEN, "val": S_VAL, "muted": S_MUTED}

        def kv(label: str, value: Text) -> Text:
            return spread(Text(label, style=S_LABEL), value, rpw)

        def tracker_row(fact: TrackerFact) -> Text:
            suffix_w = Text(fact.suffix).cell_len
            icon = Text(fact.icon, style=S_LABEL)
            style = style_for[fact.style]
            if suffix_w + icon.cell_len + 1 > rpw:
                return fit(Text(fact.suffix, style=style), rpw, ellipsis=True)
            label_budget = rpw - suffix_w - 1
            name_budget = max(0, label_budget - icon.cell_len)
            name_t = Text(fact.label, style=S_LABEL)
            if name_t.cell_len > name_budget:
                name_t = fit(name_t, name_budget, ellipsis=True)
            return spread(cat(icon, name_t), Text(fact.suffix, style=style), rpw)

        main_rows = [tracker_row(fact) for fact in facts.main_rows]
        water_row = tracker_row(facts.water_row) if facts.water_row is not None else None

        def build_panel(rows: list[Text]) -> list[tuple[Text, bool]]:
            tagged: list[tuple[Text, bool]] = []

            def add(line: Text, optional: bool = False) -> None:
                tagged.append((line, optional))

            add(Text(""))
            heading = f"🗓️ MONTH · {MO[cm - 1].upper()} {facts.year}"
            add(fit(Text(heading, style=S_LABEL), rpw, ellipsis=True))
            for row in hero_rows(hero_time_str(facts.month_total), S_VAL, rpw):
                add(row)
            add(Text(""), True)
            add(kv("ACTIVE DAYS", Text(f"{facts.n_active} / {facts.ndays}", style=S_VAL)))
            add(
                kv(
                    "DAILY AVG",
                    Text(
                        fmt_duration(facts.avg_month) if facts.n_active else "—",
                        style=S_VAL,
                    ),
                )
            )
            add(
                kv(
                    "GOAL MET",
                    Text(
                        plural(facts.n_met, "day"),
                        style=S_GREEN if facts.n_met > 0 else S_MUTED,
                    ),
                )
            )
            add(Text(""), True)
            if facts.current_streak is None:
                cur_text = Text("--", style=S_MUTED)
                longest_text = Text("--", style=S_MUTED)
            else:
                cur_text = Text(
                    plural(facts.current_streak, "day"),
                    style=S_GREEN if facts.current_streak > 0 else S_MUTED,
                )
                longest_text = Text(
                    plural(facts.longest_streak, "day"), style=S_VAL
                )
            add(kv("CURRENT STREAK", cur_text))
            add(kv("LONGEST STREAK", longest_text))
            add(Text(""), True)
            inten_head = Text("🎨 INTENSITY", style=S_HEAD)
            inten_note = Text("vs each day's goal", style=MUTED)
            if inten_head.cell_len + 1 + inten_note.cell_len <= rpw:
                inten = cat(
                    inten_head,
                    Text(" " * (rpw - inten_head.cell_len - inten_note.cell_len)),
                    inten_note,
                )
            else:
                inten = inten_head
            add(fit(inten, rpw, ellipsis=True))
            swatch_row = Text("less  ", style=MUTED)
            for i, colr in enumerate(CAL_SWATCH):
                if i:
                    swatch_row.append("  ")
                swatch_row.append("██", style=colr)
            swatch_row.append("  more", style=MUTED)
            add(fit(swatch_row, rpw, ellipsis=True))
            if rpw >= 40:
                add(
                    fit(
                        Text("0  ·  <50%  ·  <100%  ·  <150%  ·  150%+", style=DIM),
                        rpw,
                        ellipsis=True,
                    )
                )
            elif goal_today_short and rpw >= 28:
                add(
                    fit(
                        Text(f"today's goal {goal_today_short}", style=DIM),
                        rpw,
                        ellipsis=True,
                    )
                )
            add(Text(""), True)
            add(fit(Text("✅ HABITS", style=S_HEAD), rpw, ellipsis=True))
            if facts.today_done is None:
                today_text = Text("—", style=S_MUTED)
            else:
                t_done, t_total = facts.today_done
                today_text = Text(
                    f"{t_done} / {t_total}",
                    style=S_GREEN if t_done == t_total else S_VAL,
                )
            add(kv("• TODAY", today_text))
            if facts.month_all_done is None:
                month_text = Text("—  no habits", style=S_MUTED)
            else:
                month_text = Text(
                    f"{facts.month_all_done} / {facts.ndays} all done",
                    style=S_VAL if facts.month_all_done > 0 else S_MUTED,
                )
            add(kv("• MONTH", month_text))
            for row in rows:
                add(row)
            if water_row is not None:
                add(water_row)
            return tagged

        if height is None:
            return [line for line, _optional in build_panel(main_rows)]
        fixed_nonmain = sum(1 for _line, optional in build_panel([]) if not optional)
        max_main = max(0, height - fixed_nonmain)
        shown_main = main_rows
        if len(shown_main) > max_main:
            if max_main <= 0:
                shown_main = []
            elif max_main == 1:
                shown_main = [
                    fit(
                        Text(f"+{len(main_rows)} more main habits", style=S_MUTED),
                        rpw,
                        ellipsis=True,
                    )
                ]
            else:
                hidden = len(shown_main) - (max_main - 1)
                shown_main = shown_main[: max_main - 1] + [
                    fit(
                        Text(f"+{hidden} more main habits", style=S_MUTED),
                        rpw,
                        ellipsis=True,
                    )
                ]
        tagged = build_panel(shown_main)
        while len(tagged) > height:
            optional_idx = next(
                (i for i in range(len(tagged) - 1, -1, -1) if tagged[i][1]),
                None,
            )
            if optional_idx is None:
                break
            tagged.pop(optional_idx)
        return [line for line, _optional in tagged[:height]]

    def _day_panel(
        self, snap, day: date, rpw: int, H: int
    ) -> tuple[list[Text], int]:
        st = self.app.state
        facts = day_facts(snap, day)
        today = snap.today
        day = facts.day
        day_sessions = list(facts.sessions)
        n_day = len(day_sessions)
        day_focus = facts.focus_seconds
        dgoal = facts.goal_seconds
        dmet = facts.met
        dstyle = S_GREEN if dmet else (S_BLUE if day_focus > 0 else S_MUTED)

        lines: list[Text] = [Text("")]
        head = cat(
            Text(fmt_day_long(day), style=S_VAL),
            Text(" · today", style=S_LIVE) if day == today else Text(""),
        )
        meta = Text(plural(n_day, "session"), style=MUTED)
        lines.append(spread(head, meta, rpw))

        lines.extend(hero_rows(hero_time_str(day_focus), dstyle, rpw))

        if dgoal > 0:
            dpct = f"{min(999, int(round(day_focus * 100 / dgoal)))}%"
            pct_line = cat(Text(dpct, style=dstyle), Text(f" of {fmt_duration(dgoal)} goal", style=MUTED))
            if dmet:
                over = day_focus - dgoal
                status = cat(Text("goal met", style=S_GREEN))
                if over >= 60:
                    status.append(f" (+{fmt_duration(over)} over)", style=MUTED)
            else:
                status = Text(f"{fmt_duration(dgoal - day_focus)} to goal", style=MUTED)
        else:
            pct_line = Text("no goal set", style=MUTED)
            status = Text("")
        lines.append(fit(pct_line, rpw, ellipsis=True))
        lines.append(fit(status, rpw, ellipsis=True))

        ratio = (day_focus / dgoal) if dgoal > 0 else 0.0
        lines.append(
            fractional_gauge(
                ratio, rpw, S_GREEN if dmet else S_BLUE, track_style=DIM
            )
        )

        timeline_rows = panel_timeline_rows(H)

        def content_budget(blanks: int) -> int:
            return max(0, H - (11 + timeline_rows + blanks) - 2 - MIN_SESSION_ROWS)

        desired_summary, desired_rows = self._day_habits(day, rpw, max_rows=None)
        desired_count = len(desired_rows)
        blanks = 0
        habit_summary, habit_lines = desired_summary, desired_rows
        for candidate in (2, 1, 0):
            if desired_count <= content_budget(candidate):
                blanks = candidate
                break
        else:
            blanks = 0
            habit_summary, habit_lines = self._day_habits(
                day, rpw, max_rows=content_budget(0)
            )

        if blanks >= 1:
            lines.append(Text(""))
        overlapping = []
        for s in snap.sessions:
            win = day_window_minutes(s, day)
            if win is not None:
                overlapping.append((s, win))
        cells = [(" ", None)] * rpw
        has_work = False
        has_incomplete = False
        has_break = False
        for s, (a, b) in overlapping:
            if not is_work(s):
                continue
            c0 = int(a / 1440.0 * rpw)
            c1 = int((b * rpw + 1439) // 1440)
            c0 = max(0, min(rpw - 1, c0))
            c1 = max(c0 + 1, min(rpw, c1))
            if s.completed:
                ch, cs = "█", GREEN
                has_work = True
            else:
                ch, cs = "▒", ORANGE
                has_incomplete = True
            for c in range(c0, c1):
                cells[c] = (ch, cs)
        for s, (a, b) in overlapping:
            if is_work(s):
                continue
            c0 = int(a / 1440.0 * rpw)
            c1 = int((b * rpw + 1439) // 1440)
            c0 = max(0, min(rpw - 1, c0))
            c1 = max(c0 + 1, min(rpw, c1))
            has_break = True
            for c in range(c0, c1):
                cells[c] = ("░", DIM)

        def legend(short_incomplete: bool) -> Text:
            parts: list[Text] = []
            if has_work:
                parts.append(cat(Text("█", style=GREEN), Text(" work", style=MUTED)))
            if has_break:
                parts.append(cat(Text("░", style=DIM), Text(" break", style=MUTED)))
            if has_incomplete:
                label = " inc" if short_incomplete else " incomplete"
                parts.append(cat(Text("▒", style=ORANGE), Text(label, style=MUTED)))
            leg = Text()
            for i, part in enumerate(parts):
                if i:
                    leg.append("  ")
                leg.append(part)
            return leg

        tl_head = Text("⏱️ TIMELINE", style=S_HEAD)
        leg = legend(False)
        if tl_head.cell_len + 1 + leg.cell_len > rpw:
            leg = legend(True)
        lines.append(spread(tl_head, leg, rpw))

        tl = render_cells(cells)
        for _ in range(timeline_rows):
            lines.append(tl.copy())

        ac = [(" ", None)] * rpw
        for h in (0, 3, 6, 9, 12, 15, 18, 21, 24):
            lab = f"{h:02d}"
            pos = int(round(h / 24.0 * (rpw - 1)))
            start = 0 if h == 0 else (rpw - 2 if h == 24 else pos - 1)
            start = max(0, min(rpw - 2, start))
            overlay(ac, start, lab, DIM)
        lines.append(render_cells(ac))

        if blanks >= 2:
            lines.append(Text(""))
        lines.append(section_title("✅ HABITS", habit_summary, rpw))
        lines.extend(habit_lines)
        vis = max(0, H - len(lines) - 2)
        lines.append(Text(""))

        scroll = max(0, min(max(0, n_day - vis), st.cal_scroll))
        if n_day > vis > 0:
            hi = min(n_day, scroll + vis)
            sessions_meta = f"↑/↓ scroll · {scroll + 1}–{hi} of {n_day}"
            if Text("📋 SESSIONS").cell_len + 1 + Text(sessions_meta).cell_len > rpw:
                sessions_meta = f"↑/↓ {scroll + 1}–{hi} of {n_day}"
            lines.append(section_title("📋 SESSIONS", sessions_meta, rpw))
        else:
            lines.append(fit(Text("📋 SESSIONS", style=S_HEAD), rpw))

        if n_day == 0:
            if vis > 0:
                lines.append(
                    fit(Text("🌙 No sessions on this day", style=MUTED), rpw, ellipsis=True)
                )
        elif vis > 0:
            dur_w = max(len(fmt_duration(s.duration_seconds)) for s in day_sessions)
            dur_w = max(3, min(7, dur_w))
            prefix_w = 11 + 1 + dur_w + 1
            for j in range(min(vis, n_day - scroll)):
                s = day_sessions[scroll + j]
                if is_work(s):
                    time_style = S_FG
                    dur_style = S_VAL if s.completed else MUTED
                    label = s.label.strip() if s.label else ""
                    lab_t = Text(label, style=S_FG) if label else Text("—", style=S_MUTED)
                    tag = source_tag(s) + ("" if s.completed else "!")
                    tag_style = MUTED if s.completed else ORANGE
                    tag_w = len(tag)
                    lab_w = max(1, rpw - prefix_w - 1 - tag_w)
                    lab_fit = fit(lab_t, lab_w, ellipsis=True)
                    row = spread(
                        cat(
                            Text(fmt_range_hm(s.start, s.end), style=time_style),
                            Text(" "),
                            fit(
                                Text(fmt_duration(s.duration_seconds), style=dur_style),
                                dur_w,
                                "right",
                            ),
                            Text(" "),
                            lab_fit,
                        ),
                        Text(tag, style=tag_style),
                        rpw,
                    )
                else:
                    row = cat(
                        Text(fmt_range_hm(s.start, s.end), style=S_MUTED),
                        Text(" "),
                        fit(Text(fmt_duration(s.duration_seconds), style=S_MUTED), dur_w, "right"),
                        Text(" "),
                        fit(Text(s.session_type or "Break", style=MUTED), max(1, rpw - prefix_w), ellipsis=True),
                    )
                lines.append(fit(row, rpw))
        return lines, vis
