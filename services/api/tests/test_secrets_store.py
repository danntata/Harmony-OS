import stat
from pathlib import Path

from app.secrets_store import SecretsStore


def test_generates_secrets_on_first_use(tmp_path: Path) -> None:
    store = SecretsStore(tmp_path)
    assert len(store.jwt_secret) == 64
    int(store.jwt_secret, 16)  # hex
    assert len(store.vault_key) == 32


def test_secrets_stable_across_instances(tmp_path: Path) -> None:
    first = SecretsStore(tmp_path)
    second = SecretsStore(tmp_path)
    assert first.jwt_secret == second.jwt_secret
    assert first.vault_key == second.vault_key


def test_secret_files_are_owner_only(tmp_path: Path) -> None:
    store = SecretsStore(tmp_path)
    _ = store.jwt_secret, store.vault_key
    for name in ("jwt_secret", "vault.key"):
        mode = stat.S_IMODE((tmp_path / name).stat().st_mode)
        assert mode == 0o600
