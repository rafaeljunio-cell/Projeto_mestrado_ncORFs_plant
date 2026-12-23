"""Descoberta de artigos: Europe PMC e OpenAlex, mais snowballing por referências e citações.

Resultado: data/candidates.csv (um DOI por linha) e data/search_log.csv (cada busca,
com data e número de resultados, para o método do trabalho).
"""
from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from . import http
from .paths import normalize_doi

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
OPENALEX = "https://api.openalex.org"
CAND_COLS = ["doi", "title", "year", "is_oa", "pmcid", "type", "found_by", "first_seen", "decision"]


def _record(doi, title, year, is_oa, pmcid, rtype, found_by) -> dict | None:
    if not doi:
        return None
    try:
        doi = normalize_doi(doi)
    except ValueError:
        return None
    return {"doi": doi, "title": (title or "").strip(), "year": year or "", "is_oa": bool(is_oa),
            "pmcid": pmcid or "", "type": rtype or "", "found_by": found_by}


def europepmc_search(query: str, max_results: int, open_access_only: bool, from_year: int | None, found_by: str) -> tuple[list[dict], int]:
    q = query
    if open_access_only:
        q += " AND OPEN_ACCESS:y"
    if from_year:
        q += f" AND PUB_YEAR:[{from_year} TO 3000]"
    out: list[dict] = []
    cursor, total = "*", 0
    while len(out) < max_results:
        data = http.get_json(f"{EPMC}/search", {"query": q, "format": "json", "resultType": "lite",
                                               "pageSize": 100, "cursorMark": cursor})
        total = int(data.get("hitCount", 0))
        for r in data.get("resultList", {}).get("result", []):
            rec = _record(r.get("doi"), r.get("title"), r.get("pubYear"), r.get("isOpenAccess") == "Y",
                          r.get("pmcid"), r.get("pubType"), found_by)
            if rec:
                out.append(rec)
        nxt = data.get("nextCursorMark")
        if not nxt or nxt == cursor or not data.get("resultList", {}).get("result"):
            break
        cursor = nxt
    return out[:max_results], total


def _oa_record(w: dict, found_by: str) -> dict | None:
    return _record((w.get("doi") or "").replace("https://doi.org/", ""), w.get("display_name") or w.get("title"),
                   w.get("publication_year"), (w.get("open_access") or {}).get("is_oa"), "", w.get("type"), found_by)


def openalex_search(query: str, max_results: int, open_access_only: bool, from_year: int | None, found_by: str, email: str = "") -> tuple[list[dict], int]:
    filters = []
    if open_access_only:
        filters.append("open_access.is_oa:true")
    if from_year:
        filters.append(f"from_publication_date:{from_year}-01-01")
    out: list[dict] = []
    cursor, total = "*", 0
    while len(out) < max_results:
        params = {"search": query, "per-page": 100, "cursor": cursor}
        if filters:
            params["filter"] = ",".join(filters)
        if email:
            params["mailto"] = email
        data = http.get_json(f"{OPENALEX}/works", params)
        total = int(data.get("meta", {}).get("count", 0))
        for w in data.get("results", []):
            rec = _oa_record(w, found_by)
            if rec:
                out.append(rec)
        cursor = data.get("meta", {}).get("next_cursor")
        if not cursor or not data.get("results"):
            break
    return out[:max_results], total


def snowball(seed_dois: list[str], max_per_seed: int = 200, email: str = "") -> list[dict]:
    """Referências (para trás) e citações (para frente) de cada DOI-semente, via OpenAlex."""
    found: list[dict] = []
    mail = {"mailto": email} if email else {}
    for seed in seed_dois:
        try:
            work = http.get_json(f"{OPENALEX}/works/doi:{normalize_doi(seed)}", mail)
        except Exception:
            continue
        wid = (work.get("id") or "").rsplit("/", 1)[-1]
        refs = [r.rsplit("/", 1)[-1] for r in work.get("referenced_works", [])][:max_per_seed]
        for i in range(0, len(refs), 50):
            ids = "|".join(refs[i:i + 50])
            data = http.get_json(f"{OPENALEX}/works", {"filter": f"openalex:{ids}", "per-page": 50, **mail})
            found += [r for w in data.get("results", []) if (r := _oa_record(w, f"snowball:ref:{seed}"))]
        cursor, got = "*", 0
        while wid and got < max_per_seed:
            data = http.get_json(f"{OPENALEX}/works", {"filter": f"cites:{wid}", "per-page": 100, "cursor": cursor, **mail})
            batch = data.get("results", [])
            found += [r for w in batch if (r := _oa_record(w, f"snowball:cited_by:{seed}"))]
            got += len(batch)
            cursor = data.get("meta", {}).get("next_cursor")
            if not cursor or not batch:
                break
    return found


def read_candidates(path: Path) -> dict[str, dict]:
    if not Path(path).exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {r["doi"]: r for r in csv.DictReader(f)}


def merge_candidates(existing: dict[str, dict], new: list[dict], today: str | None = None) -> dict[str, dict]:
    """Junta sem duplicar por DOI; guarda todas as buscas que acharam o artigo."""
    today = today or date.today().isoformat()
    for r in new:
        cur = existing.get(r["doi"])
        if cur is None:
            existing[r["doi"]] = {**{c: "" for c in CAND_COLS}, **r, "first_seen": today}
        else:
            tags = set(filter(None, cur["found_by"].split(";"))) | {r["found_by"]}
            cur["found_by"] = ";".join(sorted(tags))
            for k in ("title", "pmcid", "year"):
                if not cur.get(k) and r.get(k):
                    cur[k] = r[k]
    return existing


def write_candidates(path: Path, rows: dict[str, dict]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAND_COLS)
        w.writeheader()
        for r in sorted(rows.values(), key=lambda r: r["doi"]):
            w.writerow({c: r.get(c, "") for c in CAND_COLS})


def log_search(path: Path, search_id: str, source: str, query: str, hits_total: int, collected: int) -> None:
    path = Path(path)
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date", "search_id", "source", "query", "hits_total", "collected"])
        w.writerow([date.today().isoformat(), search_id, source, query, hits_total, collected])


def run_plan(plan: dict, data_dir: Path, email: str = "") -> dict[str, dict]:
    flt = plan.get("filters", {})
    cand_path = Path(data_dir) / "candidates.csv"
    rows = read_candidates(cand_path)
    for s in plan["searches"]:
        args = dict(max_results=flt.get("max_results_per_search", 500),
                    open_access_only=flt.get("open_access_only", True),
                    from_year=flt.get("from_year"), found_by=f"search:{s['id']}")
        if s["source"] == "europepmc":
            recs, total = europepmc_search(s["query"], **args)
        elif s["source"] == "openalex":
            recs, total = openalex_search(s["query"], email=email, **args)
        else:
            raise ValueError(f"fonte desconhecida: {s['source']}")
        merge_candidates(rows, recs)
        log_search(Path(data_dir) / "search_log.csv", s["id"], s["source"], s["query"], total, len(recs))
    write_candidates(cand_path, rows)
    return rows
