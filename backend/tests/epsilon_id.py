"""Test stand-in for Epsilon ID (Clerk)."""

import secrets
import time

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

# A stand-in Epsilon ID (Clerk) instance: tokens are signed here with a key made for this
# run and the service is pointed at its public half. No real Clerk key is involved.
ISSUER = "https://clerk.driftgauge.test"
ORIGIN = "http://testserver"
SIGNING_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def epsilon_id_token(subject: str, key=SIGNING_KEY, algorithm: str = "RS256", **claims) -> str:
    now = int(time.time())
    body = {"sub": subject, "iss": ISSUER, "iat": now, "nbf": now - 1, "exp": now + 60,
            "azp": ORIGIN, "sid": "sess_test", **claims}
    return jwt.encode({k: v for k, v in body.items() if v is not None}, key,
                      algorithm=algorithm, headers={"kid": "test"})


def sign_in(client, subject: str | None = None) -> str:
    """Act as an Epsilon ID user, the way the web and macOS apps do: a bearer token."""
    subject = subject or f"user_{secrets.token_hex(12)}"
    client.cookies.clear()
    client.headers["authorization"] = f"Bearer {epsilon_id_token(subject)}"
    return subject


def sign_out(client) -> None:
    client.cookies.clear()
    client.headers.pop("authorization", None)
