"""Converte XML JATS, PDF e tabelas de suplemento em texto (Markdown) para a IA ler.

Prioridade: XML JATS (limpo) > PDF (pymupdf4llm ou docling). Tabelas xlsx/csv/tsv
viram CSV em parsed/tables/ e também entram no texto.
"""
from __future__ import annotations

import csv
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from .manifest import Manifest

TABLE_EXT = {".csv", ".tsv", ".txt", ".xlsx", ".xls"}
PDF_EXT = {".pdf"}


def _ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _text(el: ET.Element) -> str:
    return _ws("".join(el.itertext()))


def _strip_ns(root: ET.Element) -> ET.Element:
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def _table_rows(table: ET.Element) -> list[str]:
    rows = []
    for tr in table.iter("tr"):
        cells = [_text(c) for c in tr if c.tag in ("td", "th")]
        if cells:
            rows.append("\t".join(cells))
    return rows


def _walk(el: ET.Element, out: list[str], depth: int = 2) -> None:
    for child in el:
        tag = child.tag
        if tag == "sec":
            title = child.find("title")
            if title is not None:
                out.append(f"\n{'#' * min(depth, 4)} {_text(title)}")
            _walk(child, out, depth + 1)
        elif tag == "p":
            t = _text(child)
            if t:
                out.append(t)
        elif tag in ("table-wrap", "fig"):
            label = child.find("label")
            cap = child.find("caption")
            head = " ".join(x for x in [_text(label) if label is not None else "", _text(cap) if cap is not None else ""] if x)
            out.append(f"\n[{tag.upper()}] {head}")
            for tbl in child.iter("table"):
                out.extend(_table_rows(tbl))


def jats_to_markdown(xml_bytes: bytes) -> str:
    root = _strip_ns(ET.fromstring(xml_bytes))
    out: list[str] = []
    title = root.find(".//article-title")
    if title is not None:
        out.append(f"# {_text(title)}")
    abstract = root.find(".//abstract")
    if abstract is not None:
        out.append("\n## Abstract")
        out.append(_text(abstract))
    body = root.find(".//body")
    if body is not None:
        _walk(body, out)
    back = root.find(".//back")
    if back is not None:  # legendas e notas de rodapé de suplementos costumam estar aqui
        for sm in back.iter("supplementary-material"):
            t = _text(sm)
            if t:
                out.append(f"\n[SUPPLEMENTARY] {t}")
    return "\n".join(out).strip()


def pdf_to_markdown(path: Path, engine: str = "pymupdf") -> str:
    if engine == "docling":
        from docling.document_converter import DocumentConverter  # import tardio: pacote pesado

        return DocumentConverter().convert(str(path)).document.export_to_markdown()
    import pymupdf4llm

    pages = pymupdf4llm.to_markdown(str(path), page_chunks=True)
    return "\n\n".join(f"[PAGE {i}]\n{p['text']}" for i, p in enumerate(pages, 1))


def table_to_text(path: Path, out_dir: Path, max_rows: int = 2000) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = path.suffix.lower()
    frames: dict[str, pd.DataFrame] = {}
    if ext in (".xlsx", ".xls"):
        frames = pd.read_excel(path, sheet_name=None, dtype=str)
    else:
        sep = "," if ext == ".csv" else "\t"
        try:
            frames = {"main": pd.read_csv(path, sep=sep, dtype=str, engine="python")}
        except Exception:
            return ""
    parts = []
    for sheet, df in frames.items():
        df = df.dropna(how="all").dropna(axis=1, how="all")
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", f"{path.stem}__{sheet}")
        df.to_csv(out_dir / f"{safe}.csv", index=False)
        parts.append(f"[TABLE {path.name} / {sheet}]\n" + df.head(max_rows).to_csv(sep="\t", index=False))
    return "\n".join(parts)


def docx_to_text(path: Path, out_dir: Path) -> str:
    """Parágrafos e tabelas de um .docx; as tabelas também viram CSV."""
    from docx import Document

    doc = Document(str(path))
    parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    for n, table in enumerate(doc.tables, 1):
        rows = [[_ws(c.text) for c in r.cells] for r in table.rows]
        if not rows:
            continue
        out_dir.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", f"{path.stem}__table{n}")
        with open(out_dir / f"{safe}.csv", "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(rows)
        parts.append(f"[TABLE {path.name} / {n}]\n" + "\n".join("\t".join(r) for r in rows))
    return "\n".join(parts)


def parse_paper(pdir: Path, engine: str = "pymupdf", force: bool = False) -> Manifest:
    man = Manifest(pdir)
    if man.stage_status("parse") == "ok" and not force:
        return man
    parsed = pdir / "parsed"
    parsed.mkdir(exist_ok=True)
    main_text, source = "", ""
    xml = pdir / "fulltext.xml"
    pdf = pdir / "paper.pdf"
    try:
        if xml.exists():
            main_text, source = jats_to_markdown(xml.read_bytes()), "jats"
        elif pdf.exists():
            main_text, source = pdf_to_markdown(pdf, engine), engine
    except Exception as e:  # um artigo ruim não derruba o lote
        man.set_stage("parse", "error", error=str(e)[:300])
        man.save()
        return man
    if main_text:
        (parsed / "fulltext.md").write_text(main_text, encoding="utf-8")
        man.add_file("parsed/fulltext.md", "parsed", source)
    supp_dir = pdir / "supplementary"
    n_supp = 0
    skipped: list[str] = []
    if supp_dir.exists():
        for f in sorted(p for p in supp_dir.rglob("*") if p.is_file()):
            txt = ""
            try:
                if f.suffix.lower() in TABLE_EXT:
                    txt = table_to_text(f, parsed / "tables")
                elif f.suffix.lower() == ".docx":
                    txt = docx_to_text(f, parsed / "tables")
                elif f.suffix.lower() == ".doc":
                    skipped.append(f.name)  # formato antigo: salvar como .docx
                elif f.suffix.lower() in PDF_EXT:
                    txt = pdf_to_markdown(f, engine)
            except Exception:
                txt = ""
                skipped.append(f.name)
            if txt:
                n_supp += 1
                out = parsed / f"supp_{n_supp:02d}_{re.sub(r'[^A-Za-z0-9._-]+', '_', f.stem)}.md"
                out.write_text(f"[SUPPLEMENT FILE: {f.name}]\n{txt}", encoding="utf-8")
                man.add_file(str(out.relative_to(pdir)), "parsed", "supplement")
    status = "ok" if main_text else "no_text"
    man.set_stage("parse", status, main_source=source, supplements_parsed=n_supp, supplements_skipped=skipped)
    man.save()
    return man
