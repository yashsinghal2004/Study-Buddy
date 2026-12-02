"""Composition root shared by the HTTP API and the MCP server."""

from __future__ import annotations

from dataclasses import dataclass

from study_buddy.auth.service import AuthService
from study_buddy.config import Settings
from study_buddy.llm.factory import build_llm
from study_buddy.persistence.repository import Repository
from study_buddy.rag.retrieval import Embedder, Reranker
from study_buddy.services import StudyBuddyService


def build_embedder(settings: Settings) -> Embedder | None:
    if not settings.embedding_model:
        return None
    from study_buddy.rag.embedding import FastEmbedEmbedder

    return FastEmbedEmbedder(settings.embedding_model)


def build_reranker(settings: Settings) -> Reranker | None:
    if not settings.reranker_model:
        return None
    from study_buddy.rag.embedding import FastEmbedReranker

    return FastEmbedReranker(settings.reranker_model)


@dataclass
class Container:
    repo: Repository
    service: StudyBuddyService
    auth: AuthService


def build_container(settings: Settings) -> Container:
    # DB_CREATE_SCHEMA=false when Alembic owns the schema (Postgres / production).
    repo = Repository(settings.database_url, create_schema=settings.db_create_schema)
    service = StudyBuddyService(
        settings=settings,
        llm=build_llm(settings),
        repo=repo,
        embedder=build_embedder(settings),
        reranker=build_reranker(settings),
    )
    return Container(repo=repo, service=service, auth=AuthService(settings, repo))
