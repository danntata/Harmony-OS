"""AES-256-GCM encryption for secrets at rest. The key comes from SecretsStore."""

from __future__ import annotations

import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def encrypt(key: bytes, plaintext: str) -> tuple[bytes, bytes]:
    """Returns (nonce, ciphertext). A fresh 96-bit nonce per call."""
    nonce = os.urandom(12)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext.encode(), None)
    return nonce, ciphertext


def decrypt(key: bytes, nonce: bytes, ciphertext: bytes) -> str:
    return AESGCM(key).decrypt(nonce, ciphertext, None).decode()
