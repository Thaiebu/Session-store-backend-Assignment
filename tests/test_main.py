import json
from uuid import UUID
import pytest
from fastapi.testclient import TestClient

import main

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def clear_store():
    """Clear the in-memory sessions store before each test to ensure isolation."""
    with main.store_lock:
        main.sessions.clear()
    yield


def test_create_session():
    resp = client.post("/sessions")
    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert "created_at" in data
    assert data["message_count"] == 0
    # ensure session exists in backend store
    sid = data["id"]
    assert sid in main.sessions


def test_add_and_get_message():
    # create session
    r = client.post("/sessions")
    sid = r.json()["id"]

    # add a message
    payload = {"role": "user", "content": "Hello!"}
    add_resp = client.post(f"/sessions/{sid}/messages", json=payload)
    assert add_resp.status_code == 201
    msg = add_resp.json()
    assert msg["role"] == "user"
    assert msg["content"] == "Hello!"
    assert "id" in msg
    assert "created_at" in msg

    # get messages
    get_resp = client.get(f"/sessions/{sid}/messages")
    assert get_resp.status_code == 200
    msgs = get_resp.json()
    assert isinstance(msgs, list)
    assert len(msgs) == 1
    assert msgs[0]["content"] == "Hello!"


def test_add_message_to_missing_session_returns_404():
    fake_id = "00000000-0000-0000-0000-000000000000"
    payload = {"role": "user", "content": "Hi"}
    resp = client.post(f"/sessions/{fake_id}/messages", json=payload)
    assert resp.status_code == 404


def test_get_messages_from_missing_session_returns_404():
    fake_id = "00000000-0000-0000-0000-000000000000"
    resp = client.get(f"/sessions/{fake_id}/messages")
    assert resp.status_code == 404


def test_list_and_delete_sessions():
    # create two sessions
    r1 = client.post("/sessions")
    r2 = client.post("/sessions")
    ids = [r1.json()["id"], r2.json()["id"]]

    list_resp = client.get("/sessions")
    assert list_resp.status_code == 200
    listed = list_resp.json()
    found_ids = {str(s["id"]) for s in listed}
    # The response contains UUIDs as strings; compare set intersection
    assert set(ids).issubset(found_ids)

    # delete first session
    del_resp = client.delete(f"/sessions/{ids[0]}")
    assert del_resp.status_code == 204
    # ensure it's removed
    with main.store_lock:
        assert ids[0] not in main.sessions


def test_pagination_limit_and_offset_behavior():
    # create session
    r = client.post("/sessions")
    sid = r.json()["id"]

    # add 5 messages in chronological order
    for i in range(5):
        payload = {"role": "user", "content": f"m{i}"}
        client.post(f"/sessions/{sid}/messages", json=payload)

    # without limit should return all
    all_resp = client.get(f"/sessions/{sid}/messages")
    assert all_resp.status_code == 200
    all_msgs = [m["content"] for m in all_resp.json()]
    assert all_msgs == ["m0", "m1", "m2", "m3", "m4"]

    # limit=2 should return most recent 2 messages (m3,m4)
    lim_resp = client.get(f"/sessions/{sid}/messages?limit=2")
    assert lim_resp.status_code == 200
    lim_msgs = [m["content"] for m in lim_resp.json()]
    assert lim_msgs == ["m3", "m4"]

    # limit=2 offset=1 should skip the most recent 1 and return previous 2 (m2,m3)
    lim_off_resp = client.get(f"/sessions/{sid}/messages?limit=2&offset=1")
    assert lim_off_resp.status_code == 200
    lim_off_msgs = [m["content"] for m in lim_off_resp.json()]
    assert lim_off_msgs == ["m2", "m3"]

    # offset without limit should skip from oldest side: offset=2 -> returns m2,m3,m4
    off_only = client.get(f"/sessions/{sid}/messages?offset=2")
    assert off_only.status_code == 200
    off_msgs = [m["content"] for m in off_only.json()]
    assert off_msgs == ["m2", "m3", "m4"]


def test_message_validation_empty_content():
    r = client.post("/sessions")
    sid = r.json()["id"]
    payload = {"role": "user", "content": ""}
    resp = client.post(f"/sessions/{sid}/messages", json=payload)
    # Pydantic validation -> 422 Unprocessable Entity
    assert resp.status_code == 422


