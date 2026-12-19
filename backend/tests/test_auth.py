
import time
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app import auth


PROJECT_URL = "https://ydmaxcgqtrshlguemucy.supabase.co"
ISSUER = f"{PROJECT_URL}/auth/v1"
USER_ID = str(uuid4())

PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())
PUBLIC_KEY = PRIVATE_KEY.public_key()


class FakeSigningKey:
    key = PUBLIC_KEY


class FakeJwksClient:
    def get_signing_key_from_jwt(self, token):
        return FakeSigningKey()


@pytest.fixture
def supabase_auth(monkeypatch):
    settings = SimpleNamespace(
        auth_mode="supabase",
        supabase_url=PROJECT_URL,
    )

    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    monkeypatch.setattr(
        auth,
        "_get_jwks_client",
        lambda url: FakeJwksClient(),
    )


def make_token(**overrides):
    claims = {
        "sub": USER_ID,
        "email": "student@example.com",
        "iss": ISSUER,
        "aud": "authenticated",
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
    }
    claims.update(overrides)

    return jwt.encode(claims, PRIVATE_KEY, algorithm="ES256")


def test_valid_supabase_token(supabase_auth):
    identity = auth.get_identity(
        authorization=f"Bearer {make_token()}"
    )

    assert str(identity.auth_id) == USER_ID
    assert identity.email == "student@example.com"


@pytest.mark.parametrize(
    "claims",
    [
        {"aud": "wrong-audience"},
        {"iss": "https://wrong.example.com"},
        {"exp": int(time.time()) - 60},
        {"sub": "not-a-valid-uuid"},
    ],
)
def test_invalid_supabase_tokens_are_rejected(supabase_auth, claims):
    with pytest.raises(auth.HTTPException) as exc:
        auth.get_identity(
            authorization=f"Bearer {make_token(**claims)}"
        )

    assert exc.value.status_code == 401


def test_missing_bearer_token_is_rejected(supabase_auth):
    with pytest.raises(auth.HTTPException) as exc:
        auth.get_identity(
            authorization=None,
            x_user_id=None,
            x_user_email=None,
        )

    assert exc.value.status_code == 401


def test_wrong_signature_is_rejected(supabase_auth):
    other_key = ec.generate_private_key(ec.SECP256R1())

    token = jwt.encode(
        {
            "sub": USER_ID,
            "iss": ISSUER,
            "aud": "authenticated",
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
        },
        other_key,
        algorithm="ES256",
    )

    with pytest.raises(auth.HTTPException) as exc:
        auth.get_identity(authorization=f"Bearer {token}")

    assert exc.value.status_code == 401


def test_dev_authentication_still_works(monkeypatch):
    settings = SimpleNamespace(auth_mode="dev")

    monkeypatch.setattr(auth, "get_settings", lambda: settings)

    identity = auth.get_identity(
        authorization=None,
        x_user_id=USER_ID,
        x_user_email="student@example.com",
    )

    assert str(identity.auth_id) == USER_ID
    assert identity.email == "student@example.com"
