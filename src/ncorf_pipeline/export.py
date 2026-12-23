"""Consolida todos os extracted.json em CSV e JSON (um peptídeo por linha)."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .config import load_questions

LIST_SEP = "; "
UNVERIFIED = {"evidence_not_found", "value_not_in_text", "llm_error"}


def _checked(a: dict) -> dict:
    """Valor sem evidência confirmada não entra como dado: vai para unverified_value."""
    if a.get("status") in UNVERIFIED:
        return {**a, "value": None, "unverified_value": a.get("value")}
    return a


def _flat(v):
    if isinstance(v, list):
        return LIST_SEP.join(str(x) for x in v)
    return "" if v is None else v


def rows_for_paper(res: dict, meta: dict, questions: dict) -> list[dict]:
    paper_cols = {f"paper_{k}": _flat(_checked(a).get("value")) for k, a in res["paper"].items()}
    base = {"doi": res["doi"], "title": meta.get("title", ""), "year": meta.get("year", ""), **paper_cols}
    flags: dict[str, list[str]] = {}
    for it in res.get("review_flags", []):
        flags.setdefault(it["scope"], []).append(f"{it['field']}:{it['code']}")
    rows = []
    for p in res["peptides"]:
        row = {**base, "peptide_name": p["name"]}
        for fid in [f["id"] for f in questions["peptide_fields"]]:
            a = p["fields"].get(fid, {})
            row[fid] = _flat(_checked(a).get("value"))
            row[f"{fid}__status"] = a.get("status", "")
        row["needs_review"] = bool(flags.get(p["name"]) or flags.get("paper"))
        row["review_flags"] = LIST_SEP.join(flags.get(p["name"], []) + flags.get("paper", []))
        row["schema_version"] = res["schema_version"]
        row["model"] = res["model"]
        rows.append(row)
    return rows


def export_all(data_dir: Path, questions: dict | None = None) -> tuple[Path, Path, int]:
    questions = questions or load_questions()
    meta = {}
    cand = Path(data_dir) / "candidates.csv"
    if cand.exists():
        with open(cand, newline="", encoding="utf-8") as f:
            meta = {r["doi"]: r for r in csv.DictReader(f)}
    rows: list[dict] = []
    papers: list[dict] = []
    for p in sorted((Path(data_dir) / "papers").glob("*/extracted.json")):
        res = json.loads(p.read_text(encoding="utf-8"))
        m = meta.get(res["doi"], {})
        rows += rows_for_paper(res, m, questions)
        papers.append({
            **res, "title": m.get("title", ""), "year": m.get("year", ""),
            "paper": {k: _checked(a) for k, a in res["paper"].items()},
            "peptides": [{"name": x["name"], "fields": {k: _checked(a) for k, a in x["fields"].items()}}
                         for x in res["peptides"]],
        })
    out = Path(data_dir) / "exports"
    out.mkdir(parents=True, exist_ok=True)
    cols = list(dict.fromkeys(k for r in rows for k in r))
    csv_path, json_path = out / "peptides.csv", out / "peptides.json"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:   # utf-8-sig: abre certo no Excel
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    json_path.write_text(json.dumps(papers, ensure_ascii=False, indent=2), encoding="utf-8")
    return csv_path, json_path, len(rows)
