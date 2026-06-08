"""Model Card Registry — per-model metadata for auto-configuration and validation.

Ported from InkOS packages/core/src/llm/providers/lookup.ts + service-presets.ts

Each model card contains:
- maxOutput: maximum output tokens (for budget allocation)
- contextWindow: total context window size
- temperature: server-side hard constraint (if set, must match exactly)
- temperatureRange: allowed temperature bounds
- capabilities: text, reasoning, image_input, tools
- status: active, deprecated, disabled
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ModelCard:
    """Metadata for a specific model."""
    id: str
    max_output: int = 8192
    context_window: int = 128_000
    temperature: float | None = None  # Server-side hard constraint
    temperature_range: tuple[float, float] = (0.0, 2.0)
    capabilities: tuple[str, ...] = ("text",)
    status: str = "active"  # active, deprecated, disabled
    display_name: str = ""
    provider: str = ""

    @property
    def display_label(self) -> str:
        return self.display_name or self.id


@dataclass(frozen=True)
class ProviderPreset:
    """Preset configuration for a provider."""
    id: str
    label: str
    base_url: str
    api_format: str = "openai"  # openai, anthropic
    temperature_range: tuple[float, float] = (0.0, 2.0)
    default_temperature: float = 0.8
    writing_temperature: float = 0.8
    temperature_hint: str = ""
    requires_api_key: bool = True


# -- Provider Presets --

PROVIDER_PRESETS: dict[str, ProviderPreset] = {
    "openai": ProviderPreset(
        id="openai", label="OpenAI", base_url="https://api.openai.com/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7,
        writing_temperature=0.8, temperature_hint="创意写作推荐 0.8-1.0",
    ),
    "anthropic": ProviderPreset(
        id="anthropic", label="Anthropic", base_url="https://api.anthropic.com/v1",
        api_format="anthropic", temperature_range=(0.0, 1.0), default_temperature=0.7,
        writing_temperature=0.8, temperature_hint="Claude 推荐 0.7-1.0",
    ),
    "deepseek": ProviderPreset(
        id="deepseek", label="DeepSeek", base_url="https://api.deepseek.com/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7,
        writing_temperature=1.3, temperature_hint="创意写作推荐 1.3-1.5",
    ),
    "moonshot": ProviderPreset(
        id="moonshot", label="Moonshot (Kimi)", base_url="https://api.moonshot.cn/v1",
        temperature_range=(0.0, 1.0), default_temperature=0.7,
        writing_temperature=0.8,
    ),
    "zhipu": ProviderPreset(
        id="zhipu", label="智谱 (GLM)", base_url="https://open.bigmodel.cn/api/paas/v4",
        temperature_range=(0.0, 1.0), default_temperature=0.7,
        writing_temperature=0.8,
    ),
    "bailian": ProviderPreset(
        id="bailian", label="百炼 (通义千问)", base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7,
        writing_temperature=0.8,
    ),
    "minimax": ProviderPreset(
        id="minimax", label="MiniMax", base_url="https://api.minimax.chat/v1",
        temperature_range=(0.0, 1.0), default_temperature=0.7,
        writing_temperature=0.8,
    ),
    "siliconflow": ProviderPreset(
        id="siliconflow", label="SiliconFlow", base_url="https://api.siliconflow.cn/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7,
        writing_temperature=0.8,
    ),
    "openrouter": ProviderPreset(
        id="openrouter", label="OpenRouter", base_url="https://openrouter.ai/api/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7,
        writing_temperature=0.8,
    ),
    "ollama": ProviderPreset(
        id="ollama", label="Ollama (本地)", base_url="http://localhost:11434/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7,
        writing_temperature=0.8, requires_api_key=False,
    ),
    "google": ProviderPreset(
        id="google", label="Google Gemini", base_url="https://generativelanguage.googleapis.com/v1beta",
        api_format="gemini", temperature_range=(0.0, 2.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "mistral": ProviderPreset(
        id="mistral", label="Mistral", base_url="https://api.mistral.ai/v1",
        temperature_range=(0.0, 1.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "groq": ProviderPreset(
        id="groq", label="Groq", base_url="https://api.groq.com/openai/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "together": ProviderPreset(
        id="together", label="Together AI", base_url="https://api.together.xyz/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "fireworks": ProviderPreset(
        id="fireworks", label="Fireworks AI", base_url="https://api.fireworks.ai/inference/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "baidu": ProviderPreset(
        id="baidu", label="百度文心", base_url="https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop",
        temperature_range=(0.0, 1.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "spark": ProviderPreset(
        id="spark", label="讯飞星火", base_url="https://spark-api-open.xf-yun.com/v1",
        temperature_range=(0.0, 1.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "tongyi": ProviderPreset(
        id="tongyi", label="阿里通义", base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "azure": ProviderPreset(
        id="azure", label="Azure OpenAI", base_url="https://YOUR_RESOURCE.openai.azure.com",
        temperature_range=(0.0, 2.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "ppio": ProviderPreset(
        id="ppio", label="PPIO", base_url="https://api.ppinfra.com/v3/openai",
        temperature_range=(0.0, 2.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "cohere": ProviderPreset(
        id="cohere", label="Cohere", base_url="https://api.cohere.com/v2",
        temperature_range=(0.0, 1.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "replicate": ProviderPreset(
        id="replicate", label="Replicate", base_url="https://api.replicate.com/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "cloudflare": ProviderPreset(
        id="cloudflare", label="Cloudflare Workers AI", base_url="https://api.cloudflare.com/client/v4/accounts/YOUR_ACCOUNT/ai/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7, writing_temperature=0.8,
    ),
    "xai": ProviderPreset(
        id="xai", label="xAI (Grok)", base_url="https://api.x.ai/v1",
        temperature_range=(0.0, 2.0), default_temperature=0.7, writing_temperature=0.8,
    ),
}


# -- Model Cards --

MODEL_CARDS: dict[str, ModelCard] = {}

def _register(card: ModelCard) -> None:
    MODEL_CARDS[card.id] = card
    # Also register without provider prefix for lookup
    if "/" in card.id:
        short = card.id.split("/", 1)[1]
        if short not in MODEL_CARDS:
            MODEL_CARDS[short] = card

# --- OpenAI ---
_register(ModelCard("gpt-4o", max_output=16384, context_window=128_000, display_name="GPT-4o", provider="openai"))
_register(ModelCard("gpt-4o-mini", max_output=16384, context_window=128_000, display_name="GPT-4o Mini", provider="openai"))
_register(ModelCard("gpt-4-turbo", max_output=4096, context_window=128_000, display_name="GPT-4 Turbo", provider="openai"))
_register(ModelCard("gpt-3.5-turbo", max_output=4096, context_window=16385, display_name="GPT-3.5 Turbo", provider="openai", status="deprecated"))
_register(ModelCard("o1", max_output=100000, context_window=200_000, temperature=1.0, display_name="o1", provider="openai", capabilities=("text", "reasoning")))
_register(ModelCard("o1-mini", max_output=65536, context_window=128_000, temperature=1.0, display_name="o1-mini", provider="openai", capabilities=("text", "reasoning")))
_register(ModelCard("o3-mini", max_output=100000, context_window=200_000, temperature=1.0, display_name="o3-mini", provider="openai", capabilities=("text", "reasoning")))

# --- Anthropic ---
_register(ModelCard("claude-sonnet-4-6", max_output=16384, context_window=200_000, display_name="Claude Sonnet 4.6", provider="anthropic"))
_register(ModelCard("claude-opus-4-8", max_output=32000, context_window=200_000, display_name="Claude Opus 4.8", provider="anthropic"))
_register(ModelCard("claude-haiku-4-5", max_output=8192, context_window=200_000, display_name="Claude Haiku 4.5", provider="anthropic"))
_register(ModelCard("claude-3-5-sonnet-20241022", max_output=8192, context_window=200_000, display_name="Claude 3.5 Sonnet", provider="anthropic"))
_register(ModelCard("claude-3-haiku-20240307", max_output=4096, context_window=200_000, display_name="Claude 3 Haiku", provider="anthropic"))

# --- DeepSeek ---
_register(ModelCard("deepseek-chat", max_output=8192, context_window=64_000, display_name="DeepSeek V3", provider="deepseek"))
_register(ModelCard("deepseek-reasoner", max_output=16384, context_window=64_000, display_name="DeepSeek R1", provider="deepseek", capabilities=("text", "reasoning")))
_register(ModelCard("deepseek-v3", max_output=8192, context_window=64_000, display_name="DeepSeek V3", provider="deepseek"))
_register(ModelCard("deepseek-r1", max_output=16384, context_window=64_000, display_name="DeepSeek R1", provider="deepseek", capabilities=("text", "reasoning")))

# --- Moonshot ---
_register(ModelCard("moonshot-v1-8k", max_output=4096, context_window=8192, display_name="Moonshot V1 8K", provider="moonshot"))
_register(ModelCard("moonshot-v1-32k", max_output=4096, context_window=32768, display_name="Moonshot V1 32K", provider="moonshot"))
_register(ModelCard("moonshot-v1-128k", max_output=4096, context_window=131072, display_name="Moonshot V1 128K", provider="moonshot"))
_register(ModelCard("kimi-k2.5", max_output=16384, context_window=131072, temperature=1.0, display_name="Kimi K2.5", provider="moonshot"))
_register(ModelCard("kimi-k2.6", max_output=16384, context_window=131072, temperature=1.0, display_name="Kimi K2.6", provider="moonshot"))

# --- 智谱 ---
_register(ModelCard("glm-4-plus", max_output=4096, context_window=128_000, display_name="GLM-4 Plus", provider="zhipu"))
_register(ModelCard("glm-4-flash", max_output=4096, context_window=128_000, display_name="GLM-4 Flash", provider="zhipu"))
_register(ModelCard("glm-4-long", max_output=4096, context_window=1000000, display_name="GLM-4 Long", provider="zhipu"))

# --- 百炼 (通义千问) ---
_register(ModelCard("qwen-max", max_output=8192, context_window=32768, display_name="Qwen Max", provider="bailian"))
_register(ModelCard("qwen-plus", max_output=8192, context_window=131072, display_name="Qwen Plus", provider="bailian"))
_register(ModelCard("qwen-turbo", max_output=8192, context_window=131072, display_name="Qwen Turbo", provider="bailian"))
_register(ModelCard("qwen-long", max_output=8192, context_window=1000000, display_name="Qwen Long", provider="bailian"))

# --- MiniMax ---
_register(ModelCard("MiniMax-Text-01", max_output=8192, context_window=1000000, display_name="MiniMax Text 01", provider="minimax"))
_register(ModelCard("abab7-chat", max_output=8192, context_window=245000, display_name="Abab7 Chat", provider="minimax"))

# --- Google ---
_register(ModelCard("gemini-2.5-pro", max_output=65536, context_window=1048576, display_name="Gemini 2.5 Pro", provider="google", capabilities=("text", "reasoning", "image_input")))
_register(ModelCard("gemini-2.5-flash", max_output=65536, context_window=1048576, display_name="Gemini 2.5 Flash", provider="google", capabilities=("text", "reasoning", "image_input")))


# -- Lookup Functions --

def lookup_model(model_id: str, service: str | None = None) -> ModelCard | None:
    """Look up a model card by ID.

    Tries exact match first, then case-insensitive, then provider-scoped.
    """
    if not model_id:
        return None

    # Exact match
    card = MODEL_CARDS.get(model_id)
    if card:
        return card

    # Case-insensitive
    lower = model_id.lower()
    for cid, c in MODEL_CARDS.items():
        if cid.lower() == lower:
            return c

    # Partial match (e.g. "deepseek" matches "deepseek-chat")
    if service:
        for cid, c in MODEL_CARDS.items():
            if c.provider == service and lower in cid.lower():
                return c

    return None


def get_provider_preset(service: str) -> ProviderPreset | None:
    """Get provider preset by service ID."""
    return PROVIDER_PRESETS.get(service)


def clamp_temperature(service: str | None, model_id: str | None, requested: float) -> tuple[float, bool]:
    """Clamp temperature to valid range.

    Returns (clamped_temperature, was_clamped).
    Priority: model card hard constraint > provider range > default [0, 2].
    """
    # Check model card hard constraint first
    if model_id:
        card = lookup_model(model_id, service)
        if card and card.temperature is not None:
            if abs(requested - card.temperature) > 0.001:
                return card.temperature, True
            return requested, False

    # Check provider range
    if service:
        preset = get_provider_preset(service)
        if preset:
            lo, hi = preset.temperature_range
            clamped = max(lo, min(hi, requested))
            return clamped, abs(clamped - requested) > 0.001

    # Default range
    clamped = max(0.0, min(2.0, requested))
    return clamped, abs(clamped - requested) > 0.001


def get_max_output(model_id: str | None, service: str | None = None) -> int:
    """Get max output tokens for a model. Falls back to 8192."""
    if model_id:
        card = lookup_model(model_id, service)
        if card:
            return card.max_output
    return 8192


def get_context_window(model_id: str | None, service: str | None = None) -> int:
    """Get context window size for a model. Falls back to 128000."""
    if model_id:
        card = lookup_model(model_id, service)
        if card:
            return card.context_window
    return 128_000


def list_models_for_service(service: str) -> list[ModelCard]:
    """List all model cards for a given provider."""
    return [c for c in MODEL_CARDS.values() if c.provider == service and c.status == "active"]


def list_all_services() -> list[ProviderPreset]:
    """List all provider presets."""
    return list(PROVIDER_PRESETS.values())


def validate_model_provider_match(model_id: str, provider: str) -> tuple[bool, str]:
    """Validate that a model_id belongs to the given provider.

    Returns (is_valid, message).
    - If model_id is found in MODEL_CARDS and its provider doesn't match, returns (False, warning_message)
    - If model_id is unknown (not in MODEL_CARDS), allows it (custom models are fine)
    - If either param is empty, allows it
    """
    if not model_id or not provider:
        return True, ""

    card = lookup_model(model_id, provider)
    if card is None:
        # Model not found under this provider — check if it exists under a different one
        card = lookup_model(model_id)
        if card:
            return False, f"模型 {model_id} 属于 {card.provider}，不是 {provider}"
        return True, ""  # Unknown model, allow it (user may use custom model)

    if card.provider and card.provider != provider:
        return False, f"模型 {model_id} 属于 {card.provider}，不是 {provider}"

    return True, ""


def guess_service_from_base_url(base_url: str | None) -> str | None:
    """Guess provider service from base URL."""
    if not base_url:
        return None
    url = base_url.lower()
    for preset in PROVIDER_PRESETS.values():
        if preset.base_url.rstrip("/") in url or url in preset.base_url:
            return preset.id
    # Partial matching
    hints = {
        "deepseek": "deepseek", "moonshot": "moonshot", "kimi": "moonshot",
        "openai": "openai", "anthropic": "anthropic", "bigmodel": "zhipu",
        "dashscope": "bailian", "minimax": "minimax", "siliconflow": "siliconflow",
        "openrouter": "openrouter", "ollama": "ollama",
        "generativelanguage": "google", "mistral": "mistral", "groq": "groq",
        "together.xyz": "together", "fireworks": "fireworks", "baidubce": "baidu",
        "xf-yun": "spark", "ppinfra": "ppio", "cohere": "cohere",
        "replicate": "replicate", "cloudflare": "cloudflare", "x.ai": "xai",
    }
    for hint, service in hints.items():
        if hint in url:
            return service
    return None
