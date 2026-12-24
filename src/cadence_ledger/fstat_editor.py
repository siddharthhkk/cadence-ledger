"""Shared inline-edit and reorder mechanics for ledger list pages."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from textual import events


@dataclass
class EditorState:
    selected_id: int | None = None
    main_selected_id: int | None = None
    edit_mode: str | None = None
    edit_target_id: int | None = None
    edit_draft: str = ""
    edit_error: str | None = None
    notice: str | None = None
    notice_error: bool = False
    reorder_ids: list[int] | None = None
    reorder_id: int | None = None

    def clear_transient(self, *, clear_notice: bool = False) -> None:
        self.edit_mode = None
        self.edit_target_id = None
        self.edit_draft = ""
        self.edit_error = None
        self.reorder_ids = None
        self.reorder_id = None
        if clear_notice:
            self.notice = None
            self.notice_error = False

    def start_edit(self, mode: str, target_id: int | None, draft: str) -> None:
        self.edit_mode = mode
        self.edit_target_id = target_id
        self.edit_draft = draft
        self.edit_error = None
        self.notice = None
        self.notice_error = False

    def cancel_edit(self) -> None:
        self.edit_mode = None
        self.edit_target_id = None
        self.edit_draft = ""
        self.edit_error = None

    def finish_edit(self, notice: str, *, selected_id: int | None = None) -> None:
        self.edit_mode = None
        self.edit_target_id = None
        self.edit_draft = ""
        self.edit_error = None
        if selected_id is not None:
            self.selected_id = selected_id
        self.notice = notice
        self.notice_error = False

    def set_notice(self, message: str | None, *, error: bool = False) -> None:
        self.notice = message
        self.notice_error = error

    def clear_reorder(self) -> None:
        self.reorder_ids = None
        self.reorder_id = None

    def begin_reorder(self, item_ids: list[int], selected_id: int) -> None:
        self.reorder_ids = list(item_ids)
        self.reorder_id = selected_id
        self.selected_id = selected_id
        self.notice = None
        self.notice_error = False

    def finish_reorder(self, moved_id: int, notice: str) -> None:
        self.clear_reorder()
        self.selected_id = moved_id
        self.set_notice(notice)

    def cancel_reorder(self, notice: str = "Reorder cancelled") -> None:
        self.clear_reorder()
        self.set_notice(notice)

    @property
    def editing(self) -> bool:
        return self.edit_mode is not None

    @property
    def reordering(self) -> bool:
        return self.reorder_ids is not None


def process_edit_key(
    state: EditorState,
    event: events.Key,
    *,
    cancel: Callable[[], None],
    submit: Callable[[], None],
    refresh_current: Callable[[], None],
) -> None:
    """Apply one inline-editor key to state; always consumes the event."""
    if event.key == "escape":
        cancel()
    elif event.key == "enter":
        submit()
    elif event.key == "backspace":
        if state.edit_draft:
            state.edit_draft = state.edit_draft[:-1]
            state.edit_error = None
            refresh_current()
    elif event.is_printable and event.character is not None:
        state.edit_draft += event.character
        state.edit_error = None
        refresh_current()
    event.stop()
    event.prevent_default()


def reconcile_reorder(
    state: EditorState, item_ids: list[int]
) -> list[int] | None:
    """Filter the reorder draft to current items, append missing, drop < 2."""
    ids = state.reorder_ids
    if ids is None:
        return None
    item_set = set(item_ids)
    filtered: list[int] = []
    seen: set[int] = set()
    for item_id in ids:
        if item_id in item_set and item_id not in seen:
            filtered.append(item_id)
            seen.add(item_id)
    for item_id in item_ids:
        if item_id not in seen:
            filtered.append(item_id)
            seen.add(item_id)
    if len(filtered) < 2:
        state.clear_reorder()
        return None
    state.reorder_ids = filtered
    if state.reorder_id not in filtered:
        state.reorder_id = filtered[0]
    return filtered


def move_reorder(
    state: EditorState,
    direction: int,
    *,
    can_swap: Callable[[int, int], bool] | None = None,
) -> bool:
    """Move the selected reorder draft item one step; return whether it moved."""
    ids = state.reorder_ids
    if not ids:
        return False
    moved_id = state.reorder_id
    if moved_id not in ids:
        moved_id = ids[0]
        state.reorder_id = moved_id
    idx = ids.index(moved_id)
    new_idx = max(0, min(len(ids) - 1, idx + direction))
    if new_idx == idx:
        return False
    neighbor_id = ids[new_idx]
    if can_swap is not None and not can_swap(moved_id, neighbor_id):
        return False
    ids[idx], ids[new_idx] = ids[new_idx], ids[idx]
    state.reorder_id = ids[new_idx]
    return True


def error_message(exc: Exception) -> str:
    return str(exc) or type(exc).__name__
