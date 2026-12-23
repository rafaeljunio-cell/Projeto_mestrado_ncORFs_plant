"""Linha de comando: um comando por etapa. Todas as etapas são retomáveis."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import discover, evaluate, export, extract, fetch, parse, reference, validate
from .config import ROOT, load_questions, load_search_plan, load_settings
from .manifest import Manifest
from .ollama import OllamaClient
from .paths import normalize_doi, paper_dir


def _dois(args, data_dir: Path) -> list[str]:
    if args.doi:
        return [normalize_doi(d) for d in args.doi]
    rows = discover.read_candidates(data_dir / "candidates.csv")
    dois = [d for d, r in rows.items() if r.get("decision", "").lower() != "exclude"]
    return dois[: args.limit] if args.limit else dois


def _snowball_seeds(plan: dict) -> list[str]:
    seeds = [normalize_doi(d) for d in plan.get("seeds", {}).get("extra_dois", [])]
    gold = ROOT / plan.get("seeds", {}).get("gold_file", "")
    if gold.is_file():
        seeds += evaluate.gold_dois(gold)
    return sorted(set(seeds))


def cmd_discover(args, s):
    plan = load_search_plan()
    rows = discover.run_plan(plan, s["data_dir"], s["contact_email"])
    print(f"{len(rows)} candidatos em {s['data_dir'] / 'candidates.csv'}")


def cmd_snowball(args, s):
    plan = load_search_plan()
    seeds = _snowball_seeds(plan)
    if not seeds:
        sys.exit("Nenhuma semente. Coloque a planilha de validados em data/gold/ ou preencha seeds.extra_dois.")
    found = discover.snowball(seeds, args.max_per_seed, s["contact_email"])
    path = s["data_dir"] / "candidates.csv"
    rows = discover.merge_candidates(discover.read_candidates(path), found)
    discover.write_candidates(path, rows)
    discover.log_search(s["data_dir"] / "search_log.csv", "snowball", "openalex", f"{len(seeds)} sementes", len(found), len(found))
    print(f"{len(seeds)} sementes, {len(found)} registros, {len(rows)} candidatos no total")


def cmd_fetch(args, s):
    rows = discover.read_candidates(s["data_dir"] / "candidates.csv")
    for doi in _dois(args, s["data_dir"]):
        man = fetch.fetch_paper(doi, s["data_dir"], s["contact_email"], rows.get(doi, {}).get("pmcid", ""),
                                s["fetch"]["use_fetchpdf"], args.force)
        print(f"{doi}: {man.stage_status('fetch')}")
    print(f"Fila para download manual: {fetch.write_manual_queue(s['data_dir'])}")


def cmd_parse(args, s):
    for doi in _dois(args, s["data_dir"]):
        pdir = paper_dir(s["data_dir"], doi)
        if Manifest(pdir).stage_status("fetch") == "ok":
            print(f"{doi}: {parse.parse_paper(pdir, s['parse']['pdf_engine'], args.force).stage_status('parse')}")


def cmd_extract(args, s):
    q = load_questions()
    llm = s["llm"]
    client = OllamaClient(llm["host"], llm["model"], llm["temperature"], llm["num_ctx"], llm["timeout_s"])
    for doi in _dois(args, s["data_dir"]):
        pdir = paper_dir(s["data_dir"], doi)
        if Manifest(pdir).stage_status("parse") == "ok":
            m = extract.extract_paper(pdir, q, client, s, llm["model"], args.force)
            print(f"{doi}: {m.stage_status('extract')}")


def cmd_validate(args, s):
    mirbase = reference.load_mirbase(s["data_dir"] / "ref" / "hairpin.fa")
    if not mirbase:
        print("Aviso: sem data/ref/hairpin.fa, o miRBase não será conferido.")
    for doi in _dois(args, s["data_dir"]):
        m = validate.validate_paper(paper_dir(s["data_dir"], doi),
                                    lambda n: reference.species_exists(n, s["contact_email"]), mirbase)
        print(f"{doi}: {m.stage_status('validate')}")


def cmd_evaluate(args, s):
    gold = evaluate.load_gold(Path(args.gold))
    ex = evaluate.load_extracted(s["data_dir"], sorted(gold["doi"].unique()))
    print(json.dumps(evaluate.evaluate(gold, ex), ensure_ascii=False, indent=2))


def cmd_export(args, s):
    csv_path, json_path, n = export.export_all(s["data_dir"])
    print(f"{n} peptídeos: {csv_path} e {json_path}")


def cmd_status(args, s):
    counts: dict[str, dict[str, int]] = {}
    for p in sorted((s["data_dir"] / "papers").glob("*/manifest.json")):
        for stage, info in json.loads(p.read_text(encoding="utf-8")).get("stages", {}).items():
            counts.setdefault(stage, {}).setdefault(info["status"], 0)
            counts[stage][info["status"]] += 1
    print(json.dumps(counts, indent=2, ensure_ascii=False) if counts else "Nenhum artigo processado ainda.")


def cmd_run(args, s):
    for fn in (cmd_fetch, cmd_parse, cmd_extract, cmd_validate, cmd_export):
        fn(args, s)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="ncorf", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, doi=True):
        p = sub.add_parser(name, help=help_)
        p.set_defaults(fn=fn)
        if doi:
            p.add_argument("--doi", nargs="*", help="processa só estes DOIs")
            p.add_argument("--limit", type=int, help="processa no máximo N artigos")
            p.add_argument("--force", action="store_true", help="refaz mesmo se já estiver pronto")
        return p

    add("discover", cmd_discover, "roda o plano de busca (config/search_plan.yaml)", doi=False)
    add("snowball", cmd_snowball, "busca por referências e citações das sementes", doi=False).add_argument("--max-per-seed", type=int, default=200)
    add("fetch", cmd_fetch, "baixa texto completo e suplementos (acesso aberto)")
    add("parse", cmd_parse, "converte XML/PDF/tabelas em texto")
    add("extract", cmd_extract, "extrai os campos com o modelo local (Ollama)")
    add("validate", cmd_validate, "valida sequências, espécie e consistência")
    add("export", cmd_export, "gera exports/peptides.csv e .json", doi=False)
    add("run", cmd_run, "fetch, parse, extract, validate e export em sequência")
    add("status", cmd_status, "mostra o estado de cada etapa", doi=False)
    ev = add("evaluate", cmd_evaluate, "compara com a planilha de validados", doi=False)
    ev.add_argument("--gold", required=True, help="planilha de validados (.xlsx)")

    args = ap.parse_args(argv)
    args.fn(args, load_settings())


if __name__ == "__main__":
    main()
