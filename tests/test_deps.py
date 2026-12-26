"""Chaukas Deps: parser, scan pipeline, auth, permissions and tenant isolation (network is faked)."""

from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.models import Account, AccountUser, AccountUserRole, AuditLog, DepsPackage, GithubToken, Role, User
from app.services.deps import dispatcher, github_client, remediation, token_vault
from app.services.deps.advisories import merge_advisories
from app.services.deps.requirements_parser import is_requirements_path, parse_requirements
from app.services.deps.scan_runner import run_scan
from app.services.deps.sync_runner import run_sync
from tests.conftest import TestingSessionLocal

REQUIREMENTS = """\
# comment
django==3.0.0
requests>=2.0   # range
evilpkg==1.0 \\
    --hash=sha256:abc
fresh==2.0
-e git+https://user:hunter2tok@github.com/x/y.git#egg=y
"""


def _ts(days_ago):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat().replace("+00:00", "Z")


def _releases(**versions):
    return {"releases": {v.replace("_", "."): [{"upload_time_iso_8601": _ts(age), "yanked": False}] for v, age in versions.items()}}


def _vuln(vid, fixed, **extra):
    return {
        "id": vid,
        "affected": [{"package": {"ecosystem": "PyPI", "name": "Django"},
                      "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": fixed}]}]}],
        **extra,
    }


GOOD = "ghp_" + "a" * 36
OTHER_GOOD = "github_pat_" + "b" * 40


def _handler(state):
    def handle(request: httpx.Request) -> httpx.Response:
        url, path = str(request.url), request.url.path
        host = request.url.host
        auth = request.headers.get("authorization", "").removeprefix("Bearer ")
        if auth:  # a token must only ever travel to GitHub's API
            assert host == "api.github.com", f"token sent to {host}"
        if host == "api.github.com":
            if auth and (auth not in (GOOD, OTHER_GOOD) or state.get("revoked")):
                return httpx.Response(401, json={})
            secret = {"full_name": "octo/secret", "owner": {"login": "octo"}, "default_branch": "main",
                      "html_url": "https://github.com/octo/secret", "private": True}
            if path == "/user":
                return httpx.Response(200, json={"login": "octo", "id": 4},
                                      headers={"x-oauth-scopes": "read:org",
                                               "github-authentication-token-expiration": "2030-01-01 00:00:00 UTC",
                                               "x-ratelimit-limit": "5000", "x-ratelimit-remaining": "4999"})
            if path == "/user/repos":
                app = {"full_name": "octo/app", "owner": {"login": "octo"}, "default_branch": "main",
                       "html_url": "https://github.com/octo/app", "private": False, "pushed_at": "2026-01-02T00:00:00Z"}
                return httpx.Response(200, json=[app] if state.get("secret_gone") else [app, secret])
            if path == "/repos/octo/secret":
                return httpx.Response(200, json=secret) if auth else httpx.Response(404, json={})
            if path == "/repos/octo/secret/commits/main":
                return httpx.Response(200, json={"sha": "b" * 40})
            if path.startswith("/repos/octo/secret/git/trees/"):
                return httpx.Response(200, json={"tree": [{"type": "blob", "path": "requirements.txt"}]})
            if path == "/repos/octo/secret/contents/requirements.txt":
                return httpx.Response(200, text="django==3.0.0\n")
            if path.startswith("/repos/octo/app/contents/"):
                return httpx.Response(200, text=state["files"][path.split("/", 5)[5]])
            if path in ("/users/octo", "/users/other"):
                login = path.rsplit("/", 1)[1]
                return httpx.Response(200, json={"login": login, "id": len(login), "type": "User", "avatar_url": None})
            lib = {"full_name": "else/lib", "owner": {"login": "else"}, "default_branch": "main",
                   "html_url": "https://github.com/else/lib", "private": False, "language": "Python"}
            if path == "/repos/else/lib":
                return httpx.Response(200, json=lib)
            if path == "/repos/else/old-name":
                return httpx.Response(301, headers={"location": "https://api.github.com/repositories/9"})
            if path == "/repositories/9":
                return httpx.Response(200, json=lib)
            if path == "/users/other/repos":
                if state.get("other_broken"):
                    return httpx.Response(500)
                return httpx.Response(200, json=[])
            repo = {"full_name": "octo/app", "owner": {"login": "octo"}, "default_branch": "main",
                    "html_url": "https://github.com/octo/app", "private": state.get("private", False)}
            if path == "/users/octo/repos":
                listed = {**repo, "id": state.get("repo_id"), "full_name": state.get("renamed", repo["full_name"])}
                return httpx.Response(200, json=[listed])
            if path == "/repos/octo/app":
                return httpx.Response(200, json=repo)
            if path == "/repos/octo/app/commits/main":
                return httpx.Response(200, json={"sha": "a" * 40})
            if path.startswith("/repos/octo/app/git/trees/"):
                return httpx.Response(200, json={"tree": [{"type": "blob", "path": p} for p in state["files"]]})
            return httpx.Response(404, json={})
        if host == "raw.githubusercontent.com":
            return httpx.Response(200, text=state["files"][path.split("/", 4)[4]])
        if host == "api.deps.dev":
            if state.get("depsdev_down"):
                return httpx.Response(503)
            if path.startswith("/v3/projects/"):
                return httpx.Response(200, json={"starsCount": 7, "scorecard": {"overallScore": 4.5, "checks": [
                    {"name": "Branch-Protection", "score": 0, "reason": "not enabled", "documentation": {"url": "https://x"}}]}})
            name, version = path.split("/")[5], path.split("/")[7].split(":")[0]
            if path.endswith(":dependencies"):
                nodes = [{"versionKey": {"name": name, "version": version}}]
                edges = []
                if name == "django":
                    nodes += [{"versionKey": {"name": "sqlparse", "version": "0.4.0"}}]
                    edges = [{"fromNode": 0, "toNode": 1, "requirement": "<0.5"}]
                return httpx.Response(200, json={"nodes": nodes, "edges": edges})
            return httpx.Response(200, json={"licenses": ["BSD-3-Clause"], "relatedProjects": [
                {"relationType": "SOURCE_REPO", "projectKey": {"id": f"github.com/org/{name}"}}]})
        if host == "api.scorecard.dev":
            return httpx.Response(404)
        if host == "api.osv.dev":
            if state.get("osv_down"):
                return httpx.Response(503)
            import json

            body = json.loads(request.content)
            name, version = body["package"]["name"], body.get("version")
            vulns = []
            if name == "django" and version == "3.0.0":
                vulns = [
                    _vuln("GHSA-aaaa", "3.0.14", aliases=["CVE-2021-1"], summary="SQL injection",
                          database_specific={"severity": "CRITICAL"}),
                    _vuln("PYSEC-1", "3.0.14", aliases=["CVE-2021-1"]),  # duplicate of the first
                ]
            if name == "sqlparse" and version == "0.4.0":
                vulns = [{
                    "id": "GHSA-bbbb", "aliases": ["CVE-2023-9"], "summary": "Regular expression DoS",
                    "severity": [{"type": "CVSS_V3", "score": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:H"}],
                    "affected": [{"package": {"ecosystem": "PyPI", "name": "sqlparse"},
                                  "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0.1"}, {"fixed": "0.4.4"}]}]}],
                }]
            if name == "evilpkg":
                vulns = [{"id": "MAL-2025-1", "summary": "Steals tokens", "affected": []}]
            return httpx.Response(200, json={"vulns": vulns})
        if host == "pypi.org":
            data = {
                "sqlparse": _releases(**{"0_4_0": 1200, "0_4_4": 800, "0_5_0": 300}),
                "django": _releases(**{"3_0_0": 2000, "3_0_14": 1500, "4_0": 1000}),
                "requests": _releases(**{"2_31_0": 400}),
                "evilpkg": _releases(**{"1_0": 100}),
                "fresh": _releases(**{"2_0": 1}),
            }.get(path.split("/")[2])
            return httpx.Response(200, json=data) if data else httpx.Response(404)
        if host == "www.cisa.gov":
            return httpx.Response(200, json={"vulnerabilities": [{"cveID": "CVE-2021-1"}]})
        if host == "api.first.org":
            return httpx.Response(200, json={"data": [{"cve": "CVE-2021-1", "epss": "0.5"}]})
        raise AssertionError(f"unexpected request {url}")

    return handle


@pytest.fixture
def world(monkeypatch):
    state = {"files": {"requirements.txt": REQUIREMENTS, "README.md": ""}}
    monkeypatch.setattr(
        github_client, "build_http_client", lambda: httpx.Client(transport=httpx.MockTransport(_handler(state)))
    )

    def runner(job):
        def run(item_id):
            if state.get("hold"):
                return
            session = TestingSessionLocal()
            try:
                job(session, item_id)
            finally:
                session.close()

        return run

    scan, sync = runner(run_scan), runner(run_sync)
    monkeypatch.setattr(dispatcher, "dispatch_scans", lambda ids: [scan(i) for i in ids])
    monkeypatch.setattr(dispatcher, "dispatch_sync", sync)
    monkeypatch.setattr(dispatcher, "registered_tasks", lambda: set())
    return state


def _tenant(db, slug, email, role_slug="admin"):
    now = datetime.now(timezone.utc)
    account = Account.find_by(db, slug=slug) or Account.create(
        db, name=slug, slug=slug, status="active", settings={}, created_at=now, updated_at=now
    )
    role = Role.find_by(db, account_id=account.id, slug=role_slug) or Role.create(
        db, account_id=account.id, name=role_slug, slug=role_slug, created_at=now
    )
    user = User(email=email, name=email, status="active", created_at=now, updated_at=now)
    user.set_password("password123")
    user.save(db)
    member = AccountUser.create(db, account_id=account.id, user_id=user.id, status="active", created_at=now)
    AccountUserRole.create(db, account_user_id=member.id, role_id=role.id)
    return user


def _auth(client, email):
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"})
    return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}


def _data(r, status=200):
    assert r.status_code == status, r.text
    return r.json()["data"]


def _connect(client, headers, url="octo", token_id=None):
    return _data(client.post("/api/v1/deps/sources", headers=headers, json={"url": url, "token_id": token_id}), 201)


def _token(client, headers, name="CI token", value=GOOD):
    return _data(client.post("/api/v1/deps/tokens", headers=headers, json={"name": name, "token": value}), 201)


def _repos(client, headers):
    return _data(client.get("/api/v1/deps/repositories", headers=headers))


def _scan(client, headers, name="octo/app"):
    repo_id = next(r["id"] for r in _repos(client, headers) if r["full_name"] == name)
    started = _data(client.post("/api/v1/deps/scans", headers=headers, json={"repository_id": repo_id}), 202)
    return _data(client.get(f"/api/v1/deps/scans/{started['id']}", headers=headers))


def test_parser_and_paths():
    parsed = parse_requirements(REQUIREMENTS)
    assert [(r.name, r.pinned_version, r.hashed) for r in parsed.requirements] == [
        ("django", "3.0.0", False), ("requests", None, False), ("evilpkg", "1.0", True), ("fresh", "2.0", False)
    ]
    assert parsed.skipped and "hunter2tok" not in " ".join(parsed.skipped)
    assert parse_requirements("a==1.*\nb[x]==2 ; python_version>'3'").requirements[0].pinned_version is None
    for good in ("requirements.txt", "api/requirements-dev.txt", "requirements/base.txt"):
        assert is_requirements_path(good), good
    for bad in ("docs/notes.txt", "venv/requirements.txt", "myrequirements.txt.bak"):
        assert not is_requirements_path(bad), bad


def test_merge_keeps_one_entry_per_flaw():
    merged = merge_advisories("django", [_vuln("GHSA-a", "1.1", aliases=["CVE-1"]), _vuln("PYSEC-b", "1.2", aliases=["CVE-1"])])
    assert len(merged) == 1 and merged[0]["id"] == "CVE-1" and len(merged[0]["fixes"]) == 2


def test_scan_reports_all_four_layers(client, db, world):
    _tenant(db, "acme", "a@example.com")
    headers = _auth(client, "a@example.com")
    _connect(client, headers)
    report = _scan(client, headers)

    assert report["status"] == "completed", report["error"]
    findings = report["findings"]
    assert {f["layer"] for f in findings} == {"malware", "vulnerability", "pin", "hash", "cooldown"}
    assert findings[0]["layer"] == "malware" and report["score"] <= 10
    vulns = [f for f in findings if f["layer"] == "vulnerability"]
    assert [f["package"] for f in vulns] == ["django", "sqlparse"]  # listed, then pulled in by it
    assert vulns[0]["kev"] and vulns[0]["epss"] == 0.5 and vulns[0]["fixed_version"] == "3.0.14"
    assert "hunter2tok" not in str(report)
    sources = report["summary"]["sources"]
    assert sources["osv"]["checked"] == 5 and sources["osv"]["records"] == 4
    assert sources["pypi"] == {"status": "ok", "checked": 5, "found": 5}
    assert sources["kev"] == {"status": "ok", "list_size": 1, "checked": 2, "matched": 1}
    assert sources["epss"] == {"status": "ok", "checked": 2, "scored": 1}
    assert DepsPackage.where(db, scan_id=report["id"])[0].name == "django"
    assert {a.action for a in AuditLog.all(db)} == {"github.source.add", "deps.scan"}

    assert _repos(client, headers)[0]["latest_scan"]["id"] == report["id"]
    overview = client.get("/api/v1/deps/overview", headers=headers).json()["data"]
    assert overview["repositories_scanned"] == 1 and overview["critical"] >= 1


def test_no_requirements_file_and_source_failure(client, db, world):
    _tenant(db, "acme", "a@example.com")
    headers = _auth(client, "a@example.com")
    _connect(client, headers)
    world["files"] = {"main.py": ""}
    report = _scan(client, headers)
    assert report["status"] == "completed" and report["score"] is None
    world["files"] = {"requirements.txt": "django==3.0.0"}
    world["osv_down"] = True
    report = _scan(client, headers)
    # A failed source must never look like a clean result.
    assert report["status"] == "failed" and report["score"] is None and "OSV" in report["error"]


def test_auth_permissions_and_tenant_isolation(client, db, world):
    _tenant(db, "acme", "a@example.com")
    _tenant(db, "acme", "m@example.com", "member")
    _tenant(db, "globex", "g@example.com")
    for path in ("overview", "tokens", "sources", "repositories", "scans", "scans/1", "settings", "status"):
        assert client.get(f"/api/v1/deps/{path}").status_code == 401
    admin, member, outsider = (_auth(client, e) for e in ("a@example.com", "m@example.com", "g@example.com"))

    body = {"name": "x", "token": GOOD}
    assert client.post("/api/v1/deps/tokens", headers=member, json=body).status_code == 403
    assert client.post("/api/v1/deps/sources", headers=member, json={"url": "octo"}).status_code == 403
    token = _token(client, admin)
    source = _connect(client, admin, "octo", token["id"])
    scan_id = _scan(client, member)["id"]
    repo_id = _repos(client, admin)[0]["id"]
    assert client.patch("/api/v1/deps/settings", headers=member, json={"cooldown_days": 1}).status_code == 403
    assert client.delete(f"/api/v1/deps/tokens/{token['id']}", headers=member).status_code == 403

    # Another company sees nothing and cannot use any of these ids.
    for path in ("tokens", "sources", "repositories", "scans"):
        assert _data(client.get(f"/api/v1/deps/{path}", headers=outsider)) == []
    assert client.get(f"/api/v1/deps/scans/{scan_id}", headers=outsider).status_code == 404
    assert client.post("/api/v1/deps/scans", headers=outsider, json={"repository_id": repo_id}).status_code == 404
    for method, path in (("post", "sync"), ("post", "scan")):
        assert getattr(client, method)(f"/api/v1/deps/sources/{source['id']}/{path}", headers=outsider).status_code == 404
    assert client.delete(f"/api/v1/deps/sources/{source['id']}", headers=outsider).status_code == 404
    assert client.delete(f"/api/v1/deps/tokens/{token['id']}", headers=outsider).status_code == 404
    stolen = client.post("/api/v1/deps/sources", headers=outsider, json={"url": "octo", "token_id": token["id"]})
    assert stolen.status_code == 404


def test_token_is_encrypted_and_never_returned(client, db, world):
    _tenant(db, "acme", "a@example.com")
    headers = _auth(client, "a@example.com")
    token = _token(client, headers)
    assert token["login"] == "octo" and token["hint"] == GOOD[-4:] and token["scopes"] == "read:org"
    assert token["expires_at"].startswith("2030-01-01") and token["rate_remaining"] == 4999
    stored = GithubToken.all(db)[0].token_encrypted
    assert GOOD not in stored and token_vault.decrypt(stored) == GOOD
    for path in ("tokens", "sources", "repositories", "overview"):
        assert GOOD not in client.get(f"/api/v1/deps/{path}", headers=headers).text
    for bad, status in (("short", 422), ("has space " * 4, 422), ("ghp_" + "z" * 36, 422)):
        r = client.post("/api/v1/deps/tokens", headers=headers, json={"name": "bad", "token": bad})
        assert r.status_code == status and bad not in r.text
    duplicate = client.post("/api/v1/deps/tokens", headers=headers, json={"name": "ci TOKEN", "token": OTHER_GOOD})
    assert duplicate.status_code == 409
    second = _token(client, headers, "Second", OTHER_GOOD)
    assert [t["name"] for t in _data(client.get("/api/v1/deps/tokens", headers=headers))] == ["CI token", "Second"]
    assert _data(client.delete(f"/api/v1/deps/tokens/{second['id']}", headers=headers)) is None


def test_token_source_fetches_and_scans_private_repositories(client, db, world):
    _tenant(db, "acme", "a@example.com")
    headers = _auth(client, "a@example.com")
    # Without a token only public repositories appear.
    public = _connect(client, headers, "https://github.com/octo")
    assert [r["full_name"] for r in _repos(client, headers)] == ["octo/app"]

    token = _token(client, headers)
    source = _connect(client, headers, "https://github.com/octo", token["id"])
    assert source["id"] == public["id"] and source["token"]["name"] == "CI token"
    assert source["sync_status"] == "completed" and source["repo_count"] == 2
    repos = {r["full_name"]: r for r in _repos(client, headers)}
    assert repos["octo/secret"]["private"] and repos["octo/secret"]["token_name"] == "CI token"

    report = _scan(client, headers, "octo/secret")
    assert report["status"] == "completed", report["error"]
    assert any(f["layer"] == "vulnerability" for f in report["findings"])
    state = _data(client.get("/api/v1/deps/sources", headers=headers))[0]
    assert state["scanned_count"] == 1 and state["vulnerabilities"] == 2

    queued = _data(client.post(f"/api/v1/deps/sources/{source['id']}/scan", headers=headers), 202)
    assert queued == {"queued": 2, "left_out": 0}

    # A repository GitHub stops returning leaves the list on the next sync; its reports stay.
    world["secret_gone"] = True
    synced = _data(client.post(f"/api/v1/deps/sources/{source['id']}/sync", headers=headers), 202)
    assert synced["repo_count"] == 1
    assert client.get(f"/api/v1/deps/scans/{report['id']}", headers=headers).status_code == 200

    in_use = client.delete(f"/api/v1/deps/tokens/{token['id']}", headers=headers)
    assert in_use.status_code == 409
    _data(client.delete(f"/api/v1/deps/sources/{source['id']}", headers=headers))
    assert _repos(client, headers) == []
    overview = _data(client.get("/api/v1/deps/overview", headers=headers))
    assert overview["repositories_scanned"] == 0 and overview["critical"] == 0
    _data(client.delete(f"/api/v1/deps/tokens/{token['id']}", headers=headers))


def test_revoked_token_is_reported(client, db, world):
    _tenant(db, "acme", "a@example.com")
    headers = _auth(client, "a@example.com")
    token = _token(client, headers)
    source = _connect(client, headers, "octo", token["id"])
    world["revoked"] = True
    assert client.post("/api/v1/deps/sources", headers=headers, json={"url": "octo", "token_id": token["id"]}).status_code == 422
    failed = _data(client.post(f"/api/v1/deps/sources/{source['id']}/sync", headers=headers), 202)
    assert failed["sync_status"] == "failed" and "rejected" in failed["sync_error"]
    assert _data(client.get("/api/v1/deps/tokens", headers=headers))[0]["status"] == "invalid"
    report = _scan(client, headers)
    assert report["status"] == "failed" and report["score"] is None
    assert GOOD not in str(report) + str(failed)
    # The list fetched earlier is kept, not wiped by a failing sync.
    assert len(_repos(client, headers)) == 2


def test_validation_and_duplicate_jobs(client, db, world):
    user = _tenant(db, "acme", "a@example.com")
    headers = _auth(client, "a@example.com")
    assert client.patch("/api/v1/deps/settings", headers=headers, json={"cooldown_days": -1}).status_code == 422
    assert client.patch("/api/v1/deps/settings", headers=headers, json={"cooldown_days": 3}).json()["data"] == {"cooldown_days": 3}
    for url in ("a/../b", "https://evil.com/octo", "octo/app/../x"):
        assert client.post("/api/v1/deps/sources", headers=headers, json={"url": url}).status_code == 422
    assert client.post("/api/v1/deps/sources", headers=headers, json={"url": "octo/secret"}).status_code == 404
    source = _connect(client, headers)
    world["hold"] = True
    body = {"repository_id": _repos(client, headers)[0]["id"]}
    assert client.post("/api/v1/deps/scans", headers=headers, json=body).status_code == 202
    assert client.post("/api/v1/deps/scans", headers=headers, json=body).status_code == 409
    assert client.post(f"/api/v1/deps/sources/{source['id']}/scan", headers=headers).status_code == 409
    sync = f"/api/v1/deps/sources/{source['id']}/sync"
    assert client.post(sync, headers=headers).status_code == 202
    assert client.post(sync, headers=headers).status_code == 409
    user.status = "disabled"
    user.save(db)
    assert client.get("/api/v1/deps/scans", headers=headers).status_code == 403


@pytest.mark.parametrize(
    "value",
    ["else/lib", " https://github.com/else/lib ", "github.com/else/lib.git", "git@github.com:else/lib.git",
     "https://github.com/else/lib/tree/main/src?x=1"],
)
def test_repository_link_forms(value):
    assert github_client.parse_repository(value) == "else/lib"


def test_account_and_repository_input_rejects_other_hosts():
    assert github_client.parse_account("https://github.com/octo/") == "octo"
    assert github_client.parse_account("@octo") == "octo"
    for bad in ("https://gitlab.com/a/b", "a/b/c", "https://github.com.evil.com/a/b", "else"):
        with pytest.raises(github_client.GithubError):
            github_client.parse_repository(bad)
    for bad in ("https://github.com/octo/repo", "https://evil.com/octo"):
        with pytest.raises(github_client.GithubError):
            github_client.parse_account(bad)


def test_history_keeps_every_run_and_compares_them(client, db, world):
    _tenant(db, "acme", "a@example.com")
    _tenant(db, "globex", "g@example.com")
    headers, outsider = _auth(client, "a@example.com"), _auth(client, "g@example.com")
    source = _connect(client, headers)
    world["files"] = {"requirements.txt": "django==3.0.0\n"}
    first = _scan(client, headers)
    assert first["run_number"] == 1 and first["previous"] is None and not any(f["is_new"] for f in first["findings"])
    world["files"] = {"requirements.txt": "django==3.0.14\nfresh==2.0\n"}
    second = _scan(client, headers)
    assert second["run_number"] == 2 and second["previous"]["id"] == first["id"]
    assert any(f["vuln_id"] == "CVE-2021-1" for f in second["fixed"])
    assert any(f["is_new"] and f["layer"] == "cooldown" for f in second["findings"])
    world["osv_down"] = True
    _scan(client, headers)  # a failed run is recorded but never used for comparison
    world["osv_down"] = False
    fourth = _scan(client, headers)
    assert fourth["previous"]["id"] == second["id"] and not fourth["fixed"]

    repo_id = _repos(client, headers)[0]["id"]
    assert _repos(client, headers)[0]["scan_count"] == 4
    history = _data(client.get(f"/api/v1/deps/repositories/{repo_id}", headers=headers))
    assert history["total_runs"] == 4 and [r["number"] for r in history["runs"]] == [4, 3, 2, 1]
    newest, failed, middle, oldest = history["runs"]
    assert failed["status"] == "failed" and failed["score_change"] is None
    assert middle["score_change"] == middle["score"] - oldest["score"] > 0 and middle["fixed_count"] >= 1
    assert newest["new_count"] == 0 and newest["triggered_by"] == "a@example.com"
    assert client.get(f"/api/v1/deps/repositories/{repo_id}", headers=outsider).status_code == 404

    # Disconnecting keeps the whole history.
    _data(client.delete(f"/api/v1/deps/sources/{source['id']}", headers=headers))
    kept = _data(client.get(f"/api/v1/deps/repositories/{repo_id}", headers=headers))
    assert kept["total_runs"] == 4 and not kept["repository"]["connected"]


def test_renamed_repository_keeps_its_history(client, db, world):
    _tenant(db, "acme", "a@example.com")
    headers = _auth(client, "a@example.com")
    world["repo_id"] = 77
    source = _connect(client, headers)
    _scan(client, headers)
    repo_id = _repos(client, headers)[0]["id"]
    world["renamed"] = "octo/app-v2"
    _data(client.post(f"/api/v1/deps/sources/{source['id']}/sync", headers=headers), 202)
    repos = _repos(client, headers)
    assert [(r["id"], r["full_name"], r["scan_count"]) for r in repos] == [(repo_id, "octo/app-v2", 1)]


def test_token_edit_and_check(client, db, world):
    _tenant(db, "acme", "a@example.com")
    _tenant(db, "acme", "m@example.com", "member")
    _tenant(db, "globex", "g@example.com")
    admin, member, outsider = (_auth(client, e) for e in ("a@example.com", "m@example.com", "g@example.com"))
    token = _token(client, admin)
    url = f"/api/v1/deps/tokens/{token['id']}"
    assert client.patch(url, headers=member, json={"name": "x"}).status_code == 403
    assert client.patch(url, headers=outsider, json={"name": "x"}).status_code == 404
    assert _data(client.patch(url, headers=admin, json={"name": "Renamed"}))["name"] == "Renamed"
    replaced = _data(client.patch(url, headers=admin, json={"token": OTHER_GOOD}))
    assert replaced["hint"] == OTHER_GOOD[-4:] and replaced["name"] == "Renamed"
    assert token_vault.decrypt(GithubToken.all(db)[0].token_encrypted) == OTHER_GOOD
    bad = client.patch(url, headers=admin, json={"token": "ghp_" + "z" * 36})
    assert bad.status_code == 422 and "zzzz" not in bad.text
    world["revoked"] = True
    assert _data(client.post(f"{url}/check", headers=admin))["status"] == "invalid"
    world["revoked"] = False
    assert _data(client.post(f"{url}/check", headers=admin))["status"] == "active"


def test_edit_source(client, db, world):
    _tenant(db, "acme", "a@example.com")
    headers = _auth(client, "a@example.com")
    token = _token(client, headers)
    source = _connect(client, headers)
    url = f"/api/v1/deps/sources/{source['id']}"
    updated = _data(client.patch(url, headers=headers, json={"url": "octo", "token_id": token["id"]}))
    assert updated["token"]["id"] == token["id"] and updated["repo_count"] == 2
    moved = _data(client.patch(url, headers=headers, json={"url": "else/lib", "token_id": None}))
    assert (moved["kind"], moved["target"]) == ("repository", "else/lib")
    assert [r["full_name"] for r in _repos(client, headers)] == ["else/lib"]


def test_map_repositories_to_tokens(client, db, world):
    _tenant(db, "acme", "a@example.com")
    _tenant(db, "globex", "g@example.com")
    headers, outsider = _auth(client, "a@example.com"), _auth(client, "g@example.com")
    source = _connect(client, headers)  # public: only octo/app
    token = _token(client, headers)
    listing = _data(client.get(f"/api/v1/deps/tokens/{token['id']}/repositories", headers=headers))
    assert [(r["full_name"], r["connected"], r["uses_this_token"]) for r in listing["repositories"]] == [
        ("octo/app", True, False), ("octo/secret", False, False)
    ]
    body = {"token_id": token["id"], "repositories": ["octo/app", "octo/secret", "octo/missing"]}
    assert client.post("/api/v1/deps/mapping", headers=outsider, json=body).status_code == 404
    result = _data(client.post("/api/v1/deps/mapping", headers=headers, json=body))
    assert result["mapped"] == 2 and result["failed"][0].startswith("octo/missing")
    repos = {r["full_name"]: r for r in _repos(client, headers)}
    assert all(r["mapped"] and r["token_name"] == "CI token" for r in repos.values())
    assert _scan(client, headers, "octo/secret")["status"] == "completed"
    # A public source cannot see the private one, but its sync must not drop a mapped repository.
    _data(client.post(f"/api/v1/deps/sources/{source['id']}/sync", headers=headers), 202)
    assert len(_repos(client, headers)) == 2
    in_use = client.delete(f"/api/v1/deps/tokens/{token['id']}", headers=headers)
    assert in_use.status_code == 409

    _data(client.post("/api/v1/deps/mapping", headers=headers, json={"token_id": None, "repositories": ["octo/app"]}))
    repos = {r["full_name"]: r for r in _repos(client, headers)}
    assert not repos["octo/app"]["mapped"] and repos["octo/app"]["token_name"] is None



# -- Detailed report ---------------------------------------------------------
def test_report_shows_transitive_packages_paths_and_remediation(client, db, world):
    _tenant(db, "acme", "a@acme.com")
    headers = _auth(client, "a@acme.com")
    _connect(client, headers)
    report = _data(client.get(f"/api/v1/deps/scans/{_scan(client, headers)['id']}", headers=headers))

    packages = {p["name"]: p for p in report["packages"]}
    child = packages["sqlparse"]
    assert child["relation"] == "transitive" and child["status"] == "vulnerable"
    assert child["paths"] == [["django", "sqlparse"]]
    assert packages["django"]["relation"] == "direct"
    assert child["license"] == "BSD-3-Clause" and child["scorecard_score"] == 4.5
    assert report["scorecards"]["org/sqlparse"]["checks"][0]["name"] == "Branch-Protection"

    flaw = next(f for f in report["findings"] if f["package"] == "sqlparse")
    assert flaw["advisory"]["cvss_score"] == 7.5 and flaw["severity"] == "high"
    assert flaw["advisory"]["affected_ranges"] == [">= 0.1, < 0.4.4"]

    fix = next(i for i in report["remediation"] if i["package"] == "sqlparse")
    assert fix["recommended"] == "0.4.4" and fix["relation"] == "transitive" and fix["conflicts"] == []
    assert report["summary"]["direct_count"] == 4 and report["summary"]["package_count"] == 5
    assert report["summary"]["risk"]["vulnerability"] == 100  # the file also lists a malicious package
    assert report["repository_scorecard"] == {"status": "missing", "data": None}
    assert report["detailed"] is True


def test_missing_dependency_data_is_reported_not_hidden(client, db, world):
    world["depsdev_down"] = True
    _tenant(db, "acme", "a@acme.com")
    headers = _auth(client, "a@acme.com")
    _connect(client, headers)
    report = _data(client.get(f"/api/v1/deps/scans/{_scan(client, headers)['id']}", headers=headers))

    assert report["status"] == "completed"
    assert report["summary"]["sources"]["depsdev"]["status"] == "unavailable"
    assert any("dependency tree is incomplete" in note for note in report["summary"]["notes"])


def test_fixed_requirements_file(client, db, world):
    _tenant(db, "acme", "a@acme.com")
    headers = _auth(client, "a@acme.com")
    _connect(client, headers)
    scan_id = _scan(client, headers)["id"]
    url = f"/api/v1/deps/scans/{scan_id}/fixed-requirements"

    fix = _data(client.get(f"{url}?file=requirements.txt", headers=headers))
    assert "django==3.0.14\n" in fix["content"]
    assert "sqlparse==0.4.4  # security pin" in fix["content"]
    assert "evilpkg: not changed (no fixed release is listed)" in fix["skipped"]
    assert client.get(f"{url}?file=../.env", headers=headers).status_code == 404

    _tenant(db, "other", "b@other.com")
    assert client.get(f"{url}?file=requirements.txt", headers=_auth(client, "b@other.com")).status_code == 404


def test_rewrite_keeps_extras_markers_and_comments_and_drops_old_hashes():
    content = "Django[bcrypt]==3.0.0 ; python_version > '3'  # web\nsix==1.0 \\\n    --hash=sha256:abc\n"
    items = [
        {"package": name, "recommended": target, "current": "x", "relation": "direct", "line": line, "conflicts": []}
        for name, target, line in [("django", "3.0.14", 1), ("six", "1.16.0", 2)]
    ]
    fixed, changes, skipped = remediation.apply(content, items)
    assert fixed == 'Django[bcrypt]==3.0.14; python_version > "3"  # web\nsix==1.16.0\n'
    assert len(changes) == 2 and not skipped


def test_parent_constraint_blocks_a_transitive_pin():
    edges = [{"from": "requests", "to": "urllib3", "requirements": ["<1.27"]}]
    assert remediation.constraint_conflicts("urllib3", "2.0.0", edges, {"requests": "2.28.0"}) == [
        "requests 2.28.0 requires urllib3<1.27"
    ]
