"""
Demo human review queue — in-memory store for escalated answers.

Production would push to Jira, Linear, or a Slack approval workflow.
"""

from datetime import datetime, timezone


class ReviewQueue:
    def __init__(self):
        self._items = []

    def enqueue(self, item):
        entry = {
            "id": f"review_{len(self._items) + 1:04d}",
            "created_at": datetime.now(timezone.utc).isoformat(),
            **item,
        }
        self._items.append(entry)
        return entry

    def pending(self):
        return list(self._items)

    def count(self):
        return len(self._items)
