import io
import zipfile

from ncorf_pipeline import fetch, parse

JATS = b"""<?xml version="1.0"?>
<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta>
<title-group><article-title>miPEP171b regulates roots</article-title></title-group>
<abstract><p>We study miPEP171b in Medicago truncatula.</p></abstract></article-meta></front>
<body><sec><title>Results</title><p>The peptide MLLHRLSKFCKIERDIVYIS was detected.</p>
<table-wrap><label>Table 1</label><caption><p>Peptides</p></caption>
<table><tr><th>Name</th><th>Sequence</th></tr><tr><td>miPEP171b</td><td>MLLHRLSKFCKIERDIVYIS</td></tr></table></table-wrap>
</sec></body></article>"""


def test_jats_to_markdown():
    md = parse.jats_to_markdown(JATS)
    assert "# miPEP171b regulates roots" in md
    assert "## Results" in md
    assert "miPEP171b\tMLLHRLSKFCKIERDIVYIS" in md


def test_parse_paper_with_supplement_table(tmp_path):
    (tmp_path / "fulltext.xml").write_bytes(JATS)
    (tmp_path / "supplementary").mkdir()
    (tmp_path / "supplementary" / "S1.csv").write_text("peptide_name,peptide_sequence_aa\nmiPEP858a,MGGIESLLF\n")
    man = parse.parse_paper(tmp_path)
    assert man.stage_status("parse") == "ok"
    assert (tmp_path / "parsed" / "fulltext.md").exists()
    assert list((tmp_path / "parsed" / "tables").glob("*.csv"))
    assert any("supp_01" in f["path"] for f in man.files("parsed"))


def test_safe_extract_blocks_zip_slip(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("ok.txt", "a")
        z.writestr("../evil.txt", "b")
    out = fetch.safe_extract(buf.getvalue(), tmp_path / "dest")
    assert [p.name for p in out] == ["ok.txt"]
    assert not (tmp_path / "evil.txt").exists()
