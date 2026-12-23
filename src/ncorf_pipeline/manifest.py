"""manifest.json de cada pasta de artigo: de onde veio cada arquivo e o estado de cada etapa."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

STAGES = ("fetch", "parse", "extract", "validate")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class Manifest:
    def __init__(self, directory: Path, doi: str | None = None):
        self.dir = Path(directory)
        self.path = self.dir / "manifest.json"
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            self.data = {"doi": doi, "created_at": now(), "stages": {}, "files": []}
        if doi and not self.data.get("doi"):
            self.data["doi"] = doi

    @property
    def doi(self) -> str | None:
        return self.data.get("doi")

    def stage_status(self, stage: str) -> str | None:
        return self.data["stages"].get(stage, {}).get("status")

    def set_stage(self, stage: str, status: str, **info) -> None:
        self.data["stages"][stage] = {"status": status, "at": now(), **info}

    def add_file(self, rel_path: str, role: str, source: str) -> None:
        full = self.dir / rel_path
        entry = {
            "path": rel_path.replace("\\", "/"),
            "role": role,          # fulltext_xml | pdf | supplement | parsed | ...
            "source": source,      # europepmc | unpaywall | fetchpdf | ...
            "sha256": sha256_file(full),
            "bytes": full.stat().st_size,
            "added_at": now(),
        }
        self.data["files"] = [f for f in self.data["files"] if f["path"] != entry["path"]]
        self.data["files"].append(entry)

    def files(self, role: str) -> list[dict]:
        return [f for f in self.data["files"] if f["role"] == role]

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
