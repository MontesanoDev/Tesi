"""Reciprocal Rank Fusion of FTS5 and Qdrant: the arithmetic by hand, then the real engines."""

import pytest
from test_vector_retrieval import database, embeddings, shared, source  # noqa: F401

from app import retrieval
from app.retrieval_settings import RetrievalError, RetrievalInput, save_settings


def items(*names):
    return [{"chunk_id": name, "file_id": n, "chunk_index": 0} for n, name in enumerate(names)]


def test_rrf_by_hand():
    """Lexical A, B, C; dense C, A, D; k = 60.

    A = 1/61 + 1/62 = 0.0163934 + 0.0161290 = 0.0325225
    C = 1/63 + 1/61 = 0.0158730 + 0.0163934 = 0.0322665
    B = 1/62        = 0.0161290
    D = 1/63        = 0.0158730"""
    fused = retrieval.reciprocal_rank_fusion([items("A", "B", "C"), items("C", "A", "D")])
    assert [item["chunk_id"] for item in fused] == ["A", "C", "B", "D"]
    assert [round(item["relevance"], 7) for item in fused] == [
        0.0325225, 0.0322665, 0.0161290, 0.0158730]


def test_rrf_uses_positions_only_and_keeps_ties_in_order():
    first = [{**item, "relevance": score} for item, score in zip(items("A", "B"), (900, 1))]
    second = [{**item, "relevance": score} for item, score in zip(items("X", "Y"), (0.2, 0.1))]
    assert [i["chunk_id"] for i in retrieval.reciprocal_rank_fusion([first, second])] == [
        "A", "X", "B", "Y"]
    assert [i["chunk_id"] for i in retrieval.reciprocal_rank_fusion([[], second])] == ["X", "Y"]
    assert retrieval.reciprocal_rank_fusion([[], []]) == []


def engine(**options):
    return type(retrieval.build_retriever("alpha", **options)).__name__


def test_the_mode_is_a_parameter_and_the_default_stays_the_saved_one(embeddings, monkeypatch):  # noqa: F811
    names = {"bm25": "FTS5Retriever", "denso": "QdrantEvidenceRetriever",
             "ibrido": "HybridRetriever"}
    for saved, default in (("fts5", "FTS5Retriever"), ("qdrant", "QdrantEvidenceRetriever")):
        save_settings(RetrievalInput(backend=saved))
        monkeypatch.delenv(retrieval.MODE_VARIABLE, raising=False)
        assert engine() == default
        for mode, name in names.items():
            assert engine(mode=mode) == name
            monkeypatch.setenv(retrieval.MODE_VARIABLE, mode)
            assert engine() == name
            monkeypatch.delenv(retrieval.MODE_VARIABLE)
    monkeypatch.setenv(retrieval.MODE_VARIABLE, "misto")
    with pytest.raises(RetrievalError, match="bm25, denso o ibrido"):
        engine()


def test_hybrid_fuses_the_rankings_of_the_two_engines(embeddings):  # noqa: F811
    for text in ("Scadenza 30 giugno", "Il termine per le offerte è vicino", "Marca da bollo"):
        source(text=text)
    source("beta", "Scadenza di un altro progetto")
    shared()
    query = "Scadenza offerte"
    found = {mode: retrieval.search_project_evidence("alpha", query, 10, mode=mode)
             for mode in ("bm25", "denso", "ibrido")}
    expected = retrieval.reciprocal_rank_fusion([found["bm25"], found["denso"]])
    assert [(i["chunk_id"], i["relevance"]) for i in found["ibrido"]] == [
        (i["chunk_id"], i["relevance"]) for i in expected]
    assert {i["scope"] for i in found["ibrido"]} <= {"project:alpha", "global"}
    assert retrieval.search_project_evidence("alpha", " ", 4, mode="ibrido") == []
    assert retrieval.search_project_evidence("manca", query, 4, mode="ibrido") is None
