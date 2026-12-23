"""Regras determinísticas (sem IA) para o que é mais seguro tirar por regex ou tabela."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

AA20 = set("ACDEFGHIKLMNPQRSTVWY")
_SEQ = re.compile(r"^[A-Za-z]+\*?$")


def clean_sequence(raw: str) -> str:
    return re.sub(r"[\s\-\.]+", "", str(raw)).upper().rstrip("*")


def is_amino_acid_sequence(seq: str, min_len: int = 2, max_len: int = 250) -> bool:
    seq = clean_sequence(seq)
    return min_len <= len(seq) <= max_len and set(seq) <= AA20


def norm_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def sequences_from_tables(tables_dir: Path) -> dict[str, str]:
    """Procura, em tabelas de suplemento, colunas de nome e de sequência.

    Retorna {nome_normalizado: sequência}. Só aceita sequências com aminoácidos válidos.
    """
    found: dict[str, str] = {}
    for f in sorted(Path(tables_dir).glob("*.csv")) if Path(tables_dir).exists() else []:
        try:
            df = pd.read_csv(f, dtype=str)
        except Exception:
            continue
        cols = {c: str(c).lower() for c in df.columns}
        seq_cols = [c for c, l in cols.items() if "seq" in l and ("aa" in l or "pep" in l or "protein" in l or "amino" in l)]
        seq_cols = seq_cols or [c for c, l in cols.items() if "peptide" in l and "seq" in l]
        name_cols = [c for c, l in cols.items() if any(k in l for k in ("name", "id", "peptide", "mipep", "orf")) and c not in seq_cols]
        for sc in seq_cols:
            for nc in name_cols[:1]:
                for _, row in df[[nc, sc]].dropna().iterrows():
                    seq = clean_sequence(row[sc])
                    if is_amino_acid_sequence(seq):
                        found.setdefault(norm_name(row[nc]), seq)
    return found
