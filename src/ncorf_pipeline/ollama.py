"""Cliente do Ollama (modelo local e gratuito) com saída estruturada por JSON Schema."""
from __future__ import annotations

import json

import requests


class OllamaClient:
    def __init__(self, host: str, model: str, temperature: float = 0, num_ctx: int = 8192, timeout_s: int = 900):
        self.host = host.rstrip("/")
        self.model = model
        self.options = {"temperature": temperature, "num_ctx": num_ctx}
        self.timeout = timeout_s

    def chat_json(self, system: str, user: str, schema: dict) -> dict:
        body = {
            "model": self.model,
            "stream": False,
            "format": schema,      # o Ollama força a resposta a seguir este esquema
            "options": self.options,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        r = requests.post(f"{self.host}/api/chat", json=body, timeout=self.timeout)
        r.raise_for_status()
        return json.loads(r.json()["message"]["content"])
