"""Extração campo a campo, com evidência literal conferida contra o texto.

Fluxo por artigo:
  1. perguntas de escopo "paper" (espécie, reino, desenho do estudo...);
  2. enumeração dos peptídeos/ncORFs do artigo;
  3. para cada peptídeo, uma pergunta por campo (regras/tabelas primeiro, IA depois).
Cada resposta vem com evidência copiada do texto; se a evidência não for achada no
texto, o campo é marcado "evidence_not_found" para revisão humana.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import __version__
from .locate import locate
from .manifest import Manifest, now
from .rules import norm_name, sequences_from_tables

SYSTEM_SUFFIX = "\nAnswer with JSON that follows the given schema."


# ---------- recuperação de trechos ----------
def split_chunks(text: str, chunk_chars: int = 1500) -> list[str]:
    chunks, cur = [], ""
    for para in re.split(r"\n\s*\n|\n(?=#)", text):
        para = para.strip()
        if not para:
            continue
        if cur and len(cur) + len(para) > chunk_chars:
            chunks.append(cur)
            cur = ""
        while len(para) > chunk_chars * 2:      # parágrafo gigante (ex.: tabela): corta
            chunks.append(para[:chunk_chars * 2])
            para = para[chunk_chars * 2:]
        cur = f"{cur}\n{para}".strip()
    if cur:
        chunks.append(cur)
    return chunks


def select_chunks(chunks: list[str], keywords: list[str], top_k: int) -> list[str]:
    kws = [k.lower() for k in keywords if k]
    scored = []
    for i, c in enumerate(chunks):
        low = c.lower()
        score = sum(low.count(k) for k in kws)
        if score:
            scored.append((score, i))
    best = sorted(scored, reverse=True)[:top_k]
    return [chunks[i] for _, i in sorted(best, key=lambda x: x[1])]  # volta à ordem do texto


# ---------- esquema de resposta ----------
def value_schema(field: dict) -> dict:
    t = field["type"]
    if t == "string":
        return {"type": ["string", "null"]}
    if t == "integer":
        return {"type": ["integer", "null"]}
    if t == "boolean":
        return {"type": ["boolean", "null"]}
    if t == "enum":
        return {"enum": list(field["values"]) + [None]}
    if t == "list_enum":
        return {"type": "array", "items": {"enum": list(field["values"])}}
    if t == "list_string":
        return {"type": "array", "items": {"type": "string"}}
    raise ValueError(f"tipo desconhecido: {t}")


def answer_schema(field: dict) -> dict:
    return {
        "type": "object",
        "properties": {
            "value": value_schema(field),
            "evidence": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
            "confidence": {"enum": ["high", "medium", "low", None]},
        },
        "required": ["value", "evidence", "confidence"],
    }


ENUM_SCHEMA = {
    "type": "object",
    "properties": {
        "peptides": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "evidence": {"type": "array", "items": {"type": "string"}, "maxItems": 2}},
            "required": ["name", "evidence"]}},
        "truncated": {"type": "boolean"},
    },
    "required": ["peptides", "truncated"],
}


# ---------- conferência de evidência ----------
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def evidence_found(evidence: list[str], source: str) -> tuple[int, int]:
    src = _norm(source)
    ok = sum(1 for e in evidence if e and _norm(e) in src)
    return ok, len(evidence)


def value_in_text(value, source: str) -> bool:
    return re.sub(r"\s+", "", str(value)).lower() in re.sub(r"\s+", "", source).lower()


def is_empty(value) -> bool:
    return value is None or value == "" or value == []


def build_prompt(field: dict, context: str, peptide: str | None = None) -> str:
    instr = " ".join(field["instruction"].split())
    if peptide:
        instr = instr.replace("{peptide}", peptide)
    return f"QUESTION ({field['id']}): {instr}\n\nEXCERPTS:\n{context}\n"


def ask_field(client, rules_text: str, field: dict, chunks: list[str], full_text: str, top_k: int, peptide: str | None = None) -> dict:
    kws = list(field.get("keywords", [])) + ([peptide] if peptide else [])
    selected = select_chunks(chunks, kws, top_k) or chunks[:top_k]
    context = "\n---\n".join(selected)
    try:
        ans = client.chat_json(rules_text + SYSTEM_SUFFIX, build_prompt(field, context, peptide), answer_schema(field))
    except Exception as e:
        return {"value": None, "evidence": [], "confidence": None, "status": "llm_error", "error": str(e)[:200]}
    value, ev = ans.get("value"), [e for e in ans.get("evidence", []) if e]
    if is_empty(value):
        status = "not_reported"
    else:
        ok, total = evidence_found(ev, full_text)
        status = "ok" if ok else "evidence_not_found"
        if field["id"] == "peptide_sequence_aa" and not value_in_text(value, full_text):
            status = "value_not_in_text"
    return {"value": value, "evidence": ev, "locations": locate(ev, full_text), "confidence": ans.get("confidence"), "status": status}


# ---------- artigo inteiro ----------
def read_parsed_text(pdir: Path) -> str:
    parts = []
    for p in sorted((pdir / "parsed").glob("*.md")):
        parts.append(f"[FILE: {p.name}]\n" + p.read_text(encoding="utf-8"))
    return "\n\n".join(parts)


def extract_paper(pdir: Path, questions: dict, client, settings: dict, model_name: str, force: bool = False) -> Manifest:
    man = Manifest(pdir)
    out_path = pdir / "extracted.json"
    if man.stage_status("extract") == "ok" and out_path.exists() and not force:
        return man
    text = read_parsed_text(pdir)
    if not text.strip():
        man.set_stage("extract", "no_text")
        man.save()
        return man
    rcfg = settings["retrieval"]
    chunks = split_chunks(text, rcfg["chunk_chars"])
    top_k = rcfg["top_k"]
    rules_text = questions["general_rules"]

    paper = {f["id"]: ask_field(client, rules_text, f, chunks, text, top_k) for f in questions["paper_fields"]}

    enum_cfg = questions["peptide_enumeration"]
    sel = select_chunks(chunks, enum_cfg["keywords"], top_k + 2) or chunks[: top_k + 2]
    try:
        listed = client.chat_json(rules_text + SYSTEM_SUFFIX,
                                  f"QUESTION ({enum_cfg['id']}): {' '.join(enum_cfg['instruction'].split())}\n\nEXCERPTS:\n" + "\n---\n".join(sel),
                                  ENUM_SCHEMA)
    except Exception as e:
        listed = {"peptides": [], "truncated": False, "error": str(e)[:200]}

    table_seqs = sequences_from_tables(pdir / "parsed" / "tables")
    peptides, seen = [], set()
    for item in listed.get("peptides", []):
        name = (item.get("name") or "").strip()
        key = norm_name(name)
        if not name or key in seen:
            continue
        seen.add(key)
        fields = {}
        for f in questions["peptide_fields"]:
            if f.get("rule") == "table_sequence" and key in table_seqs:
                fields[f["id"]] = {"value": table_seqs[key], "evidence": [], "confidence": "high", "status": "rule_table"}
            else:
                fields[f["id"]] = ask_field(client, rules_text, f, chunks, text, top_k, peptide=name)
        peptides.append({"name": name, "fields": fields})

    result = {
        "schema_version": questions["schema_version"],
        "pipeline_version": __version__,
        "model": model_name,
        "doi": man.doi,
        "extracted_at": now(),
        "peptide_list_truncated": bool(listed.get("truncated")),
        "paper": paper,
        "peptides": peptides,
    }
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    man.add_file("extracted.json", "extracted", f"ollama:{model_name}")
    man.set_stage("extract", "ok", peptides=len(peptides))
    man.save()
    return man
