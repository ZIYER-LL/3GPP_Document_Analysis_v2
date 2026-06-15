from __future__ import annotations

from functools import lru_cache

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from app.core.config import settings


@lru_cache(maxsize=1)
def get_qdrant_client() -> QdrantClient:
    if settings.qdrant_api_key:
        return QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key,
        )
    return QdrantClient(url=settings.qdrant_url)


def ensure_qdrant_collection(
    collection_name: str | None = None,
    vector_size: int | None = None,
) -> None:
    client = get_qdrant_client()
    collection_name = collection_name or settings.qdrant_collection
    vector_size = vector_size or settings.embedding_dim

    collections = client.get_collections().collections
    existing_names = {c.name for c in collections}

    if collection_name in existing_names:
        return

    client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(
            size=vector_size,
            distance=Distance.COSINE,
        ),
    )