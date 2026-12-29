"""The only file that talks to a model. Swapping Ollama for OpenAI changes this file and nothing else."""
import json
import math
from functools import lru_cache

import httpx

import config as C

BATCH = 16


class ModelUnavailable(Exception):
    """Ollama is stopped, timed out, or the model is not pulled. The API turns this into a 503."""


def _post(path: str, payload: dict, timeout: float) -> dict:
    try:
        r = httpx.post(C.OLLAMA_URL + path, json=payload, timeout=timeout)
        r.raise_for_status()
        return r.json()
    except httpx.HTTPStatusError as e:
        raise ModelUnavailable(
            f"Ollama returned {e.response.status_code}. Is '{payload['model']}' pulled?") from e
    except httpx.HTTPError as e:
        raise ModelUnavailable("Ollama is not reachable. Start it and try again.") from e


def _normalise(v: list[float]) -> list[float]:
    length = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / length for x in v]


def _embed(texts: list[str]) -> list[list[float]]:
    vectors = []
    for i in range(0, len(texts), BATCH):
        reply = _post("/api/embed", {"model": C.EMBED_MODEL, "input": texts[i:i + BATCH]}, 120)
        vectors += [_normalise(v) for v in reply["embeddings"]]
    return vectors


# nomic-embed-text was trained with these prefixes: documents and questions are embedded differently.
def embed_documents(texts: list[str]) -> list[list[float]]:
    return _embed(["search_document: " + t for t in texts])


@lru_cache(maxsize=512)
def embed_query(text: str) -> tuple[float, ...]:
    return tuple(_embed(["search_query: " + text])[0])


def chat_json(system: str, user: str, schema: dict) -> dict:
    """Ask the chat model for a reply that follows a JSON schema."""
    reply = _post("/api/chat", {
        "model": C.CHAT_MODEL,
        "stream": False,
        "keep_alive": "30m",  # loading the model again takes seconds
        "format": schema,
        **({"think": False} if C.CHAT_MODEL.startswith("qwen3") else {}),
        "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 600},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }, 300)
    try:
        return json.loads(reply["message"]["content"])
    except json.JSONDecodeError as e:  # cut off by num_predict
        raise ModelUnavailable("The model returned an incomplete answer. Try again.") from e
