"""Monthly goals page actions, editing, reorder, and selection state."""

from __future__ import annotations

import sqlite3
from datetime import date

from textual import events

from .fstat_calendar_model import MONTHS_FULL, shift_month
from .fstat_editor import (
    error_message,
    move_reorder,
    process_edit_key,
    reconcile_reorder,
)
from .fstat_pages import PAGE_MONTHLY


class MonthlyControllerMixin:
    # ---------------------------------------------------------- helpers ----
    def _todo_ym(self) -> tuple[int, int]:
        st = self.state
        if st.todo_year is not None and st.todo_month is not None:
            return st.todo_year, st.todo_month
        snap = st.snapshot
        today = snap.today if snap is not None else date.today()
        return today.year, today.month

    def _todo_month_label(self, year: int | None = None, month: int | None = None) -> str:
        if year is None or month is None:
            year, month = self._todo_ym()
        return f"{MONTHS_FULL[month - 1]} {year}"

    def _todo_items_for(self, year: int, month: int) -> list:
        habits = self.state.habits
        if habits is None:
            return []
        return habits.monthly_on(year, month)

    def _todo_items(self) -> list:
        year, month = self._todo_ym()
        return self._todo_items_for(year, month)

    def _todo_selected(self):
        st = self.state
        if st.todo_editor.selected_id is None:
            return None
        return next(
            (todo for todo in self._todo_items() if todo.id == st.todo_editor.selected_id),
            None,
        )

    # ------------------------------------------------------ state helpers ---
    def _clear_todo_transient(self, *, clear_notice: bool = False) -> None:
        self.state.todo_editor.clear_transient(clear_notice=clear_notice)

    def _enter_todo_page(self) -> None:
        st = self.state
        snap = st.snapshot
        today = snap.today if snap is not None else date.today()
        st.todo_year, st.todo_month = today.year, today.month
        self._clear_todo_transient(clear_notice=True)
        self._sync_todo_selection()

    def _sync_todo_selection(self) -> None:
        st = self.state
        items = self._todo_items()
        item_ids = {todo.id for todo in items}
        if st.todo_editor.selected_id in item_ids:
            return
        if st.todo_editor.reorder_id in item_ids:
            st.todo_editor.selected_id = st.todo_editor.reorder_id
            return
        st.todo_editor.selected_id = items[0].id if items else None

    def _todo_page_ready(self) -> bool:
        st = self.state
        editor = st.todo_editor
        return (
            st.page == PAGE_MONTHLY
            and not self.input_blocked()
            and st.habits_error is None
            and not editor.editing
            and not editor.reordering
            and st.snapshot is not None
            and st.habits is not None
            and self._habits_module is not None
        )

    def _todo_editing(self) -> bool:
        st = self.state
        return (
            st.page == PAGE_MONTHLY
            and st.todo_editor.editing
            and not self.input_blocked()
            and st.habits_error is None
        )

    async def _check_bindings(self, key: str, priority: bool = False) -> bool:
        if not priority and self._todo_editing():
            return True
        return await super()._check_bindings(key, priority=priority)

    def on_key(self, event: events.Key) -> None:
        if not self._todo_editing():
            super().on_key(event)
            return
        process_edit_key(
            self.state.todo_editor,
            event,
            cancel=self._cancel_todo_edit,
            submit=self._submit_todo_edit,
            refresh_current=self._refresh_current,
        )

    # -------------------------------------------------------------- edits ---
    def _start_todo_edit(self, mode: str, target_id: int | None, draft: str) -> None:
        self.state.todo_editor.start_edit(mode, target_id, draft)
        self._refresh_views()

    def _cancel_todo_edit(self) -> None:
        self.state.todo_editor.cancel_edit()
        self._refresh_views()

    def _start_todo_add(self) -> None:
        if not self._todo_page_ready():
            return
        self._start_todo_edit("add", None, "")

    def _start_todo_rename(self) -> None:
        if not self._todo_page_ready():
            return
        todo = self._todo_selected()
        if todo is None:
            return
        self._start_todo_edit("rename", todo.id, todo.name)

    def _try_todo_change(self, change, *, edit_error: bool):
        fh = self._habits_module
        st = self.state
        try:
            result = change()
        except (fh.HabitError, sqlite3.Error, OSError) as exc:
            message = error_message(exc)
            if edit_error:
                st.todo_editor.edit_error = message
            else:
                st.todo_editor.set_notice(message, error=True)
            if not isinstance(exc, fh.HabitError):
                self._load_habits()
                self._reconcile_todo_reorder()
                self._sync_todo_selection()
            self._refresh_views()
            return False, None
        self._load_habits()
        self._reconcile_todo_reorder()
        self._sync_todo_selection()
        return True, result

    def _submit_todo_edit(self) -> None:
        fh = self._habits_module
        st = self.state
        snap = st.snapshot
        mode = st.todo_editor.edit_mode
        if snap is None or st.habits is None or fh is None or mode is None:
            return
        year, month = self._todo_ym()
        draft = st.todo_editor.edit_draft
        target_id = st.todo_editor.edit_target_id
        old_name = ""
        if mode == "rename":
            old_name = next(
                (todo.name for todo in self._todo_items() if todo.id == target_id),
                "",
            )

        def change():
            if mode == "add":
                return fh.add_monthly_todo(year, month, draft)
            fh.rename_monthly_todo(target_id, draft)
            return None

        ok, created = self._try_todo_change(change, edit_error=True)
        if not ok:
            return
        month_label = self._todo_month_label(year, month)
        if mode == "add":
            name = created.name if created is not None else draft.strip()
            st.todo_editor.selected_id = created.id if created is not None else st.todo_editor.selected_id
            notice = f"Added goal '{name}' for {month_label}"
        else:
            st.todo_editor.selected_id = target_id
            notice = f"Renamed goal '{old_name}' to '{draft.strip()}'"
        st.todo_editor.finish_edit(notice)
        self._sync_todo_selection()
        self._refresh_views()

    def _remove_todo(self) -> None:
        if not self._todo_page_ready():
            return
        fh = self._habits_module
        st = self.state
        todo = self._todo_selected()
        if todo is None:
            return
        year, month = self._todo_ym()
        month_label = self._todo_month_label(year, month)
        ok, _ = self._try_todo_change(
            lambda: fh.remove_monthly_todo(todo.id),
            edit_error=False,
        )
        if not ok:
            return
        st.todo_editor.set_notice(f"Removed goal '{todo.name}' from {month_label}")
        self._sync_todo_selection()
        self._refresh_views()

    def _toggle_todo(self) -> None:
        if not self._todo_page_ready():
            return
        fh = self._habits_module
        st = self.state
        todo = self._todo_selected()
        if todo is None:
            return
        ok, _ = self._try_todo_change(
            lambda: fh.set_monthly_todo_done(todo.id, not todo.done),
            edit_error=False,
        )
        if not ok:
            return
        st.todo_editor.set_notice(None)
        self._refresh_views()

    # ------------------------------------------------------------ reorder ---
    def _reconcile_todo_reorder(self) -> None:
        st = self.state
        state = st.todo_editor
        if state.reorder_ids is None:
            return
        if st.habits is None or st.habits_error is not None or st.snapshot is None:
            state.clear_reorder()
            return
        reconcile_reorder(state, [todo.id for todo in self._todo_items()])

    def _start_todo_reorder(self) -> None:
        if not self._todo_page_ready():
            return
        state = self.state.todo_editor
        items = self._todo_items()
        if len(items) < 2:
            state.set_notice("Need at least two goals to reorder.")
            self._refresh_views()
            return
        selected = self._todo_selected() or items[0]
        state.begin_reorder([todo.id for todo in items], selected.id)
        self._refresh_views()

    def _move_todo_reorder(self, direction: int) -> None:
        state = self.state.todo_editor
        by_id = {todo.id: todo for todo in self._todo_items()}

        def can_swap(moved_id: int, neighbor_id: int) -> bool:
            moved = by_id.get(moved_id)
            neighbor = by_id.get(neighbor_id)
            return not (
                moved is not None
                and neighbor is not None
                and moved.level != neighbor.level
            )

        if move_reorder(state, direction, can_swap=can_swap):
            state.selected_id = state.reorder_id
            self._refresh_current()

    def _commit_todo_reorder(self) -> None:
        if self.state.page != PAGE_MONTHLY or self.state.todo_editor.reorder_ids is None:
            return
        fh = self._habits_module
        st = self.state
        state = st.todo_editor
        if fh is None or st.snapshot is None or st.habits is None:
            return
        self._reconcile_todo_reorder()
        ids = state.reorder_ids
        moved_id = state.reorder_id
        if ids is None or moved_id is None:
            self._sync_todo_selection()
            self._refresh_views()
            return
        year, month = self._todo_ym()
        ok, _ = self._try_todo_change(
            lambda: fh.reorder_monthly_todos(year, month, list(ids)),
            edit_error=False,
        )
        if not ok:
            return
        state.finish_reorder(moved_id, "Goal order saved")
        self._sync_todo_selection()
        self._refresh_views()

    def _cancel_todo_reorder(self) -> None:
        self.state.todo_editor.cancel_reorder()
        self._sync_todo_selection()
        self._refresh_views()

    # ---------------------------------------------------------- navigation ---
    def _shift_todo_month(self, direction: int) -> None:
        st = self.state
        editor = st.todo_editor
        if (
            st.page != PAGE_MONTHLY
            or st.snapshot is None
            or self.input_blocked()
            or editor.editing
            or editor.reordering
        ):
            return
        year, month = self._todo_ym()
        ny, nm = shift_month(year, month, direction)
        today = st.snapshot.today
        if (ny, nm) > (today.year, today.month):
            ny, nm = today.year, today.month
        if (ny, nm) == (year, month):
            return
        st.todo_year, st.todo_month = ny, nm
        editor.set_notice(None)
        self._sync_todo_selection()
        self._refresh_current()

    def _move_todo_selection(self, direction: int) -> None:
        st = self.state
        if (
            st.page != PAGE_MONTHLY
            or st.snapshot is None
            or self.input_blocked()
            or st.todo_editor.editing
        ):
            return
        if st.todo_editor.reordering:
            self._move_todo_reorder(direction)
            return
        items = self._todo_items()
        if not items:
            return
        ids = [todo.id for todo in items]
        idx = ids.index(st.todo_editor.selected_id) if st.todo_editor.selected_id in ids else 0
        new_idx = max(0, min(len(items) - 1, idx + direction))
        st.todo_editor.selected_id = ids[new_idx]
        self._refresh_current()

    # ---------------------------------------------------------- app actions ---
    def open_monthly_page(self, year: int, month: int) -> None:
        st = self.state
        if self.input_blocked():
            return
        if st.snapshot is not None and (year, month) > (
            st.snapshot.today.year,
            st.snapshot.today.month,
        ):
            return
        if self.state.todo_editor.reordering:
            return
        if st.page != PAGE_MONTHLY:
            self._set_page(PAGE_MONTHLY)
        if st.page != PAGE_MONTHLY:
            return
        st.todo_year, st.todo_month = year, month
        self._clear_todo_transient(clear_notice=True)
        self._sync_todo_selection()
        self._refresh_views()

    def action_add_habit(self) -> None:
        if self.state.page == PAGE_MONTHLY:
            self._start_todo_add()
        else:
            super().action_add_habit()

    def action_edit_habit(self) -> None:
        if self.state.page == PAGE_MONTHLY:
            self._start_todo_rename()
        else:
            super().action_edit_habit()

    def action_remove_habit(self) -> None:
        if self.state.page == PAGE_MONTHLY:
            self._remove_todo()
        else:
            super().action_remove_habit()

    def action_toggle_habit(self) -> None:
        if self.state.page == PAGE_MONTHLY:
            self._toggle_todo()
        else:
            super().action_toggle_habit()
