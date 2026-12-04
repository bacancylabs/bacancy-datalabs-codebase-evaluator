from __future__ import annotations
from .. import http_client

API = "https://api.github.com"


class GitHubPlatform:
    name = "github"

    def __init__(self, token: str):
        self.token = token
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def whoami(self) -> str:
        resp = http_client.get(f"{API}/user", headers=self.headers)
        resp.raise_for_status()
        return resp.json().get("login", "")

    def _paginate(self, url: str, params: dict | None = None):
        params = dict(params or {})
        params.setdefault("per_page", 100)
        page = 1
        items = []
        while True:
            params["page"] = page
            resp = http_client.get(url, headers=self.headers, params=params)
            resp.raise_for_status()
            batch = resp.json()
            if not batch:
                break
            items.extend(batch)
            if len(batch) < params["per_page"]:
                break
            page += 1
            if page > 50:  # safety cap: 5000 repos
                break
        return items

    def list_orgs(self) -> list[str]:
        items = self._paginate(f"{API}/user/orgs")
        return [o["login"] for o in items]

    def list_repos(self, org: str) -> list[dict]:
        items = self._paginate(f"{API}/orgs/{org}/repos", {"type": "all"})
        return [{"full_name": r["full_name"], "private": r["private"]} for r in items]

    def list_accessible_repos(self) -> list[dict]:
        items = self._paginate(
            f"{API}/user/repos",
            {"affiliation": "owner,collaborator,organization_member"},
        )
        return [{"full_name": r["full_name"], "private": r["private"]} for r in items]

    def repo_meta(self, full_name: str) -> dict:
        resp = http_client.get(f"{API}/repos/{full_name}", headers=self.headers)
        resp.raise_for_status()
        data = resp.json()
        return {
            "full_name": data["full_name"],
            "default_branch": data.get("default_branch"),
            "visibility": "private" if data.get("private") else "public",
            "license": (data.get("license") or {}).get("spdx_id"),
            "size_kb": data.get("size"),
            "created_at": data.get("created_at"),
            "pushed_at": data.get("pushed_at"),
            "html_url": data.get("html_url"),
        }

    def languages(self, full_name: str) -> dict:
        resp = http_client.get(f"{API}/repos/{full_name}/languages", headers=self.headers)
        resp.raise_for_status()
        return resp.json()

    def merged_pr_count(self, full_name: str) -> int | None:
        resp = http_client.get(
            f"{API}/search/issues",
            headers=self.headers,
            params={"q": f"repo:{full_name} type:pr is:merged"},
        )
        if resp.status_code != 200:
            return None
        return resp.json().get("total_count")

    def clone_url(self, full_name: str) -> str:
        return f"https://x-access-token:{self.token}@github.com/{full_name}.git"
