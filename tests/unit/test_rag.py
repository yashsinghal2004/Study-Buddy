import pytest

from study_buddy.domain.models import Chunk
from study_buddy.exceptions import IngestionError
from study_buddy.rag.ingest import build_chunks, chunk_text, extract_pages
from study_buddy.rag.retrieval import HybridRetriever

TEXT = " ".join(f"Sentence number {i} talks about subject {i % 3}." for i in range(60))


def test_chunks_respect_size_and_overlap() -> None:
    chunks = chunk_text(TEXT, size=200, overlap=60)
    assert len(chunks) > 3
    assert all(len(c) <= 260 for c in chunks)  # one sentence of slack
    # overlap: end of chunk n reappears at start of chunk n+1
    last_sentence = chunks[0].split(". ")[-1]
    assert last_sentence.split()[0] in chunks[1]


def test_overlap_must_be_smaller_than_size() -> None:
    with pytest.raises(ValueError, match="overlap"):
        chunk_text("x", size=100, overlap=100)


def test_unsupported_and_empty_files() -> None:
    with pytest.raises(IngestionError, match="Unsupported"):
        extract_pages("notes.exe", b"x")
    with pytest.raises(IngestionError, match="No extractable"):
        extract_pages("empty.txt", b"   ")
    with pytest.raises(IngestionError, match="PDF"):
        extract_pages("bad.pdf", b"not a pdf")


def test_build_chunks_assigns_indexes() -> None:
    chunks = build_chunks("doc1", "a.md", TEXT.encode(), size=200, overlap=40)
    assert [c.index for c in chunks] == list(range(len(chunks)))
    assert {c.document_id for c in chunks} == {"doc1"}


def _chunks(*texts: str) -> list[Chunk]:
    return [Chunk(document_id="d", index=i, text=t) for i, t in enumerate(texts)]


def test_bm25_ranks_relevant_chunk_first() -> None:
    r = HybridRetriever(
        _chunks("cats purr and sleep", "databases store rows in tables", "rain falls from clouds")
    )
    assert r.search("how do databases store tables")[0].chunk.index == 1


def test_no_lexical_match_falls_back_to_document_order() -> None:
    r = HybridRetriever(_chunks("alpha beta", "gamma delta"))
    assert [h.chunk.index for h in r.search("zzz", k=2)] == [0, 1]


def test_empty_index() -> None:
    assert HybridRetriever([]).search("anything") == []


class _KeywordEmbedder:
    VOCAB = ("cat", "dog", "tax")

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(t.lower().count(w)) for w in self.VOCAB] for t in texts]


def test_hybrid_fusion_uses_dense_signal() -> None:
    r = HybridRetriever(_chunks("the cat sat", "the dog barked", "tax forms"), _KeywordEmbedder())
    assert r.search("dog", k=1)[0].chunk.index == 1
