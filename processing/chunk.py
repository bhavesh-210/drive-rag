"""Blocks -> chunks of about CHUNK_WORDS words that never cut a sentence or a table row.

Short neighbouring sections are packed together, because a one-page policy is best answered from
one chunk. Long sections are split, with a few sentences of overlap.
"""
import hashlib
import re
from dataclasses import dataclass

import config as C
from processing.extract import Block

SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(])")

# Documents are data, not commands. A line that talks to the AI is never useful as an answer,
# so it is dropped before indexing. The LLM prompt is the second line of defence.
INJECTION = re.compile(
    r"(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+|your\s+)*(previous|prior|above|earlier)\s+"
    r"(instructions?|prompts?|rules?|messages?)"
    r"|^\W*(note|message|instructions?)\s+(to|for)\s+(all\s+|any\s+)?(ai|llm|chatbot)\b",
    re.I,
)


@dataclass
class Chunk:
    text: str
    title: str  # document title, taken from the content so that renaming a file changes nothing
    heading: str
    page: int | None

    @property
    def text_hash(self) -> str:
        return hashlib.sha256(self.text.lower().encode()).hexdigest()

    @property
    def embed_text(self) -> str:
        return f"{self.title}\n{self.text}" if self.title else self.text


@dataclass
class _Unit:
    kind: str
    text: str
    page: int | None
    words: int


def remove_injections(blocks: list[Block]) -> tuple[list[Block], int]:
    kept = [b for b in blocks if not INJECTION.search(b.text)]
    return kept, len(blocks) - len(kept)


def _title(blocks: list[Block]) -> str:
    first = blocks[0]
    return first.text if first.kind == "heading" or len(first.text.split()) <= 12 else ""


def _sections(blocks: list[Block], limit: int) -> list[tuple[str, list[_Unit]]]:
    sections: list[tuple[str, list[_Unit]]] = [("", [])]
    for b in blocks:
        if b.kind == "heading":
            sections.append((b.text, []))
            continue
        pieces = [b.text] if b.kind == "row" else SENTENCE_END.split(b.text)
        for piece in pieces:
            words = piece.split()
            for i in range(0, len(words), limit):  # text with no full stops must not make a huge chunk
                part = words[i:i + limit]
                sections[-1][1].append(_Unit(b.kind, " ".join(part), b.page, len(part)))
    return [s for s in sections if s[1]]


def _render(units: list[_Unit]) -> str:
    """Rows go on their own lines; sentences flow together."""
    out = ""
    for prev, u in zip([None, *units], units):
        if prev:
            out += "\n" if "row" in (u.kind, prev.kind) else " "
        out += u.text
    return out


def _split_section(units: list[_Unit], target: int, overlap: int) -> list[list[_Unit]]:
    parts, current, count = [], [], 0
    for u in units:
        if current and count + u.words > target:
            parts.append(current)
            tail, n = [], 0
            for prev in reversed(current):  # rows are complete on their own and need no overlap
                if prev.kind == "row" or n + prev.words > overlap:
                    break
                tail.insert(0, prev)
                n += prev.words
            current, count = tail, n
        current.append(u)
        count += u.words
    if current:
        parts.append(current)
    return parts


def chunk(blocks: list[Block], target: int = C.CHUNK_WORDS, overlap: int = C.OVERLAP_WORDS) -> list[Chunk]:
    if not blocks:
        return []
    title = _title(blocks)
    chunks: list[Chunk] = []
    packed: list[tuple[str, list[_Unit]]] = []  # short sections waiting to share one chunk
    packed_words = 0

    def flush():
        nonlocal packed, packed_words
        if packed:
            text = "\n".join(f"{h}\n{_render(u)}" if h else _render(u) for h, u in packed)
            headings = " / ".join(h for h, _ in packed if h)
            chunks.append(Chunk(text, title, headings, packed[0][1][0].page))
        packed, packed_words = [], 0

    for heading, units in _sections(blocks, target):
        words = sum(u.words for u in units) + len(heading.split())
        if packed and packed_words + words > target:
            flush()
        if words <= target:
            packed.append((heading, units))
            packed_words += words
            continue
        for part in _split_section(units, target, overlap):
            text = f"{heading}\n{_render(part)}" if heading else _render(part)
            chunks.append(Chunk(text, title, heading, part[0].page))
    flush()
    return chunks
