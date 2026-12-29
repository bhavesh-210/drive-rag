import shutil
from pathlib import Path

import pytest

from processing import extract as ex

DATA = Path(__file__).parent.parent / "sample_data" / "drive_upload"


def texts(name: str, kind: str | None = None) -> list[str]:
    return [b.text for b in ex.extract(DATA / name) if kind in (None, b.kind)]


def test_pdf_headings_and_text():
    assert texts("Policies/Refund_Policy.pdf", "heading") == [
        "Refund Policy", "Document control", "Refund window", "Conditions", "Processing"]
    assert "Customers may request a refund within 14 days of delivery." in texts("Policies/Refund_Policy.pdf")


def test_pdf_headers_and_footers_are_removed():
    for name in ("Policies/Refund_Policy.pdf", "HR/Employee_Handbook.pdf", "Policies/Travel_Expense_Policy.pdf"):
        assert not [t for t in texts(name) if t.startswith(("Page ", "Nimbus Retail (fictional)"))]


def test_pdf_table_rows_keep_their_column_names():
    rows = texts("Policies/Travel_Expense_Policy.pdf", "row")
    assert "Grade and city tier: G7, Tier 2 | Hotel (INR): 6400 | Meals (INR): 1450 | Local travel (INR): 1020" in rows
    assert len(rows) == 36  # 12 grades x 3 tiers, across two pages, header rows not counted


def test_pdf_table_text_is_not_repeated_as_paragraphs():
    paragraphs = " ".join(texts("Policies/Travel_Expense_Policy.pdf", "para"))
    assert paragraphs == "Claims must be submitted within 30 days with receipts."


def test_handbook_fact_is_found_under_its_heading():
    heading = None
    for b in ex.extract(DATA / "HR/Employee_Handbook.pdf"):
        if b.kind == "heading":
            heading = b.text
        if "INR 25,000" in b.text:
            assert (heading, b.page) == ("Section 31: Remote work", 6)
            return
    pytest.fail("learning budget not extracted")


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")
def test_scanned_pdf_uses_ocr():
    text = " ".join(texts("Edge_Cases/Vendor_Agreement_Scanned.pdf"))
    assert "Kaveri Logistics" in text and "45 days from invoice date" in text


def test_scanned_pdf_without_tesseract_is_reported(monkeypatch):
    monkeypatch.setattr(ex.shutil, "which", lambda _: None)
    with pytest.raises(ex.ExtractError) as e:
        ex.extract(DATA / "Edge_Cases/Vendor_Agreement_Scanned.pdf")
    assert e.value.code == "ocr_unavailable"


def test_docx_headings_and_table():
    assert "Entitlement" in texts("HR/Leave_Policy.docx", "heading")
    assert "Employment type: Intern | Earned: 6 | Casual: 4 | Sick: 4" in texts("HR/Leave_Policy.docx", "row")


def test_txt_encodings(tmp_path):
    assert "Café Nimbus: crème brûlée" in texts("Edge_Cases/Cafeteria_Notice_latin1.txt")[0]
    for encoding in ("utf-8", "utf-8-sig", "utf-16"):
        f = tmp_path / f"{encoding}.txt"
        f.write_bytes("Café £2".encode(encoding))
        assert [b.text for b in ex.extract(f)] == ["Café £2"]


@pytest.mark.parametrize("name, code", [
    ("Edge_Cases/Corrupt_Report.pdf", "corrupt"),
    ("Edge_Cases/Board_Minutes_Locked.pdf", "encrypted"),
    ("Edge_Cases/Empty_Notes.txt", "empty"),
    ("Edge_Cases/Office_Photo.png", "unsupported"),
])
def test_bad_files_are_reported(name, code):
    with pytest.raises(ex.ExtractError) as e:
        ex.extract(DATA / name)
    assert e.value.code == code


def test_corrupt_docx(tmp_path):
    f = tmp_path / "bad.docx"
    f.write_bytes(b"not a zip file")
    with pytest.raises(ex.ExtractError) as e:
        ex.extract(f)
    assert e.value.code == "corrupt"
