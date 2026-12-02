"""Read-only MCP server: lets an MCP client (Claude Desktop, Cursor, agents) use *your* notes.

Run it over stdio:  ``study-buddy-mcp``  (needs ``pip install '.[mcp]'``).

Design choices
- Read-only tools only. Quiz generation and grading stay in the application, where the
  quality gates, answer secrecy and spaced-repetition bookkeeping live.
- The server acts as exactly one user, fixed at start-up (never a tool argument the model can
  change): ``STUDY_BUDDY_TOKEN`` when AUTH_ENABLED=true, otherwise the single "public" user.
- Returned note text passes the same prompt-injection sanitiser as quiz generation, because
  anything a tool returns is untrusted input to the client's model.
"""

from __future__ import annotations

import importlib
import os
from typing import Any

from study_buddy.auth import security
from study_buddy.bootstrap import build_container
from study_buddy.config import Settings, get_settings
from study_buddy.exceptions import ConfigurationError, StudyBuddyError
from study_buddy.generation import guardrails
from study_buddy.services import StudyBuddyService


def resolve_user(settings: Settings, token: str | None) -> str:
    if not settings.auth_enabled:
        return security.PUBLIC_USER
    if not token or settings.jwt_secret is None:
        raise ConfigurationError(
            "AUTH_ENABLED=true: set STUDY_BUDDY_TOKEN to a valid access token."
        )
    return security.decode_token(token, settings.jwt_secret.get_secret_value())


def build_server(service: StudyBuddyService, user_id: str, *, sanitize: bool = True) -> Any:
    try:
        from mcp.types import ToolAnnotations
    except ImportError as exc:
        raise ConfigurationError("MCP support needs: pip install '.[mcp]'") from exc
    # mcp >= 2 renamed FastMCP to MCPServer; support both generations of the SDK.
    try:
        server_cls = importlib.import_module("mcp.server.mcpserver").MCPServer
    except (ImportError, AttributeError):
        server_cls = importlib.import_module("mcp.server.fastmcp").FastMCP

    mcp = server_cls("study-buddy")
    read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)

    @mcp.tool(annotations=read_only)
    async def list_documents() -> list[dict[str, Any]]:
        """List the study documents the user has uploaded (id, filename, chunk count)."""
        docs = await service.list_documents(user_id)
        return [d.model_dump(mode="json") for d in docs]

    @mcp.tool(annotations=read_only)
    async def search_notes(document_id: str, query: str, k: int = 5) -> list[dict[str, Any]]:
        """Search one uploaded document with hybrid retrieval (BM25 + dense + reranking).

        Returns the most relevant passages with page numbers so answers can cite the notes.
        """
        try:
            hits = await service.search_notes(user_id, document_id, query, max(1, min(k, 10)))
        except StudyBuddyError as exc:
            raise ValueError(str(exc)) from exc
        out = []
        for h in hits:
            text = guardrails.sanitize_context(h.text, enabled=sanitize).text
            out.append({**h.model_dump(), "text": text})
        return out

    @mcp.tool(annotations=read_only)
    async def get_due_topics() -> list[dict[str, Any]]:
        """Topics whose spaced-repetition review is due now, most overdue first."""
        rows = await service.progress(user_id)
        return [r.model_dump(mode="json") for r in rows if r.due]

    @mcp.tool(annotations=read_only)
    async def get_progress() -> list[dict[str, Any]]:
        """Per-topic attempts, average score and next scheduled review."""
        return [r.model_dump(mode="json") for r in await service.progress(user_id)]

    return mcp


def run() -> None:
    settings = get_settings()
    container = build_container(settings)
    user_id = resolve_user(settings, os.environ.get("STUDY_BUDDY_TOKEN"))
    server = build_server(container.service, user_id, sanitize=settings.guardrails_enabled)
    try:
        server.run(transport="stdio")
    finally:
        container.repo.dispose()


if __name__ == "__main__":
    run()
