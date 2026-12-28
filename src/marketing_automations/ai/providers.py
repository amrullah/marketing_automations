"""Sends each call to its provider, through the adapter for the provider's API format (ADR 0011 #5)."""

import os
import threading

import anthropic
import openai

from ..catalogue.repository import Provider
from ..catalogue.service import Catalogue, key_is_set
from .backend import AIBackend, AINotConfigured, AIRequest, AIResult, AnthropicBackend
from .openai_backend import OpenAIBackend


def build_backend(provider: Provider) -> AIBackend:
    """A provider only ever gets its own key: keys are passed explicitly, never left for an SDK to find."""
    if provider.id == "anthropic" and provider.base_url is None:
        return AnthropicBackend()  # may also sign in with a token or an `ant auth login` profile
    key = os.environ[provider.api_key_env]
    if provider.api_format == "anthropic":
        return AnthropicBackend(anthropic.Anthropic(api_key=key, base_url=provider.base_url))
    client = openai.OpenAI(api_key=key, base_url=provider.base_url)
    own = provider.id == "openai"
    if not own:  # the SDK fills these from OPENAI_* variables; another company must not receive them
        client.organization = client.project = None
    return OpenAIBackend(client, legacy_max_tokens=not own)


class ProviderBackends:
    """The app's AIBackend. Adapters are built on first use, so a missing key affects only its own provider."""

    def __init__(self, catalogue: Catalogue) -> None:
        self._catalogue = catalogue
        self._built: dict[str, tuple[tuple, AIBackend]] = {}
        self._lock = threading.Lock()  # parallel drafts share the adapters

    def configured(self, provider_id: str) -> bool:
        provider = self._catalogue.repo.provider(provider_id)
        return provider is not None and key_is_set(provider)

    def complete(self, request: AIRequest) -> AIResult:
        provider = self._catalogue.provider(request.provider_id)
        if not key_is_set(provider):
            raise AINotConfigured(f"The AI is not set up: there is no key for {provider.label}. Put "
                                  f"{provider.api_key_env}=... in the .env file in the project folder and restart the app.")
        setup = (provider.api_format, provider.base_url, os.environ.get(provider.api_key_env))
        with self._lock:
            cached = self._built.get(provider.id)
            if cached is None or cached[0] != setup:
                cached = self._built[provider.id] = (setup, build_backend(provider))
        return cached[1].complete(request)
