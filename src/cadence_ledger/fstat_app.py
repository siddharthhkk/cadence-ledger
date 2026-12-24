#!/usr/bin/env python3
"""ledger — a calm personal focus ledger TUI (Textual).

Launch:  python3 fstat_app.py
Reads the local focus history + sidecar metadata through fstat_data.
"""

from __future__ import annotations

import calendar
import math
import sys
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

# Make sibling modules importable however the script is launched.
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

try:
    from . import fstat_data
except Exception as _exc:  # pragma: no cover - reported calmly in the UI
    fstat_data = None
    _DATA_IMPORT_ERROR: Exception | None = _exc
else:
    _DATA_IMPORT_ERROR = None

try:
    from . import fstat_habits
except Exception as _exc:  # pragma: no cover - reported calmly in the UI
    fstat_habits = None
    _HABITS_IMPORT_ERROR: Exception | None = _exc
else:
    _HABITS_IMPORT_ERROR = None

try:
    from . import fstat_daily
except Exception as _exc:  # pragma: no cover - reported calmly in the UI
    fstat_daily = None
    _DAILY_IMPORT_ERROR: Exception | None = _exc
else:
    _DAILY_IMPORT_ERROR = None

try:
    from . import fstat_water
except Exception as _exc:  # pragma: no cover - reported calmly in the UI
    fstat_water = None
    _WATER_IMPORT_ERROR: Exception | None = _exc
else:
    _WATER_IMPORT_ERROR = None

from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding

from . import fstat_config
from .fstat_calendar import CalendarPage
from .fstat_calendar_model import shift_month
from .fstat_daily_controller import DailyControllerMixin
from .fstat_daily_page import DailyPage
from .fstat_editor import EditorState
from .fstat_goal_settings import GoalSettingsScreen
from .fstat_habits_controller import HabitControllerMixin
from .fstat_habits_page import HabitsPage
from .fstat_monthly_controller import MonthlyControllerMixin
from .fstat_monthly_page import MonthlyPage
from .fstat_overview import OverviewPage
from .fstat_pages import (
    PAGE_CALENDAR,
    PAGE_DAILY,
    PAGE_HABITS,
    PAGE_MONTHLY,
    PAGE_OVERVIEW,
    PAGE_SELECTORS,
    PAGE_TRENDS,
)
from .fstat_shell import FooterBar, Hairline, HeaderBar, TooSmall
from .fstat_theme import BG, FG, PULSE_TO
from .fstat_trends import TrendsPage
from .fstat_ui import BLUE, mix_hex

MIN_WIDTH = 90
MIN_HEIGHT = 26


@dataclass
class AppState:
    snapshot: object | None = None
    live: str | None = None
    error: str | None = None
    page: int = PAGE_OVERVIEW
    selected_day: date | None = None
    range_idx: int = 1  # 30d
    cal_year: int | None = None
    cal_month: int | None = None
    cal_follow: bool = True
    cal_open: bool = False
    cal_scroll: int = 0
    habits: object | None = None
    habits_error: str | None = None
    habit_day: date | None = None
    habit_editor: EditorState = field(default_factory=EditorState)
    water: object | None = None
    water_error: str | None = None
    daily: object | None = None
    daily_error: str | None = None
    daily_day: date | None = None
    daily_editor: EditorState = field(default_factory=EditorState)
    todo_year: int | None = None
    todo_month: int | None = None
    todo_editor: EditorState = field(default_factory=EditorState)


class FstatApp(DailyControllerMixin, MonthlyControllerMixin, HabitControllerMixin, App):
    TITLE = "ledger"
    ENABLE_COMMAND_PALETTE = False
    CSS = f"""
    Screen {{
        layout: grid;
        grid-size: 1 5;
        grid-rows: 2 1 1fr 1 1;
        background: {BG};
        color: {FG};
    }}
    Screen.too-small {{
        grid-size: 1 1;
        grid-rows: 1fr;
    }}
    #header {{ height: 2; background: {BG}; }}
    .rule {{ height: 1; background: {BG}; }}
    #footer {{ height: 1; background: {BG}; }}
    .page {{ display: none; height: 100%; background: {BG}; color: {FG}; }}
    .page.active {{ display: block; }}
    #toosmall {{ display: none; height: 100%; width: 100%; background: {BG}; }}
    Screen.too-small #header, Screen.too-small .rule, Screen.too-small #footer, Screen.too-small .page {{
        display: none;
    }}
    Screen.too-small #toosmall {{ display: block; }}
    """
    BINDINGS = [
        Binding("left_square_bracket", "prev_page", "Prev page", show=False),
        Binding("right_square_bracket", "next_page", "Next page", show=False),
        Binding("left", "nav_left", "Left", show=False),
        Binding("right", "nav_right", "Right", show=False),
        Binding("up", "nav_up", "Up", show=False),
        Binding("down", "nav_down", "Down", show=False),
        Binding("enter", "open_day", "Open day", show=False),
        Binding("escape", "close_day", "Close day", show=False),
        Binding("r", "refresh_data", "Refresh", show=False),
        Binding("space", "toggle_habit", "Check", show=False),
        Binding("a", "add_habit", "Add", show=False),
        Binding("e", "edit_habit", "Edit", show=False),
        Binding("x", "remove_habit", "Remove", show=False),
        Binding("m", "main_habit", "Main", show=False),
        Binding("g", "goal_link_habit", "Goal link", show=False),
        Binding("plus", "add_water", "Add water", show=False),
        Binding("minus", "remove_water", "Remove water", show=False),
        Binding("w", "water_goal", "Water goal", show=False),
        Binding("c", "daily_goal", "Daily goal", show=False),
        Binding("q", "quit", "Quit", show=False),
        Binding("ctrl+c", "quit", "Quit", show=False, priority=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.state = AppState()
        self._too_small = False
        self._pulse_phase = 0.0

    def live_style(self) -> str:
        if self.state.live is None:
            return f"bold {BLUE}"
        pulse = (math.sin(self._pulse_phase) + 1) / 2
        return f"bold {mix_hex(BLUE, PULSE_TO, 0.10 + 0.45 * pulse)}"

    def _pulse_tick(self) -> None:
        st = self.state
        if st.live is None or self._too_small or st.error is not None:
            self._pulse_phase = 0.0
            return
        self._pulse_phase = time.time() * 2 * math.pi / 1.3
        self.query_one("#header").refresh()
        if st.page == PAGE_OVERVIEW:
            self.query_one(PAGE_SELECTORS[PAGE_OVERVIEW]).refresh()

    @property
    def _habits_module(self):
        return fstat_habits

    @property
    def _daily_module(self):
        return fstat_daily

    @property
    def _water_module(self):
        return fstat_water

    # ------------------------------------------------------------ compose ---
    def compose(self) -> ComposeResult:
        yield HeaderBar(id="header")
        yield Hairline(id="rule1", classes="rule")
        yield OverviewPage(id="page-overview", classes="page active")
        yield TrendsPage(id="page-trends", classes="page")
        yield CalendarPage(id="page-calendar", classes="page")
        yield HabitsPage(id="page-habits", classes="page")
        yield DailyPage(id="page-daily", classes="page")
        yield MonthlyPage(id="page-monthly", classes="page")
        yield Hairline(id="rule2", classes="rule")
        yield FooterBar(id="footer")
        yield TooSmall(id="toosmall")

    def on_mount(self) -> None:
        self._apply_too_small(self.size.width, self.size.height)
        self._reload()
        self.set_interval(3.0, self._tick)
        self.set_interval(0.3, self._pulse_tick)

    # --------------------------------------------------------------- data ---
    def input_blocked(self) -> bool:
        return self._too_small or self.state.error is not None

    def _tick(self) -> None:
        self._reload()

    def _reload(self) -> None:
        st = self.state
        self._load_habits()
        self._load_water()
        if fstat_data is None:
            st.error = f"fstat_data unavailable ({_DATA_IMPORT_ERROR})"
            self._refresh_views()
            return
        try:
            snapshot = fstat_data.load_snapshot()
        except Exception as exc:  # calm error panel, last state kept
            st.error = f"{type(exc).__name__}: {exc}"
            st.live = None
            self._refresh_views()
            return
        st.error = None
        st.live = fstat_data.read_live_stopwatch()
        self._load_daily(snapshot.today)
        self._apply_goal_days(snapshot)
        self._apply_snapshot(snapshot)
        self._clamp_calendar_scroll()
        self._refresh_views()

    def _clamp_calendar_scroll(self) -> None:
        st = self.state
        if st.snapshot is None or not st.cal_open or self.input_blocked():
            return
        self.query_one("#page-calendar", CalendarPage).clamp_scroll()

    def _load_habits(self) -> None:
        st = self.state
        if fstat_habits is None:
            st.habits = None
            st.habits_error = f"fstat_habits unavailable ({_HABITS_IMPORT_ERROR})"
            return
        try:
            st.habits = fstat_habits.load_snapshot()
        except Exception as exc:  # corrupt/unreadable habits DB, calm panel
            st.habits = None
            st.habits_error = f"{type(exc).__name__}: {exc}"
        else:
            st.habits_error = None
            self._apply_goal_days(st.snapshot)

    def _load_water(self) -> None:
        st = self.state
        if fstat_water is None:
            st.water = None
            st.water_error = f"fstat_water unavailable ({_WATER_IMPORT_ERROR})"
            return
        try:
            st.water = fstat_water.load_snapshot()
        except Exception as exc:
            st.water = None
            st.water_error = f"{type(exc).__name__}: {exc}"
        else:
            st.water_error = None

    def _load_daily(self, today: date) -> None:
        st = self.state
        if fstat_daily is None:
            st.daily = None
            st.daily_error = f"fstat_daily unavailable ({_DAILY_IMPORT_ERROR})"
            return
        try:
            fstat_daily.rollover(today)
            st.daily = fstat_daily.load_snapshot()
        except Exception as exc:
            st.daily = None
            st.daily_error = f"{type(exc).__name__}: {exc}"
        else:
            st.daily_error = None

    def _apply_goal_days(self, snapshot) -> None:
        st = self.state
        if st.habits is not None and snapshot is not None:
            st.habits.goal_days = snapshot.goal_met_days()

    def _apply_snapshot(self, snapshot) -> None:
        st = self.state
        old_today = st.snapshot.today if st.snapshot is not None else None
        st.snapshot = snapshot
        today = snapshot.today
        selection_changed = False
        if st.selected_day is None:
            st.selected_day = today
            selection_changed = True
        elif old_today is not None and st.selected_day == old_today and today != old_today:
            st.selected_day = today  # midnight rollover while viewing today
            selection_changed = True
        if st.selected_day > today:
            st.selected_day = today
            selection_changed = True
        if selection_changed:
            st.cal_scroll = 0
        month_changed = False
        if st.cal_year is None or st.cal_month is None or st.cal_follow:
            if (st.cal_year, st.cal_month) != (today.year, today.month):
                st.cal_year, st.cal_month = today.year, today.month
                month_changed = True
        if month_changed and st.cal_open:
            if st.selected_day is None or (st.selected_day.year, st.selected_day.month) != (
                st.cal_year,
                st.cal_month,
            ):
                st.cal_open = False
                st.cal_scroll = 0
        if st.habit_day is None:
            st.habit_day = today
        elif old_today is not None and st.habit_day == old_today and today != old_today:
            st.habit_day = today  # rollover follows today only when viewing today
        if st.habit_day > today:
            st.habit_day = today
        if st.daily_day is None:
            st.daily_day = today
        elif old_today is not None and st.daily_day == old_today and today != old_today:
            st.daily_day = today  # rollover follows today only when viewing today
        if st.daily_day > today:
            st.daily_day = today
        if st.todo_year is None or st.todo_month is None:
            st.todo_year, st.todo_month = today.year, today.month
        elif (
            old_today is not None
            and today != old_today
            and (st.todo_year, st.todo_month) == (old_today.year, old_today.month)
        ):
            st.todo_year, st.todo_month = today.year, today.month
        self._reconcile_habit_reorder()
        self._sync_habit_selection()
        self._reconcile_daily_reorder()
        self._sync_daily_selection()
        self._reconcile_todo_reorder()
        self._sync_todo_selection()

    def _refresh_views(self) -> None:
        for sel in ("#header", "#footer") + PAGE_SELECTORS:
            self.query_one(sel).refresh()

    def _refresh_current(self) -> None:
        self.query_one(PAGE_SELECTORS[self.state.page]).refresh()

    # ----------------------------------------------------------- footer -----
    def footer_hints(self) -> tuple[tuple[str, str], ...]:
        st = self.state
        if st.error is not None:
            return (("r", "retry"), ("q", "quit"))
        if self._too_small:
            return (("q", "quit"),)
        if st.page == PAGE_OVERVIEW:
            return (
                ("c", "goal"),
                ("[ / ]", "pages"),
                ("r", "refresh"),
                ("q", "quit"),
            )
        if st.page == PAGE_TRENDS:
            return (("←/→", "range"), ("[ / ]", "pages"), ("r", "refresh"), ("q", "quit"))
        if st.page == PAGE_HABITS:
            if st.habits_error is not None:
                return (("[ / ]", "pages"), ("r", "retry"), ("q", "quit"))
            if st.habit_editor.edit_mode is not None:
                return (
                    ("Enter", "save"),
                    ("Esc", "cancel"),
                    ("Bksp", "delete"),
                    ("Ctrl+C", "quit"),
                )
            if st.habit_editor.reorder_ids is not None:
                return (
                    ("↑/↓", "move"),
                    ("Enter", "save"),
                    ("Esc", "cancel"),
                    ("q", "quit"),
                )
            return (
                ("←/→", "day"),
                ("↑/↓", "pick"),
                ("Space", "check"),
                ("Enter", "move"),
                ("a", "add"),
                ("e", "edit"),
                ("x", "del"),
                ("g", "link"),
                ("m", "main"),
                ("[ / ]", "pg"),
                ("q", "quit"),
            )
        if st.page == PAGE_DAILY:
            if st.daily_error is not None:
                return (("[ / ]", "pages"), ("r", "retry"), ("q", "quit"))
            if st.daily_editor.edit_mode is not None:
                return (
                    ("Enter", "save"),
                    ("Esc", "cancel"),
                    ("Bksp", "delete"),
                    ("Ctrl+C", "quit"),
                )
            if st.daily_editor.reorder_ids is not None:
                return (
                    ("↑/↓", "move"),
                    ("Enter", "save"),
                    ("Esc", "cancel"),
                    ("q", "quit"),
                )
            if not self._daily_is_today():
                return (
                    ("←/→", "day"),
                    ("[ / ]", "pages"),
                    ("q", "quit"),
                )
            return (
                ("←/→", "day"),
                ("↑/↓", "pick"),
                ("Space", "check"),
                ("Enter", "move"),
                ("a", "add"),
                ("e", "edit"),
                ("x", "del"),
                ("[ / ]", "pages"),
                ("q", "quit"),
            )
        if st.page == PAGE_MONTHLY:
            if st.habits_error is not None:
                return (("[ / ]", "pages"), ("r", "retry"), ("q", "quit"))
            if st.todo_editor.edit_mode is not None:
                return (
                    ("Enter", "save"),
                    ("Esc", "cancel"),
                    ("Bksp", "delete"),
                    ("Ctrl+C", "quit"),
                )
            if st.todo_editor.reorder_ids is not None:
                return (
                    ("↑/↓", "move"),
                    ("Enter", "save"),
                    ("Esc", "cancel"),
                    ("q", "quit"),
                )
            return (
                ("←/→", "month"),
                ("↑/↓", "pick"),
                ("Space", "check"),
                ("Enter", "move"),
                ("a", "add"),
                ("e", "edit"),
                ("x", "del"),
                ("[ / ]", "pages"),
                ("q", "quit"),
            )
        if st.cal_open:
            return (
                ("←/→", "month"),
                ("click", "day"),
                ("↑/↓", "scroll"),
                ("Esc", "overview"),
                ("[ / ]", "pages"),
                ("r", "refresh"),
                ("q", "quit"),
            )
        return (
            ("←/→", "month"),
            ("click/Enter", "day"),
            ("[ / ]", "pages"),
            ("r", "refresh"),
            ("q", "quit"),
        )

    # ----------------------------------------------------------- pages ------

    def _set_page(self, page: int) -> None:
        if not 0 <= page < len(PAGE_SELECTORS):
            return
        st = self.state
        target = page
        if st.habit_editor.reorder_ids is not None and target != st.page:
            return
        if st.todo_editor.reorder_ids is not None and target != st.page:
            return
        if st.daily_editor.reorder_ids is not None and target != st.page:
            return
        if target == st.page:
            return
        if target == PAGE_HABITS:
            snap = st.snapshot
            st.habit_day = snap.today if snap is not None else date.today()
            self._clear_habit_transient(clear_notice=True)
            self._sync_habit_selection()
        elif st.page == PAGE_HABITS:
            self._clear_habit_transient(clear_notice=True)
            self._sync_habit_selection()
        if target == PAGE_DAILY:
            self._enter_daily_page()
        elif st.page == PAGE_DAILY:
            self._clear_daily_transient(clear_notice=True)
            self._sync_daily_selection()
        if target == PAGE_MONTHLY:
            self._enter_todo_page()
        elif st.page == PAGE_MONTHLY:
            self._clear_todo_transient(clear_notice=True)
            self._sync_todo_selection()
        st.page = target
        for i, sel in enumerate(PAGE_SELECTORS):
            self.query_one(sel).set_class(i == st.page, "active")
        for sel in ("#header", "#footer", PAGE_SELECTORS[st.page]):
            self.query_one(sel).refresh()

    def goto_page(self, page: int) -> None:
        self._set_page(page)

    def action_prev_page(self) -> None:
        if not self.input_blocked():
            self._set_page(self.state.page - 1)

    def action_next_page(self) -> None:
        if not self.input_blocked():
            self._set_page(self.state.page + 1)

    # ------------------------------------------------------ calendar state --
    def select_habit_day(self, day: date) -> None:
        st = self.state
        snap = st.snapshot
        if snap is None or st.habit_editor.reorder_ids is not None or st.habit_editor.edit_mode is not None:
            return
        today = snap.today
        if day > today:
            day = today
        if st.habit_day == day:
            return
        st.habit_day = day
        st.habit_editor.notice = None
        st.habit_editor.notice_error = False
        self._sync_habit_selection()
        self._refresh_current()

    def shift_month(self, delta: int) -> None:
        st = self.state
        snap = st.snapshot
        if snap is None:
            return
        today = snap.today
        cy = st.cal_year or today.year
        cm = st.cal_month or today.month
        ny, nm = shift_month(cy, cm, delta)
        if (ny, nm) > (today.year, today.month):
            ny, nm = today.year, today.month
        if (ny, nm) == (cy, cm):
            return
        st.cal_year, st.cal_month = ny, nm
        base = st.selected_day or today
        ndays = calendar.monthrange(ny, nm)[1]
        new_day = date(ny, nm, min(base.day, ndays))
        if new_day > today:
            new_day = today
        st.selected_day = new_day
        st.cal_follow = (ny, nm) == (today.year, today.month)
        st.cal_open = False
        st.cal_scroll = 0
        self._sync_habit_selection()
        self._refresh_current()

    def open_day(self, day: date | None = None) -> None:
        st = self.state
        snap = st.snapshot
        if snap is None:
            return
        today = snap.today
        if day is not None:
            if day > today:
                return
            st.selected_day = day
            st.cal_year, st.cal_month = day.year, day.month
            st.cal_follow = (day.year, day.month) == (today.year, today.month)
        elif st.selected_day is None:
            st.selected_day = today
        if st.selected_day is not None and st.selected_day > today:
            st.selected_day = today
        st.cal_open = True
        st.cal_scroll = 0
        self._sync_habit_selection()
        self._refresh_views()

    def close_day(self) -> None:
        st = self.state
        if not st.cal_open:
            return
        st.cal_open = False
        st.cal_scroll = 0
        self._refresh_views()

    # ----------------------------------------------------------- actions ----
    def action_nav_left(self) -> None:
        self._nav_horizontal(-1)

    def action_nav_right(self) -> None:
        self._nav_horizontal(1)

    def _nav_horizontal(self, direction: int) -> None:
        st = self.state
        if st.snapshot is None or self.input_blocked():
            return
        if st.page == PAGE_TRENDS:  # Trends: cycle range
            st.range_idx = (st.range_idx + direction) % 4
            self._refresh_current()
        elif st.page == PAGE_CALENDAR:  # Calendar: switch months
            self.shift_month(direction)
        elif st.page == PAGE_HABITS:  # Habits: move habit day
            if st.habit_editor.reorder_ids is not None or st.habit_editor.edit_mode is not None:
                return
            base = st.habit_day or st.snapshot.today
            self.select_habit_day(base + timedelta(days=direction))
        elif st.page == PAGE_DAILY:  # Daily: move task day
            self._move_daily_day(direction)
        elif st.page == PAGE_MONTHLY:  # Monthly: switch months
            self._shift_todo_month(direction)

    def action_nav_up(self) -> None:
        self._nav_vertical(-1)

    def action_nav_down(self) -> None:
        self._nav_vertical(1)

    def _nav_vertical(self, direction: int) -> None:
        st = self.state
        if st.snapshot is None or self.input_blocked():
            return
        if st.page == PAGE_HABITS:  # Habits: move habit selection
            self._move_habit_selection(direction)
            return
        if st.page == PAGE_DAILY:  # Daily: move task selection
            self._move_daily_selection(direction)
            return
        if st.page == PAGE_MONTHLY:  # Monthly: move goal selection
            self._move_todo_selection(direction)
            return
        if st.page == PAGE_CALENDAR and st.cal_open:
            self.query_one(PAGE_SELECTORS[PAGE_CALENDAR], CalendarPage).scroll_sessions(direction)

    def action_open_day(self) -> None:
        st = self.state
        if self.input_blocked() or st.snapshot is None:
            return
        if st.page == PAGE_CALENDAR:
            if not st.cal_open:
                self.open_day()
        elif st.page == PAGE_HABITS:
            if st.habit_editor.reorder_ids is not None:
                self._commit_habit_reorder()
            else:
                self._start_habit_reorder()
        elif st.page == PAGE_DAILY:
            if st.daily_editor.reorder_ids is not None:
                self._commit_daily_reorder()
            else:
                self._start_daily_reorder()
        elif st.page == PAGE_MONTHLY:
            if st.todo_editor.reorder_ids is not None:
                self._commit_todo_reorder()
            else:
                self._start_todo_reorder()

    def action_close_day(self) -> None:
        st = self.state
        if self.input_blocked():
            return
        if st.page == PAGE_DAILY:
            if st.daily_editor.edit_mode is not None:
                self._cancel_daily_edit()
            elif st.daily_editor.reorder_ids is not None:
                self._cancel_daily_reorder()
            return
        if st.page == PAGE_MONTHLY:
            if st.todo_editor.edit_mode is not None:
                self._cancel_todo_edit()
            elif st.todo_editor.reorder_ids is not None:
                self._cancel_todo_reorder()
            return
        if st.page == PAGE_HABITS and st.habit_editor.reorder_ids is not None:
            st.habit_editor.reorder_ids = None
            st.habit_editor.reorder_id = None
            st.habit_editor.notice = "Reorder cancelled"
            st.habit_editor.notice_error = False
            self._sync_habit_selection()
            self._refresh_views()
            return
        if st.page == PAGE_CALENDAR and st.cal_open:
            self.close_day()

    def action_refresh_data(self) -> None:
        if not self._too_small:
            self._reload()

    def action_daily_goal(self) -> None:
        if self.input_blocked() or len(self.screen_stack) > 1:
            return
        st = self.state
        if (
            st.habit_editor.edit_mode is not None
            or st.todo_editor.edit_mode is not None
            or st.daily_editor.edit_mode is not None
            or st.habit_editor.reorder_ids is not None
            or st.todo_editor.reorder_ids is not None
            or st.daily_editor.reorder_ids is not None
        ):
            return
        initial = fstat_config.load_daily_goal_minutes()
        self.push_screen(GoalSettingsScreen(initial, self._save_daily_goal))

    def _save_daily_goal(self, minutes: int) -> str | None:
        try:
            fstat_config.save_daily_goal_minutes(minutes)
        except (fstat_config.ConfigError, OSError) as exc:
            return str(exc)
        self._reload()
        return None

    # ----------------------------------------------------------- sizing -----
    def on_resize(self, event: events.Resize) -> None:
        self._apply_too_small(event.size.width, event.size.height)
        if not self._too_small:
            self._clamp_calendar_scroll()

    def _apply_too_small(self, width: int, height: int) -> None:
        too = width < MIN_WIDTH or height < MIN_HEIGHT
        self._too_small = too
        base = self.screen_stack[0] if self.screen_stack else self.screen
        base.set_class(too, "too-small")
        if too:
            base.query_one("#toosmall").refresh()


def main() -> None:
    FstatApp().run()


if __name__ == "__main__":
    main()
