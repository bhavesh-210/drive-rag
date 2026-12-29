"""File on disk -> list of Blocks (headings, paragraphs, table rows) in reading order.

Every file type produces the same Blocks, so the chunker never needs to know what the file was.
A file that cannot be read raises ExtractError with a short code; the sync records the code and
moves on, so one bad file never stops the others.
"""
import re
import shutil
import subprocess
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import docx
import pymupdf
from docx.opc.exceptions import PackageNotFoundError
from docx.table import Table

MARGIN = 0.06  # headers and footers live in the top and bottom 6% of a page
OCR_DPI = 300
MIN_PAGE_CHARS = 20  # a page with an image and less text than this is treated as a scan

pymupdf.TOOLS.mupdf_display_errors(False)  # corrupt files are reported through ExtractError


@dataclass
class Block:
    kind: str  # "heading", "para" or "row"
    text: str
    page: int | None = None  # only PDFs have real page numbers


class ExtractError(Exception):
    """code: unsupported, corrupt, encrypted, empty or ocr_unavailable."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def extract(path: str | Path) -> list[Block]:
    path = Path(path)
    reader = READERS.get(path.suffix.lower())
    if reader is None:
        raise ExtractError("unsupported", f"Unsupported file type: {path.suffix or 'none'}")
    if path.stat().st_size == 0:
        raise ExtractError("empty", "The file is empty.")
    blocks = [b for b in reader(path) if b.text]
    if not blocks:
        raise ExtractError("empty", "No text found in the file.")
    return blocks


def _clean(text: str) -> str:
    text = text.replace("\u00ad", "").replace("\x00", "")  # soft hyphens, stray nulls
    return re.sub(r"\s+", " ", text).strip()


def _table_rows(rows: list[list[str | None]], page: int | None = None) -> list[Block]:
    """Repeat the column names in every row: 'Grade: G7 | Hotel: 6400'.

    A bare '6400' means nothing once chunking separates it from the header row.
    """
    rows = [[_clean(cell or "") for cell in row] for row in rows]
    rows = [r for r in rows if any(r)]
    if len(rows) < 2:
        return [Block("row", " | ".join(c for c in r if c), page) for r in rows]
    header, *body = rows
    return [
        Block("row", " | ".join(f"{h}: {c}" if h else c for h, c in zip(header, row) if c), page)
        for row in body
    ]


# ---------- PDF ----------

def _ocr(page: pymupdf.Page) -> list[Block]:
    if shutil.which("tesseract") is None:
        raise ExtractError("ocr_unavailable", "Scanned PDF, but Tesseract is not installed.")
    png = page.get_pixmap(dpi=OCR_DPI).tobytes("png")
    done = subprocess.run(["tesseract", "stdin", "stdout"], input=png, capture_output=True, timeout=120)
    if done.returncode != 0:
        raise ExtractError("ocr_unavailable", "Tesseract failed: " + done.stderr.decode(errors="replace")[:200])
    paragraphs = re.split(r"\n\s*\n", done.stdout.decode("utf-8", errors="replace"))
    return [Block("para", _clean(p), page.number + 1) for p in paragraphs]


def _page_lines(page: pymupdf.Page) -> list[dict]:
    lines = []
    for block_no, block in enumerate(page.get_text("dict")["blocks"]):
        for line in block.get("lines", []):  # image blocks have no lines
            text = _clean("".join(s["text"] for s in line["spans"]))
            if text:
                size = max(s["size"] for s in line["spans"])
                lines.append({"text": text, "size": size, "bbox": line["bbox"], "block": block_no})
    return lines


def _body_size(pages: list[list[dict]]) -> float:
    """The font size used by the most characters. Anything clearly larger is a heading."""
    sizes = Counter()
    for lines in pages:
        for ln in lines:
            sizes[round(ln["size"], 1)] += len(ln["text"])
    return sizes.most_common(1)[0][0] if sizes else 0.0


def _is_furniture(line: dict, page: pymupdf.Page, body: float) -> bool:
    """Running header or footer: in the margin AND smaller than body text, or a page number."""
    top, bottom = line["bbox"][1], line["bbox"][3]
    height = page.rect.height
    if bottom > height * MARGIN and top < height * (1 - MARGIN):
        return False
    return line["size"] < body - 0.5 or bool(re.fullmatch(r"(page\s*)?\d+(\s*(of|/)\s*\d+)?", line["text"], re.I))


def _pdf_page(page: pymupdf.Page, lines: list[dict], body: float) -> list[Block]:
    number = page.number + 1
    tables = [(pymupdf.Rect(t.bbox), _table_rows(t.extract(), number)) for t in page.find_tables().tables]

    items = [(rect.y0, rect.x0, rows) for rect, rows in tables]  # (top, left, blocks)
    para: list[dict] = []

    def flush():
        if para:
            text = _clean(" ".join(ln["text"] for ln in para))
            items.append((para[0]["bbox"][1], para[0]["bbox"][0], [Block("para", text, number)]))
            para.clear()

    for ln in lines:
        x0, y0, x1, y1 = ln["bbox"]
        centre = pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)
        if _is_furniture(ln, page, body) or any(rect.contains(centre) for rect, _ in tables):
            continue
        if ln["size"] > body * 1.15:
            flush()
            items.append((y0, x0, [Block("heading", ln["text"], number)]))
            continue
        if para and ln["block"] != para[-1]["block"]:
            flush()
        para.append(ln)
    flush()

    items.sort(key=lambda i: (round(i[0]), i[1]))
    return [b for _, _, blocks in items for b in blocks]


def _read_pdf(path: Path) -> list[Block]:
    try:
        doc = pymupdf.open(path, filetype="pdf")
    except Exception as e:
        raise ExtractError("corrupt", f"Not a readable PDF: {type(e).__name__}") from e
    with doc:
        if doc.needs_pass:
            raise ExtractError("encrypted", "The PDF is password protected.")
        if doc.page_count == 0:
            raise ExtractError("corrupt", "The PDF has no readable pages.")
        pages = [_page_lines(p) for p in doc]
        body = _body_size(pages)
        blocks = []
        for page, lines in zip(doc, pages):
            if sum(len(ln["text"]) for ln in lines) < MIN_PAGE_CHARS and page.get_images():
                blocks += _ocr(page)
            else:
                blocks += _pdf_page(page, lines, body)
        return blocks


# ---------- DOCX (Google Docs are exported as DOCX, which keeps headings and tables) ----------

def _read_docx(path: Path) -> list[Block]:
    try:
        document = docx.Document(str(path))
    except (PackageNotFoundError, zipfile.BadZipFile, KeyError, ValueError) as e:
        raise ExtractError("corrupt", f"Not a readable DOCX: {type(e).__name__}") from e
    blocks = []
    for item in document.iter_inner_content():  # paragraphs and tables in document order
        if isinstance(item, Table):
            blocks += _table_rows([[cell.text for cell in row.cells] for row in item.rows])
        else:
            style = (item.style.name or "") if item.style else ""
            kind = "heading" if style.startswith(("Heading", "Title")) else "para"
            blocks.append(Block(kind, _clean(item.text)))
    return blocks


# ---------- TXT ----------

def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            pass
    return data.decode("latin-1")  # accepts every byte, so this never fails


def _read_txt(path: Path) -> list[Block]:
    # One block per line: in plain text a line is usually a list item or a full paragraph.
    return [Block("para", _clean(line)) for line in _decode(path.read_bytes()).splitlines()]


READERS = {".pdf": _read_pdf, ".docx": _read_docx, ".txt": _read_txt}
