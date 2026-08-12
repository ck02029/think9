"""
Slack export connector — reads demo JSON or standard Slack export directories.

Standard Slack export layout:
  export_dir/
    channels.json
    users.json
    general/2025-01-15.json   # array of message objects per day
"""

import json
import re
from pathlib import Path
from typing import Optional

DEFAULT_EXPORT = Path(__file__).resolve().parent.parent / "demo_exports" / "slack_export.json"
SKIP_FILES = {"channels.json", "users.json", "integration_logs.json"}


class SlackExportConnector:
    """Extract normalized records from Slack-shaped exports."""

    source = "slack"

    def extract(self, path=None) -> list[dict]:
        path = Path(path) if path else DEFAULT_EXPORT
        if not path.exists():
            raise FileNotFoundError(f"Slack export not found: {path}")
        if path.is_dir():
            return self._extract_directory(path)
        return self._extract_json_file(path)

    def _extract_json_file(self, path: Path) -> list[dict]:
        with open(path, encoding="utf-8") as f:
            payload = json.load(f)

        if isinstance(payload, list):
            return [self._normalize_message(row, channel=row.get("channel")) for row in payload]

        if isinstance(payload, dict) and "messages" in payload:
            channel = payload.get("channel", {}).get("name", "unknown")
            return [self._normalize_message(m, channel=channel) for m in payload["messages"]]

        raise ValueError(f"Unsupported Slack JSON format: {path}")

    def _extract_directory(self, export_dir: Path) -> list[dict]:
        records = []
        channel_names = self._load_channel_names(export_dir)

        for json_path in sorted(export_dir.rglob("*.json")):
            if json_path.name in SKIP_FILES:
                continue

            channel = channel_names.get(json_path.parent.name, json_path.parent.name)
            try:
                with open(json_path, encoding="utf-8") as f:
                    messages = json.load(f)
            except (json.JSONDecodeError, OSError):
                continue

            if not isinstance(messages, list):
                continue

            for msg in messages:
                if msg.get("type") != "message" or msg.get("subtype"):
                    continue
                if not msg.get("text"):
                    continue
                records.append(self._normalize_message(msg, channel=channel))

        return records

    def _load_channel_names(self, export_dir: Path) -> dict[str, str]:
        channels_file = export_dir / "channels.json"
        if not channels_file.exists():
            return {}
        with open(channels_file, encoding="utf-8") as f:
            channels = json.load(f)
        return {c["name"]: c.get("name", c["id"]) for c in channels if "name" in c}

    def _normalize_message(self, row: dict, channel: Optional[str]) -> dict:
        ts = row.get("ts", row.get("thread_ts", ""))
        channel_name = channel or row.get("channel", "unknown")
        text = row.get("text", "")
        text = re.sub(r"<@[A-Z0-9]+>", "", text).strip()

        return {
            "source": self.source,
            "source_id": f"slack_{ts}_{channel_name}",
            "title": f"#{channel_name}",
            "text": text,
            "date": ts[:10] if ts else "",
            "metadata": row.get("metadata", {}),
        }
