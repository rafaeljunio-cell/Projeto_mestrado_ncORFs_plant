"""Descobre onde está cada trecho de evidência: arquivo, página, seção ou tabela."""
from __future__ import annotations

import re

MARK = re.compile(r"^\[(FILE|PAGE|TABLE-WRAP|FIG|TABLE|SUPPLEMENT FILE|SUPPLEMENTARY)[:\]\s]")


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def build_index(text: str) -> tuple[str, list[tuple[int, str]]]:
    """Retorna o texto normalizado e a lista (posição inicial, local) de cada linha."""
    ctx: dict[str, str] = {}
    parts, marks, pos = [], [], 0
    for line in text.splitlines():
        s = line.strip()
        m = MARK.match(s)
        if m:
            kind = m.group(1)
            if kind == "FILE":
                ctx = {"file": s[1:-1].split(":", 1)[1].strip()}
            elif kind == "PAGE":
                ctx["page"] = "p. " + s[1:-1].split()[-1]
            else:
                ctx["block"] = s[:120]
        elif s.startswith("#"):
            ctx["section"] = s.lstrip("# ")[:80]
            ctx.pop("block", None)
        n = norm(s)
        if n:
            marks.append((pos, " | ".join(ctx[k] for k in ("file", "page", "section", "block") if k in ctx)))
            parts.append(n)
            pos += len(n) + 1
    return " ".join(parts), marks


def locate(evidence: list[str], text: str) -> list[str | None]:
    src, marks = build_index(text)
    out = []
    for e in evidence:
        i = src.find(norm(e)) if norm(e) else -1
        where = None
        if i >= 0:
            for start, label in marks:
                if start > i:
                    break
                where = label
        out.append(where)
    return out
