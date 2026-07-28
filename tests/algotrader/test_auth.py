"""JWT verification — pure, fail-closed (AT-001, ADR-047)."""

from datetime import UTC, datetime, timedelta

import jwt as pyjwt
import pytest

from algotrader.backend.app.auth import AuthError, TokenClaims, verify_token

SECRET = "test-secret"
ISSUER = "https://proj.supabase.co/auth/v1"


def make_token(
    *,
    sub: str | None = "11111111-1111-1111-1111-111111111111",
    aud: str = "authenticated",
    iss: str = ISSUER,
    exp_delta: timedelta = timedelta(hours=1),
    secret: str = SECRET,
    phone: str | None = "+919999999999",
) -> str:
    payload: dict[str, object] = {
        "aud": aud,
        "iss": iss,
        "exp": datetime.now(UTC) + exp_delta,
    }
    if sub is not None:
        payload["sub"] = sub
    if phone is not None:
        payload["phone"] = phone
    return pyjwt.encode(payload, secret, algorithm="HS256")


def test_valid_token_yields_claims() -> None:
    claims = verify_token(make_token(), secret=SECRET, issuer=ISSUER)
    assert isinstance(claims, TokenClaims)
    assert claims.tenant_id == "11111111-1111-1111-1111-111111111111"
    assert claims.phone == "+919999999999"
    assert claims.expires_at > datetime.now(UTC)


def test_expired_token_rejected() -> None:
    token = make_token(exp_delta=timedelta(hours=-1))
    with pytest.raises(AuthError):
        verify_token(token, secret=SECRET, issuer=ISSUER)


def test_tampered_signature_rejected() -> None:
    token = make_token(secret="wrong-secret")
    with pytest.raises(AuthError):
        verify_token(token, secret=SECRET, issuer=ISSUER)


def test_wrong_issuer_rejected() -> None:
    token = make_token(iss="https://evil.example.com")
    with pytest.raises(AuthError):
        verify_token(token, secret=SECRET, issuer=ISSUER)


def test_wrong_audience_rejected() -> None:
    token = make_token(aud="anon")
    with pytest.raises(AuthError):
        verify_token(token, secret=SECRET, issuer=ISSUER)


def test_missing_sub_rejected() -> None:
    token = make_token(sub=None)
    with pytest.raises(AuthError):
        verify_token(token, secret=SECRET, issuer=ISSUER)


def test_garbage_token_rejected() -> None:
    with pytest.raises(AuthError):
        verify_token("not-a-jwt", secret=SECRET, issuer=ISSUER)
