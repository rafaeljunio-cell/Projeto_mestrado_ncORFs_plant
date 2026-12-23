import json

import pandas as pd

from ncorf_pipeline import evaluate, export
from ncorf_pipeline.config import load_questions
from ncorf_pipeline.paths import doi_to_slug


def make_gold(path):
    pd.DataFrame({
        "Ano": [2015, None, 2016], "Artigo ": ["P1", None, "P2"],
        "doi": ["https://doi.org/10.1038/nature14346", None, "10.1111/nph.13991"],
        "Planta/foco": ["Medicago truncatula", None, "Glycine max"],
        "miPEP": ["miPEP171b", "miPEP169d", "miPEP172c"],
        "Seq": ["MLLHRLSKFCKIERDIVYIS", "MVKESFMERLKVR", "MWVLCLFCWPTYTHGS"],
    }).to_excel(path, index=False)


def write_extracted(data_dir, doi, peps, species):
    d = data_dir / "papers" / doi_to_slug(doi)
    d.mkdir(parents=True)
    f = lambda v: {"value": v, "evidence": [], "confidence": "high", "status": "ok"}
    res = {"schema_version": "0.1.0", "pipeline_version": "0", "model": "fake", "doi": doi, "extracted_at": "",
           "paper": {"organism_species": f(species)},
           "peptides": [{"name": n, "fields": {"peptide_sequence_aa": f(s)}} for n, s in peps]}
    (d / "extracted.json").write_text(json.dumps(res))


def test_load_gold_and_evaluate(tmp_path):
    make_gold(tmp_path / "gold.xlsx")
    gold = evaluate.load_gold(tmp_path / "gold.xlsx")
    assert list(gold["doi"].unique()) == ["10.1038/nature14346", "10.1111/nph.13991"]
    assert len(gold) == 3                                     # DOI em branco herdou da linha de cima
    write_extracted(tmp_path, "10.1038/nature14346", [("miPEP171b", "MLLHRLSKFCKIERDIVYIS"), ("miPEP169d", "WRONG")], "Medicago truncatula")
    ex = evaluate.load_extracted(tmp_path, list(gold["doi"].unique()))
    r = evaluate.evaluate(gold, ex)
    assert r["gold_peptides"] == 2 and r["peptide_recall"] == 1.0
    assert r["sequence_exact_match"] == "1/2" and r["species_match"] == "2/2"


def test_export(tmp_path):
    write_extracted(tmp_path, "10.1038/nature14346", [("miPEP171b", "MLLHRL")], "Medicago truncatula")
    csv_path, json_path, n = export.export_all(tmp_path, load_questions())
    assert n == 1
    assert "miPEP171b" in csv_path.read_text(encoding="utf-8-sig")
    assert json.loads(json_path.read_text())[0]["doi"] == "10.1038/nature14346"
