"""Merge a browser capture of new Discord messages into the Markdown export (`amlr discord-merge`).

The capture is a JSON file written by `scripts/discord_capture.js` in the author's logged-in browser:
{"threads": [{"channel", "id", "title", "created", "msgs": [{"id", "author", "time", "text"}]}],
 "channels": {"unrolling-vc3d": [{"id", "author", "time", "text"}]}}.
New threads go before the old ones of their channel (newest first, as in the export); messages of
channels without threads are appended by day. Threads already in the old export are not repeated.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

GUILD = "1079907749569237093"
FORUMS = ("show-and-tell", "ink-detection", "robots")
TEXT_CHANNELS = ("unrolling-vc3d",)


def _local(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()


def _quote_safe(text: str) -> str:
    # a line starting with "# #" or "## " would open a new channel or thread in parse_export
    return "\n".join(("​" + l) if l.startswith(("# #", "## ", "### ")) else l for l in text.splitlines())


def thread_md(t: dict) -> str:
    created = _local(t["created"]).strftime("%Y-%m-%d %H:%M")
    out = [f"## {t['title']}", f"Thread: https://discord.com/channels/{GUILD}/{t['id']} (erstellt {created})", ""]
    for m in t["msgs"]:
        if not m.get("text"):
            continue
        out += [f"**{m['author']}** · {_local(m['time']).strftime('%Y-%m-%d %H:%M')}", _quote_safe(m["text"]), ""]
    return "\n".join(out)


def days_md(msgs: list[dict]) -> str:
    out, day = [], None
    for m in msgs:
        if not m.get("text"):
            continue
        t = datetime.fromisoformat(m["time"].replace("Z", "+00:00"))
        if t.date().isoformat() != day:
            day = t.date().isoformat()
            out += [f"### {day}", ""]
        out += [f"**{m['author']}** · {t.strftime('%H:%M')} UTC", _quote_safe(m["text"]), ""]
    return "\n".join(out)


def split_channels(text: str) -> tuple[str, dict[str, str]]:
    """Header and the body of each `# #channel` section of an export."""

    parts = re.split(r"^(# #[\w-]+.*)$", text, flags=re.M)
    head, sections = parts[0], {}
    for i in range(1, len(parts), 2):
        name = parts[i][3:].split(" (")[0].strip()
        sections[name] = parts[i + 1].strip("\n")
    return head, sections


def merge(old_text: str, capture: dict, today: str) -> tuple[str, dict]:
    _, old = split_channels(old_text)
    known = set(re.findall(rf"discord\.com/channels/{GUILD}/(\d+)", old_text))
    stats, body = {}, []
    for ch in FORUMS:
        new = [t for t in capture.get("threads", []) if t["channel"] == ch and t["id"] not in known and t["msgs"]]
        new.sort(key=lambda t: int(t["id"]), reverse=True)
        stats[ch] = len(new)
        body.append(f"# #{ch}\n\n" + "\n\n".join([thread_md(t) for t in new] + ([old[ch]] if old.get(ch) else [])))
    for ch in TEXT_CHANNELS:
        msgs = sorted(capture.get("channels", {}).get(ch, []), key=lambda m: int(m["id"]))
        last_day = max(re.findall(r"^### (\d{4}-\d{2}-\d{2})$", old.get(ch, ""), flags=re.M), default="")
        # the previous export may have ended in the middle of its last day
        tail = old.get(ch, "").rpartition(f"### {last_day}")[2] if last_day else ""
        times = re.findall(r"^\*\*.+\*\* · (\d{2}:\d{2}) UTC$", tail, flags=re.M)
        last = f"{last_day}T{max(times, default='23:59')}" if last_day else ""
        msgs = [m for m in msgs if m["time"][:16] > last]
        stats[ch] = len(msgs)
        old_body = re.sub(r"^\(.*?\)\n", "", old.get(ch, ""))
        body.append(f"# #{ch} (chronologisch)\n\n" + "\n\n".join(p for p in (old_body, days_md(msgs)) if p))
    start = re.search(r"Zeitraum: seit (\d{4}-\d{2}-\d{2})", old_text)
    head = (f"# Vesuvius Challenge Discord – Export (vollständige Fassung)\n"
            f"Export: {today} · Zeitraum: seit {start.group(1) if start else '?'} (Threads nach Erstellungsdatum)\n"
            f"Fortgeschrieben aus dem vorigen Export; neu: " + ", ".join(f"#{k} {v}" for k, v in stats.items()) + "\n"
            "Hinweis: Zeiten bei #unrolling-vc3d in UTC; Threads neueste zuerst.\n\n")
    return head + "\n\n".join(body) + "\n", stats


def run_merge(old: Path, capture: Path, out: Path, today: str) -> dict:
    text, stats = merge(old.read_text(encoding="utf-8"), json.loads(capture.read_text(encoding="utf-8")), today)
    out.write_text(text, encoding="utf-8")
    return stats
