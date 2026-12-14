"""Bring-your-own-AI: any OpenAI-compatible endpoint, or none.

Config names the env var holding the key; the key itself never lives
in a file in this repo. No key = deterministic mode, fully working.
"""
from __future__ import annotations
import json, os, urllib.request
from dataclasses import dataclass

@dataclass
class Provider:
    base_url: str = "https://api.openai.com/v1"
    model: str = ""
    api_key_env: str = "EA_API_KEY"
    wire_api: str = "chat"  # chat | responses

    @property
    def api_key(self) -> str | None:
        return os.environ.get(self.api_key_env) or None

    @property
    def enabled(self) -> bool:
        return bool(self.model and self.api_key)

    def complete(self, prompt: str, timeout: int = 60) -> str:
        """Judgement only: summarise, draft, explain. Never arithmetic."""
        if not self.enabled:
            raise RuntimeError("no provider configured: deterministic mode")
        path = "/responses" if self.wire_api == "responses" else "/chat/completions"
        body = ({"model": self.model, "input": prompt} if self.wire_api == "responses"
                else {"model": self.model,
                      "messages": [{"role": "user", "content": prompt}]})
        req = urllib.request.Request(
            self.base_url.rstrip("/") + path,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
        if self.wire_api == "responses":
            return data.get("output_text", "")
        return data["choices"][0]["message"]["content"]

PRESETS = {  # base_url examples; user supplies model + key
    "openai": "https://api.openai.com/v1",
    "xai": "https://api.x.ai/v1",
    "meta": "https://api.meta.ai/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://localhost:11434/v1",
    "lmstudio": "http://localhost:1234/v1",
}
