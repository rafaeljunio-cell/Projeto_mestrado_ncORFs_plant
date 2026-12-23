import json

from docx import Document

from ncorf_pipeline import export, fetch, parse, reference, validate
from ncorf_pipeline.locate import locate
from ncorf_pipeline.manifest import Manifest


def test_locate_page_and_section():
    text = "[FILE: fulltext.md]\n[PAGE 3]\n## Results\nThe peptide increases root growth."
    assert locate(["increases root growth", "absent"], text) == ["fulltext.md | p. 3 | Results", None]


def test_json_keeps_evidence_and_hides_unverified(tmp_path):
    d = tmp_path / "papers" / "x"
    d.mkdir(parents=True)
    a = {"value": "MLK", "status": "evidence_not_found", "evidence": ["q"], "confidence": "low"}
    res = {"doi": "10.1000/x", "schema_version": "1", "model": "m", "paper": {},
           "peptides": [{"name": "p", "fields": {"peptide_sequence_aa": a}}]}
    (d / "extracted.json").write_text(json.dumps(res))
    _, js, n = export.export_all(tmp_path)
    f = json.loads(js.read_text(encoding="utf-8"))[0]["peptides"][0]["fields"]["peptide_sequence_aa"]
    assert n == 1 and f["value"] is None and f["unverified_value"] == "MLK" and f["evidence"] == ["q"]


def test_manual_pdf_is_accepted(tmp_path):
    fetch.paper_dir(tmp_path, "10.1000/x").mkdir(parents=True)
    (fetch.paper_dir(tmp_path, "10.1000/x") / "paper.pdf").write_bytes(b"%PDF-1.4")
    assert fetch.fetch_paper("10.1000/x", tmp_path).stage_status("fetch") == "ok"


def test_docx_table(tmp_path):
    doc = Document()
    t = doc.add_table(rows=2, cols=2)
    for r, vals in enumerate([("name", "peptide sequence"), ("miPEP1", "MLKV")]):
        for c, v in enumerate(vals):
            t.cell(r, c).text = v
    doc.save(tmp_path / "s.docx")
    assert "MLKV" in parse.docx_to_text(tmp_path / "s.docx", tmp_path / "tables")
    assert list((tmp_path / "tables").glob("*.csv"))


def test_mirbase_and_species(tmp_path):
    fa = tmp_path / "hairpin.fa"
    fa.write_text(">ath-MIR171b MI0000989 Arabidopsis thaliana miR171b stem-loop\nAAAA\n")
    mb = reference.load_mirbase(fa)
    assert reference.mirna_known("pri-miR171b", "Arabidopsis thaliana", mb) is True
    assert reference.mirna_known("MIR999", "Arabidopsis thaliana", mb) is False
    res = {"paper": {"organism_species": {"value": "Planta falsa"}, "kingdom": {"value": "plant"}}, "peptides": []}
    assert [i["code"] for i in validate.validate_result(res, lambda n: False)] == ["species_not_in_ncbi"]
