from __future__ import annotations

from openai import AsyncAzureOpenAI

from app.config import Settings


async def create_embeddings(
    client: AsyncAzureOpenAI,
    texts: list[str],
    settings: Settings,
) -> list[list[float]]:
    """Call Azure OpenAI Embeddings API and return one vector per input text."""
    response = await client.embeddings.create(
        model=settings.azure_openai_embedding_deployment,
        input=texts,
        dimensions=settings.azure_openai_embedding_dimension,
    )
    # API guarantees ordering matches input order
    return [item.embedding for item in sorted(response.data, key=lambda d: d.index)]
