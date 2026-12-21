"""Verify the access tokens that Supabase Auth gives signed-in users.

The browser signs in with Supabase directly and sends its access token (a JWT)
as ``Authorization: Bearer ...``. The server never sees a password. Tokens are
checked against the project's signing keys, published at
``<SUPABASE_URL>/auth/v1/.well-known/jwks.json``, or against the legacy shared
JWT secret when one is configured.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import jwt
from jwt import PyJWKClient

AUDIENCE = "authenticated"


class AuthError(Exception):
    """The request carries no valid access token."""


@dataclass(frozen=True)
class User:
    id: UUID
    email: str


class TokenVerifier:
    def __init__(self, supabase_url: str, jwt_secret: str | None = None) -> None:
        self.issuer = supabase_url.rstrip("/") + "/auth/v1"
        self.secret = jwt_secret
        self._jwks = None if jwt_secret else PyJWKClient(self.issuer + "/.well-known/jwks.json")

    def verify(self, token: str) -> User:
        try:
            if self._jwks is None:
                key: object = self.secret
                algorithms = ["HS256"]
            else:
                key = self._jwks.get_signing_key_from_jwt(token).key
                algorithms = ["RS256", "ES256", "EdDSA"]
            claims = jwt.decode(
                token,
                key,  # type: ignore[arg-type]
                algorithms=algorithms,
                audience=AUDIENCE,
                issuer=self.issuer,
                options={"require": ["exp", "sub", "aud"]},
            )
            return User(id=UUID(claims["sub"]), email=str(claims.get("email", "")).lower())
        except (jwt.PyJWTError, ValueError, KeyError) as error:
            raise AuthError("Sign in again: the access token is invalid or expired.") from error


def bearer_token(header: str | None) -> str:
    if not header or not header.lower().startswith("bearer "):
        raise AuthError("Sign in to use the hosted workspace.")
    return header[7:].strip()
