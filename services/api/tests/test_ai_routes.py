import httpx

from tests.conftest import auth_header, bootstrap_owner


async def test_list_supported_providers(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    resp = await client.get("/v1/ai/providers", headers=auth_header(token))
    assert resp.status_code == 200
    ids = {p["id"] for p in resp.json()}
    assert {"anthropic", "openai", "ollama", "openai-compatible"} <= ids
    anthropic = next(p for p in resp.json() if p["id"] == "anthropic")
    assert anthropic["requires_key"] is True
    ollama = next(p for p in resp.json() if p["id"] == "ollama")
    assert ollama["is_local"] is True and ollama["requires_key"] is False


async def test_local_profile_create_activate_and_propagate(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    h = auth_header(token)

    created = await client.post(
        "/v1/ai/profiles",
        headers=h,
        json={
            "name": "local-ollama",
            "provider": "ollama",
            "model": "llama3.1",
            "base_url": "http://ollama:11434",
            "deep_model": "llama3.1:70b",
            "quick_model": "llama3.1:8b",
        },
    )
    assert created.status_code == 201, created.text
    profile_id = created.json()["id"]
    assert created.json()["is_active"] is False

    activated = await client.post(f"/v1/ai/profiles/{profile_id}/activate", headers=h)
    assert activated.status_code == 200
    assert activated.json()["is_active"] is True

    active = await client.get("/v1/ai/profiles/active", headers=h)
    assert active.json()["name"] == "local-ollama"

    # Propagated descriptor is in redis for services to consume.
    raw = await client.get("/v1/ai/profiles/active", headers=h)
    assert raw.json()["deep_model"] == "llama3.1:70b"


async def test_cloud_profile_requires_key_ref(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    h = auth_header(token)
    resp = await client.post(
        "/v1/ai/profiles",
        headers=h,
        json={"name": "claude", "provider": "anthropic", "model": "claude-sonnet-5"},
    )
    assert resp.status_code == 422
    assert "api_key_ref" in resp.text


async def test_cloud_profile_with_vault_key(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    h = auth_header(token)
    stored = await client.post(
        "/v1/vault/keys", headers=h, json={"name": "anthropic-key", "secret": "sk-ant-123"}
    )
    key_id = stored.json()["id"]

    resp = await client.post(
        "/v1/ai/profiles",
        headers=h,
        json={
            "name": "claude",
            "provider": "anthropic",
            "model": "claude-sonnet-5",
            "api_key_ref": key_id,
        },
    )
    assert resp.status_code == 201
    # The plaintext key is never surfaced — only its vault reference.
    assert resp.json()["api_key_ref"] == key_id
    assert "sk-ant" not in resp.text


async def test_usage_record_and_aggregate(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    h = auth_header(token)
    for _ in range(2):
        await client.post(
            "/v1/ai/usage",
            headers=h,
            json={"provider": "anthropic", "model": "claude-sonnet-5", "role": "deep",
                  "input_tokens": 100, "output_tokens": 50},
        )
    summary = await client.get("/v1/ai/usage", headers=h)
    assert summary.status_code == 200
    rows = summary.json()
    anthropic = next(r for r in rows if r["provider"] == "anthropic")
    assert anthropic["input_tokens"] == 200
    assert anthropic["output_tokens"] == 100
