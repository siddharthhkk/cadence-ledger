"""Daily page actions, editing, reorder, and day navigation state."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from textual import events

from .fstat_editor import (
    error_message,
    move_reorder,
    process_edit_key,
    reconcile_reorder,
)
from .fstat_pages import PAGE_DAILY
from .fstat_ui import fmt_dm


class DailyControllerMixin:
    # ---------------------------------------------------------- helpers ----
    def _daily_today(self) -> date:
        snap = self.state.snapshot
        return snap.today if snap is not None else date.today()

    def _daily_day(self) -> date:
        st = self.state
        today = self._daily_today()
        day = st.daily_day or today
        return min(day, today)

    def _daily_is_today(self) -> bool:
        return self._daily_day() == self._daily_today()

    def _daily_items(self) -> list:
        st = self.state
        if st.daily is None:
            return []
        return st.daily.on(self._daily_day())

    def _daily_selected(self):
        st = self.state
        if st.daily_editor.selected_id is None:
            return None
        return next(
            (task for task in self._daily_items() if task.id == st.daily_editor.selected_id),
            None,
        )

    # ------------------------------------------------------ state helpers ---
    def _clear_daily_transient(self, *, clear_notice: bool = False) -> None:
        self.state.daily_editor.clear_transient(clear_notice=clear_notice)

    def _enter_daily_page(self) -> None:
        st = self.state
        snap = st.snapshot
        st.daily_day = snap.today if snap is not None else date.today()
        self._clear_daily_transient(clear_notice=True)
        self._sync_daily_selection()

    def _sync_daily_selection(self) -> None:
        st = self.state
        if st.daily is None:
            st.daily_editor.selected_id = None
            return
        if not self._daily_is_today():
            st.daily_editor.selected_id = None
            return
        items = self._daily_items()
        item_ids = {task.id for task in items}
        if st.daily_editor.selected_id in item_ids:
            return
        if st.daily_editor.reorder_id in item_ids:
            st.daily_editor.selected_id = st.daily_editor.reorder_id
            return
        st.daily_editor.selected_id = items[0].id if items else None

    def _daily_page_ready(self) -> bool:
        st = self.state
        editor = st.daily_editor
        return (
            st.page == PAGE_DAILY
            and not self.input_blocked()
            and st.daily_error is None
            and not editor.editing
            and not editor.reordering
            and st.snapshot is not None
            and st.daily is not None
            and self._daily_module is not None
        )

    def _daily_editing(self) -> bool:
        st = self.state
        return (
            st.page == PAGE_DAILY
            and st.daily_editor.editing
            and not self.input_blocked()
            and st.daily_error is None
        )

    async def _check_bindings(self, key: str, priority: bool = False) -> bool:
        if not priority and self._daily_editing():
            return True
        return await super()._check_bindings(key, priority=priority)

    def on_key(self, event: events.Key) -> None:
        if not self._daily_editing():
            super().on_key(event)
            return
        process_edit_key(
            self.state.daily_editor,
            event,
            cancel=self._cancel_daily_edit,
            submit=self._submit_daily_edit,
            refresh_current=self._refresh_current,
        )

    def _show_daily_readonly_notice(self) -> None:
        self.state.daily_editor.set_notice(
            "Past days are read-only — ←/→ to today."
        )
        self._refresh_views()

    def _daily_require_editable(self) -> bool:
        if self._daily_is_today():
            return True
        self._show_daily_readonly_notice()
        return False

    # -------------------------------------------------------------- edits ---
    def _start_daily_edit(self, mode: str, target_id: int | None, draft: str) -> None:
        self.state.daily_editor.start_edit(mode, target_id, draft)
        self._refresh_views()

    def _cancel_daily_edit(self) -> None:
        self.state.daily_editor.cancel_edit()
        self._refresh_views()

    def _start_daily_add(self) -> None:
        if not self._daily_page_ready():
            return
        if not self._daily_require_editable():
            return
        self._start_daily_edit("add", None, "")

    def _start_daily_rename(self) -> None:
        if not self._daily_page_ready():
            return
        if not self._daily_require_editable():
            return
        task = self._daily_selected()
        if task is None:
            return
        self._start_daily_edit("rename", task.id, task.name)

    def _try_daily_change(self, change, *, edit_error: bool):
        fh = self._daily_module
        st = self.state
        try:
            result = change()
        except (fh.DailyError, sqlite3.Error, OSError) as exc:
            message = error_message(exc)
            if edit_error:
                st.daily_editor.edit_error = message
            else:
                st.daily_editor.set_notice(message, error=True)
            if not isinstance(exc, fh.DailyError):
                today = st.snapshot.today if st.snapshot is not None else date.today()
                self._load_daily(today)
                self._reconcile_daily_reorder()
                self._sync_daily_selection()
            self._refresh_views()
            return False, None
        today = st.snapshot.today if st.snapshot is not None else date.today()
        self._load_daily(today)
        self._reconcile_daily_reorder()
        self._sync_daily_selection()
        return True, result

    def _submit_daily_edit(self) -> None:
        fh = self._daily_module
        st = self.state
        snap = st.snapshot
        mode = st.daily_editor.edit_mode
        if snap is None or st.daily is None or fh is None or mode is None:
            return
        if not self._daily_is_today():
            st.daily_editor.cancel_edit()
            self._show_daily_readonly_notice()
            return
        day = self._daily_day()
        draft = st.daily_editor.edit_draft
        target_id = st.daily_editor.edit_target_id
        old_name = ""
        if mode == "rename":
            old_name = next(
                (task.name for task in self._daily_items() if task.id == target_id),
                "",
            )

        def change():
            if mode == "add":
                return fh.add_task(day, draft)
            fh.rename_task(target_id, draft)
            return None

        ok, created = self._try_daily_change(change, edit_error=True)
        if not ok:
            return
        if mode == "add":
            name = created.name if created is not None else draft.strip()
            st.daily_editor.selected_id = created.id if created is not None else st.daily_editor.selected_id
            notice = f"Added task '{name}' for {fmt_dm(day)}"
        else:
            st.daily_editor.selected_id = target_id
            notice = f"Renamed task '{old_name}' to '{draft.strip()}'"
        st.daily_editor.finish_edit(notice)
        self._sync_daily_selection()
        self._refresh_views()

    def _remove_daily(self) -> None:
        if not self._daily_page_ready():
            return
        if not self._daily_require_editable():
            return
        fh = self._daily_module
        st = self.state
        task = self._daily_selected()
        if task is None:
            return
        day = self._daily_day()
        ok, _ = self._try_daily_change(
            lambda: fh.remove_task(task.id),
            edit_error=False,
        )
        if not ok:
            return
        st.daily_editor.set_notice(f"Removed task '{task.name}' from {fmt_dm(day)}")
        self._sync_daily_selection()
        self._refresh_views()

    def _toggle_daily(self) -> None:
        if not self._daily_page_ready():
            return
        if not self._daily_require_editable():
            return
        fh = self._daily_module
        st = self.state
        task = self._daily_selected()
        if task is None:
            return
        ok, _ = self._try_daily_change(
            lambda: fh.set_done(task.id, not task.done),
            edit_error=False,
        )
        if not ok:
            return
        st.daily_editor.set_notice(None)
        self._refresh_views()

    # ------------------------------------------------------------ reorder ---
    def _reconcile_daily_reorder(self) -> None:
        st = self.state
        state = st.daily_editor
        if state.reorder_ids is None:
            return
        if st.daily is None or st.daily_error is not None or st.snapshot is None:
            state.clear_reorder()
            return
        reconcile_reorder(state, [task.id for task in self._daily_items()])

    def _start_daily_reorder(self) -> None:
        if not self._daily_page_ready():
            return
        if not self._daily_require_editable():
            return
        state = self.state.daily_editor
        items = self._daily_items()
        if len(items) < 2:
            state.set_notice("Need at least two tasks to reorder.")
            self._refresh_views()
            return
        selected = self._daily_selected() or items[0]
        state.begin_reorder([task.id for task in items], selected.id)
        self._refresh_views()

    def _move_daily_reorder(self, direction: int) -> None:
        state = self.state.daily_editor
        if move_reorder(state, direction):
            state.selected_id = state.reorder_id
            self._refresh_current()

    def _commit_daily_reorder(self) -> None:
        if self.state.page != PAGE_DAILY or self.state.daily_editor.reorder_ids is None:
            return
        fh = self._daily_module
        st = self.state
        state = st.daily_editor
        if fh is None or st.snapshot is None or st.daily is None:
            return
        if not self._daily_is_today():
            state.clear_reorder()
            self._show_daily_readonly_notice()
            return
        self._reconcile_daily_reorder()
        ids = state.reorder_ids
        moved_id = state.reorder_id
        if ids is None or moved_id is None:
            self._sync_daily_selection()
            self._refresh_views()
            return
        day = self._daily_day()
        ok, _ = self._try_daily_change(
            lambda: fh.reorder_tasks(day, list(ids)),
            edit_error=False,
        )
        if not ok:
            return
        state.finish_reorder(moved_id, "Task order saved")
        self._sync_daily_selection()
        self._refresh_views()

    def _cancel_daily_reorder(self) -> None:
        self.state.daily_editor.cancel_reorder()
        self._sync_daily_selection()
        self._refresh_views()

    # ---------------------------------------------------------- navigation ---
    def _move_daily_day(self, direction: int) -> None:
        st = self.state
        editor = st.daily_editor
        if (
            st.page != PAGE_DAILY
            or st.snapshot is None
            or self.input_blocked()
            or editor.editing
            or editor.reordering
        ):
            return
        today = self._daily_today()
        day = self._daily_day()
        new_day = min(today, day + timedelta(days=direction))
        if new_day == day:
            return
        st.daily_day = new_day
        editor.set_notice(None)
        self._sync_daily_selection()
        self._refresh_current()

    def _move_daily_selection(self, direction: int) -> None:
        st = self.state
        if (
            st.page != PAGE_DAILY
            or st.snapshot is None
            or self.input_blocked()
            or st.daily_editor.editing
        ):
            return
        if not self._daily_is_today():
            return
        if st.daily_editor.reordering:
            self._move_daily_reorder(direction)
            return
        items = self._daily_items()
        if not items:
            return
        ids = [task.id for task in items]
        idx = ids.index(st.daily_editor.selected_id) if st.daily_editor.selected_id in ids else 0
        new_idx = max(0, min(len(items) - 1, idx + direction))
        st.daily_editor.selected_id = ids[new_idx]
        self._refresh_current()

    # ---------------------------------------------------------- app actions ---
    def action_add_habit(self) -> None:
        if self.state.page == PAGE_DAILY:
            self._start_daily_add()
        else:
            super().action_add_habit()

    def action_edit_habit(self) -> None:
        if self.state.page == PAGE_DAILY:
            self._start_daily_rename()
        else:
            super().action_edit_habit()

    def action_remove_habit(self) -> None:
        if self.state.page == PAGE_DAILY:
            self._remove_daily()
        else:
            super().action_remove_habit()

    def action_toggle_habit(self) -> None:
        if self.state.page == PAGE_DAILY:
            self._toggle_daily()
        else:
            super().action_toggle_habit()
