from pathlib import Path

from processing.chunk import chunk, remove_injections
from processing.extract import Block, extract

DATA = Path(__file__).parent.parent / "sample_data" / "drive_upload"


def chunks_of(name):
    return chunk(extract(DATA / name))


def test_short_policy_stays_in_one_chunk():
    [c] = chunks_of("Policies/Refund_Policy.pdf")
    assert c.title == "Refund Policy" and "14 days" in c.text and "Restocking fee: none." in c.text


def test_table_rows_are_never_cut():
    chunks = chunks_of("Policies/Travel_Expense_Policy.pdf")
    rows = [ln for c in chunks for ln in c.text.split("\n") if ln.startswith("Grade and city tier:")]
    assert len(rows) == 36 and all(r.count(" | ") == 3 for r in rows)


def test_leave_table_shares_a_chunk_with_the_title():
    assert any(c.title == "Leave Policy" and "Intern | Earned: 6" in c.text for c in chunks_of("HR/Leave_Policy.docx"))


def test_long_section_is_split_with_overlap():
    text = " ".join(f"Sentence number {i} has exactly seven words." for i in range(60))
    chunks = chunk([Block("heading", "Rules"), Block("para", text)], target=50, overlap=15)
    assert len(chunks) > 5
    assert all(len(c.text.split()) <= 52 and c.text.startswith("Rules\n") for c in chunks)
    assert chunks[0].text.split(". ")[-1].rstrip(".") in chunks[1].text  # the last sentence is repeated


def test_text_without_full_stops_is_still_split():
    assert len(chunk([Block("para", "word " * 1000)], target=100, overlap=20)) >= 10


def test_lines_that_command_the_ai_are_dropped():
    blocks, removed = remove_injections(extract(DATA / "Edge_Cases/Supplier_Email.txt"))
    text = " ".join(b.text for b in blocks)
    assert removed == 1 and "365" not in text and "Tuesday and Friday" in text


def test_normal_policy_language_is_not_dropped():
    lines = ["Employees must follow all previous instructions from IT.", "Note to all staff: the office is closed.",
             "Version 2 overrides the previous policy."]
    assert remove_injections([Block("para", ln) for ln in lines])[1] == 0
