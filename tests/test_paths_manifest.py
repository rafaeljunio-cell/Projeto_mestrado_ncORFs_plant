from ncorf_pipeline.manifest import Manifest
from ncorf_pipeline.paths import doi_to_slug, normalize_doi
import pytest


def test_normalize_and_slug():
    assert normalize_doi("https://doi.org/10.1038/Nature14346") == "10.1038/nature14346"
    assert normalize_doi("doi: 10.1002/ppp3.10501.") == "10.1002/ppp3.10501"
    assert doi_to_slug("10.1002/PPP3.10501") == "10.1002_ppp3.10501"
    assert "/" not in doi_to_slug("10.1016/s0092-8674(00)81717-1")
    with pytest.raises(ValueError):
        normalize_doi("não é doi")


def test_manifest_roundtrip(tmp_path):
    (tmp_path / "a.txt").write_text("oi")
    m = Manifest(tmp_path, "10.1/x")
    m.add_file("a.txt", "pdf", "teste")
    m.set_stage("fetch", "ok")
    m.save()
    m2 = Manifest(tmp_path)
    assert m2.doi == "10.1/x" and m2.stage_status("fetch") == "ok"
    assert m2.files("pdf")[0]["sha256"]
