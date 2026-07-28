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


def _es256_setup():  # type: ignore[no-untyped-def]
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    private_key = ec.generate_private_key(ec.SECP256R1())
    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )

    class StubJwks:
        def get_signing_key_from_jwt(self, token: str):  # type: ignore[no-untyped-def]
            return pyjwt.PyJWK.from_json(
                pyjwt.algorithms.ECAlgorithm.to_jwk(serialization.load_pem_public_key(public_pem))
            )

    return private_key, StubJwks()


def test_es256_token_verifies_via_jwks() -> None:
    private_key, jwks = _es256_setup()
    token = pyjwt.encode(
        {
            "sub": "22222222-2222-2222-2222-222222222222",
            "aud": "authenticated",
            "iss": ISSUER,
            "exp": datetime.now(UTC) + timedelta(hours=1),
        },
        private_key,
        algorithm="ES256",
    )
    claims = verify_token(token, secret=SECRET, issuer=ISSUER, jwks_client=jwks)
    assert claims.tenant_id == "22222222-2222-2222-2222-222222222222"


def test_es256_without_jwks_client_rejected() -> None:
    private_key, _ = _es256_setup()
    token = pyjwt.encode(
        {
            "sub": "x",
            "aud": "authenticated",
            "iss": ISSUER,
            "exp": datetime.now(UTC) + timedelta(hours=1),
        },
        private_key,
        algorithm="ES256",
    )
    with pytest.raises(AuthError):
        verify_token(token, secret=SECRET, issuer=ISSUER)  # no JWKS resolver


def test_unsupported_algorithm_rejected() -> None:
    token = pyjwt.encode(
        {"sub": "x", "aud": "authenticated", "iss": ISSUER, "exp": datetime.now(UTC) + timedelta(hours=1)},
        SECRET,
        algorithm="HS512",
    )
    with pytest.raises(AuthError):
        verify_token(token, secret=SECRET, issuer=ISSUER)
