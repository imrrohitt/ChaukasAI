"""Read-only GitHub access for public repositories. Customer code is only read, never run."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx

from config.settings import get_settings

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
FULL_NAME_RE = re.compile(r"^[A-Za-z0-9-]{1,39}/(?!\.{1,2}$)[A-Za-z0-9._-]{1,100}$")
MAX_FILE_BYTES = 1_000_000
_URL_PREFIX_RE = re.compile(r"^(?:(?:https?://)?(?:www\.)?github\.com/|git@github\.com:)", re.IGNORECASE)


def parse_account(value: str) -> str:
    """Accept `name`, `@name` or a github.com profile link."""
    login = _URL_PREFIX_RE.sub("", value.strip()).strip("/").removeprefix("@")
    if not LOGIN_RE.match(login):
        raise GithubError("Enter a GitHub username, organization or profile link", 422)
    return login


def parse_repository(value: str) -> str:
    """Accept `owner/name`, a github.com link (also deep links) or a git remote."""
    text = value.strip().split("?")[0].split("#")[0]
    linked = bool(_URL_PREFIX_RE.match(text))
    parts = _URL_PREFIX_RE.sub("", text).strip("/").split("/")
    if len(parts) >= 2 and (linked or len(parts) == 2):
        full_name = f"{parts[0]}/{parts[1].removesuffix('.git')}"
        if FULL_NAME_RE.match(full_name):
            return full_name
    raise GithubError("Enter a repository as owner/name or a github.com link", 422)


class GithubError(Exception):
    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.status = status


def build_http_client() -> httpx.Client:
    """Single place that creates outbound clients (tests replace it)."""
    return httpx.Client(timeout=20.0, headers={"User-Agent": "chaukas-deps"})


class GithubClient:
    def __init__(self, http: httpx.Client) -> None:
        self.http = http

    def _get(self, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
        headers = {"Accept": "application/vnd.github+json"}
        token = get_settings().GITHUB_TOKEN
        if token and url.startswith(API):
            headers["Authorization"] = f"Bearer {token}"
        try:
            res = self.http.get(url, params=params, headers=headers)
            # Renamed repositories and accounts redirect; only follow within GitHub's API.
            target = res.headers.get("location", "")
            if res.status_code in (301, 302, 307) and target.startswith(f"{API}/"):
                res = self.http.get(target, headers=headers)
        except httpx.HTTPError:
            raise GithubError("Could not reach GitHub. Try again.") from None
        if res.status_code == 404:
            raise GithubError("Not found on GitHub (or it is private)", 404)
        if res.status_code in (403, 429) and res.headers.get("x-ratelimit-remaining") == "0":
            raise GithubError("GitHub rate limit reached. Try again later or set GITHUB_TOKEN.", 429)
        if res.status_code >= 300:
            raise GithubError(f"GitHub returned HTTP {res.status_code}")
        return res

    def get_account(self, login: str) -> dict[str, Any]:
        if not LOGIN_RE.match(login):
            raise GithubError("That is not a valid GitHub username", 422)
        return self._get(f"{API}/users/{login}").json()

    def list_repositories(self, login: str, max_pages: int = 3) -> tuple[list[dict[str, Any]], bool]:
        """Public repositories, most recently pushed first. Returns (repos, truncated)."""
        repos: list[dict[str, Any]] = []
        url: str | None = f"{API}/users/{login}/repos"
        params: dict[str, Any] | None = {"per_page": 100, "sort": "pushed", "type": "owner"}
        for _ in range(max_pages):
            res = self._get(url, params)
            repos.extend(r for r in res.json() if not r.get("private"))
            url, params = res.links.get("next", {}).get("url"), None
            if not url or not url.startswith(API):
                return repos, False
        return repos, True

    def get_repository(self, full_name: str) -> dict[str, Any]:
        if not FULL_NAME_RE.match(full_name):
            raise GithubError("Repository must look like owner/name", 422)
        repo = self._get(f"{API}/repos/{full_name}").json()
        # A server token could see private repos; a public-username connection must not.
        if repo.get("private"):
            raise GithubError("Private repositories are not supported yet", 403)
        return repo

    def get_commit_sha(self, full_name: str, branch: str) -> str:
        return self._get(f"{API}/repos/{full_name}/commits/{quote(branch, safe='')}").json()["sha"]

    def get_tree(self, full_name: str, sha: str) -> tuple[list[dict[str, Any]], bool]:
        data = self._get(f"{API}/repos/{full_name}/git/trees/{sha}", {"recursive": "1"}).json()
        return [e for e in data.get("tree", []) if e.get("type") == "blob"], bool(data.get("truncated"))

    def get_file(self, full_name: str, sha: str, path: str) -> str:
        res = self._get(f"{RAW}/{full_name}/{sha}/{quote(path)}")
        if len(res.content) > MAX_FILE_BYTES:
            raise GithubError(f"{path} is larger than 1 MB", 422)
        return res.content.decode("utf-8-sig", errors="replace")
