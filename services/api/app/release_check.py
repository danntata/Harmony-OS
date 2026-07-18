"""GitHub Releases API client for the Update Orchestrator."""

from __future__ import annotations

import httpx

from app.updater import Release


class GitHubReleaseChecker:
    """Reads the latest release tag + notes from the public GitHub API."""

    def __init__(self, timeout: float = 10.0) -> None:
        self._timeout = timeout

    async def latest_release(self, github_repo: str) -> Release | None:
        url = f"https://api.github.com/repos/{github_repo}/releases/latest"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.get(url, headers={"Accept": "application/vnd.github+json"})
        if resp.status_code != 200:
            return None
        data = resp.json()
        return Release(
            version=str(data.get("tag_name", "")),
            notes=str(data.get("body", "") or "")[:5000],
            url=str(data.get("html_url", "")),
        )
