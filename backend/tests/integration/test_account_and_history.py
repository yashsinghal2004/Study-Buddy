from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from study_buddy.api.app import create_app
from study_buddy.config import Settings

PASSWORD = "correct horse battery"
NOTES = b"Photosynthesis converts light into chemical energy inside the chloroplast. " * 3


@pytest.fixture
def secured(make_settings: Callable[..., Settings]) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings(auth_enabled=True, jwt_secret="x" * 40))) as c:
        yield c


def _signup(c: TestClient, email: str) -> dict[str, str]:
    r = c.post("/v1/auth/register", json={"email": email, "password": PASSWORD})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_config_and_me_in_single_user_mode(client: TestClient) -> None:
    assert client.get("/v1/config").json() == {"auth_enabled": False, "allow_registration": False}
    me = client.get("/v1/me").json()
    assert me["user_id"] == "public" and me["email"] is None
    assert client.post("/v1/account/delete", json={"password": "x"}).status_code == 409


def test_config_is_public_and_me_needs_a_login(secured: TestClient) -> None:
    assert secured.get("/v1/config").json() == {"auth_enabled": True, "allow_registration": True}
    assert secured.get("/v1/me").status_code == 401
    h = _signup(secured, "me@example.com")
    assert secured.get("/v1/me", headers=h).json()["email"] == "me@example.com"


def test_quiz_history_is_newest_first_scored_and_private(secured: TestClient) -> None:
    alice, bob = _signup(secured, "a@example.com"), _signup(secured, "b@example.com")
    first = secured.post("/v1/quizzes", json={"topic": "Alpha topic"}, headers=alice).json()
    second = secured.post(
        "/v1/quizzes", json={"topic": "Beta topic", "difficulty": "hard"}, headers=alice
    ).json()
    secured.post(f"/v1/quizzes/{first['quiz']['id']}/grade", json={"answers": {}}, headers=alice)

    rows = secured.get("/v1/quizzes", headers=alice).json()
    assert [r["topic"] for r in rows] == ["Beta topic", "Alpha topic"]
    assert rows[0]["id"] == second["quiz"]["id"] and rows[0]["difficulty"] == "hard"
    assert rows[0]["attempts"] == 0 and rows[0]["last_percentage"] is None
    assert rows[1]["attempts"] == 1 and rows[1]["last_percentage"] == 0.0
    assert rows[1]["num_questions"] == len(first["quiz"]["questions"])
    assert secured.get("/v1/quizzes", headers=bob).json() == []
    assert len(secured.get("/v1/quizzes?limit=1", headers=alice).json()) == 1
    assert secured.get("/v1/quizzes?limit=0", headers=alice).status_code == 422


def test_review_topic_remembers_its_notes(client: TestClient) -> None:
    doc = client.post("/v1/documents", files={"file": ("n.txt", NOTES)}).json()
    quiz = client.post(
        "/v1/quizzes", json={"topic": "Photosynthesis", "document_id": doc["id"]}
    ).json()["quiz"]
    client.post(f"/v1/quizzes/{quiz['id']}/grade", json={"answers": {}})
    [row] = client.get("/v1/progress").json()
    assert row["document_id"] == doc["id"]


def test_change_password_requires_the_current_one(secured: TestClient) -> None:
    h = _signup(secured, "pw@example.com")
    bad = secured.post(
        "/v1/auth/password",
        json={"current_password": "wrong-password", "new_password": "a brand new passphrase"},
        headers=h,
    )
    assert bad.status_code == 401
    ok = secured.post(
        "/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "a brand new passphrase"},
        headers=h,
    )
    assert ok.status_code == 204
    old = secured.post("/v1/auth/login", json={"email": "pw@example.com", "password": PASSWORD})
    new = secured.post(
        "/v1/auth/login", json={"email": "pw@example.com", "password": "a brand new passphrase"}
    )
    assert old.status_code == 401 and new.status_code == 200


def test_delete_account_erases_everything_and_only_that_account(secured: TestClient) -> None:
    alice, bob = _signup(secured, "alice@example.com"), _signup(secured, "bob@example.com")
    doc = secured.post("/v1/documents", files={"file": ("n.txt", NOTES)}, headers=alice).json()
    quiz = secured.post(
        "/v1/quizzes", json={"topic": "Photosynthesis", "document_id": doc["id"]}, headers=alice
    ).json()["quiz"]
    secured.post(f"/v1/quizzes/{quiz['id']}/grade", json={"answers": {}}, headers=alice)
    secured.post("/v1/quizzes", json={"topic": "Bob only"}, headers=bob)

    wrong = secured.post("/v1/account/delete", json={"password": "not my password"}, headers=alice)
    assert wrong.status_code == 401
    gone = secured.post("/v1/account/delete", json={"password": PASSWORD}, headers=alice)
    assert gone.status_code == 204

    assert secured.get("/v1/documents", headers=alice).status_code == 401  # token now dead
    assert (
        secured.post(
            "/v1/auth/login", json={"email": "alice@example.com", "password": PASSWORD}
        ).status_code
        == 401
    )
    assert len(secured.get("/v1/quizzes", headers=bob).json()) == 1  # Bob is untouched
