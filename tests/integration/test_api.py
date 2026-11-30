from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient

from study_buddy.api.app import create_app
from study_buddy.config import Settings

NOTES = (
    "Photosynthesis converts light energy into chemical energy inside the chloroplast. "
    "Chlorophyll absorbs sunlight and drives the splitting of water molecules. "
    "The Calvin cycle then fixes carbon dioxide into glucose using ATP and NADPH. "
    "Oxygen is released as a by-product of the light-dependent reactions."
)


def _make_quiz(client: TestClient, **overrides: object) -> dict:  # type: ignore[type-arg]
    body = {"topic": "Photosynthesis", "question_type": "mcq", "num_questions": 3, **overrides}
    resp = client.post("/v1/quizzes", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()  # type: ignore[no-any-return]


def test_health_and_metrics(client: TestClient) -> None:
    assert client.get("/health/live").json()["status"] == "ok"
    assert client.get("/health/ready").json()["status"] == "ready"
    assert "studybuddy_http_requests_total" in client.get("/metrics").text


def test_quiz_responses_never_leak_answers(client: TestClient) -> None:
    created = _make_quiz(client)
    raw = client.get(f"/v1/quizzes/{created['quiz']['id']}").text
    assert "correct_index" not in raw and "explanation" not in raw
    assert all(len(q["options"]) == 4 for q in created["quiz"]["questions"])


def test_full_flow_generate_grade_progress(client: TestClient) -> None:
    created = _make_quiz(client, question_type="fill_blank")
    quiz_id = created["quiz"]["id"]
    # Answer every question wrongly, then check results and progress bookkeeping.
    answers = {q["id"]: "definitely wrong" for q in created["quiz"]["questions"]}
    graded = client.post(f"/v1/quizzes/{quiz_id}/grade", json={"answers": answers}).json()
    assert graded["correct"] == 0 and graded["total"] == 3 and graded["next_review_at"]
    assert all(r["correct_answer"] for r in graded["results"])

    progress = client.get("/v1/progress").json()
    assert progress[0]["topic"] == "photosynthesis" and progress[0]["attempts"] == 1


def test_perfect_score_via_server_side_answers(client: TestClient) -> None:
    created = _make_quiz(client)
    quiz_id = created["quiz"]["id"]
    wrong = client.post(f"/v1/quizzes/{quiz_id}/grade", json={"answers": {}}).json()
    answers = {r["question_id"]: r["correct_answer"] for r in wrong["results"]}
    perfect = client.post(f"/v1/quizzes/{quiz_id}/grade", json={"answers": answers}).json()
    assert perfect["percentage"] == 100.0


def test_rag_document_flow(client: TestClient) -> None:
    up = client.post("/v1/documents", files={"file": ("bio.txt", NOTES.encode())})
    assert up.status_code == 201 and up.json()["chunks"] >= 1
    doc_id = up.json()["id"]
    assert client.get("/v1/documents").json()[0]["id"] == doc_id

    created = _make_quiz(client, document_id=doc_id, question_type="fill_blank", num_questions=2)
    assert created["quiz"]["document_id"] == doc_id
    assert created["stats"]["rejected_ungrounded"] == 0


def test_error_contract(client: TestClient) -> None:
    missing = client.get("/v1/quizzes/nope")
    assert missing.status_code == 404
    assert set(missing.json()["error"]) == {"code", "message", "request_id"}
    assert missing.headers["x-request-id"] == missing.json()["error"]["request_id"]

    assert client.post("/v1/quizzes", json={"topic": "x"}).status_code == 422
    assert (
        client.post("/v1/quizzes", json={"topic": "ok topic", "num_questions": 99}).status_code
        == 422
    )
    bad_doc = client.post("/v1/documents", files={"file": ("a.exe", b"x")})
    assert bad_doc.status_code == 422 and bad_doc.json()["error"]["code"] == "ingestion_error"
    unknown_doc = client.post("/v1/quizzes", json={"topic": "ok topic", "document_id": "zzz"})
    assert unknown_doc.status_code == 404


def test_upload_size_limit(make_settings: Callable[..., Settings]) -> None:
    small = make_settings(max_upload_mb=1)
    with TestClient(create_app(small)) as c:
        resp = c.post("/v1/documents", files={"file": ("big.txt", b"a" * (1024 * 1024 + 10))})
        assert resp.status_code == 413


def test_api_key_enforced_only_when_configured(make_settings: Callable[..., Settings]) -> None:
    secured = make_settings(api_key="s3cret")
    with TestClient(create_app(secured)) as c:
        assert c.get("/health/live").status_code == 200  # ops endpoints stay open
        assert c.get("/v1/progress").status_code == 401
        assert c.get("/v1/progress", headers={"X-API-Key": "wrong"}).status_code == 401
        assert c.get("/v1/progress", headers={"X-API-Key": "s3cret"}).status_code == 200


def test_rate_limit(make_settings: Callable[..., Settings]) -> None:
    limited = make_settings(rate_limit_per_minute=3)
    with TestClient(create_app(limited)) as c:
        codes = [c.get("/v1/progress").status_code for _ in range(5)]
        assert codes[:3] == [200, 200, 200] and codes[3:] == [429, 429]
        assert c.get("/health/live").status_code == 200
