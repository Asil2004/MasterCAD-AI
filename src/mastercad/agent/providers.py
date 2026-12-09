"""Swappable LLM providers. API keys come only from environment variables (or a local ``.env``)."""
from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

DEFAULT_GEMINI_MODEL = "gemini-4-neon"
RECOMMENDED_GEMINI_MODELS = ("gemini-4-neon", "gemini-4-hydrogen", "gemini-4-argon", "gemini-3.6-flash")
DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"


@dataclass
class Attachment:
    data: bytes
    mime_type: str  # image/png, image/jpeg, application/pdf

    @classmethod
    def from_file(cls, path: str | Path) -> Attachment:
        path = Path(path)
        mime = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
            ".pdf": "application/pdf",
        }.get(path.suffix.lower())
        if mime is None:
            raise ValueError(f"unsupported drawing format {path.suffix!r} (png, jpg, webp, pdf)")
        return cls(path.read_bytes(), mime)


class LLMProvider(ABC):
    name = "base"

    @abstractmethod
    def generate(self, prompt: str, attachments: list[Attachment] | None = None) -> str:
        """Return the model's text answer."""


def load_dotenv(path: str | Path = ".env") -> None:
    """Minimal ``.env`` reader (KEY=VALUE lines); existing environment variables win."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


def _key(*names: str) -> str:
    for n in names:
        if os.environ.get(n):
            return os.environ[n]
    raise RuntimeError(f"missing API key: set {' or '.join(names)} in your environment or .env file")


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, model: str | None = None) -> None:
        self.model = model or os.environ.get("MASTERCAD_GEMINI_MODEL", DEFAULT_GEMINI_MODEL)

    def generate(self, prompt: str, attachments: list[Attachment] | None = None) -> str:
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:  # pragma: no cover
            raise ImportError("pip install 'mastercad-ai[gemini]'") from exc
        client = genai.Client(api_key=_key("GEMINI_API_KEY", "GOOGLE_API_KEY"))
        parts = [types.Part.from_bytes(data=a.data, mime_type=a.mime_type) for a in attachments or []]
        resp = client.models.generate_content(
            model=self.model,
            contents=[*parts, prompt],
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        return resp.text or ""


class ClaudeProvider(LLMProvider):
    name = "claude"

    def __init__(self, model: str | None = None) -> None:
        self.model = model or os.environ.get("MASTERCAD_CLAUDE_MODEL", DEFAULT_CLAUDE_MODEL)

    def generate(self, prompt: str, attachments: list[Attachment] | None = None) -> str:
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover
            raise ImportError("pip install 'mastercad-ai[claude]'") from exc
        import base64

        client = anthropic.Anthropic(api_key=_key("ANTHROPIC_API_KEY"))
        content: list[dict] = []
        for a in attachments or []:
            kind = "document" if a.mime_type == "application/pdf" else "image"
            content.append({"type": kind, "source": {"type": "base64", "media_type": a.mime_type,
                                                     "data": base64.b64encode(a.data).decode()}})
        content.append({"type": "text", "text": prompt})
        msg = client.messages.create(model=self.model, max_tokens=8000,
                                     messages=[{"role": "user", "content": content}])
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def _is_file(text: str) -> bool:
    try:
        return Path(text).is_file()
    except (OSError, ValueError):  # e.g. "File name too long" on Linux
        return False


class MockProvider(LLMProvider):
    """Offline provider for tests and demos: returns queued answers (or one fixed answer)."""

    name = "mock"

    def __init__(self, responses: list[str] | str | dict | None = None) -> None:
        if responses is None:
            responses = os.environ.get("MASTERCAD_MOCK_RESPONSE", "")
            if responses and not responses.lstrip().startswith(("{", "[")) and _is_file(responses):
                responses = Path(responses).read_text(encoding="utf-8")
        if isinstance(responses, dict):
            responses = json.dumps(responses)
        self.responses = [responses] if isinstance(responses, str) else list(responses)
        self.calls: list[tuple[str, int]] = []

    def generate(self, prompt: str, attachments: list[Attachment] | None = None) -> str:
        self.calls.append((prompt, len(attachments or [])))
        if not self.responses or not self.responses[0]:
            raise RuntimeError("MockProvider has no response configured (set MASTERCAD_MOCK_RESPONSE)")
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


PROVIDERS = {"gemini": GeminiProvider, "claude": ClaudeProvider, "mock": MockProvider}


def get_provider(name: str | None = None, model: str | None = None) -> LLMProvider:
    load_dotenv()
    name = (name or os.environ.get("MASTERCAD_LLM_PROVIDER") or "gemini").lower()
    if name not in PROVIDERS:
        raise ValueError(f"unknown LLM provider {name!r}; choose from {sorted(PROVIDERS)}")
    if name == "mock":
        return MockProvider()
    return PROVIDERS[name](model=model)
