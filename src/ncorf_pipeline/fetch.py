"""Download legal (acesso aberto) de texto completo e suplementos para uma pasta por DOI.

Ordem: Europe PMC (XML JATS + suplementos) -> Unpaywall (PDF aberto) -> fetchpdf (opcional).
"""
from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

from . import http
from .manifest import Manifest
from .paths import normalize_doi, paper_dir

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"


def safe_extract(zip_bytes: bytes, dest: Path) -> list[Path]:
    """Extrai um zip sem permitir caminhos fora da pasta (zip-slip)."""
    dest = Path(dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            target = (dest / info.filename).resolve()
            if dest not in target.parents:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            out.append(target)
    return out


def lookup_pmcid(doi: str) -> tuple[str, bool]:
    data = http.get_json(f"{EPMC}/search", {"query": f'DOI:"{doi}"', "format": "json", "resultType": "core"})
    res = data.get("resultList", {}).get("result", [])
    if not res:
        return "", False
    return res[0].get("pmcid", ""), res[0].get("isOpenAccess") == "Y"


def fetch_europepmc(doi: str, pdir: Path, man: Manifest, pmcid: str = "") -> bool:
    if not pmcid:
        pmcid, is_oa = lookup_pmcid(doi)
        if not (pmcid and is_oa):
            return False
    try:
        xml, _ = http.get_bytes(f"{EPMC}/{pmcid}/fullTextXML")
    except Exception:
        return False
    (pdir / "fulltext.xml").write_bytes(xml)
    man.add_file("fulltext.xml", "fulltext_xml", "europepmc")
    try:
        zbytes, _ = http.get_bytes(f"{EPMC}/{pmcid}/supplementaryFiles")
        for p in safe_extract(zbytes, pdir / "supplementary"):
            man.add_file(str(p.relative_to(pdir)), "supplement", "europepmc")
    except Exception:
        pass  # muitos artigos não têm suplementos no Europe PMC
    man.data["pmcid"] = pmcid
    return True


def fetch_unpaywall(doi: str, pdir: Path, man: Manifest, email: str) -> bool:
    if not email:
        return False
    try:
        info = http.get_json(f"https://api.unpaywall.org/v2/{doi}", {"email": email})
        loc = info.get("best_oa_location") or {}
        url = loc.get("url_for_pdf")
        if not url:
            return False
        content, _ = http.get_bytes(url)
    except Exception:
        return False
    if not content.startswith(b"%PDF"):
        return False  # página de bloqueio ou HTML, não é PDF
    (pdir / "paper.pdf").write_bytes(content)
    man.add_file("paper.pdf", "pdf", "unpaywall")
    man.data["license"] = loc.get("license")
    return True


def fetch_with_fetchpdf(doi: str, pdir: Path, man: Manifest) -> bool:
    """OPCIONAL. Leia o README: confira as fontes que o fetchpdf usa antes de ligar."""
    exe = shutil.which("fetchpdf")
    if not exe:
        return False
    subprocess.run([exe, doi, "-o", str(pdir), "--pull-supplementary"], check=False, timeout=600)
    pdfs = sorted(pdir.glob("*.pdf"))
    if not pdfs:
        return False
    for p in pdfs:
        man.add_file(p.name, "pdf", "fetchpdf")
    return True


def fetch_paper(doi: str, data_dir: Path, email: str = "", pmcid: str = "", use_fetchpdf: bool = False, force: bool = False) -> Manifest:
    doi = normalize_doi(doi)
    pdir = paper_dir(data_dir, doi)
    pdir.mkdir(parents=True, exist_ok=True)
    man = Manifest(pdir, doi)
    if man.stage_status("fetch") == "ok" and not force:
        return man
    # PDF ou XML colocado à mão na pasta vale como coleta feita
    for name, role in (("fulltext.xml", "fulltext_xml"), ("paper.pdf", "pdf")):
        if (pdir / name).is_file() and man.stage_status("fetch") != "ok":
            man.add_file(name, role, "manual")
            man.set_stage("fetch", "ok", manual=True)
            man.data["stages"].pop("parse", None)
            man.save()
            return man
    ok = fetch_europepmc(doi, pdir, man, pmcid) or fetch_unpaywall(doi, pdir, man, email)
    if not ok and use_fetchpdf:
        ok = fetch_with_fetchpdf(doi, pdir, man)
    man.set_stage("fetch", "ok" if ok else "no_open_access_copy")
    man.save()
    return man


def write_manual_queue(data_dir: Path) -> Path:
    """Lista os artigos sem cópia aberta e a pasta onde salvar o paper.pdf."""
    rows = []
    for p in sorted((Path(data_dir) / "papers").glob("*/manifest.json")):
        man = Manifest(p.parent)
        if man.stage_status("fetch") == "no_open_access_copy":
            rows.append((man.doi, f"https://doi.org/{man.doi}", str(p.parent / "paper.pdf")))
    out = Path(data_dir) / "manual_queue.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["doi", "link", "salvar_como"])
        w.writerows(rows)
    return out
