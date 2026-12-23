import json

from ncorf_pipeline import extract, parse, validate
from ncorf_pipeline.config import load_questions
from ncorf_pipeline.rules import is_amino_acid_sequence, sequences_from_tables
from test_parse import JATS

SETTINGS = {"retrieval": {"chunk_chars": 800, "top_k": 4}}


class FakeClient:
    """Faz de conta de modelo: devolve respostas fixas por campo."""

    def chat_json(self, system, user, schema):
        if "peptide_list" in user:
            return {"peptides": [{"name": "miPEP171b", "evidence": []}, {"name": "miPEP171b", "evidence": []}], "truncated": False}
        if "(kingdom)" in user:
            return {"value": "plant", "evidence": ["We study miPEP171b in Medicago truncatula."], "confidence": "high"}
        if "(organism_species)" in user:
            return {"value": "Medicago truncatula", "evidence": ["in Medicago truncatula"], "confidence": "high"}
        if "(study_design)" in user:
            return {"value": "experimental_validation", "evidence": ["frase inventada que não está no texto"], "confidence": "low"}
        if "(peptide_sequence_aa)" in user:
            return {"value": "MLLHRLSKFCKIERDIVYIS", "evidence": ["The peptide MLLHRLSKFCKIERDIVYIS was detected."], "confidence": "high"}
        if "(peptide_length_aa)" in user:
            return {"value": 18, "evidence": ["18 aa"], "confidence": "low"}   # errado de propósito
        if "(evidence_types)" in user:
            return {"value": [], "evidence": [], "confidence": "low"}
        return {"value": None, "evidence": [], "confidence": None}


def test_chunks_and_retrieval():
    chunks = extract.split_chunks("intro\n\nresultados com miPEP171b\n\n" + "x" * 3000, 500)
    assert all(len(c) <= 1100 for c in chunks)
    picked = extract.select_chunks(chunks, ["mipep171b"], 2)
    assert len(picked) == 1 and "miPEP171b" in picked[0]


def test_answer_schema_types():
    q = load_questions()
    for f in q["paper_fields"] + q["peptide_fields"]:
        s = extract.answer_schema(f)
        assert set(s["required"]) == {"value", "evidence", "confidence"}
        json.dumps(s)


def test_full_extraction_and_validation(tmp_path):
    (tmp_path / "fulltext.xml").write_bytes(JATS)
    m = parse.parse_paper(tmp_path)
    m.data["doi"] = "10.1/x"; m.save()
    q = load_questions()
    extract.extract_paper(tmp_path, q, FakeClient(), SETTINGS, "fake")
    res = json.loads((tmp_path / "extracted.json").read_text())
    assert len(res["peptides"]) == 1                      # duplicata removida
    assert res["paper"]["kingdom"]["status"] == "ok"
    assert res["paper"]["study_design"]["status"] == "evidence_not_found"
    seq = res["peptides"][0]["fields"]["peptide_sequence_aa"]
    assert seq["value"].startswith("MLLHRL") and seq["status"] in ("ok", "rule_table")
    validate.validate_paper(tmp_path)
    flags = json.loads((tmp_path / "extracted.json").read_text())["review_flags"]
    codes = {(f["field"], f["code"]) for f in flags}
    assert ("peptide_length_aa", "length_mismatch") in codes
    assert ("study_design", "evidence_not_found") in codes


def test_rules_table_sequence(tmp_path):
    (tmp_path / "t.csv").write_text("peptide_name,peptide_sequence_aa\nmiPEP858a,MGGIESLLF\nruim,XXX123\n")
    found = sequences_from_tables(tmp_path)
    assert found == {"mipep858a": "MGGIESLLF"}
    assert is_amino_acid_sequence("MLL*") and not is_amino_acid_sequence("MLLZ")
