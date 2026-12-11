"""Qdrant wrapper: store chunk vectors and search them.

Qdrant runs as a server (docker-compose, NORA_QDRANT_URL) or embedded in the Python process
(a local folder, or ":memory:" in tests). The code is the same for all three.

Qdrant never decides what a user may see: every search receives the list of allowed version
ids computed in Postgres (see app/rag/retrieval.py).
"""

import contextlib
import warnings
from dataclasses import dataclass

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm


@dataclass(frozen=True)
class VectorPoint:
    chunk_id: str
    vector: list[float]
    version_id: str
    document_id: str


@dataclass(frozen=True)
class ScoredChunk:
    chunk_id: str
    score: float


class VectorStore:
    def __init__(self, client: QdrantClient, collection: str, dimension: int) -> None:
        self._client = client
        self._collection = collection
        self.dimension = dimension
        if not client.collection_exists(collection):
            client.create_collection(
                collection,
                vectors_config=qm.VectorParams(size=dimension, distance=qm.Distance.COSINE),
            )
        else:
            existing = client.get_collection(collection).config.params.vectors
            size = getattr(existing, "size", None)
            if size is not None and size != dimension:
                raise RuntimeError(
                    f"Qdrant collection '{collection}' has vectors of size {size}, but the "
                    f"embedding model produces {dimension}. Use another collection name or "
                    "re-create it."
                )
        for field in ("version_id", "document_id"):
            # Indexes make filtered searches fast on a server; embedded mode ignores them.
            with contextlib.suppress(Exception), warnings.catch_warnings():
                warnings.simplefilter("ignore")  # embedded mode warns that it ignores them
                self._client.create_payload_index(
                    collection, field, field_schema=qm.PayloadSchemaType.KEYWORD
                )

    def upsert(self, points: list[VectorPoint]) -> None:
        if not points:
            return
        self._client.upsert(
            self._collection,
            points=[
                qm.PointStruct(
                    id=p.chunk_id,
                    vector=p.vector,
                    payload={"version_id": p.version_id, "document_id": p.document_id},
                )
                for p in points
            ],
            wait=True,
        )

    def search(self, vector: list[float], version_ids: list[str], top_k: int) -> list[ScoredChunk]:
        if not version_ids:
            return []  # nothing the user is allowed to see
        result = self._client.query_points(
            self._collection,
            query=vector,
            query_filter=qm.Filter(
                must=[qm.FieldCondition(key="version_id", match=qm.MatchAny(any=version_ids))]
            ),
            limit=top_k,
            with_payload=False,
        )
        return [ScoredChunk(str(point.id), float(point.score)) for point in result.points]

    def delete_version(self, version_id: str) -> None:
        self._client.delete(
            self._collection,
            points_selector=qm.FilterSelector(
                filter=qm.Filter(
                    must=[
                        qm.FieldCondition(key="version_id", match=qm.MatchValue(value=version_id))
                    ]
                )
            ),
            wait=True,
        )
