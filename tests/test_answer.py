from api.answer import NOT_FOUND, Answerer
from search.opensearch_store import Hit, _filters, merge


def source(name, text="text", archived=False):
    return {"file_name": name, "doc_id": name, "folder": "", "title": "", "heading": "", "page": 1, "url": "",
            "chunk_text": text, "archived": archived, "text_hash": text}


class Store:
    def __init__(self, hits):
        self.hits = hits

    def search(self, *_):
        return self.hits


def make(hits, reply):
    calls = []

    def chat(system, user, schema):
        calls.append(user)
        return reply
    return Answerer(Store(hits), embed=lambda q: (1.0,), chat=chat), calls


HITS = [Hit(source("a.pdf"), 0.8, 1), Hit(source("b.pdf"), 0.7, 0.9)]


def test_sources_are_only_the_files_used():
    bot, _ = make(HITS, {"found": True, "answer": "14 days", "used": [2, 2, 99]})
    r = bot.ask("refund?", {}, 0)
    assert r["answer"] == "14 days" and r["sources"] == ["b.pdf"]


def test_weak_match_refuses_without_calling_the_model():
    bot, calls = make([Hit(source("a.pdf"), 0.1, 1)], {})
    assert bot.ask("refund?", {}, 0)["answer"] == NOT_FOUND and not calls


def test_model_can_refuse():
    bot, _ = make(HITS, {"found": False, "answer": "made up", "used": [1]})
    r = bot.ask("refund?", {}, 0)
    assert r["answer"] == NOT_FOUND and r["sources"] == []


def test_cache_is_dropped_after_a_sync_and_separate_per_filter():
    bot, calls = make(HITS, {"found": True, "answer": "x", "used": [1]})
    assert not bot.ask("Refund?", {}, 0)["cached"]
    assert bot.ask("refund?  ", {}, 0)["cached"]
    assert not bot.ask("refund?", {"folder": "HR"}, 0)["cached"]
    assert not bot.ask("refund?", {}, 1)["cached"]
    assert len(calls) == 3


def raw(id, text, archived=False, score=0.9):
    return {"_id": id, "_score": score, "_source": source(id, text, archived)}


def test_merge_rewards_agreement_and_collapses_copies():
    hits = merge([raw("x", "one"), raw("y", "two")], [raw("y", "two"), raw("copy", "two"), raw("z", "three")], 5)
    assert [h.chunk["file_name"] for h in hits][0] == "y"
    assert [h.chunk["chunk_text"] for h in hits].count("two") == 1


def test_merge_prefers_the_current_copy_over_the_archived_one():
    [hit] = merge([raw("old", "same", archived=True)], [raw("old", "same", archived=True), raw("new", "same")], 5)
    assert hit.chunk["file_name"] == "new"


def test_archive_is_excluded_unless_asked_for():
    assert {"term": {"archived": False}} in _filters({})
    assert _filters({"include_archived": True, "folder": "HR"}) == [{"term": {"folder": "HR"}}]
