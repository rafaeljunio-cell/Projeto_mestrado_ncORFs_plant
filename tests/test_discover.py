from ncorf_pipeline import discover, http


def test_europepmc_paging_and_merge(monkeypatch):
    pages = [
        {"hitCount": 3, "nextCursorMark": "c2", "resultList": {"result": [
            {"doi": "10.1038/NATURE14346", "title": "A", "pubYear": "2015", "isOpenAccess": "Y", "pmcid": "PMC1", "pubType": "research-article"},
            {"doi": None, "title": "sem doi"}]}},
        {"hitCount": 3, "nextCursorMark": "c2", "resultList": {"result": [
            {"doi": "10.1111/nph.13991", "title": "B", "pubYear": "2016", "isOpenAccess": "N"}]}},
    ]
    calls = []

    def fake(url, params=None, **kw):
        calls.append(params["cursorMark"])
        return pages[len(calls) - 1]

    monkeypatch.setattr(http, "get_json", fake)
    recs, total = discover.europepmc_search("miPEP", 10, True, 2010, "search:x")
    assert total == 3 and [r["doi"] for r in recs] == ["10.1038/nature14346", "10.1111/nph.13991"]
    rows = discover.merge_candidates({}, recs, today="2026-12-22")
    rows = discover.merge_candidates(rows, [{**recs[0], "found_by": "search:y"}])
    assert rows["10.1038/nature14346"]["found_by"] == "search:x;search:y"
    assert rows["10.1038/nature14346"]["first_seen"] == "2026-12-22"


def test_candidates_csv_roundtrip(tmp_path):
    rows = discover.merge_candidates({}, [{"doi": "10.1/a", "title": "T", "year": "2020", "is_oa": True, "pmcid": "", "type": "", "found_by": "s"}])
    discover.write_candidates(tmp_path / "c.csv", rows)
    assert discover.read_candidates(tmp_path / "c.csv")["10.1/a"]["title"] == "T"
