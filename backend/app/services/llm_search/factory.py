"""
Factory for the dine-out offer search provider (direct page reads + LLM fallback).
"""

import logging
from typing import Optional
from enum import Enum

from .base import LLMSearchProvider
from .direct_search import DirectFirstProvider
from .perplexity import PerplexityProvider
from .tavily import TavilyProvider

logger = logging.getLogger(__name__)


class LLMSearchProviderType(str, Enum):
    PERPLEXITY = "perplexity"
    TAVILY = "tavily"


# Singleton instance
_provider_instance: Optional[LLMSearchProvider] = None


def get_llm_search_provider(
    provider_type: Optional[str] = None,
    perplexity_api_key: Optional[str] = None,
    tavily_api_key: Optional[str] = None,
    gemini_api_key: Optional[str] = None,
) -> Optional[LLMSearchProvider]:
    """
    Get or create the dine-out offer search provider.

    Offers are read directly from each platform's restaurant page; the LLM
    provider configured here (Perplexity or Tavily) is only the fallback, so a
    provider is returned even when no LLM keys are set.

    Args:
        provider_type: "perplexity" or "tavily" (auto-detected if not specified)
        perplexity_api_key: Perplexity API key
        tavily_api_key: Tavily API key
        gemini_api_key: Gemini API key (required for Tavily)
    """
    global _provider_instance

    # Return cached instance if available
    if _provider_instance is not None:
        return _provider_instance

    try:
        llm = _create_llm_provider(provider_type, perplexity_api_key, tavily_api_key, gemini_api_key)
    except ValueError as e:
        logger.warning(f"LLM fallback disabled: {e}")
        llm = None

    _provider_instance = DirectFirstProvider(llm)
    return _provider_instance


def _create_llm_provider(
    provider_type: Optional[str],
    perplexity_api_key: Optional[str],
    tavily_api_key: Optional[str],
    gemini_api_key: Optional[str],
) -> Optional[LLMSearchProvider]:
    # Load from environment if keys not provided
    if not any([perplexity_api_key, tavily_api_key]):
        from ...core.config import settings
        perplexity_api_key = getattr(settings, "perplexity_api_key", None)
        tavily_api_key = getattr(settings, "tavily_api_key", None)
        gemini_api_key = gemini_api_key or getattr(settings, "gemini_api_key", None)

    # Auto-detect provider type based on available keys
    if provider_type is None:
        if perplexity_api_key:
            provider_type = LLMSearchProviderType.PERPLEXITY
        elif tavily_api_key and gemini_api_key:
            provider_type = LLMSearchProviderType.TAVILY
        else:
            return None

    if provider_type == LLMSearchProviderType.PERPLEXITY or provider_type == "perplexity":
        if not perplexity_api_key:
            raise ValueError("Perplexity API key required for Perplexity provider")
        return PerplexityProvider(api_key=perplexity_api_key)

    if provider_type == LLMSearchProviderType.TAVILY or provider_type == "tavily":
        if not tavily_api_key or not gemini_api_key:
            raise ValueError("Both Tavily and Gemini API keys required for Tavily provider")
        return TavilyProvider(
            tavily_api_key=tavily_api_key,
            gemini_api_key=gemini_api_key,
        )

    raise ValueError(f"Unknown provider type: {provider_type}")


def reset_provider():
    """Reset the cached provider instance (useful for testing)."""
    global _provider_instance
    _provider_instance = None
