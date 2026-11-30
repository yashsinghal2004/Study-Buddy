"""Thin HTTP client the Streamlit UI uses to talk to the API."""

from __future__ import annotations

from typing import Any

import httpx


class ApiError(RuntimeError):
    pass


class StudyBuddyClient:
    def __init__(self, base_url: str, api_key: str | None = None, timeout: float = 120.0) -> None:
        headers = {"X-API-Key": api_key} if api_key else {}
        self._http = httpx.Client(base_url=base_url, headers=headers, timeout=timeout)

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            resp = self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise ApiError(f"Cannot reach the API: {exc}") from exc
        if resp.status_code >= 400:
            try:
                message = resp.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                message = resp.text
            raise ApiError(message)
        return resp.json()

    def create_quiz(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/v1/quizzes", json=payload)

    def grade(self, quiz_id: str, answers: dict[str, str]) -> dict[str, Any]:
        return self._request("POST", f"/v1/quizzes/{quiz_id}/grade", json={"answers": answers})

    def upload(self, filename: str, data: bytes) -> dict[str, Any]:
        return self._request("POST", "/v1/documents", files={"file": (filename, data)})

    def documents(self) -> list[dict[str, Any]]:
        return self._request("GET", "/v1/documents")

    def progress(self) -> list[dict[str, Any]]:
        return self._request("GET", "/v1/progress")
