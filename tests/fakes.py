"""An in-memory stand-in for OpenSearch, so the sync logic can be tested without any service."""


class FakeStore:
    def __init__(self):
        self.docs: dict[str, list[dict]] = {}
        self.is_new = True

    def ensure_index(self):
        was_new, self.is_new = self.is_new, False
        return was_new

    def replace(self, doc_id, docs):
        self.docs[doc_id] = docs

    def update_metadata(self, doc_id, fields):
        for d in self.docs[doc_id]:
            d.update(fields)

    def delete(self, doc_id):
        self.docs.pop(doc_id, None)

    def count(self):
        return sum(len(d) for d in self.docs.values())

    def text_of(self, file_name):
        return " ".join(d["chunk_text"] for docs in self.docs.values() for d in docs if d["file_name"] == file_name)


class FakeEmbedder:
    def __init__(self):
        self.calls = 0

    def __call__(self, texts):
        self.calls += len(texts)
        return [[1.0, 0.0] for _ in texts]
