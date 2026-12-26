"""Read-only GitHub access. Customer code is only read, never run."""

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
    def __init__(self, message: str, status: int = 502, bad_token: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.bad_token = bad_token


def build_http_client() -> httpx.Client:
    """Single place that creates outbound clients (tests replace it)."""
    return httpx.Client(timeout=20.0, headers={"User-Agent": "chaukas-deps"})


def parse_target(value: str) -> tuple[str, str]:
    """A github.com link or name: ("repository", "owner/name") or ("account", "login")."""
    text = value.strip().split("?")[0].split("#")[0]
    path = _URL_PREFIX_RE.sub("", text).strip("/")
    # github.com/orgs/<name> is how GitHub links organization pages.
    path = path.removeprefix("orgs/").removesuffix("/repositories")
    if "/" in path:
        return "repository", parse_repository(value)
    return "account", parse_account(path)


class GithubClient:
    """With `token` (a company's own token) private repositories are allowed; without it, public only."""

    def __init__(self, http: httpx.Client, token: str | None = None) -> None:
        self.http = http
        self.token = token
        self.rate_limit: int | None = None
        self.rate_remaining: int | None = None

    def _get(self, url: str, params: dict[str, Any] | None = None, accept: str = "application/vnd.github+json") -> httpx.Response:
        headers = {"Accept": accept}
        token = self.token or get_settings().GITHUB_TOKEN
        if token and url.startswith(f"{API}/"):
            headers["Authorization"] = f"Bearer {token}"
        try:
            res = self.http.get(url, params=params, headers=headers)
            # Renamed repositories and accounts redirect; only follow within GitHub's API.
            target = res.headers.get("location", "")
            if res.status_code in (301, 302, 307) and target.startswith(f"{API}/"):
                res = self.http.get(target, headers=headers)
        except httpx.HTTPError:
            raise GithubError("Could not reach GitHub. Try again.") from None
        remaining, limit = res.headers.get("x-ratelimit-remaining"), res.headers.get("x-ratelimit-limit")
        if remaining and remaining.isdigit() and limit and limit.isdigit():
            self.rate_remaining, self.rate_limit = int(remaining), int(limit)
        if res.status_code == 401:
            raise GithubError("GitHub rejected the token. It may be wrong, expired or revoked.", 422, bad_token=True)
        if res.status_code == 404:
            hint = "Not found, or this token has no access to it" if self.token else "Not found on GitHub (or it is private)"
            raise GithubError(hint, 404)
        if res.status_code in (403, 429) and remaining == "0":
            raise GithubError("GitHub rate limit reached. Try again later, or connect with a token.", 429)
        if res.status_code == 403:
            raise GithubError("GitHub refused access. Check the token's permissions and organization approval.", 403)
        if res.status_code >= 300:
            raise GithubError(f"GitHub returned HTTP {res.status_code}")
        return res

    def get_token_owner(self) -> dict[str, Any]:
        """Who the token belongs to, plus what GitHub says about the token itself."""
        res = self._get(f"{API}/user")
        data = res.json()
        return {
            "login": data["login"],
            "avatar_url": data.get("avatar_url"),
            "scopes": res.headers.get("x-oauth-scopes") or None,
            "expires": res.headers.get("github-authentication-token-expiration"),
        }

    def get_account(self, login: str) -> dict[str, Any]:
        if not LOGIN_RE.match(login):
            raise GithubError("That is not a valid GitHub username", 422)
        return self._get(f"{API}/users/{login}").json()

    def iter_repositories(self, login: str, account_type: str, token_owner: str | None = None, max_pages: int = 10):
        """Yield (page of repositories, more_left). With a token, private ones it can read are included."""
        params: dict[str, Any] | None = {"per_page": 100, "sort": "pushed"}
        if token_owner and token_owner.lower() == login.lower():
            url: str | None = f"{API}/user/repos"
            params["affiliation"] = "owner"
        elif account_type == "Organization":
            url = f"{API}/orgs/{login}/repos"
            params["type"] = "all" if self.token else "public"
        else:
            url = f"{API}/users/{login}/repos"
            params["type"] = "owner"
        for page in range(max_pages):
            res = self._get(url, params)
            repos = [r for r in res.json() if self.token or not r.get("private")]
            url, params = res.links.get("next", {}).get("url"), None
            more = bool(url and url.startswith(f"{API}/"))
            yield repos, more and page == max_pages - 1
            if not more:
                return

    def iter_accessible(self, max_pages: int = 10):
        """Pages of every repository the token can reach: own, shared with it, and its organizations'."""
        url: str | None = f"{API}/user/repos"
        params: dict[str, Any] | None = {
            "per_page": 100, "sort": "pushed", "affiliation": "owner,collaborator,organization_member",
        }
        for page in range(max_pages):
            res = self._get(url, params)
            url, params = res.links.get("next", {}).get("url"), None
            more = bool(url and url.startswith(f"{API}/"))
            yield res.json(), more and page == max_pages - 1
            if not more:
                return

    def get_repository(self, full_name: str) -> dict[str, Any]:
        if not FULL_NAME_RE.match(full_name):
            raise GithubError("Repository must look like owner/name", 422)
        repo = self._get(f"{API}/repos/{full_name}").json()
        # The server's own token could see private repos; only the company's token may.
        if repo.get("private") and not self.token:
            raise GithubError("This repository is private. Connect it with a token that can read it.", 403)
        return repo

    def get_commit_sha(self, full_name: str, branch: str) -> str:
        return self._get(f"{API}/repos/{full_name}/commits/{quote(branch, safe='')}").json()["sha"]

    def get_tree(self, full_name: str, sha: str) -> tuple[list[dict[str, Any]], bool]:
        data = self._get(f"{API}/repos/{full_name}/git/trees/{sha}", {"recursive": "1"}).json()
        return [e for e in data.get("tree", []) if e.get("type") == "blob"], bool(data.get("truncated"))

    def get_file(self, full_name: str, sha: str, path: str) -> str:
        if self.token:  # private files are served by the API, not by the raw host
            res = self._get(
                f"{API}/repos/{full_name}/contents/{quote(path)}", {"ref": sha}, "application/vnd.github.raw+json"
            )
        else:
            res = self._get(f"{RAW}/{full_name}/{sha}/{quote(path)}")
        if len(res.content) > MAX_FILE_BYTES:
            raise GithubError(f"{path} is larger than 1 MB", 422)
        return res.content.decode("utf-8-sig", errors="replace")
