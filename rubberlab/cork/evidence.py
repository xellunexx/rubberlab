"""The reviewed evidence pack: candidates, accepted targets and literature benchmarks."""

import json
from pathlib import Path
from typing import Any

from rubberlab.store import sqlite_store


def load_pack() -> dict[str, Any]:
    return json.loads(Path(__file__).with_name("evidence_pack.json").read_text(encoding="utf-8"))


def quote_of(benchmark: dict[str, Any]) -> str:
    return " … ".join(benchmark["needles"])


def seed(db_path: Path) -> dict[str, int]:
    """Add the pack rows that the database does not have yet."""
    from rubberlab.cork.ledger import writing

    pack = load_pack()
    now = sqlite_store._local_iso_now()
    with writing(db_path) as con:
        have = {row[0] for row in con.execute("SELECT candidate_id FROM cork_candidate")}
        candidates = [(c["id"], c["family"], c["chemistry"], now) for c in pack["candidates"] if c["id"] not in have]
        con.executemany("INSERT INTO cork_candidate VALUES (?, ?, ?, ?)", candidates)

        have = {row[0] for row in con.execute("SELECT evidence_id FROM cork_evidence")}
        evidence = [
            (
                b["id"],
                b["source"],
                quote_of(b),
                f"{b['system']}; {b['property']}: {b['value']} {b['unit']}; {b['conditions']}",
                b["read_level"],
                b["accessed"],
            )
            for b in pack["benchmarks"]
            if b["id"] not in have
        ]
        con.executemany(
            "INSERT INTO cork_evidence (evidence_id, kind, url, quote, context, read_level, accessed_at)"
            " VALUES (?, 'LITERATURE', ?, ?, ?, ?, ?)",
            evidence,
        )
    return {"candidates_added": len(candidates), "evidence_added": len(evidence)}
