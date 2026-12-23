"""Leitura de configurações e variáveis de ambiente."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def load_env(path: Path | None = None) -> None:
    """Carrega um .env simples (CHAVE=valor) sem depender de pacotes extras."""
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_settings(path: Path | None = None) -> dict:
    load_env()
    s = load_yaml(path or ROOT / "config" / "settings.yaml")
    s["data_dir"] = Path(os.environ.get("DATA_DIR") or s["data_dir"])
    if not s["data_dir"].is_absolute():
        s["data_dir"] = ROOT / s["data_dir"]
    s["llm"]["host"] = os.environ.get("OLLAMA_HOST", s["llm"]["host"])
    s["llm"]["model"] = os.environ.get("OLLAMA_MODEL", s["llm"]["model"])
    s["contact_email"] = os.environ.get("CONTACT_EMAIL", "")
    return s


def load_questions(path: Path | None = None) -> dict:
    return load_yaml(path or ROOT / "config" / "questions.yml")


def load_search_plan(path: Path | None = None) -> dict:
    return load_yaml(path or ROOT / "config" / "search_plan.yaml")
