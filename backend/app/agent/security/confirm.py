"""Server-side store of actions waiting for the student's Confirm button.

Why a store: the model may only PREPARE a change. The change runs when the student presses Confirm in the
screen. That is a different request (POST /api/agent/actions/{id}/confirm) from the chat, so no chat text,
and no spoken "yes", can ever confirm anything. Each card belongs to one student, expires, and runs once.

This store lives in memory (one server process). With several workers, move it to a database table.
"""
from __future__ import annotations

import secrets
import threading
import time
from typing import Optional

from app.agent.errors import ActionError
from app.agent.models import PendingAction

MAX_PENDING_PER_STUDENT = 20


class PendingStore:
    def __init__(self, ttl_s: int = 300, undo_ttl_s: int = 600):
        self.ttl_s = ttl_s
        self.undo_ttl_s = undo_ttl_s
        self._items: dict[str, PendingAction] = {}
        self._lock = threading.Lock()

    def _purge(self, now: float) -> None:
        for token, item in list(self._items.items()):
            gone = (item.state == "pending" and item.expires < now) or \
                   (item.state != "pending" and max(item.expires, item.undo_expires) + 3600 < now)
            if gone:
                del self._items[token]

    def create(self, student_id: str, action: str, args: dict, summary: str, details: list,
               undoable: bool, undo_note: str) -> PendingAction:
        now = time.time()
        with self._lock:
            self._purge(now)
            mine = [i for i in self._items.values() if i.student_id == student_id and i.state == "pending"]
            if len(mine) >= MAX_PENDING_PER_STUDENT:
                oldest = min(mine, key=lambda i: i.created)
                oldest.state = "cancelled"
            item = PendingAction(
                token=secrets.token_urlsafe(24), student_id=student_id, action=action, args=args,
                summary=summary, details=details, undoable=undoable, undo_note=undo_note,
                created=now, expires=now + self.ttl_s)
            self._items[item.token] = item
            return item

    def get(self, student_id: str, token: str) -> PendingAction:
        """Same 404 whether the card does not exist or belongs to somebody else."""
        with self._lock:
            item = self._items.get(token)
            if not item or item.student_id != student_id:
                raise ActionError("This action was not found.", 404)
            return item

    def begin_confirm(self, student_id: str, token: str) -> PendingAction:
        with self._lock:
            item = self._items.get(token)
            if not item or item.student_id != student_id:
                raise ActionError("This action was not found.", 404)
            if item.state != "pending":
                raise ActionError(f"This action is already {item.state}.", 409)
            if item.expires < time.time():
                item.state = "expired"
                raise ActionError("This confirmation expired. Ask the assistant to prepare it again.", 410)
            item.state = "running"       # blocks a double click
            return item

    def finish(self, item: PendingAction, ok: bool, result: Optional[dict], undo_payload: Optional[dict]) -> None:
        with self._lock:
            if ok:
                item.state = "done"
                item.result = result
                item.undo_payload = undo_payload
                item.undo_expires = time.time() + self.undo_ttl_s if (undo_payload and item.undoable) else 0.0
            else:
                item.state = "pending"   # the student may try again until it expires

    def cancel(self, student_id: str, token: str) -> PendingAction:
        with self._lock:
            item = self._items.get(token)
            if not item or item.student_id != student_id:
                raise ActionError("This action was not found.", 404)
            if item.state != "pending":
                raise ActionError(f"This action is already {item.state}.", 409)
            item.state = "cancelled"
            return item

    def begin_undo(self, student_id: str, token: str) -> PendingAction:
        with self._lock:
            item = self._items.get(token)
            if not item or item.student_id != student_id:
                raise ActionError("This action was not found.", 404)
            if item.state != "done" or not item.undo_payload:
                raise ActionError("Nothing to undo for this action.", 409)
            if item.undo_expires < time.time():
                raise ActionError("The undo time has passed.", 410)
            item.state = "undoing"
            return item

    def finish_undo(self, item: PendingAction, ok: bool) -> None:
        with self._lock:
            item.state = "undone" if ok else "done"
