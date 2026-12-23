"""DOI normalizado e nome de pasta seguro (funciona no Windows, Linux e Mac)."""
from __future__ import annotations

import re
from pathlib import Path

_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.I)
_DOI = re.compile(r"^10\.\d{4,9}/\S+$")


def normalize_doi(raw: str) -> str:
    """'https://doi.org/10.1038/Nature14346' -> '10.1038/nature14346'."""
    doi = _PREFIX.sub("", str(raw).strip()).strip().rstrip(".,;)")
    doi = doi.lower()
    if not _DOI.match(doi):
        raise ValueError(f"DOI inválido: {raw!r}")
    return doi


def doi_to_slug(doi: str) -> str:
    """Nome de pasta legível: '10.1038/nature14346' -> '10.1038_nature14346'.

    O DOI verdadeiro sempre fica gravado no manifest.json da pasta.
    """
    doi = normalize_doi(doi)
    slug = re.sub(r"[^a-z0-9._()-]", lambda m: "_" if m.group() == "/" else "-", doi)
    return slug.rstrip(".")  # o Windows não aceita nome de pasta terminando em ponto


def paper_dir(data_dir: Path, doi: str) -> Path:
    return Path(data_dir) / "papers" / doi_to_slug(doi)
