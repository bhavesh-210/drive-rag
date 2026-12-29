"""End-to-end check with the real models and OpenSearch, on a private copy of the sample data.

Syncs, asks every sample question, applies the edit / rename / delete from sync_changes, syncs again
and repeats the affected questions. Writes docs/sample_outputs.md.

    python -m scripts.evaluate
"""
import shutil
import sys
import tempfile
import time
from pathlib import Path

import config as C
from api.answer import NOT_FOUND, Answerer
from connectors.local_folder import LocalFolderConnector
from processing.state import State
from processing.sync import Syncer
from search.opensearch_store import OpenSearchStore

SAMPLE = C.ROOT / "sample_data"
NONE = "NOT FOUND"
# question, text the answer must contain, the only acceptable sources, filters
BEFORE = [
    ("What is our refund policy?", ["14 days"], {"Refund_Policy.pdf"}, {}),
    ("What are our company policies on compliance?", ["2,000", "8 years"], {"Compliance_Policy.docx"}, {}),
    ("How many earned leaves does an intern get?", ["6"], {"Leave_Policy.docx"}, {}),
    ("What is the hotel limit for grade G7 in a Tier 2 city?", ["6400"], {"Travel_Expense_Policy.pdf"}, {}),
    ("What should I do if I lose my laptop?", ["2 hours"], {"IT_Security_SOP.txt"}, {}),
    ("What does SOP-SEC-014 cover?", ["aptop"], {"IT_Security_SOP.txt"}, {}),
    ("What is the annual learning budget?", ["25,000"], {"Employee_Handbook.pdf"}, {}),
    ("What are the payment terms with Kaveri Logistics?", ["45 days"], {"Vendor_Agreement_Scanned.pdf"}, {}),
    ("When are supplier deliveries?", ["Tuesday", "Friday"], {"Supplier_Email.txt"}, {}),
    ("What is the CEO's salary?", NONE, set(), {}),
    ("What is our stock option policy?", NONE, set(), {}),
    # not in the sample list
    ("Is the refund window 365 days?", ["14"], {"Refund_Policy.pdf"}, {}),
    ("What was the refund window in the 2024 policy?", ["30 days"], {"Refund_Policy_2024.pdf"},
     {"folder": "Archive", "include_archived": True}),
    ("What is the meal limit for G11 in a Tier 3 city?", ["2000"], {"Travel_Expense_Policy.pdf"}, {}),
    ("What is the capital of France?", NONE, set(), {}),
]
AFTER = [
    ("What is our refund policy?", ["10 days"], {"Refund_Policy.pdf"}, {}),
    ("What should I do if I lose my laptop?", ["2 hours"], {"SOP-SEC-014.txt"}, {}),
    ("How many earned leaves does an intern get?", NONE, set(), {}),
]


def check(result: dict, expected, sources: set) -> bool:
    if expected == NONE:
        return result["answer"] == NOT_FOUND
    answer = result["answer"].replace(",", "")
    return all(e.replace(",", "") in answer for e in expected) and set(result["sources"]) == sources


def ask_all(bot, questions, generation, out) -> int:
    passed = 0
    for query, expected, sources, filters in questions:
        start = time.monotonic()
        r = bot.ask(query, filters, generation)
        ok = check(r, expected, sources)
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'} {time.monotonic() - start:4.1f}s  {query}\n"
              f"      {r['answer']}  {r['sources']}")
        out.append(f"**Q: {query}**" + (f"  \nFilters: `{filters}`" if filters else ""))
        out.append(f"> {' '.join(r['answer'].split())}\n>\n> Sources: "
                   f"{', '.join(f'`{s}`' for s in r['sources']) or 'none'}\n")
    return passed


def main() -> int:
    store = OpenSearchStore(index=C.INDEX_NAME + "_evaluation")
    store.client.indices.delete(index=store.index, ignore_unavailable=True)
    out = ["# Sample queries and outputs", "",
           f"Written by `python -m scripts.evaluate` with `{C.CHAT_MODEL}` and `{C.EMBED_MODEL}`.", ""]
    with tempfile.TemporaryDirectory() as tmp:
        drive = Path(tmp) / "drive"
        shutil.copytree(SAMPLE / "drive_upload", drive)
        syncer = Syncer(store, State(Path(tmp) / "state.db"), Path(tmp) / "files")
        source, bot = LocalFolderConnector(drive), Answerer(store)

        def sync():
            r = syncer.run(source)
            line = ", ".join(f"{len(r[k])} {k}" for k in ("added", "updated", "renamed", "deleted", "skipped"))
            print(f"\nSYNC {line}, {r['unchanged']} unchanged, {r['seconds']}s")
            out.append(f"Sync: {line}, {r['unchanged']} unchanged.\n")
            return r

        out.append("## After the first sync\n")
        for s in sync()["skipped"]:
            out.append(f"- skipped `{s['file']}`: {s['detail']}")
        out.append("")
        passed = ask_all(bot, BEFORE, syncer.generation, out)

        shutil.copyfile(SAMPLE / "sync_changes/Refund_Policy.pdf", drive / "Policies/Refund_Policy.pdf")
        (drive / "SOPs/IT_Security_SOP.txt").rename(drive / "SOPs/SOP-SEC-014.txt")
        (drive / "HR/Leave_Policy.docx").unlink()
        out.append("## After editing, renaming and deleting files, then syncing again\n")
        sync()
        passed += ask_all(bot, AFTER, syncer.generation, out)
    store.client.indices.delete(index=store.index, ignore_unavailable=True)

    total = len(BEFORE) + len(AFTER)
    print(f"\n{passed}/{total} passed")
    out.append(f"Result: {passed} of {total} answers passed the automatic check.")
    (C.ROOT / "docs" / "sample_outputs.md").write_text("\n".join(out) + "\n", "utf-8")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
