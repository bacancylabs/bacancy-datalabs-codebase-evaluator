from __future__ import annotations
from .. import http_client


class GitLabPlatform:
    name = "gitlab"

    def __init__(self, token: str, host: str = "gitlab.com"):
        self.token = token
        self.host = host
        self.api = f"https://{host}/api/v4"
        self.headers = {"PRIVATE-TOKEN": token}

    def whoami(self) -> str:
        resp = http_client.get(f"{self.api}/user", headers=self.headers)
        resp.raise_for_status()
        return resp.json().get("username", "")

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
            if page > 50:
                break
        return items

    def list_orgs(self) -> list[str]:
        items = self._paginate(f"{self.api}/groups", {"membership": "true"})
        return [g["full_path"] for g in items]

    def list_repos(self, group: str) -> list[dict]:
        resp = http_client.get(f"{self.api}/groups/{group}", headers=self.headers)
        resp.raise_for_status()
        group_id = resp.json()["id"]
        items = self._paginate(
            f"{self.api}/groups/{group_id}/projects",
            {"include_subgroups": "true"},
        )
        return [{"full_name": p["path_with_namespace"], "private": p["visibility"] != "public", "id": p["id"]} for p in items]

    def _project_id(self, full_name: str) -> str:
        from urllib.parse import quote
        return quote(full_name, safe="")

    def repo_meta(self, full_name: str) -> dict:
        pid = self._project_id(full_name)
        resp = http_client.get(f"{self.api}/projects/{pid}", headers=self.headers)
        resp.raise_for_status()
        data = resp.json()
        return {
            "full_name": data["path_with_namespace"],
            "default_branch": data.get("default_branch"),
            "visibility": data.get("visibility"),
            "license": None,
            "size_kb": None,
            "created_at": data.get("created_at"),
            "pushed_at": data.get("last_activity_at"),
            "html_url": data.get("web_url"),
            "_id": data["id"],
        }

    def languages(self, full_name: str) -> dict:
        pid = self._project_id(full_name)
        resp = http_client.get(f"{self.api}/projects/{pid}/languages", headers=self.headers)
        if resp.status_code != 200:
            return {}
        return resp.json()

    def merged_pr_count(self, full_name: str) -> int | None:
        pid = self._project_id(full_name)
        resp = http_client.get(
            f"{self.api}/projects/{pid}/merge_requests",
            headers=self.headers,
            params={"state": "merged", "per_page": 1},
        )
        if resp.status_code != 200:
            return None
        total = resp.headers.get("X-Total")
        return int(total) if total is not None else None

    def clone_url(self, full_name: str) -> str:
        return f"https://oauth2:{self.token}@{self.host}/{full_name}.git"
