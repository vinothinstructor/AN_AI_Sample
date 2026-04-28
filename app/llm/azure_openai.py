from __future__ import annotations

import time
import urllib.parse
from typing import Any

import structlog

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)


def get_azure_openai_client(
    endpoint: str,
    api_version: str,
    api_key: str | None,
    use_managed_identity: bool,
    timeout: int,
    max_retries: int,
) -> Any:
    """Create and return a synchronous AzureOpenAI client."""
    from openai import AzureOpenAI

    if use_managed_identity:
        from azure.identity import DefaultAzureCredential, get_bearer_token_provider

        credential = DefaultAzureCredential()
        token_provider = get_bearer_token_provider(
            credential, "https://cognitiveservices.azure.com/.default"
        )
        client: AzureOpenAI = AzureOpenAI(
            azure_endpoint=endpoint,
            api_version=api_version,
            azure_ad_token_provider=token_provider,
            timeout=float(timeout),
            max_retries=max_retries,
        )
    else:
        client = AzureOpenAI(
            azure_endpoint=endpoint,
            api_version=api_version,
            api_key=api_key,
            timeout=float(timeout),
            max_retries=max_retries,
        )

    host = urllib.parse.urlparse(endpoint).netloc
    logger.info("aoai_client_initialized", endpoint_host=host, api_version=api_version)
    return client


def get_async_azure_openai_client(
    endpoint: str,
    api_version: str,
    api_key: str | None,
    use_managed_identity: bool,
    timeout: int,
    max_retries: int,
) -> Any:
    """Create and return an async AzureOpenAI client."""
    from openai import AsyncAzureOpenAI

    if use_managed_identity:
        from azure.identity import DefaultAzureCredential, get_bearer_token_provider

        credential = DefaultAzureCredential()
        token_provider = get_bearer_token_provider(
            credential, "https://cognitiveservices.azure.com/.default"
        )
        client: AsyncAzureOpenAI = AsyncAzureOpenAI(
            azure_endpoint=endpoint,
            api_version=api_version,
            azure_ad_token_provider=token_provider,
            timeout=float(timeout),
            max_retries=max_retries,
        )
    else:
        client = AsyncAzureOpenAI(
            azure_endpoint=endpoint,
            api_version=api_version,
            api_key=api_key,
            timeout=float(timeout),
            max_retries=max_retries,
        )

    host = urllib.parse.urlparse(endpoint).netloc
    logger.info("aoai_async_client_initialized", endpoint_host=host, api_version=api_version)
    return client


async def ping_azure_openai(client: Any) -> tuple[bool, int]:
    """Ping Azure OpenAI. Returns (ok, latency_ms). Never raises."""
    if client is None:
        return False, -1
    start = time.perf_counter()
    try:
        await client.models.list()
        latency_ms = int((time.perf_counter() - start) * 1000)
        return True, latency_ms
    except Exception as exc:
        latency_ms = int((time.perf_counter() - start) * 1000)
        logger.warning("aoai_ping_failed", error=str(exc), latency_ms=latency_ms)
        return False, -1
