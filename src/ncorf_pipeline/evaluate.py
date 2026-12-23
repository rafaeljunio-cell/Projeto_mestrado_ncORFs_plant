"""Compara o que o pipeline extraiu com a planilha de miPEPs validados (gabarito)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .paths import doi_to_slug, normalize_doi
from .rules import clean_sequence, norm_name


def load_gold(path: Path) -> pd.DataFrame:
    """Lê a planilha no formato: Ano | Artigo | doi | Planta/foco | miPEP | Seq (células mescladas em branco)."""
    df = pd.read_excel(path, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]
    df = df[[c for c in ("Ano", "Artigo", "doi", "Planta/foco", "miPEP", "Seq") if c in df.columns]]
    df[["Ano", "Artigo", "doi", "Planta/foco"]] = df[["Ano", "Artigo", "doi", "Planta/foco"]].ffill()
    df = df.dropna(subset=["miPEP"])

    def _doi(x):
        try:
            return normalize_doi(x)
        except Exception:
            return None

    df["doi"] = df["doi"].map(_doi)
    df = df.dropna(subset=["doi"]).copy()
    df["key"] = df["miPEP"].map(norm_name)
    df["seq"] = df["Seq"].fillna("").map(clean_sequence)
    return df.reset_index(drop=True)


def gold_dois(path: Path) -> list[str]:
    return sorted(load_gold(path)["doi"].unique())


def load_extracted(data_dir: Path, dois: list[str]) -> dict[str, dict]:
    out = {}
    for d in dois:
        p = Path(data_dir) / "papers" / doi_to_slug(d) / "extracted.json"
        if p.exists():
            out[d] = json.loads(p.read_text(encoding="utf-8"))
    return out


def evaluate(gold: pd.DataFrame, extracted: dict[str, dict]) -> dict:
    gold = gold[gold["doi"].isin(extracted)]
    n_gold = len(gold)
    found = seq_ok = seq_cmp = sp_ok = sp_cmp = 0
    for doi, g in gold.groupby("doi"):
        ex_peps = {norm_name(p["name"]): p for p in extracted[doi]["peptides"]}
        ex_species = str((extracted[doi]["paper"].get("organism_species") or {}).get("value") or "").lower()
        for _, row in g.iterrows():
            p = ex_peps.get(row["key"])
            if not p:
                continue
            found += 1
            es = clean_sequence((p["fields"].get("peptide_sequence_aa") or {}).get("value") or "")
            if row["seq"]:
                seq_cmp += 1
                seq_ok += int(es == row["seq"])
            gs = str(row.get("Planta/foco") or "").lower()
            if gs:
                sp_cmp += 1
                gen = gs.split("(")[-1].strip(") ") if "(" in gs else gs
                sp_ok += int(gen in ex_species or ex_species.split(" ")[0] in gen)
    ex_total = sum(len(v["peptides"]) for v in extracted.values())
    return {
        "papers_evaluated": len(extracted),
        "gold_peptides": n_gold,
        "peptides_found": found,
        "peptide_recall": round(found / n_gold, 3) if n_gold else None,
        "sequence_exact_match": f"{seq_ok}/{seq_cmp}",
        "species_match": f"{sp_ok}/{sp_cmp}",
        "extracted_peptides_total": ex_total,
        "note": "O gabarito pode estar incompleto: peptídeos extraídos que não estão nele não são necessariamente erros.",
    }
