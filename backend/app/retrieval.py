"""Every search engine exposes LangChain's Retriever -> list[Document] contract."""

import os
from itertools import zip_longest
from typing import Literal

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import Field

from app.ai_profiles import ProfileError
from app.repository import (
    _expand_neighbor_evidence,
    get_project,
    rank_project_evidence,
    select_anchors,
)
from app.repository import search_project_evidence as search_lexical_evidence
from app.retrieval_documents import document_evidence, evidence_document
from app.retrieval_settings import (
    RetrievalError,
    RetrievalSettings,
    public_settings,
    resolve_settings,
)
from app.vector_retrieval import run_vector_search

RRF_K = 60
Mode = Literal["bm25", "denso", "ibrido"]
MODE_VARIABLE = "MAPI_RICERCA"


def reciprocal_rank_fusion(rankings: list[list[dict]], k: int = RRF_K) -> list[dict]:
    """One ranking from several: a chunk scores 1 / (k + position) in each that holds it, with
    positions from 1 and no weights. Only positions count, so BM25 and cosine scores, which have
    different scales, never mix. Ties keep the better position, then the order of the rankings."""
    scores, items = {}, {}
    for row in zip_longest(*(enumerate(ranking, 1) for ranking in rankings)):
        for position, item in filter(None, row):
            chunk = item["chunk_id"]
            scores[chunk] = scores.get(chunk, 0.0) + 1 / (k + position)
            items.setdefault(chunk, item)
    order = sorted(items, key=scores.get, reverse=True)
    return [{**items[chunk], "relevance": scores[chunk]} for chunk in order]


def merge_evidence_results(groups: list[list[dict]], limit: int = 8) -> list[dict]:
    """Alternate ranked results so each query gets space in the bounded context."""
    merged, seen = [], set()
    for row in zip_longest(*groups):
        for item in row:
            if item is None or item["chunk_id"] in seen:
                continue
            seen.add(item["chunk_id"])
            merged.append(item)
            if len(merged) == limit:
                return merged
    return merged


def expand_evidence_context(
    project_id: str, anchors: list[dict], *, target: str = "source", form_id: int | None = None,
    max_results: int = 8,
    document_id: int | None = None,
) -> list[dict]:
    # Reserve context for neighboring text after merging queries. Merging eight
    # hits from each query first would crowd all neighbors out of the final list.
    return _expand_neighbor_evidence(
        project_id, anchors, max_results=max_results, target=target, form_id=form_id,
        document_id=document_id,
    )


class ProjectRetriever(BaseRetriever):
    project_id: str
    limit: int = Field(default=4, ge=1, le=10)
    include_neighbors: bool = False
    target: Literal["source", "form"] = "source"
    form_id: int | None = Field(default=None, gt=0)
    document_id: int | None = Field(default=None, gt=0)


class FTS5Retriever(ProjectRetriever):
    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: CallbackManagerForRetrieverRun,
    ) -> list[Document]:
        evidence = search_lexical_evidence(
            self.project_id,
            query,
            self.limit,
            self.include_neighbors,
            target=self.target,
            form_id=self.form_id,
            document_id=self.document_id,
        )
        return [evidence_document(item) for item in evidence or []]


class QdrantEvidenceRetriever(ProjectRetriever):
    settings: RetrievalSettings = Field(exclude=True, repr=False)

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: CallbackManagerForRetrieverRun,
    ) -> list[Document]:
        if not query.strip() or get_project(self.project_id) is None:
            return []
        return run_vector_search(
            self.settings,
            self.project_id,
            query,
            self.limit,
            self.include_neighbors,
            target=self.target,
            form_id=self.form_id,
            document_id=self.document_id,
        )


class HybridRetriever(QdrantEvidenceRetriever):
    """FTS5 and Qdrant on the same query, merged by position (RRF). Each engine gives all the
    candidates it already considers for `limit`; the anchors are then chosen as in either."""

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: CallbackManagerForRetrieverRun,
    ) -> list[Document]:
        if not query.strip() or get_project(self.project_id) is None:
            return []
        scope = dict(target=self.target, form_id=self.form_id, document_id=self.document_id)
        lexical = rank_project_evidence(self.project_id, query, self.limit, **scope) or []
        dense = run_vector_search(
            self.settings, self.project_id, query, self.limit, ranking=True, **scope,
        )
        anchors = select_anchors(
            reciprocal_rank_fusion([lexical, [document_evidence(d) for d in dense]]), self.limit,
        )
        if self.include_neighbors:
            anchors = expand_evidence_context(
                self.project_id, anchors, max_results=self.limit * 2, **scope,
            )
        return [evidence_document(item) for item in anchors]


def build_retriever(
    project_id: str,
    limit: int = 4,
    include_neighbors: bool = False,
    *,
    target: Literal["source", "form"] = "source",
    form_id: int | None = None,
    document_id: int | None = None,
    mode: Mode | None = None,
) -> BaseRetriever:
    """`mode`, or MAPI_RICERCA for the whole server: bm25, denso or ibrido. Without either, the
    engine is the one saved in the settings of the app, as before."""
    mode = mode or os.environ.get(MODE_VARIABLE) or None
    if mode not in {None, "bm25", "denso", "ibrido"}:
        raise RetrievalError(f"{MODE_VARIABLE} ammette bm25, denso o ibrido")
    options = dict(
        project_id=project_id, limit=limit, include_neighbors=include_neighbors,
        target=target, form_id=form_id, document_id=document_id,
    )
    # FTS5 remains usable even if an old embedding credential cannot be decrypted.
    if mode == "bm25" or mode is None and public_settings()["backend"] == "fts5":
        return FTS5Retriever(**options)
    try:
        settings = resolve_settings()
    except ProfileError as exc:
        raise RetrievalError(str(exc)) from None
    if mode == "ibrido":
        return HybridRetriever(settings=settings, **options)
    if mode is None and settings.backend == "fts5":
        return FTS5Retriever(**options)
    return QdrantEvidenceRetriever(settings=settings, **options)


def search_project_evidence(
    project_id: str,
    query: str,
    limit: int = 4,
    include_neighbors: bool = False,
    *,
    target: Literal["source", "form"] = "source",
    form_id: int | None = None,
    document_id: int | None = None,
    mode: Mode | None = None,
) -> list[dict] | None:
    if get_project(project_id) is None:
        return None
    if not query.strip():
        return []
    documents = build_retriever(
        project_id, limit, include_neighbors, target=target, form_id=form_id,
        document_id=document_id, mode=mode,
    ).invoke(query)
    return [document_evidence(document) for document in documents]
