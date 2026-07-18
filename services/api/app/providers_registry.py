"""Registry of supported AI providers (spec §3b).

Extensible: new providers are added here (or as plugins) without touching the
routes. `requires_key` gates cloud providers; local providers run key-free so
local-only mode works with zero cloud keys configured.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    label: str
    is_local: bool
    requires_key: bool
    requires_base_url: bool = False


SUPPORTED_PROVIDERS: dict[str, ProviderSpec] = {
    # Local / self-hosted
    "ollama": ProviderSpec("ollama", "Ollama", is_local=True, requires_key=False),
    "vllm": ProviderSpec("vllm", "vLLM", is_local=True, requires_key=False),
    "lmstudio": ProviderSpec("lmstudio", "LM Studio", is_local=True, requires_key=False),
    "openai-compatible": ProviderSpec(
        "openai-compatible", "OpenAI-compatible", is_local=True, requires_key=False,
        requires_base_url=True,
    ),
    # Cloud
    "anthropic": ProviderSpec("anthropic", "Anthropic (Claude)", is_local=False, requires_key=True),
    "openai": ProviderSpec("openai", "OpenAI (GPT)", is_local=False, requires_key=True),
    "google": ProviderSpec("google", "Google (Gemini)", is_local=False, requires_key=True),
    "xai": ProviderSpec("xai", "xAI (Grok)", is_local=False, requires_key=True),
    "deepseek": ProviderSpec("deepseek", "DeepSeek", is_local=False, requires_key=True),
    "qwen": ProviderSpec("qwen", "Qwen", is_local=False, requires_key=True),
    "glm": ProviderSpec("glm", "GLM", is_local=False, requires_key=True),
    "openrouter": ProviderSpec("openrouter", "OpenRouter", is_local=False, requires_key=True),
    "azure": ProviderSpec("azure", "Azure OpenAI", is_local=False, requires_key=True,
                          requires_base_url=True),
}


def get_spec(provider_id: str) -> ProviderSpec | None:
    return SUPPORTED_PROVIDERS.get(provider_id)
