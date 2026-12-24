"""Habit page actions, editing, reorder, and selection state for ledger."""

from __future__ import annotations

import sqlite3
from datetime import date

from textual import events

from .fstat_editor import (
    error_message,
    move_reorder,
    process_edit_key,
    reconcile_reorder,
)
from .fstat_habits_page import selected_index
from .fstat_pages import PAGE_HABITS
from .fstat_ui import fmt_dm
from .fstat_water import WATER_STEP_ML, fmt_litres
from .fstat_water_settings import WaterGoalSettingsScreen


class HabitControllerMixin:
    def _habit_day(self) -> date:
        st = self.state
        today = st.snapshot.today if st.snapshot is not None else date.today()
        day = st.habit_day or today
        return min(day, today)

    def _sync_habit_selection(self) -> None:
        st = self.state
        habits = st.habits
        if habits is None:
            return
        active = habits.active_on(self._habit_day())
        active_ids = {habit.id for habit in active}
        main_ids = {main.id for main in habits.main_habits}
        if st.habit_editor.reorder_ids is not None:
            st.habit_editor.main_selected_id = None
            if st.habit_editor.selected_id not in active_ids:
                st.habit_editor.selected_id = active[0].id if active else None
            return
        if st.habit_editor.main_selected_id in main_ids:
            st.habit_editor.selected_id = None
            return
        st.habit_editor.main_selected_id = None
        if st.habit_editor.selected_id in active_ids:
            return
        if active:
            st.habit_editor.selected_id = active[0].id
        elif habits.main_habits:
            st.habit_editor.main_selected_id = habits.main_habits[0].id
            st.habit_editor.selected_id = None
        else:
            st.habit_editor.selected_id = None

    def _clear_habit_transient(self, *, clear_notice: bool = False) -> None:
        self.state.habit_editor.clear_transient(clear_notice=clear_notice)

    def _habit_page_ready(self) -> bool:
        st = self.state
        editor = st.habit_editor
        return (
            st.page == PAGE_HABITS
            and not self.input_blocked()
            and st.habits_error is None
            and not editor.editing
            and not editor.reordering
            and st.snapshot is not None
            and st.habits is not None
            and self._habits_module is not None
        )

    def _habit_editing(self) -> bool:
        st = self.state
        return (
            st.page == PAGE_HABITS
            and st.habit_editor.editing
            and not self.input_blocked()
            and st.habits_error is None
        )

    async def _check_bindings(self, key: str, priority: bool = False) -> bool:
        if not priority and self._habit_editing():
            return True
        return await super()._check_bindings(key, priority=priority)

    def on_key(self, event: events.Key) -> None:
        if not self._habit_editing():
            return
        process_edit_key(
            self.state.habit_editor,
            event,
            cancel=self._cancel_habit_edit,
            submit=self._submit_habit_edit,
            refresh_current=self._refresh_current,
        )

    def _cancel_habit_edit(self) -> None:
        self.state.habit_editor.cancel_edit()
        self._refresh_views()

    def _start_habit_edit(self, mode: str, target_id: int | None, draft: str) -> None:
        self.state.habit_editor.start_edit(mode, target_id, draft)
        self._refresh_views()

    def _try_habit_change(self, change, *, edit_error: bool):
        fh = self._habits_module
        st = self.state
        try:
            result = change()
        except (fh.HabitError, sqlite3.Error, OSError) as exc:
            message = error_message(exc)
            if edit_error:
                st.habit_editor.edit_error = message
            else:
                st.habit_editor.set_notice(message, error=True)
            if not isinstance(exc, fh.HabitError):
                self._load_habits()
                self._reconcile_habit_reorder()
                self._sync_habit_selection()
                self._clamp_calendar_scroll()
            self._refresh_views()
            return False, None
        self._load_habits()
        self._reconcile_habit_reorder()
        self._sync_habit_selection()
        self._clamp_calendar_scroll()
        return True, result

    def _submit_habit_edit(self) -> None:
        fh = self._habits_module
        st = self.state
        snap = st.snapshot
        mode = st.habit_editor.edit_mode
        if snap is None or st.habits is None or fh is None or mode is None:
            return
        draft = st.habit_editor.edit_draft
        today = snap.today
        target_id = st.habit_editor.edit_target_id

        if mode in ("main_add", "main_rename"):
            old_name = ""
            if mode == "main_rename":
                main = st.habits.main_by_id(target_id) if target_id is not None else None
                if main is None:
                    return
                old_name = main.name

            def change_main():
                if mode == "main_add":
                    return fh.add_main_habit(draft, today)
                fh.rename_main_habit(target_id, draft)
                return None

            ok, created = self._try_habit_change(change_main, edit_error=True)
            if not ok:
                return
            state = st.habit_editor
            if mode == "main_add":
                state.main_selected_id = created.id if created is not None else None
                state.selected_id = None
                day = self._habit_day()
                name = created.name if created is not None else draft.strip()
                if day == today:
                    notice = f"Added main habit '{name}' — starts today ({fmt_dm(today)})"
                else:
                    notice = (
                        f"Added main habit '{name}' — starts today ({fmt_dm(today)}); "
                        f"not active on {fmt_dm(day)}"
                    )
            else:
                state.main_selected_id = target_id
                state.selected_id = None
                notice = f"Renamed main habit '{old_name}' to '{draft.strip()}'"
            state.finish_edit(notice)
            self._sync_habit_selection()
            self._refresh_views()
            return

        if mode not in ("add", "rename"):
            return
        old_name = ""
        if mode == "rename":
            old_name = next(
                (habit.name for habit in st.habits.habits if habit.id == target_id),
                "",
            )

        def change():
            if mode == "add":
                return fh.add_habit(draft, today)
            fh.rename_habit(target_id, draft)
            return None

        ok, created = self._try_habit_change(change, edit_error=True)
        if not ok:
            return
        day = self._habit_day()
        if mode == "add":
            name = created.name if created is not None else draft.strip()
            if day == today:
                notice = f"Added '{name}' — starts today ({fmt_dm(today)})"
            else:
                notice = (
                    f"Added '{name}' — starts today ({fmt_dm(today)}); "
                    f"not active on {fmt_dm(day)}"
                )
        else:
            notice = f"Renamed '{old_name}' to '{draft.strip()}'"
        st.habit_editor.finish_edit(notice)
        self._refresh_views()

    def _reconcile_habit_reorder(self) -> None:
        st = self.state
        state = st.habit_editor
        if state.reorder_ids is None:
            return
        habits = st.habits
        if habits is None or st.habits_error is not None or st.snapshot is None:
            state.clear_reorder()
            return
        active_ids = [habit.id for habit in habits.active_on(self._habit_day())]
        if reconcile_reorder(state, active_ids) is not None:
            state.main_selected_id = None

    def _reorder_full_order(self, draft_ids: list[int]) -> list[int] | None:
        st = self.state
        habits = st.habits
        if habits is None:
            return None
        global_ids = [habit.id for habit in habits.habits]
        draft_set = set(draft_ids)
        slots = [index for index, habit_id in enumerate(global_ids) if habit_id in draft_set]
        if len(slots) != len(draft_ids):
            return None
        full_order = list(global_ids)
        for slot, habit_id in zip(slots, draft_ids):
            full_order[slot] = habit_id
        return full_order

    def _start_habit_reorder(self) -> None:
        if not self._habit_page_ready():
            return
        st = self.state
        state = st.habit_editor
        habits = st.habits
        if state.main_selected_id is not None:
            state.set_notice("Select a regular habit to reorder.")
            self._refresh_views()
            return
        active = habits.active_on(self._habit_day())
        if len(active) < 2:
            state.set_notice("Need at least two active habits to reorder.")
            self._refresh_views()
            return
        selected = self._daily_active_habit() or active[0]
        state.begin_reorder([habit.id for habit in active], selected.id)
        self._refresh_views()

    def _move_habit_reorder(self, direction: int) -> None:
        if move_reorder(self.state.habit_editor, direction):
            self._refresh_current()

    def _commit_habit_reorder(self) -> None:
        fh = self._habits_module
        st = self.state
        state = st.habit_editor
        snap = st.snapshot
        if snap is None or st.habits is None or fh is None:
            return
        if state.reorder_ids is None:
            return
        self._reconcile_habit_reorder()
        ids = state.reorder_ids
        moved_id = state.reorder_id
        if ids is None or moved_id is None:
            self._sync_habit_selection()
            self._refresh_views()
            return
        full_order = self._reorder_full_order(ids)
        if full_order is None:
            state.clear_reorder()
            state.set_notice("Couldn't save habit order — try again.", error=True)
            self._sync_habit_selection()
            self._refresh_views()
            return
        state.selected_id = moved_id
        state.main_selected_id = None
        ok, _ = self._try_habit_change(
            lambda: fh.reorder_habits(full_order),
            edit_error=False,
        )
        if not ok:
            return
        state.finish_reorder(moved_id, "Habit order saved")
        state.main_selected_id = None
        self._sync_habit_selection()
        self._refresh_views()

    def _daily_active_habit(self):
        st = self.state
        snap = st.snapshot
        habits = st.habits
        if snap is None or habits is None or st.habit_editor.main_selected_id is not None:
            return None
        day = self._habit_day()
        active = habits.active_on(day)
        if not active:
            return None
        return active[selected_index(active, st.habit_editor.selected_id)]

    def _start_main_add(self) -> None:
        self._start_habit_edit("main_add", None, "")

    def _start_main_rename(self) -> None:
        st = self.state
        habits = st.habits
        if habits is None or st.habit_editor.main_selected_id is None:
            return
        main = habits.main_by_id(st.habit_editor.main_selected_id)
        if main is None:
            return
        self._start_habit_edit("main_rename", main.id, main.name)

    def _move_habit_selection(self, direction: int) -> None:
        st = self.state
        snap = st.snapshot
        habits = st.habits
        if (
            snap is None
            or habits is None
            or st.habits_error is not None
            or self.input_blocked()
            or st.habit_editor.editing
        ):
            return
        if st.habit_editor.reordering:
            self._move_habit_reorder(direction)
            return
        main_ids = [main.id for main in habits.main_habits]
        active = habits.active_on(self._habit_day())
        if st.habit_editor.main_selected_id in main_ids:
            idx = main_ids.index(st.habit_editor.main_selected_id)
            if direction < 0:
                if idx > 0:
                    st.habit_editor.main_selected_id = main_ids[idx - 1]
                    st.habit_editor.selected_id = None
            elif idx < len(main_ids) - 1:
                st.habit_editor.main_selected_id = main_ids[idx + 1]
                st.habit_editor.selected_id = None
            elif active:
                st.habit_editor.main_selected_id = None
                st.habit_editor.selected_id = active[0].id
            self._refresh_current()
            return
        if not active:
            if main_ids:
                st.habit_editor.main_selected_id = main_ids[0]
                st.habit_editor.selected_id = None
            self._refresh_current()
            return
        idx = selected_index(active, st.habit_editor.selected_id)
        if direction < 0:
            if idx == 0 and main_ids:
                st.habit_editor.main_selected_id = main_ids[-1]
                st.habit_editor.selected_id = None
            else:
                st.habit_editor.selected_id = active[max(0, idx - 1)].id
        elif idx < len(active) - 1:
            st.habit_editor.selected_id = active[idx + 1].id
        self._refresh_current()

    def action_add_habit(self) -> None:
        if not self._habit_page_ready():
            return
        self._start_habit_edit("add", None, "")

    def action_main_habit(self) -> None:
        if not self._habit_page_ready():
            return
        self._start_main_add()

    def action_edit_habit(self) -> None:
        if not self._habit_page_ready():
            return
        st = self.state
        if st.habit_editor.main_selected_id is not None:
            self._start_main_rename()
            return
        habit = self._daily_active_habit()
        if habit is None:
            return
        self._start_habit_edit("rename", habit.id, habit.name)

    def action_remove_habit(self) -> None:
        if not self._habit_page_ready():
            return
        fh = self._habits_module
        st = self.state
        snap = st.snapshot
        if st.habit_editor.main_selected_id is not None:
            st.habit_editor.notice = "Main habits stay configured — rename with e."
            st.habit_editor.notice_error = False
            self._refresh_views()
            return
        habit = self._daily_active_habit()
        if habit is None:
            return
        today = snap.today
        day = self._habit_day()
        if habit.removed_on is not None:
            st.habit_editor.notice = f"'{habit.name}' is already removed — history stays on earlier days"
            st.habit_editor.notice_error = False
            self._refresh_views()
            return
        ok, _ = self._try_habit_change(
            lambda: fh.remove_habit(habit.id, today),
            edit_error=False,
        )
        if not ok:
            return
        if day == today:
            notice = f"Removed '{habit.name}' — hidden from today; history stays on earlier days"
        else:
            notice = (
                f"Removed '{habit.name}' — from today ({fmt_dm(today)}); "
                f"still shown on {fmt_dm(day)}"
            )
        st.habit_editor.notice = notice
        st.habit_editor.notice_error = False
        self._refresh_views()

    def action_goal_link_habit(self) -> None:
        if not self._habit_page_ready():
            return
        fh = self._habits_module
        st = self.state
        if st.habit_editor.main_selected_id is not None:
            st.habit_editor.notice = "Only regular habits can link to the daily goal."
            st.habit_editor.notice_error = False
            self._refresh_views()
            return
        habit = self._daily_active_habit()
        if habit is None:
            return
        new_linked = not habit.goal_linked
        if new_linked:
            other = next(
                (
                    h
                    for h in st.habits.habits
                    if h.goal_linked and h.removed_on is None and h.id != habit.id
                ),
                None,
            )
            if other is not None:
                st.habit_editor.notice = (
                    "Only one habit can link to the daily goal — "
                    f"unlink '{other.name}' (g) first"
                )
                st.habit_editor.notice_error = False
                self._refresh_views()
                return
        ok, _ = self._try_habit_change(
            lambda: fh.set_goal_linked(habit.id, new_linked),
            edit_error=False,
        )
        if not ok:
            return
        if new_linked:
            notice = (
                f"Linked '{habit.name}' to the daily goal — auto-checks when you reach it"
            )
        else:
            notice = f"Unlinked '{habit.name}' — manual checks again"
        st.habit_editor.notice = notice
        st.habit_editor.notice_error = False
        self._refresh_views()

    def action_toggle_habit(self) -> None:
        if not self._habit_page_ready():
            return
        fh = self._habits_module
        st = self.state
        snap = st.snapshot
        habits = st.habits
        today = snap.today
        day = self._habit_day()
        if st.habit_editor.main_selected_id is not None:
            main_id = st.habit_editor.main_selected_id
            if habits.main_by_id(main_id) is None:
                return
            checked = habits.is_main_checked(main_id, day)
            ok, _ = self._try_habit_change(
                lambda: fh.set_main_checked(main_id, day, not checked, today),
                edit_error=False,
            )
            if not ok:
                return
            st.habit_editor.notice = None
            st.habit_editor.notice_error = False
            self._refresh_views()
            return
        habit = self._daily_active_habit()
        if habit is None:
            return
        if habit.goal_linked:
            st.habit_editor.notice = (
                "Linked to the daily goal — auto-checks when reached (g to unlink)"
            )
            st.habit_editor.notice_error = False
            self._refresh_views()
            return
        checked = habits.is_checked(habit.id, day)
        ok, _ = self._try_habit_change(
            lambda: fh.set_checked(habit.id, day, not checked, today),
            edit_error=False,
        )
        if not ok:
            return
        st.habit_editor.notice = None
        st.habit_editor.notice_error = False
        self._refresh_views()

    # ------------------------------------------------------------- water ----
    def _water_today(self) -> date:
        snap = self.state.snapshot
        return snap.today if snap is not None else date.today()

    def _water_page_ready(self) -> bool:
        st = self.state
        editor = st.habit_editor
        return (
            st.page == PAGE_HABITS
            and not self.input_blocked()
            and st.habits_error is None
            and not editor.editing
            and not editor.reordering
            and st.snapshot is not None
            and st.habits is not None
            and st.water is not None
            and st.water_error is None
            and self._water_module is not None
        )

    def _require_water_today(self) -> bool:
        st = self.state
        if self._habit_day() == self._water_today():
            return True
        st.habit_editor.set_notice("Past days are read-only — ←/→ to today.")
        self._refresh_views()
        return False

    def _try_water_change(self, change):
        fw = self._water_module
        st = self.state
        try:
            result = change()
        except (fw.WaterError, sqlite3.Error, OSError) as exc:
            st.habit_editor.set_notice(error_message(exc), error=True)
            if not isinstance(exc, fw.WaterError):
                self._load_water()
            self._refresh_views()
            return False, None
        self._load_water()
        return True, result

    def _water_adjust(self, delta_ml: int) -> None:
        if not self._water_page_ready():
            return
        if not self._require_water_today():
            return
        fw = self._water_module
        st = self.state
        today = self._water_today()
        if delta_ml < 0 and st.water.amount_for(today) == 0:
            return
        ok, _ = self._try_water_change(
            lambda: fw.adjust_water(today, delta_ml, today)
        )
        if not ok:
            return
        st.habit_editor.set_notice(None)
        self._refresh_views()

    def _water_open_goal(self) -> None:
        st = self.state
        if (
            st.page != PAGE_HABITS
            or len(self.screen_stack) > 1
            or not self._water_page_ready()
        ):
            return
        if not self._require_water_today():
            return
        self.push_screen(
            WaterGoalSettingsScreen(st.water.goal_ml, self._save_water_goal)
        )

    def _save_water_goal(self, goal_ml: int) -> str | None:
        fw = self._water_module
        st = self.state
        if fw is None:
            return "Water logging is unavailable."
        today = self._water_today()
        try:
            saved = fw.set_goal(goal_ml, today)
        except (fw.WaterError, sqlite3.Error, OSError) as exc:
            return error_message(exc)
        self._load_water()
        st.habit_editor.set_notice(f"Water goal set to {fmt_litres(saved)}")
        self._refresh_views()
        return None

    def action_add_water(self) -> None:
        self._water_adjust(WATER_STEP_ML)

    def action_remove_water(self) -> None:
        self._water_adjust(-WATER_STEP_ML)

    def action_water_goal(self) -> None:
        self._water_open_goal()
