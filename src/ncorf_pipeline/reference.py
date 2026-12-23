"""Conferência contra bases externas: taxonomia do NCBI e miRBase."""
from __future__ import annotations

import re
from pathlib import Path

from . import http

ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
_cache: dict[str, bool] = {}


def binomial(name: str) -> str:
    return " ".join(re.sub(r"\(.*?\)", "", name).split()[:2])


def species_exists(name: str, email: str = "") -> bool | None:
    """True/False conforme o NCBI Taxonomy; None se não foi possível consultar."""
    key = binomial(name)
    if key not in _cache:
        params = {"db": "taxonomy", "term": f'"{key}"[All Names]', "retmode": "json"}
        if email:
            params["email"] = email
        try:
            _cache[key] = int(http.get_json(ESEARCH, params)["esearchresult"]["count"]) > 0
        except Exception:
            return None
    return _cache[key]


def mirna_key(name: str) -> str | None:
    m = re.search(r"mir[-_ ]?(\d+[a-z]?)", name.lower())
    return m.group(1) if m else None


def load_mirbase(path: Path) -> dict[str, set[str]]:
    """Lê o hairpin.fa do miRBase: {espécie: {171b, 858a, ...}}."""
    out: dict[str, set[str]] = {}
    if not Path(path).is_file():
        return out
    for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = line[1:].split()
        if line.startswith(">") and len(parts) >= 5:
            key = mirna_key(parts[0])
            if key:
                out.setdefault(f"{parts[2]} {parts[3]}".lower(), set()).add(key)
    return out


def mirna_known(host: str, species: str, mirbase: dict[str, set[str]]) -> bool | None:
    """None quando não dá para conferir (sem arquivo, espécie ausente ou nome sem miR)."""
    key = mirna_key(host)
    known = mirbase.get(binomial(species).lower())
    if not key or not known:
        return None
    # "miR171" sem letra aceita qualquer membro da família
    return key in known or (key.isdigit() and any(k.rstrip("abcdefghijklmnopqrstuvwxyz") == key for k in known))
