from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.config import Settings
from app.models.source import Source


@dataclass(frozen=True)
class EvidenceMemoryIndexSummary:
    backend: str
    indexed_source_count: int
    indexed_chunk_count: int
    collection_name: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class EvidenceMemoryRetrievalSummary:
    backend: str
    retrieved_chunk_count: int
    section_hits: dict[str, list[dict[str, Any]]]
    collection_name: str | None = None
    error: str | None = None


class EvidenceMemoryService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = None
        self._disabled_reason: str | None = None

    def index_approved_sources(self, *, job_id: str, sources: list[Source]) -> EvidenceMemoryIndexSummary:
        self._delete_collection(job_id)
        collection = self._get_collection(job_id)
        if collection is None:
            return EvidenceMemoryIndexSummary(
                backend="disabled",
                indexed_source_count=0,
                indexed_chunk_count=0,
                error=self._disabled_reason,
            )

        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict[str, Any]] = []
        indexed_source_count = 0

        for source in sources:
            chunks = self._chunk_source_text(source.cleaned_text or source.snippet or "")
            if not chunks:
                continue
            indexed_source_count += 1
            for chunk_index, chunk_text in enumerate(chunks):
                ids.append(f"{source.id}:{chunk_index}")
                documents.append(chunk_text)
                metadatas.append(
                    {
                        "job_id": job_id,
                        "source_id": source.id,
                        "source_title": source.title,
                        "source_url": source.url,
                        "source_domain": source.domain,
                        "search_query": source.query,
                        "chunk_index": chunk_index,
                    }
                )

        if not ids:
            return EvidenceMemoryIndexSummary(
                backend="chroma",
                indexed_source_count=0,
                indexed_chunk_count=0,
                collection_name=self._collection_name(job_id),
            )

        try:
            collection.upsert(
                ids=ids,
                documents=documents,
                metadatas=metadatas,
                embeddings=[self._build_embedding(document) for document in documents],
            )
        except Exception as exc:
            self._disabled_reason = str(exc)
            return EvidenceMemoryIndexSummary(
                backend="disabled",
                indexed_source_count=0,
                indexed_chunk_count=0,
                error=str(exc),
            )

        return EvidenceMemoryIndexSummary(
            backend="chroma",
            indexed_source_count=indexed_source_count,
            indexed_chunk_count=len(ids),
            collection_name=self._collection_name(job_id),
        )

    def index_sources(self, job: Any, sources: list[Source]) -> dict[str, Any]:
        summary = self.index_approved_sources(job_id=str(job.id), sources=sources)
        return {
            "backend": summary.backend,
            "indexed_sources": summary.indexed_source_count,
            "indexed_chunks": summary.indexed_chunk_count,
            "collection_name": summary.collection_name,
            "error": summary.error,
        }

    def retrieve_section_hits(
        self,
        *,
        job_id: str,
        sections: list[str],
        topic: str,
        focus_points: list[str],
        top_k: int = 3,
    ) -> EvidenceMemoryRetrievalSummary:
        collection = self._get_collection(job_id)
        if collection is None:
            return EvidenceMemoryRetrievalSummary(
                backend="disabled",
                retrieved_chunk_count=0,
                section_hits={section: [] for section in sections},
                error=self._disabled_reason,
            )

        try:
            payload = collection.get(include=["documents", "metadatas"])
        except Exception as exc:
            self._disabled_reason = str(exc)
            return EvidenceMemoryRetrievalSummary(
                backend="disabled",
                retrieved_chunk_count=0,
                section_hits={section: [] for section in sections},
                error=str(exc),
            )

        documents = payload.get("documents") or []
        metadatas = payload.get("metadatas") or []
        corpus = [
            (str(document), metadata if isinstance(metadata, dict) else {})
            for document, metadata in zip(documents, metadatas)
            if isinstance(document, str) and document.strip()
        ]

        section_hits: dict[str, list[dict[str, Any]]] = {}
        total_hits = 0
        for section in sections:
            hits = self._rank_section_hits(
                section=section,
                topic=topic,
                focus_points=focus_points,
                corpus=corpus,
                top_k=top_k,
            )
            section_hits[section] = hits
            total_hits += len(hits)

        return EvidenceMemoryRetrievalSummary(
            backend="chroma",
            retrieved_chunk_count=total_hits,
            section_hits=section_hits,
            collection_name=self._collection_name(job_id),
        )

    def retrieve_section_packets(
        self,
        *,
        job_id: str,
        sections: list[str],
        source_ids: list[str] | None = None,
        topic: str = "",
        focus_points: list[str] | None = None,
        top_k: int = 3,
    ) -> dict[str, list[dict[str, Any]]]:
        retrieval = self.retrieve_section_hits(
            job_id=job_id,
            sections=sections,
            topic=topic,
            focus_points=focus_points or [],
            top_k=top_k,
        )
        allowed_source_ids = set(source_ids or [])
        packets: dict[str, list[dict[str, Any]]] = {}
        for section, hits in retrieval.section_hits.items():
            packets[section] = [
                hit
                for hit in hits
                if not allowed_source_ids or str(hit.get("source_id") or "") in allowed_source_ids
            ]
        return packets

    def _get_collection(self, job_id: str):
        if self._disabled_reason:
            return None

        try:
            if self._client is None:
                import chromadb

                self._client = chromadb.PersistentClient(path=str(self.settings.chroma_persist_dir))
            return self._client.get_or_create_collection(
                name=self._collection_name(job_id),
                embedding_function=None,
            )
        except Exception as exc:
            self._disabled_reason = str(exc)
            return None

    def _delete_collection(self, job_id: str) -> None:
        if self._disabled_reason:
            return
        try:
            if self._client is None:
                import chromadb

                self._client = chromadb.PersistentClient(path=str(self.settings.chroma_persist_dir))
            self._client.delete_collection(self._collection_name(job_id))
        except Exception:
            return

    @staticmethod
    def _collection_name(job_id: str) -> str:
        normalized = re.sub(r"[^a-zA-Z0-9_-]", "", job_id.replace("-", ""))
        return f"job-{normalized[:48]}"

    def _chunk_source_text(self, value: str) -> list[str]:
        words = value.split()
        if not words:
            return []
        chunk_words = max(int(self.settings.chroma_chunk_size_words), 1)
        overlap_words = max(int(self.settings.chroma_chunk_overlap_words), 0)
        if len(words) <= chunk_words:
            return [" ".join(words)]

        chunks: list[str] = []
        step = max(chunk_words - overlap_words, 1)
        for start in range(0, len(words), step):
            chunk = words[start : start + chunk_words]
            if not chunk:
                continue
            chunks.append(" ".join(chunk))
            if start + chunk_words >= len(words):
                break
        return chunks

    def _rank_section_hits(
        self,
        *,
        section: str,
        topic: str,
        focus_points: list[str],
        corpus: list[tuple[str, dict[str, Any]]],
        top_k: int,
    ) -> list[dict[str, Any]]:
        query_terms = self._extract_terms(" ".join([section, topic, *focus_points]))
        if not query_terms:
            return []

        ranked: list[tuple[int, dict[str, Any]]] = []
        for document, metadata in corpus:
            haystack = " ".join(
                [
                    document,
                    str(metadata.get("source_title") or ""),
                    str(metadata.get("search_query") or ""),
                ]
            ).lower()
            score = sum(1 for term in query_terms if term in haystack)
            if score <= 0:
                continue
            ranked.append(
                (
                    score,
                    {
                        "source_id": metadata.get("source_id"),
                        "source_title": metadata.get("source_title"),
                        "source_url": metadata.get("source_url"),
                        "source_domain": metadata.get("source_domain"),
                        "search_query": metadata.get("search_query"),
                        "snippet": self._normalize_snippet(document),
                        "memory_score": score,
                    },
                )
            )

        ranked.sort(key=lambda item: (-item[0], str(item[1].get("source_title") or "")))
        return [item[1] for item in ranked[:top_k]]

    @staticmethod
    def _extract_terms(value: str) -> list[str]:
        raw_terms = re.findall(r"[a-zA-Z0-9]{3,}", value.lower())
        stopwords = {
            "the",
            "and",
            "for",
            "with",
            "from",
            "that",
            "this",
            "into",
            "market",
            "focus",
            "area",
            "report",
            "summary",
        }
        return [term for term in raw_terms if term not in stopwords]

    @staticmethod
    def _normalize_snippet(value: str) -> str:
        collapsed = " ".join(value.split())
        return collapsed[:320]

    @staticmethod
    def _build_embedding(value: str) -> list[float]:
        buckets = [0.0] * 12
        for token in value.lower().split():
            buckets[hash(token) % len(buckets)] += 1.0
        total = sum(buckets) or 1.0
        return [bucket / total for bucket in buckets]
