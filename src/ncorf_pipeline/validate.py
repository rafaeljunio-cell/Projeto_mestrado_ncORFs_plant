"""Validação automática do que a IA extraiu. Não prova que está certo; acha o que está errado."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .manifest import Manifest
from .reference import mirna_known
from .rules import clean_sequence, is_amino_acid_sequence

BINOMIAL = re.compile(r"^[A-Z][a-z]+ [a-z][a-z-]+(?: .*)?$")


def _val(d: dict, key: str):
    return (d.get(key) or {}).get("value")


def validate_result(res: dict, species_check=None, mirbase: dict | None = None) -> list[dict]:
    issues: list[dict] = []

    def add(scope: str, field: str, code: str, msg: str):
        issues.append({"scope": scope, "field": field, "code": code, "message": msg})

    paper = res.get("paper", {})
    sp = _val(paper, "organism_species")
    if sp:
        for name in str(sp).split(";"):
            if not BINOMIAL.match(name.strip()):
                add("paper", "organism_species", "species_format", f"Não parece 'Gênero espécie': {name.strip()!r}")
            elif species_check:
                found = species_check(name.strip())
                if found is False:
                    add("paper", "organism_species", "species_not_in_ncbi", f"Não achada no NCBI: {name.strip()!r}")
                elif found is None:
                    add("paper", "organism_species", "species_unchecked", "Não foi possível consultar o NCBI")
    if _val(paper, "kingdom") not in ("plant", "fungus"):
        add("paper", "kingdom", "out_of_scope", "Reino fora de planta/fungo ou não informado")
    for fid, a in paper.items():
        if a.get("status") in ("evidence_not_found", "llm_error", "value_not_in_text"):
            add("paper", fid, a["status"], "Revisar à mão")

    paper_types = set(_val(paper, "evidence_types") or [])
    for p in res.get("peptides", []):
        f, name = p["fields"], p["name"]
        seq = _val(f, "peptide_sequence_aa")
        host = _val(f, "host_transcript")
        if mirbase and sp and host and _val(f, "ncorf_class") == "miPEP":
            results = [mirna_known(str(host), s.strip(), mirbase) for s in str(sp).split(";")]
            if False in results and True not in results:
                add(name, "host_transcript", "mirna_not_in_mirbase", f"{host!r} não está no miRBase para {sp}")
        if seq:
            if not is_amino_acid_sequence(seq):
                add(name, "peptide_sequence_aa", "invalid_sequence", "Caracteres fora dos 20 aminoácidos ou tamanho fora de 2 a 250")
            length = _val(f, "peptide_length_aa")
            if length and len(clean_sequence(seq)) != int(length):
                add(name, "peptide_length_aa", "length_mismatch", f"Sequência tem {len(clean_sequence(seq))} aa, mas o campo diz {length}")
        else:
            add(name, "peptide_sequence_aa", "missing_sequence", "Sem sequência")
        if _val(f, "validated_experimentally") and paper_types and paper_types <= {"computational_prediction"}:
            add(name, "validated_experimentally", "inconsistent", "Marcado como validado, mas o artigo só tem predição")
        for fid, a in f.items():
            if a.get("status") in ("evidence_not_found", "llm_error", "value_not_in_text"):
                add(name, fid, a["status"], "Revisar à mão")
    return issues


def validate_paper(pdir: Path, species_check=None, mirbase: dict | None = None) -> Manifest:
    man = Manifest(pdir)
    path = pdir / "extracted.json"
    if not path.exists():
        return man
    res = json.loads(path.read_text(encoding="utf-8"))
    issues = validate_result(res, species_check, mirbase)
    res["review_flags"] = issues
    path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    man.set_stage("validate", "ok", issues=len(issues))
    man.save()
    return man
