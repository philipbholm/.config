import base64
import os
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt

KEY_PATH = Path(os.environ["LEGACY_STATE"]) / "signing-key.pem"
KID = "offline-key-1"


def _private_key():
    if not KEY_PATH.exists():
        KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        KEY_PATH.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
    return serialization.load_pem_private_key(KEY_PATH.read_bytes(), password=None)


def _b64(number: int) -> str:
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def jwks() -> dict:
    public = _private_key().public_key().public_numbers()
    return {
        "keys": [
            {"kty": "RSA", "alg": "RS256", "use": "sig", "kid": KID, "n": _b64(public.n), "e": _b64(public.e)}
        ]
    }


def user_token(username: str | None = None, user_id: str | None = None, days: int = 30) -> str:
    username = username or os.environ["OFFLINE_USERNAME"]
    user_id = user_id or os.environ["OFFLINE_USER_ID"]
    now = int(time.time())
    claims = {
        "sub": f"sub-{username}",
        "iss": os.environ["OFFLINE_ISSUER"],
        "aud": os.environ["OFFLINE_CLIENT_ID"],
        "token_use": "id",
        "auth_time": now,
        "iat": now,
        "exp": now + days * 86400,
        "cognito:username": username,
        "email": f"{username}@example.test",
        "email_verified": True,
        "ledidi:user_id": user_id,
        "origin_jti": f"jti-{username}",
    }
    pem = KEY_PATH.read_bytes() if KEY_PATH.exists() else None
    if pem is None:
        _private_key()
        pem = KEY_PATH.read_bytes()
    return jwt.encode(claims, pem.decode(), algorithm="RS256", headers={"kid": KID})


if __name__ == "__main__":
    print(user_token())
