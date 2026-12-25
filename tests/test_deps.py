"""Chaukas Deps: parser, scan pipeline, auth, permissions and tenant isolation (network is faked)."""

from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.models import Account, AccountUser, AccountUserRole, AuditLog, DepsPackage, Role, User
from app.services.deps import deps_service, dispatcher, github_client
from app.services.deps.advisories import merge_advisories
from app.services.deps.requirements_parser import is_requirements_path, parse_requirements
from app.services.deps.scan_runner import run_scan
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


def _handler(state):
    def handle(request: httpx.Request) -> httpx.Response:
        url, path = str(request.url), request.url.path
        host = request.url.host
        if host == "api.github.com":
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
                return httpx.Response(200, json=[repo])
            if path == "/repos/octo/app":
                return httpx.Response(200, json=repo)
            if path == "/repos/octo/app/commits/main":
                return httpx.Response(200, json={"sha": "a" * 40})
            if path.startswith("/repos/octo/app/git/trees/"):
                return httpx.Response(200, json={"tree": [{"type": "blob", "path": p} for p in state["files"]]})
            return httpx.Response(404, json={})
        if host == "raw.githubusercontent.com":
            return httpx.Response(200, text=state["files"][path.split("/", 4)[4]])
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
            if name == "evilpkg":
                vulns = [{"id": "MAL-2025-1", "summary": "Steals tokens", "affected": []}]
            return httpx.Response(200, json={"vulns": vulns})
        if host == "pypi.org":
            data = {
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
    deps_service.clear_list_cache()
    monkeypatch.setattr(
        github_client, "build_http_client", lambda: httpx.Client(transport=httpx.MockTransport(_handler(state)))
    )

    def run_now(scan_id):
        if state.get("hold"):
            return
        session = TestingSessionLocal()
        try:
            run_scan(session, scan_id)
        finally:
            session.close()

    monkeypatch.setattr(dispatcher, "dispatch_scan", run_now)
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


def _connect(client, headers, username="octo"):
    r = client.post("/api/v1/deps/github", headers=headers, json={"username": username})
    assert r.status_code == 200, r.text


def _scan(client, headers):
    r = client.post("/api/v1/deps/scans", headers=headers, json={"full_name": "octo/app"})
    assert r.status_code == 202, r.text
    return client.get(f"/api/v1/deps/scans/{r.json()['data']['id']}", headers=headers).json()["data"]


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
    assert len(vulns) == 1
    assert vulns[0]["kev"] and vulns[0]["epss"] == 0.5 and vulns[0]["fixed_version"] == "3.0.14"
    assert "hunter2tok" not in str(report)
    assert DepsPackage.where(db, scan_id=report["id"])[0].name == "django"
    assert {a.action for a in AuditLog.all(db)} == {"github.connect", "deps.scan"}

    repos = client.get("/api/v1/deps/repositories", headers=headers).json()["data"]["repositories"]
    assert repos[0]["latest_scan"]["id"] == report["id"]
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
    for path in ("overview", "github", "repositories", "scans", "scans/1", "settings"):
        assert client.get(f"/api/v1/deps/{path}").status_code == 401
    admin, member, outsider = (_auth(client, e) for e in ("a@example.com", "m@example.com", "g@example.com"))

    assert client.post("/api/v1/deps/github", headers=member, json={"username": "octo"}).status_code == 403
    assert client.post("/api/v1/deps/scans", headers=admin, json={"full_name": "octo/app"}).status_code == 403
    _connect(client, admin)
    scan_id = _scan(client, member)["id"]
    assert client.patch("/api/v1/deps/settings", headers=member, json={"cooldown_days": 1}).status_code == 403

    assert client.get(f"/api/v1/deps/scans/{scan_id}", headers=outsider).status_code == 404
    assert client.get("/api/v1/deps/scans", headers=outsider).json()["data"] == []
    assert client.get("/api/v1/deps/github", headers=outsider).json()["data"] == []
    # Another account's connection does not allow scanning this repository.
    _connect(client, outsider, "other")
    assert client.post("/api/v1/deps/scans", headers=outsider, json={"full_name": "octo/app"}).status_code == 403


def test_validation_private_repo_and_duplicate_scan(client, db, world):
    user = _tenant(db, "acme", "a@example.com")
    headers = _auth(client, "a@example.com")
    assert client.post("/api/v1/deps/github", headers=headers, json={"username": "a/../b"}).status_code == 422
    assert client.patch("/api/v1/deps/settings", headers=headers, json={"cooldown_days": -1}).status_code == 422
    assert client.patch("/api/v1/deps/settings", headers=headers, json={"cooldown_days": 3}).json()["data"] == {"cooldown_days": 3}
    _connect(client, headers)
    for name in ("octo/..", "octo/app/../x"):
        assert client.post("/api/v1/deps/scans", headers=headers, json={"full_name": name}).status_code == 422
    world["private"] = True
    assert client.post("/api/v1/deps/scans", headers=headers, json={"full_name": "octo/app"}).status_code == 403
    world["private"] = False
    world["hold"] = True
    body = {"full_name": "octo/app"}
    assert client.post("/api/v1/deps/scans", headers=headers, json=body).status_code == 202
    assert client.post("/api/v1/deps/scans", headers=headers, json=body).status_code == 409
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


def _repos(client, headers, query=""):
    return client.get(f"/api/v1/deps/repositories{query}", headers=headers).json()["data"]


def test_several_accounts_and_disconnect(client, db, world):
    _tenant(db, "acme", "a@example.com")
    _tenant(db, "globex", "g@example.com")
    admin, outsider = _auth(client, "a@example.com"), _auth(client, "g@example.com")
    _connect(client, admin, "https://github.com/octo")
    _connect(client, admin, "other")
    _connect(client, admin, "octo")  # connecting again must not duplicate
    accounts = client.get("/api/v1/deps/github", headers=admin).json()["data"]
    assert [a["login"] for a in accounts] == ["octo", "other"]

    world["other_broken"] = True
    data = _repos(client, admin, "?refresh=1")
    # One failing account is reported without hiding the others.
    assert [r["full_name"] for r in data["repositories"]] == ["octo/app"] and data["errors"][0].startswith("other:")

    assert client.delete(f"/api/v1/deps/github/{accounts[0]['id']}", headers=outsider).status_code == 404
    assert client.delete(f"/api/v1/deps/github/{accounts[0]['id']}", headers=admin).status_code == 200
    assert _repos(client, admin)["repositories"] == []
    assert client.post("/api/v1/deps/scans", headers=admin, json={"full_name": "octo/app"}).status_code == 403


def test_add_repository_by_link(client, db, world):
    _tenant(db, "acme", "a@example.com")
    _tenant(db, "acme", "m@example.com", "member")
    _tenant(db, "globex", "g@example.com")
    admin, member, outsider = (_auth(client, e) for e in ("a@example.com", "m@example.com", "g@example.com"))
    link = {"url": "https://github.com/else/lib"}

    assert client.post("/api/v1/deps/repositories", headers=member, json=link).status_code == 403
    world["private"] = True  # only affects octo/app
    r = client.post("/api/v1/deps/repositories", headers=admin, json=link)
    assert r.status_code == 201, r.text
    repo_id = r.json()["data"]["added_id"]
    # Adding twice (here through the old name) keeps one entry.
    again = client.post("/api/v1/deps/repositories", headers=admin, json={"url": "else/old-name"})
    assert again.json()["data"]["added_id"] == repo_id
    listed = _repos(client, member)["repositories"]
    assert [(x["full_name"], x["language"], x["account"]) for x in listed] == [("else/lib", "Python", None)]
    assert _repos(client, outsider)["repositories"] == []
    assert client.post("/api/v1/deps/scans", headers=outsider, json={"full_name": "else/lib"}).status_code == 403

    scan = client.post("/api/v1/deps/scans", headers=member, json={"full_name": "else/lib"})
    assert scan.status_code == 202, scan.text
    assert _repos(client, admin)["repositories"][0]["latest_scan"]["id"] == scan.json()["data"]["id"]

    assert client.delete(f"/api/v1/deps/repositories/{repo_id}", headers=outsider).status_code == 404
    assert client.delete(f"/api/v1/deps/repositories/{repo_id}", headers=admin).status_code == 200
    assert _repos(client, admin)["repositories"] == []
    # History survives removal.
    assert len(client.get("/api/v1/deps/scans", headers=admin).json()["data"]) == 1

    private = client.post("/api/v1/deps/repositories", headers=admin, json={"url": "octo/app"})
    assert private.status_code == 403
