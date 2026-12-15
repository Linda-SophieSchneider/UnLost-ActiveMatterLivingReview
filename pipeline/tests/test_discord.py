import json
from datetime import datetime, timezone

import yaml

from amlr import discord as D

MSGS = [
    {"id": "300", "content": "Ping <@123> new scan of PHerc. 172 released: https://example.org/scan and https://discord.com/channels/1/2/3",
     "author": {"username": "someone_real"}},
    {"id": "100", "content": "", "embeds": [{"title": "Prize deadline", "description": "Submissions for the unwrapping prize close on Friday."}]},
    {"id": "200", "content": "thanks everyone!"},
]


def test_snowflake_orders_with_time():
    a = D.snowflake(datetime(2026, 11, 1, tzinfo=timezone.utc))
    b = D.snowflake(datetime(2026, 11, 8, tzinfo=timezone.utc))
    assert 0 < a < b


def test_fetch_pages_until_short_page_and_sorts():
    calls = []

    def get(path, token, params):
        calls.append(params["after"])
        return MSGS if len(calls) == 1 else []

    out = D.fetch_messages("1", "t", 0, get=get)
    assert [m["id"] for m in out] == ["100", "200", "300"] and len(calls) == 1


def test_message_text_drops_mentions_and_ignores_author():
    t = D.message_text(MSGS[0])
    assert "<@123>" not in t and "someone_real" not in t and "PHerc. 172" in t
    assert "Prize deadline" in D.message_text(MSGS[1])


def test_links_exclude_discord():
    links = D.links_in([D.message_text(MSGS[0])])
    assert links == {"https://example.org/scan"}


def test_copied_passages_are_detected():
    src = ["Submissions for the unwrapping prize close on Friday at noon."]
    assert D.copies_source("Submissions for the unwrapping prize close on Friday at noon, they said", src)
    assert not D.copies_source("The unwrapping prize has a deadline this week", src)


def test_summarise_filters_links_and_copies():
    texts = [D.message_text(MSGS[0]), D.message_text(MSGS[1])]
    answer = json.dumps({"summary": "A quiet week with one release.", "highlights": [
        {"title": "New scan", "summary": "A new scan was released.", "links": ["https://example.org/scan", "https://evil.example/x", "https://discord.com/channels/1/2/3"]},
        {"title": "Copy", "summary": "Submissions for the unwrapping prize close on Friday.", "links": []},
    ]})
    out = D.summarise(texts, ask=lambda: answer)
    assert len(out["highlights"]) == 1 and out["dropped_as_copies"] == 1
    assert out["highlights"][0]["links"] == ["https://example.org/scan"]


def test_empty_week_makes_no_model_call():
    out = D.summarise([], ask=lambda: (_ for _ in ()).throw(AssertionError("called")))
    assert out["highlights"] == []


def test_run_writes_entry_and_state_and_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "OUT", tmp_path / "h.yml")
    monkeypatch.setattr(D, "STATE", tmp_path / "state.json")
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "t")
    monkeypatch.setenv("DISCORD_CHANNEL_ID", "1")
    now = datetime(2026, 11, 23, tzinfo=timezone.utc)
    answer = json.dumps({"summary": "One release.", "highlights": [{"title": "Scan", "summary": "A scan.", "links": []}]})
    pages = iter([MSGS, []])
    res = D.run(now=now, get=lambda *a: next(pages), ask=lambda: answer)
    assert res["n_messages"] == 3
    assert json.loads((tmp_path / "state.json").read_text())["last_id"] == "300"
    D.run(now=now, get=lambda *a: [], ask=lambda: answer)  # nothing new: same week_end entry is replaced
    rows = yaml.safe_load((tmp_path / "h.yml").read_text())
    assert len(rows) == 1 and rows[0]["week_end"] == "2026-11-23"


EXPORT = """# Vesuvius Challenge Discord – Export
# #show-and-tell

## Ink labels: one dataset
Thread: https://discord.com/channels/1/2 (erstellt 2026-11-23 19:25)

**alicehandle** · 2026-11-23 19:25
Released labels, see https://huggingface.co/datasets/someone/ink-labels and https://cdn.discordapp.com/x.png thanks @bobhandle

**bobhandle** · 2026-11-23 19:40
great work alicehandle, repo https://github.com/org/tool and https://github.com/user-attachments/assets/1

# #unrolling-vc3d (4 Nachrichten, chronologisch)

### 2026-06-29

**alicehandle** · 13:16 UTC
fiber question

### 2026-07-01

**bobhandle** · 10:00 UTC
reply
"""


def test_parse_export_threads_and_weeks():
    items = D.parse_export(EXPORT)
    # 29 June and 1 July fall into the same ISO week, so they form one item
    assert [i["channel"] for i in items] == ["show-and-tell", "unrolling-vc3d"]
    assert items[0]["title"] == "Ink labels: one dataset" and items[0]["period"] == "2026-11-23"
    assert "Thread:" not in items[0]["body"]
    assert items[1]["title"] == "Week 2026-W27" and "reply" in items[1]["body"] and "fiber question" in items[1]["body"]


def test_anonymise_replaces_authors_and_mentions():
    names = D.author_names(EXPORT)
    out = D.anonymise(D.parse_export(EXPORT)[0]["body"], names)
    assert "alicehandle" not in out and "bobhandle" not in out
    assert "**P1**" in out and "**P2**" in out


def test_repo_links_keep_code_and_data_only():
    body = D.parse_export(EXPORT)[0]["body"]
    assert D.repo_links(body) == ["https://huggingface.co/datasets/someone/ink-labels", "https://github.com/org/tool"]


def test_snapshot_selects_by_relevance_and_scrubs_names():
    items = D.parse_export(EXPORT)
    names = D.author_names(EXPORT)

    def ask(system, user):
        rel = 3 if "Ink labels" in user else 0
        return json.dumps({"title": "Ink label dataset", "summary": "alicehandle released a merged ink dataset.",
                           "topic": "ink_detection", "relevance": rel})

    snap = D.build_snapshot(items, names, ask, workers=1)
    assert snap["n_discussions"] == 2 and snap["n_selected"] == 1
    item = snap["topics"][0]["items"][0]
    assert item["summary"] == "a participant released a merged ink dataset."
    assert item["links"][0]["url"].startswith("https://huggingface.co/")
    assert item["links"][0]["label"] == "huggingface.co/datasets/someone/ink-labels"
    assert item["discord"] == "https://discord.com/channels/1/2"
    # the link directory also lists discussions below the highlight threshold, with all their links
    assert snap["n_links"] == 2 and snap["directory"][0]["items"][0]["links"][1]["label"] == "github.com/org/tool"


def test_unsummarisable_discussion_stays_in_link_directory():
    items = D.parse_export(EXPORT)
    snap = D.build_snapshot(items, D.author_names(EXPORT), lambda system, user: "not json", workers=1)
    assert snap["n_selected"] == 0 and snap["n_summarised"] == 0
    assert snap["directory"][0]["id"] == "other" and snap["n_links"] == 2


def test_long_week_is_split():
    body = "\n\n".join(f"**a** · 10:{i:02d} UTC\n" + "x" * 3000 for i in range(10))
    parts = D._chunks(body, size=14000)
    assert len(parts) >= 3 and all(len(p) <= 14000 + 3100 for p in parts)


def test_link_labels():
    assert D.link_label("https://github.com/org/repo/tree/main/x") == "github.com/org/repo"
    assert D.link_label("https://arxiv.org/abs/2606.29085") == "arXiv:2606.29085"
    assert D.link_label("https://doi.org/10.1/abc") == "doi:10.1/abc"
    assert D.link_label("https://huggingface.co/scrollprize/dinovol") == "huggingface.co/scrollprize/dinovol"
    assert D.link_label("https://dl.ash2txt.org/community-uploads/will/x.zip") == "dl.ash2txt.org/community-uploads/will"


def test_channel_without_threads_links_to_the_channel(monkeypatch):
    monkeypatch.setitem(D.CHANNEL_LINKS, "unrolling-vc3d", "https://discord.com/channels/1/9")
    items = D.parse_export(EXPORT)
    assert items[0]["url"] == "https://discord.com/channels/1/2" and items[1]["url"] == "https://discord.com/channels/1/9"


def test_new_since_keeps_unseen_threads_and_recent_channel_weeks():
    chan = D.CHANNEL_LINKS["unrolling-vc3d"]
    prev = {"period_end": "2026-11-23",
            "topics": [{"id": "x", "label": "X", "items": [{"title": "old", "date": "2026-11-01", "relevance": 3, "discord": "u/1"}]}],
            "directory": [{"id": "x", "label": "X", "items": [{"title": "dir", "date": "2026-10-01", "discord": "u/2"}]}]}
    cur = {"topics": [{"id": "x", "label": "X", "items": [
        {"title": "old again", "date": "2026-11-01", "relevance": 3, "discord": "u/1"},
        {"title": "was only in directory", "date": "2026-10-01", "relevance": 2, "discord": "u/2"},
        {"title": "new thread", "date": "2026-12-01", "relevance": 2, "discord": "u/3"},
        {"title": "Week 47", "date": "2026-11-16", "relevance": 3, "discord": chan},
        {"title": "Week 48", "date": "2026-11-23", "relevance": 3, "discord": chan}]}]}
    got = D.new_since(prev, cur)
    assert [h["title"] for h in got] == ["Week 48", "new thread"] and got[0]["topic"] == "X"


def test_merge_puts_new_threads_first_and_appends_channel_days():
    from amlr import discord_export as X

    old = ("# Vesuvius Challenge Discord – Export (vollständige Fassung)\nExport: 2026-11-24 · Zeitraum: seit 2026-05-24\n\n"
           "# #show-and-tell\n\n## Old thread\nThread: https://discord.com/channels/1079907749569237093/111 (erstellt 2026-11-20 10:00)\n\n"
           "**a** · 2026-11-20 10:00\nold text\n\n# #ink-detection\n\n# #robots\n\n# #unrolling-vc3d (5 Nachrichten, chronologisch)\n\n"
           "### 2026-11-22\n\n**b** · 10:00 UTC\nold day\n")
    cap = {"threads": [
        {"channel": "show-and-tell", "id": "111", "title": "Old thread", "created": "2026-11-20T09:00:00Z", "msgs": [{"id": "1", "author": "a", "time": "2026-11-20T09:00:00Z", "text": "x"}]},
        {"channel": "show-and-tell", "id": "222", "title": "New thread", "created": "2026-12-01T09:00:00Z",
         "msgs": [{"id": "2", "author": "c", "time": "2026-12-01T09:00:00Z", "text": "## not a heading\nnew text"}]}],
        "channels": {"unrolling-vc3d": [{"id": "3", "author": "d", "time": "2026-12-02T08:00:00Z", "text": "new day"}]}}
    text, stats = X.merge(old, cap, "2026-12-11")
    items = D.parse_export(text)
    titles = [i["title"] for i in items]
    assert stats["show-and-tell"] == 1 and stats["unrolling-vc3d"] == 1
    assert titles[:2] == ["New thread", "Old thread"] and titles.count("Old thread") == 1
    assert any(i["channel"] == "unrolling-vc3d" and "new day" in i["body"] for i in items)
    assert "Zeitraum: seit 2026-05-24" in text


def test_merge_keeps_messages_posted_after_the_previous_export_on_its_last_day():
    from amlr import discord_export as X

    old = "# #unrolling-vc3d (chronologisch)\n\n### 2026-12-11\n\n**b** · 10:00 UTC\nold\n"
    msg = lambda i, t, x: {"id": i, "author": "d", "time": f"2026-12-11T{t}:00.000Z", "text": x}
    text, stats = X.merge(old, {"channels": {"unrolling-vc3d": [msg("1", "10:00", "old"), msg("2", "15:00", "later")]}}, "2026-12-15")
    assert stats["unrolling-vc3d"] == 1 and text.count("old") == 1 and "later" in text


def test_new_since_ignores_old_threads_that_were_not_listed_before():
    prev = {"period_end": "2026-12-11", "topics": [], "directory": []}
    cur = {"topics": [{"id": "x", "label": "X", "items": [
        {"title": "old, unlisted", "date": "2026-07-21", "relevance": 2, "discord": "u/1"},
        {"title": "new", "date": "2026-12-12", "relevance": 2, "discord": "u/2"}]}]}
    assert [h["title"] for h in D.new_since(prev, cur)] == ["new"]
