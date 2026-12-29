"""Stores chunks in OpenSearch and finds them by meaning (vectors) and by keywords (BM25)."""
from dataclasses import dataclass

from opensearchpy import OpenSearch, helpers
from opensearchpy.exceptions import ConnectionError as OSConnectionError
from opensearchpy.exceptions import NotFoundError

import config as C

CANDIDATES = 20  # hits taken from each of the two searches before they are merged
RRF_K = 60  # standard constant for reciprocal rank fusion

KEYWORD, TEXT = {"type": "keyword"}, {"type": "text", "analyzer": "english"}
MAPPING = {
    "settings": {"index": {"knn": True, "number_of_shards": 1, "number_of_replicas": 0}},
    "mappings": {"dynamic": "strict", "properties": {
        "chunk_text": TEXT, "title": TEXT, "heading": TEXT,
        "file_name": {"type": "text", "fields": {"raw": KEYWORD}},
        "doc_id": KEYWORD, "source": KEYWORD, "folder": KEYWORD, "url": KEYWORD, "text_hash": KEYWORD,
        "archived": {"type": "boolean"},
        "position": {"type": "integer"}, "page": {"type": "integer"},
        "modified": {"type": "date"},
        "embedding": {"type": "knn_vector", "dimension": C.EMBED_DIM,
                      "method": {"name": "hnsw", "engine": "lucene", "space_type": "cosinesimil"}},
    }},
}


class StoreUnavailable(Exception):
    """OpenSearch is not running. The API turns this into a 503."""


@dataclass
class Hit:
    chunk: dict  # the stored fields, without the vector
    similarity: float | None  # cosine; None if only the keyword search found it
    score: float  # merged rank score


def _filters(filters: dict) -> list[dict]:
    clauses = []
    if not filters.get("include_archived"):
        clauses.append({"term": {"archived": False}})
    for name, field in (("doc_id", "doc_id"), ("file_name", "file_name.raw"), ("folder", "folder")):
        if filters.get(name):
            clauses.append({"term": {field: filters[name]}})
    return clauses


def merge(vector_hits: list[dict], keyword_hits: list[dict], k: int) -> list[Hit]:
    """Reciprocal rank fusion: a chunk scores by its rank in each list, so the two scales never mix.

    Copies of the same text are collapsed, so a duplicated file cannot fill several slots.
    """
    found: dict[str, Hit] = {}
    for hits, is_vector in ((vector_hits, True), (keyword_hits, False)):
        for rank, h in enumerate(hits):
            hit = found.setdefault(h["_id"], Hit(h["_source"], None, 0.0))
            hit.score += 1 / (RRF_K + rank + 1)
            if is_vector:
                hit.similarity = 2 * h["_score"] - 1  # OpenSearch reports (1 + cosine) / 2
    # equal text: prefer the current copy over the archived one
    ranked = sorted(found.values(), key=lambda h: (-h.score, h.chunk["archived"], h.chunk["file_name"]))
    out, seen = [], {}
    for hit in ranked:
        key = hit.chunk["text_hash"]
        if key not in seen:
            seen[key] = len(out)
            out.append(hit)
        elif out[seen[key]].chunk["archived"] and not hit.chunk["archived"]:
            out[seen[key]] = hit
    return out[:k]


class OpenSearchStore:
    def __init__(self, url: str = C.OPENSEARCH_URL, index: str = C.INDEX_NAME):
        self.client = OpenSearch(url, timeout=30, max_retries=2, retry_on_timeout=True)
        self.index = index

    def _call(self, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except OSConnectionError as e:
            raise StoreUnavailable("OpenSearch is not reachable. Run: docker compose up -d opensearch") from e

    def ensure_index(self) -> bool:
        """Create the index if needed. True means it is new, so everything must be indexed again."""
        if self._call(self.client.indices.exists, index=self.index):
            return False
        self._call(self.client.indices.create, index=self.index, body=MAPPING)
        return True

    def replace(self, doc_id: str, docs: list[dict]) -> None:
        """Write the new chunks over the old ones, then remove leftovers if the document got shorter."""
        actions = [{"_index": self.index, "_id": f"{doc_id}:{d['position']}", "_source": d} for d in docs]
        self._call(helpers.bulk, self.client, actions, refresh=True)
        self._delete({"bool": {"filter": [
            {"term": {"doc_id": doc_id}}, {"range": {"position": {"gte": len(docs)}}}]}})

    def update_metadata(self, doc_id: str, fields: dict) -> None:
        self._call(self.client.update_by_query, index=self.index, refresh=True, conflicts="proceed", body={
            "query": {"term": {"doc_id": doc_id}},
            "script": {"source": "for (e in params.entrySet()) { ctx._source[e.getKey()] = e.getValue() }",
                       "params": fields}})

    def delete(self, doc_id: str) -> None:
        self._delete({"term": {"doc_id": doc_id}})

    def _delete(self, query: dict) -> None:
        self._call(self.client.delete_by_query, index=self.index, body={"query": query},
                   refresh=True, conflicts="proceed")

    def count(self) -> int:
        try:
            return self._call(self.client.count, index=self.index)["count"]
        except NotFoundError:
            return 0

    def search(self, text: str, vector: list[float], k: int, filters: dict | None = None) -> list[Hit]:
        clauses = _filters(filters or {})
        fields = {"excludes": ["embedding"]}
        by_meaning = {"size": CANDIDATES, "_source": fields, "query": {"knn": {"embedding": {
            "vector": list(vector), "k": CANDIDATES, "filter": {"bool": {"filter": clauses}}}}}}
        by_keyword = {"size": CANDIDATES, "_source": fields, "query": {"bool": {"filter": clauses, "must": {
            "multi_match": {"query": text, "type": "most_fields",
                            "fields": ["chunk_text", "title^2", "heading", "file_name"]}}}}}
        reply = self._call(self.client.msearch, body=[
            {"index": self.index}, by_meaning, {"index": self.index}, by_keyword])
        lists = []
        for r in reply["responses"]:
            if r.get("status") == 404:  # nothing has been synced yet
                return []
            if "error" in r:
                raise RuntimeError(f"OpenSearch query failed: {r['error'].get('reason')}")
            lists.append(r["hits"]["hits"])
        return merge(*lists, k)
