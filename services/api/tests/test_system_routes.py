import httpx

from app.updater import Release, Upstream
from tests.conftest import auth_header, bootstrap_owner


class FakeChecker:
    async def latest_release(self, github_repo: str) -> Release | None:
        return Release(version="v9.9.9", notes="shiny new release", url="https://example/r")


class HealthFailDeployer:
    async def build(self, repo: Upstream, version: str) -> str:
        return f"img:{version}"

    async def smoke_test(self, image_tag: str) -> bool:
        return True

    async def deploy(self, repo: Upstream, image_tag: str) -> None:
        return None

    async def healthcheck(self, repo: Upstream) -> bool:
        return False

    async def rollback(self, repo: Upstream, image_tag: str) -> None:
        return None


async def test_list_updates_shows_latest(client: httpx.AsyncClient) -> None:
    client._transport.app.state.release_checker = FakeChecker()  # type: ignore[attr-defined]
    token = await bootstrap_owner(client)
    resp = await client.get("/v1/system/updates", headers=auth_header(token))
    assert resp.status_code == 200
    repos = {r["repo"] for r in resp.json()}
    assert repos == {"fincept", "tradingagents", "vibetrading"}
    assert all(r["latest_version"] == "v9.9.9" for r in resp.json())


async def test_apply_update_deploys_and_records_history(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    resp = await client.post(
        "/v1/system/updates/vibetrading/apply",
        headers=auth_header(token),
        json={"version": "v0.1.5"},
    )
    assert resp.status_code == 200
    assert resp.json()["outcome"] == "deployed"

    history = await client.get("/v1/system/updates/history", headers=auth_header(token))
    assert history.status_code == 200
    assert history.json()[0]["to_version"] == "v0.1.5"
    assert history.json()[0]["outcome"] == "deployed"


async def test_apply_update_rolls_back_on_healthcheck_failure(client: httpx.AsyncClient) -> None:
    client._transport.app.state.deployer = HealthFailDeployer()  # type: ignore[attr-defined]
    token = await bootstrap_owner(client)
    resp = await client.post(
        "/v1/system/updates/fincept/apply",
        headers=auth_header(token),
        json={"version": "v4.9.0"},
    )
    assert resp.status_code == 200
    assert resp.json()["outcome"] == "rolled_back"


async def test_apply_unknown_repo_404(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    resp = await client.post(
        "/v1/system/updates/nope/apply", headers=auth_header(token), json={"version": "v1"}
    )
    assert resp.status_code == 404
