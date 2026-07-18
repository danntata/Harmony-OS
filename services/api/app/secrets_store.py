"""First-boot secret generation. Secrets live in a docker volume, never in git."""

from __future__ import annotations

import os
import secrets
from collections.abc import Callable
from functools import cached_property
from pathlib import Path


class SecretsStore:
    def __init__(self, directory: Path) -> None:
        self._dir = directory
        self._dir.mkdir(parents=True, exist_ok=True)

    @cached_property
    def jwt_secret(self) -> str:
        return self._load_or_create("jwt_secret", lambda: secrets.token_hex(32).encode()).decode()

    @cached_property
    def vault_key(self) -> bytes:
        return self._load_or_create("vault.key", lambda: secrets.token_bytes(32))

    def _load_or_create(self, name: str, generate: Callable[[], bytes]) -> bytes:
        path = self._dir / name
        if path.exists():
            return path.read_bytes()
        value = generate()
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, value)
        finally:
            os.close(fd)
        return value
