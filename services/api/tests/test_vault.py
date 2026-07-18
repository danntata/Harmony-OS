import os

import httpx
import pytest
from cryptography.exceptions import InvalidTag

from app.vault import decrypt, encrypt
from tests.conftest import auth_header, bootstrap_owner


def test_encrypt_decrypt_round_trip() -> None:
    key = os.urandom(32)
    nonce, ciphertext = encrypt(key, "sk-broker-secret")
    assert decrypt(key, nonce, ciphertext) == "sk-broker-secret"


def test_decrypt_with_wrong_key_fails() -> None:
    nonce, ciphertext = encrypt(os.urandom(32), "sk-broker-secret")
    with pytest.raises(InvalidTag):
        decrypt(os.urandom(32), nonce, ciphertext)


async def test_store_list_masked_then_delete(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    h = auth_header(token)

    stored = await client.post(
        "/v1/vault/keys", json={"name": "binance", "secret": "sk-123"}, headers=h
    )
    assert stored.status_code == 201
    body = stored.json()
    assert body["name"] == "binance"
    assert "secret" not in body  # never echoed
    key_id = body["id"]

    listed = await client.get("/v1/vault/keys", headers=h)
    assert listed.status_code == 200
    rows = listed.json()
    assert len(rows) == 1
    assert rows[0]["name"] == "binance"
    assert "secret" not in rows[0]
    assert "ciphertext" not in rows[0]

    deleted = await client.delete(f"/v1/vault/keys/{key_id}", headers=h)
    assert deleted.status_code == 204
    assert (await client.get("/v1/vault/keys", headers=h)).json() == []


async def test_vault_requires_owner(client: httpx.AsyncClient) -> None:
    resp = await client.post("/v1/vault/keys", json={"name": "x", "secret": "y"})
    assert resp.status_code == 401


async def test_audit_records_login_and_vault_write(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    h = auth_header(token)
    await client.post("/v1/vault/keys", json={"name": "kraken", "secret": "sk-9"}, headers=h)

    audit = await client.get("/v1/audit", headers=h)
    assert audit.status_code == 200
    actions = {row["action"] for row in audit.json()}
    assert "auth.bootstrap" in actions
    assert "vault.store" in actions
