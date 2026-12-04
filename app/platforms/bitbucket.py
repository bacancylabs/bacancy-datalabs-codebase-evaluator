from __future__ import annotations
from .. import http_client

API = "https://api.bitbucket.org/2.0"


class BitbucketPlatform:
    name = "bitbucket"

    def __init__(self, token: str, email: str | None = None):
        self.token = token
        self.email = email
        if email:
            import base64
            basic = base64.b64encode(f"{email}:{token}".encode()).decode()
            self.headers = {"Authorization": f"Basic {basic}"}
        else:
            self.headers = {"Authorization": f"Bearer {token}"}

    def whoami(self) -> str:
        resp = http_client.get(f"{API}/user", headers=self.headers)
        if resp.status_code != 200:
            return ""
        return resp.json().get("username", "")

    def list_orgs(self) -> list[str]:
        # Bitbucket Cloud has no account-wide workspace discovery via a plain
        # repository/member token; the workspace slug must be supplied directly.
        return []

    def list_repos(self, workspace: str) -> list[dict]:
        items = []
        url = f"{API}/repositories/{workspace}"
        params = {"pagelen": 100}
        page_count = 0
        while url:
            resp = http_client.get(url, headers=self.headers, params=params if page_count == 0 else None)
            resp.raise_for_status()
            data = resp.json()
            for r in data.get("values", []):
                items.append({"full_name": r["full_name"], "private": r.get("is_private", True)})
            url = data.get("next")
            page_count += 1
            if page_count > 50:
                break
        return items

    def repo_meta(self, full_name: str) -> dict:
        resp = http_client.get(f"{API}/repositories/{full_name}", headers=self.headers)
        resp.raise_for_status()
        data = resp.json()
        return {
            "full_name": data["full_name"],
            "default_branch": (data.get("mainbranch") or {}).get("name"),
            "visibility": "private" if data.get("is_private") else "public",
            "license": None,
            "size_kb": round(data.get("size", 0) / 1024) if data.get("size") else None,
            "created_at": data.get("created_on"),
            "pushed_at": data.get("updated_on"),
            "html_url": (data.get("links", {}).get("html") or {}).get("href"),
            "_language": data.get("language"),
        }

    def languages(self, full_name: str) -> dict:
        # Bitbucket Cloud exposes no language-breakdown endpoint; the single
        # `language` field from repo_meta is used as primary_language instead.
        return {}

    def merged_pr_count(self, full_name: str) -> int | None:
        url = f"{API}/repositories/{full_name}/pullrequests"
        params = {"state": "MERGED", "pagelen": 50}
        count = 0
        page_count = 0
        while url:
            resp = http_client.get(url, headers=self.headers, params=params if page_count == 0 else None)
            if resp.status_code != 200:
                return None if page_count == 0 else count
            data = resp.json()
            count += len(data.get("values", []))
            url = data.get("next")
            page_count += 1
            if page_count > 40:  # safety cap: ~2000 PRs
                break
        return count

    def clone_url(self, full_name: str) -> str:
        return f"https://x-token-auth:{self.token}@bitbucket.org/{full_name}.git"
