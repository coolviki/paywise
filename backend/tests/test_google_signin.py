"""Google sign-in: only tokens signed by Google, for our Firebase project, are accepted."""
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from jose import jwt

from app.core.config import Settings, settings
from app.models import User
from app.services import auth_service
from app.services.auth_service import AuthService

PROJECT = settings.firebase_project_id


def _keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
            .sign(key, hashes.SHA256()))
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    return pem, cert.public_bytes(serialization.Encoding.PEM).decode()


GOOGLE_KEY, GOOGLE_CERT = _keypair()
OTHER_KEY, OTHER_CERT = _keypair()


@pytest.fixture(autouse=True)
def google(monkeypatch):
    """Stand-in for Google's certificate endpoint."""
    state = {"certs": {"k1": GOOGLE_CERT}, "calls": 0, "down": False}

    class FakeClient:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def get(self, url):
            state["calls"] += 1
            if state["down"]:
                raise httpx.ConnectError("down")
            return httpx.Response(200, json=state["certs"], headers={"cache-control": "public, max-age=1000"},
                                  request=httpx.Request("GET", url))

    monkeypatch.setattr(auth_service.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(AuthService, "_certs", {})
    monkeypatch.setattr(AuthService, "_certs_expire_at", 0)
    monkeypatch.setattr(AuthService, "_certs_fetched_at", 0)
    return state


def _claims(**changes):
    now = int(time.time())
    claims = {
        "iss": f"https://securetoken.google.com/{PROJECT}", "aud": PROJECT, "sub": "uid-1", "user_id": "uid-1",
        "iat": now - 10, "auth_time": now - 10, "exp": now + 3600, "email": "ravi@example.com",
        "email_verified": True, "name": "Ravi", "firebase": {"sign_in_provider": "google.com"}, **changes,
    }
    return {k: v for k, v in claims.items() if v is not None}


def _token(key=GOOGLE_KEY, kid="k1", alg="RS256", **changes):
    return jwt.encode(_claims(**changes), key, algorithm=alg, headers={"kid": kid} if kid else None)


def _sign_in(client, token):
    return client.post("/api/auth/google", json={"id_token": token})


def test_valid_token_signs_in(client, db):
    res = _sign_in(client, _token())
    assert res.status_code == 200, res.text
    assert res.json()["user"]["email"] == "ravi@example.com"
    me = client.get("/api/users/me", headers={"Authorization": f"Bearer {res.json()['access_token']}"})
    assert me.json()["name"] == "Ravi"


def _unsigned():
    import base64
    import json
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()  # noqa: E731
    return f"{part({'alg': 'none', 'kid': 'k1'})}.{part(_claims())}."


PAST, FUTURE = int(time.time()) - 7200, int(time.time()) + 7200


@pytest.mark.parametrize("make", [
    lambda: _token(key=OTHER_KEY),                             # forged: not Google's key
    lambda: _token(key="guess", alg="HS256"),                  # forged: different algorithm
    _unsigned,
    lambda: _token()[:-6] + "AAAAAA",                          # tampered signature
    lambda: _token(kid="unknown"),
    lambda: _token(kid=None),
    lambda: _token(exp=PAST),
    lambda: _token(exp=None),
    lambda: _token(iat=FUTURE),
    lambda: _token(auth_time=FUTURE),
    lambda: _token(aud="another-project"),
    lambda: _token(aud=None),
    lambda: _token(iss="https://securetoken.google.com/another-project"),
    lambda: _token(iss=None),
    lambda: _token(sub=""),
    lambda: _token(email=None),
    lambda: _token(email_verified=False),
    lambda: _token(firebase={"sign_in_provider": "password"}),
    lambda: "not-a-token",
    lambda: "",
])
def test_bad_tokens_are_rejected_and_create_nobody(client, db, make):
    res = _sign_in(client, make())
    assert res.status_code == 401, res.text
    assert db.query(User).count() == 0


def test_forged_token_cannot_sign_in_as_an_existing_admin(client, db):
    db.add(User(email="ravi@example.com", name="Ravi", auth_provider="google", is_admin=True))
    db.commit()
    assert _sign_in(client, _token(key=OTHER_KEY)).status_code == 401


def test_keys_are_cached_and_refetched_when_google_rotates_them(client, google, monkeypatch):
    assert _sign_in(client, _token()).status_code == 200
    assert _sign_in(client, _token()).status_code == 200
    assert google["calls"] == 1
    google["certs"] = {"k2": OTHER_CERT}
    # Unknown key ids can't trigger a fetch more than once a minute
    assert _sign_in(client, _token(key=OTHER_KEY, kid="k2")).status_code == 401
    assert google["calls"] == 1
    monkeypatch.setattr(AuthService, "_certs_fetched_at", time.time() - 61)
    assert _sign_in(client, _token(key=OTHER_KEY, kid="k2")).status_code == 200
    # The retired key no longer works
    assert _sign_in(client, _token()).status_code == 401


def test_google_unreachable_is_a_503_not_a_sign_in(client, google):
    google["down"] = True
    assert _sign_in(client, _token()).status_code == 503


def test_blank_project_id_falls_back_to_ours():
    assert Settings(firebase_project_id=" ").firebase_project_id == "paywise-f5617"
