"""Which models people are offered, and in what order."""

import pytest

from app.engine.llm import ModelInfo
from app.engine.model_catalog import RECOMMENDED, ModelChoice, choices, is_preview, suits_agents
from app.models.enums import LLMProvider

GEMINI = LLMProvider.GEMINI


@pytest.mark.parametrize(
    "model",
    [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-3-flash-preview",
        "gemini-4-carbon",
        "gemma-4-31b-it",
        "gemini-flash-latest",
    ],
)
def test_models_that_write_text_are_offered(model: str) -> None:
    assert suits_agents(GEMINI, model)


@pytest.mark.parametrize(
    "model",
    [
        "gemini-3.1-flash-image",
        "gemini-3.1-flash-tts-preview",
        "gemini-2.5-flash-preview-tts",
        "gemini-nano-banana-3",
        "nano-banana-pro-preview",
        "gemini-embedding-001",
        "gemini-3.5-transcribe",
        "gemini-3.8-live",
        "gemini-2.5-flash-native-audio-preview-12-2025",
        "gemini-omni-1.2-flash",
        "genie-4",
        "lyria-3-pro-preview",
        "veo-3.1-generate-preview",
        "imagen-4.0-generate-001",
        "gemini-robotics-er-2-preview",
        "gemini-2.5-computer-use-preview-10-2025",
        "deep-research-max-preview-04-2026",
        "antigravity-preview-09-2026",
    ],
)
def test_googles_models_for_other_work_are_left_out(model: str) -> None:
    assert not suits_agents(GEMINI, model)


@pytest.mark.parametrize(
    "model",
    [
        "whisper-large-v3",
        "canopylabs/orpheus-v1-english",
        "meta-llama/llama-prompt-guard-2-86m",
        "openai/gpt-oss-safeguard-20b",
        "mistral-embed",
        "mistral-ocr-latest",
        "mistral-moderation-latest",
    ],
)
def test_other_services_models_for_other_work_are_left_out(model: str) -> None:
    assert not suits_agents(LLMProvider.GROQ, model)


def test_googles_words_mean_nothing_special_elsewhere() -> None:
    """An "omni" model of another company answers text like any other."""
    assert suits_agents(LLMProvider.OPENROUTER, "some/omni-live-70b")


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("gemini-3-flash-preview", True),
        ("gemini-2.0-flash-exp", True),
        ("grok-4-beta", True),
        ("gemini-3.8-flash", False),
        ("openai/gpt-5-expert", False),  # "exp" only as a whole word
    ],
)
def test_previews_are_marked(model: str, expected: bool) -> None:
    assert is_preview(model) is expected


def test_recommended_first_then_steady_then_previews() -> None:
    listed = [
        ModelInfo("gemini-3-flash-preview", "Gemini 3 Flash Preview"),
        ModelInfo("gemini-3.6-flash", "Gemini 3.6 Flash"),
        ModelInfo("gemma-4-31b-it", "Gemma 4"),
        ModelInfo("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite"),
        ModelInfo("gemini-3.1-flash-image", "Nano Banana 2"),
    ]
    assert choices(GEMINI, listed) == [
        ModelChoice("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite", True, False),
        ModelChoice("gemini-3.6-flash", "Gemini 3.6 Flash", True, False),
        ModelChoice("gemma-4-31b-it", "Gemma 4", False, False),
        ModelChoice("gemini-3-flash-preview", "Gemini 3 Flash Preview", False, True),
    ]


def test_nothing_is_recommended_that_the_key_cannot_use() -> None:
    found = choices(GEMINI, [ModelInfo("gemini-9-new", "New")])
    assert [(m.id, m.recommended) for m in found] == [("gemini-9-new", False)]


def test_nothing_is_recommended_for_a_service_we_do_not_know() -> None:
    assert LLMProvider.CUSTOM not in RECOMMENDED
    found = choices(LLMProvider.CUSTOM, [ModelInfo("gemini-3.5-flash-lite", "x")])
    assert not found[0].recommended


def test_every_recommendation_is_one_we_would_offer_and_none_is_a_preview() -> None:
    for provider, models in RECOMMENDED.items():
        for model in models:
            assert suits_agents(provider, model) and not is_preview(model)
            # "-latest" names can move to a preview without warning (Google's documentation).
            assert not model.endswith("-latest")
