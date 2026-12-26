"""Integration tests against PostgreSQL through the real API and the real migration."""

import json
import time

from epsilon_id import epsilon_id_token, sign_in, sign_out

from driftgauge import synthetic

API = "/api/v1"


def _import(client, export):
    return client.post(f"{API}/imports", files={
        "file": ("export.json", json.dumps(export).encode(), "application/json")})


def _seed(client):
    today = client.get(f"{API}/auth/me").json()["today"]
    from datetime import date

    day = date.fromisoformat(today)
    r = _import(client, synthetic.sample_export(day))
    assert r.status_code == 201, r.text
    for d, payload in synthetic.sample_checkins(day).items():
        assert client.put(f"{API}/checkins/{d}", json=payload).status_code == 200
    return r.json()


def test_health_and_only_versioned_routes(client):
    assert client.get(f"{API}/health").json()["status"] == "ok"
    paths = client.get(f"{API}/openapi.json").json()["paths"]
    assert paths and all(p.startswith("/api/v1/") for p in paths)


def test_sign_in_is_epsilon_id_only(client, account):
    me = client.get(f"{API}/auth/me").json()
    assert set(me) == {"timezone", "demo", "demo_mode", "today"} and me["demo"] is False
    # There is no DriftGauge login, registration or password route to call.
    paths = client.get(f"{API}/openapi.json").json()["paths"]
    assert not [p for p in paths if "register" in p or "login" in p or "password" in p]
    config = client.get(f"{API}/auth/config").json()
    assert config["provider"] == "epsilon-id" and config["demo"] is False

    # The same Epsilon ID user always reaches the same records; a new one starts empty.
    client.put(f"{API}/checkins/2026-01-01", json={"mood": 5})
    sign_in(client, account["subject"])
    assert len(client.get(f"{API}/checkins").json()) == 1
    sign_in(client)
    assert all(not c["granted"] for c in client.get(f"{API}/consents").json())

    # Time zone is an app setting kept here; identity fields are not.
    sign_in(client, account["subject"])
    assert client.put(f"{API}/account/settings", json={"timezone": "Europe/Bratislava"}
                      ).json()["timezone"] == "Europe/Bratislava"
    assert client.put(f"{API}/account/settings", json={"timezone": "Mars/Olympus"}
                      ).status_code == 422
    assert client.put(f"{API}/account/settings", json={"timezone": "UTC", "email": "a@b.example"}
                      ).json().get("email") is None


def test_session_tokens_are_checked(client, account):
    from cryptography.hazmat.primitives.asymmetric import rsa

    subject = account["subject"]
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    bad = {
        "expired": epsilon_id_token(subject, exp=now - 120, nbf=now - 300),
        "not yet valid": epsilon_id_token(subject, nbf=now + 300),
        "another issuer": epsilon_id_token(subject, iss="https://clerk.elsewhere.test"),
        "another site": epsilon_id_token(subject, azp="https://evil.example"),
        "pending session": epsilon_id_token(subject, sts="pending"),
        "no subject": epsilon_id_token(subject, sub=None),
        "not a user": epsilon_id_token("org_123"),
        "no expiry": epsilon_id_token(subject, exp=None),
        "wrong key": epsilon_id_token(subject, key=other_key),
        "shared secret": epsilon_id_token(subject, key="x" * 40, algorithm="HS256"),
        "garbage": "a.b.c",
        "opaque": "nope",
    }
    sign_out(client)
    assert client.get(f"{API}/auth/me").status_code == 401
    for why, token in bad.items():
        r = client.get(f"{API}/auth/me", headers={"authorization": f"Bearer {token}"})
        assert r.status_code == 401, why
    # Native apps send no origin claim; that is accepted.
    native = epsilon_id_token(subject, azp=None)
    assert client.get(f"{API}/auth/me", headers={"authorization": f"Bearer {native}"}
                      ).status_code == 200
    # A token in a cookie is never read as an Epsilon ID session.
    client.cookies.set("dg_session", native)
    assert client.get(f"{API}/auth/me").status_code == 401


def test_sign_in_is_refused_when_epsilon_id_is_not_configured(client, account, monkeypatch):
    from driftgauge.config import get_settings

    monkeypatch.setattr(get_settings(), "clerk_issuer", "")
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.get(f"{API}/auth/config").json()["configured"] is False
    # A malformed key is "not set up", never a server error.
    monkeypatch.setattr(get_settings(), "clerk_publishable_key", "${NOT_SUBSTITUTED}")
    config = client.get(f"{API}/auth/config").json()
    assert config["configured"] is False and config["clerk_publishable_key"] is None
    assert client.get(f"{API}/auth/me").status_code == 401


def test_nothing_is_processed_without_consent(client):
    sign_in(client)
    assert all(not c["granted"] for c in client.get(f"{API}/consents").json())
    assert _import(client, {"items": []}).status_code == 403
    assert client.put(f"{API}/checkins/2026-01-01", json={"mood": 5}).status_code == 403
    assert client.get(f"{API}/memoir/chapters").status_code == 403
    assert client.get(f"{API}/study/entries").status_code == 403
    assert client.get(f"{API}/meals/profile").status_code == 403
    assert client.post(f"{API}/consents/unknown/grant").status_code == 404


def test_demo_sample_is_hidden_outside_demo_mode(client):
    assert client.get(f"{API}/demo/sample-export").status_code == 404


def test_demo_runs_without_accounts_and_only_in_demo_mode(client, monkeypatch):
    from driftgauge.config import get_settings

    assert client.post(f"{API}/auth/demo").status_code == 404
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    assert synthetic.seed_demo() is True
    assert synthetic.seed_demo() is False  # seeding twice adds nothing
    assert client.get(f"{API}/health").json()["demo"] is True
    me = client.post(f"{API}/auth/demo", json={"token_response": True}).json()
    assert me["demo"] is True and me["token"]
    client.cookies.clear()
    bearer = {"Authorization": f"Bearer {me['token']}"}
    d = client.get(f"{API}/dashboard", headers=bearer).json()
    assert d["demo"] is True and d["alert"]
    assert client.get(f"{API}/memoir/chapters", headers=bearer).json()
    assert client.get(f"{API}/study/summary", headers=bearer).json()["phases"]
    assert client.get(f"{API}/meals/grocery-lists", headers=bearer).status_code == 200
    # The shared account stays put; deletion is tried in a private one.
    assert client.post(f"{API}/privacy/delete-account", json={"confirm": "DELETE"},
                       headers=bearer).status_code == 403

    # A private synthetic account: empty, cookie-held, and deletable.
    r = client.post(f"{API}/auth/demo", json={"fresh": True})
    cookie = r.headers["set-cookie"].lower()
    assert r.json()["demo"] is True and "httponly" in cookie and "samesite=strict" in cookie
    assert client.put(f"{API}/checkins/2026-01-01", json={"mood": 5}
                      ).status_code == 403  # nothing consented yet
    del client.headers["x-driftgauge-csrf"]
    assert client.post(f"{API}/consents/checkins/grant").status_code == 403
    client.headers["x-driftgauge-csrf"] = "1"
    assert client.post(f"{API}/consents/checkins/grant").status_code == 200
    assert client.put(f"{API}/checkins/2026-01-01", json={"mood": 5}).status_code == 200
    assert client.post(f"{API}/privacy/delete-account", json={"confirm": "yes"}
                       ).status_code == 422
    assert client.post(f"{API}/privacy/delete-account", json={"confirm": "DELETE"}
                       ).status_code == 200
    assert client.get(f"{API}/auth/me").status_code == 401

    # The demo door is capped, and shut again outside demo mode.
    monkeypatch.setattr(get_settings(), "max_demo_sandboxes", 1)
    assert client.post(f"{API}/auth/demo", json={"fresh": True}).status_code == 429
    monkeypatch.setattr(get_settings(), "demo_mode", False)
    assert client.get(f"{API}/dashboard", headers=bearer).status_code == 401
