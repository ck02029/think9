"""
Persistent vector store with sentence-transformer embeddings.

Uses ChromaDB on disk (default: data/chroma/). Same query interface as before:
upsert + filtered similarity search.
"""

import os
import re
from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

DEFAULT_DB_PATH = Path(__file__).parent / "data" / "chroma"
COLLECTION_NAME = "think9_chunks"
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "all-MiniLM-L6-v2")


def _stable_chunk_id(source_id: str, chunk_index: int = 0) -> str:
    safe = re.sub(r"[^\w\-]", "_", source_id)
    return f"{safe}__c{chunk_index}"


class VectorStore:
    def __init__(self, persist_path=None):
        self.persist_path = Path(
            persist_path or os.environ.get("VECTOR_STORE_PATH", DEFAULT_DB_PATH)
        )
        self.persist_path.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self.persist_path))
        self._ef = SentenceTransformerEmbeddingFunction(model_name=EMBEDDING_MODEL)
        self._collection = self._client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=self._ef,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert(self, documents):
        """Add or replace documents in the index (idempotent by chunk id)."""
        if not documents:
            return {"inserted": 0, "updated": 0}

        existing = set(self._collection.get(ids=[d["id"] for d in documents])["ids"])
        ids = []
        texts = []
        metadatas = []

        for doc in documents:
            ids.append(doc["id"])
            texts.append(f"{doc['title']}. {doc['text']}")
            metadatas.append(self._to_metadata(doc))

        self._collection.upsert(ids=ids, documents=texts, metadatas=metadatas)
        inserted = len([i for i in ids if i not in existing])
        return {"inserted": inserted, "updated": len(ids) - inserted}

    def delete_by_source_id(self, source_id: str):
        """Remove all chunks for a source (used before re-indexing changed docs)."""
        results = self._collection.get(where={"source_id": source_id})
        if results["ids"]:
            self._collection.delete(ids=results["ids"])
        return len(results["ids"])

    def _to_metadata(self, doc):
        return {
            "source": doc["source"],
            "source_id": doc["source_id"],
            "title": doc["title"],
            "date": doc["date"],
            "brand": doc["brand"],
            "domain": doc["domain"],
            "outcome": doc["outcome"],
            "chunk_index": int(doc.get("chunk_index", 0)),
        }

    def _from_result(self, doc_id, text, metadata, distance):
        title, _, body = text.partition(". ")
        score = round(max(0.0, 1.0 - float(distance)), 3)
        return {
            "id": doc_id,
            "source": metadata["source"],
            "source_id": metadata["source_id"],
            "title": metadata["title"],
            "text": body if body else text,
            "date": metadata["date"],
            "brand": metadata["brand"],
            "domain": metadata["domain"],
            "outcome": metadata["outcome"],
            "chunk_index": metadata.get("chunk_index", 0),
            "score": score,
        }

    def query(self, text, domains=None, brand=None, same_brand_only=False, top_k=4):
        where = self._build_where(domains, brand, same_brand_only)
        n_results = min(max(top_k * 4, top_k), self.count() or top_k)

        if n_results == 0:
            return []

        kwargs = {"query_texts": [text], "n_results": n_results, "include": ["documents", "metadatas", "distances"]}
        if where:
            kwargs["where"] = where

        raw = self._collection.query(**kwargs)
        candidates = []
        for doc_id, doc_text, meta, dist in zip(
            raw["ids"][0], raw["documents"][0], raw["metadatas"][0], raw["distances"][0]
        ):
            candidates.append(self._from_result(doc_id, doc_text, meta, dist))

        if brand and not same_brand_only:
            candidates.sort(key=lambda x: (x.get("brand") == brand, x["score"]), reverse=True)
        else:
            candidates.sort(key=lambda x: x["score"], reverse=True)

        return [c for c in candidates[:top_k] if c["score"] > 0]

    def _build_where(self, domains, brand, same_brand_only):
        clauses = []
        if domains:
            if len(domains) == 1:
                clauses.append({"domain": domains[0]})
            else:
                clauses.append({"domain": {"$in": domains}})
        if same_brand_only and brand:
            clauses.append({"brand": brand})
        if not clauses:
            return None
        if len(clauses) == 1:
            return clauses[0]
        return {"$and": clauses}

    def count(self):
        return self._collection.count()

    def list_source_ids(self):
        results = self._collection.get(include=["metadatas"])
        return sorted({m["source_id"] for m in results["metadatas"]})
