"""Which of a key's models to offer for an agent, and which to suggest first.

Providers list everything a key can reach, including models that only draw or speak, and say little
about what each is for, so this goes by the model's name. It only shapes the list: any model name
can still be typed. Names are from the providers' documentation, read 2026-12-14.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.engine.llm import ModelInfo
from app.models.enums import LLMProvider

# Suggested for agents, best starting point first. Only fixed names of finished models: Google says
# a "-latest" name can move to a preview. Mistral's documentation names no clear choice, OpenRouter
# offers hundreds, and a service by address is unknown, so nothing is suggested for those.
RECOMMENDED: dict[LLMProvider, tuple[str, ...]] = {
    LLMProvider.GEMINI: ("gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash"),
    LLMProvider.GROQ: ("openai/gpt-oss-120b", "llama-3.3-70b-versatile"),
    LLMProvider.DEEPSEEK: ("deepseek-flash", "deepseek-v4-pro"),
}

# Whole words in a name that mean the model draws, speaks, listens, searches or checks, but does
# not work as an agent.
_OTHER_WORK = frozenset(
    "image tts audio embed embedding embeddings whisper transcribe orpheus "
    "guard safeguard moderation ocr rerank".split()
)
# The same for Google, whose names use words that mean something else elsewhere.
_GOOGLES_OTHER_WORK = frozenset(
    "live omni banana imagen veo lyria genie robotics antigravity computer research".split()
)
_PREVIEW = frozenset("preview exp experimental beta alpha".split())


@dataclass(frozen=True)
class ModelChoice:
    id: str
    name: str
    recommended: bool
    preview: bool  # may change or be busy without notice


def _words(model: str) -> set[str]:
    return set(re.split(r"[^a-z0-9]+", model.lower()))


def suits_agents(provider: LLMProvider, model: str) -> bool:
    words = _words(model)
    if words & _OTHER_WORK:
        return False
    return provider is not LLMProvider.GEMINI or not words & _GOOGLES_OTHER_WORK


def is_preview(model: str) -> bool:
    return bool(_words(model) & _PREVIEW)


def choices(provider: LLMProvider, models: Iterable[ModelInfo]) -> list[ModelChoice]:
    """The models to offer: recommended ones first, then the others, previews last."""
    order = {model: place for place, model in enumerate(RECOMMENDED.get(provider, ()))}
    found = [
        ModelChoice(model.id, model.name, model.id in order, is_preview(model.id))
        for model in models
        if suits_agents(provider, model.id)
    ]
    return sorted(found, key=lambda m: (order.get(m.id, len(order)), m.preview, m.id.lower()))
