"""
Database seeding for Chaukas.
Creates: 1 account, admin + superadmin roles, seed users, permissions matrix.
"""

import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DEMO_PASSWORD = "password123"

DEMO_WORKSPACE_USERS: tuple[tuple[str, str, str], ...] = (
    ("recruiter@example.com", "Recruiter Riley", "recruiter"),
    ("hm@example.com", "Hiring Manager Morgan", "hiring_manager"),
    ("coordinator@example.com", "Coordinator Casey", "coordinator"),
    ("interviewer@example.com", "Interviewer Ira", "interviewer"),
    ("sourcer@example.com", "Sourcer Sam", "sourcer"),
    ("approver@example.com", "Approver Avery", "approver"),
    ("jobadmin@example.com", "Job Admin Jordan", "job_admin"),
    ("basic@example.com", "Basic Bailey", "member"),
)

ROLE_SLUG_LABELS: dict[str, tuple[str, str]] = {
    "superadmin": ("Super Admin", "Highest workspace access"),
    "site_admin": ("Site Admin", "Full system configuration"),
    "admin": ("Admin", "Full workspace access"),
    "job_admin": ("Job Admin", "Job admin (no site role matrix edits)"),
    "recruiter": ("Recruiter", "Pipeline and posting operator"),
    "hiring_manager": ("Hiring Manager", "Role owner / decision maker"),
    "coordinator": ("Coordinator", "Scheduling and logistics"),
    "interviewer": ("Interviewer", "Evaluation and scorecards"),
    "sourcer": ("Sourcer", "Sourcing and tagging"),
    "approver": ("Approver", "Offer / comp approval"),
    "member": ("Member", "Basic workspace access"),
    "basic": ("Basic", "Basic workspace access"),
}


def _get_or_create_role(db, account_id: int, slug: str, now: datetime):
    from app.models.role import Role

    r = Role.find_by(db, account_id=account_id, slug=slug)
    if r:
        return r
    label, desc = ROLE_SLUG_LABELS.get(slug, (slug.replace("_", " ").title(), ""))
    r = Role(account_id=account_id, name=label, slug=slug, description=desc, created_at=now)
    db.add(r)
    db.flush()
    return r


def _ensure_permission_rows(db) -> bool:
    from app.models.permission import Permission
    from app.services.permission_resolution_service import PERMISSION_CATALOG

    changed = False
    for resource, action, description in PERMISSION_CATALOG:
        existing = Permission.find_by(db, resource=resource, action=action)
        if existing:
            continue
        db.add(Permission(resource=resource, action=action, description=description))
        changed = True
    if changed:
        db.flush()
    return changed


def _permission_id_for_key(db, key: str) -> int | None:
    from app.models.permission import Permission

    resource, _, action = key.partition(":")
    if not action:
        return None
    p = Permission.find_by(db, resource=resource, action=action)
    return p.id if p else None


def _link_role_to_keys(db, role, keys: frozenset[str]) -> bool:
    from app.models.role_permission import RolePermission

    changed = False
    for key in keys:
        pid = _permission_id_for_key(db, key)
        if pid is None:
            continue
        existing = RolePermission.find_by(db, role_id=role.id, permission_id=pid)
        if existing:
            continue
        db.add(RolePermission(role_id=role.id, permission_id=pid))
        changed = True
    if changed:
        db.flush()
    return changed


def _ensure_role_permissions_for_account(db, account_id: int, now: datetime) -> bool:
    from app.models.role import Role
    from app.services.permission_resolution_service import ALL_PERMISSION_KEYS, WORKSPACE_ROLE_PERMISSIONS

    changed = False
    if _ensure_permission_rows(db):
        changed = True
    slugs = set(WORKSPACE_ROLE_PERMISSIONS.keys()) | {"admin", "superadmin"}
    for slug in slugs:
        role = Role.find_by(db, account_id=account_id, slug=slug)
        if not role:
            if slug not in ROLE_SLUG_LABELS:
                continue
            role = _get_or_create_role(db, account_id, slug, now)
            changed = True
        if slug in ("admin", "superadmin"):
            keys = ALL_PERMISSION_KEYS
        else:
            keys = WORKSPACE_ROLE_PERMISSIONS.get(slug, frozenset())
        if keys and _link_role_to_keys(db, role, keys):
            changed = True
    return changed


def _ensure_demo_user(db, account_id: int, email: str, name: str, role_slug: str, now: datetime) -> bool:
    from app.models.account_user import AccountUser
    from app.models.account_user_role import AccountUserRole
    from app.models.user import User

    changed = False
    user = User.find_by(db, email=email)
    if not user:
        user = User(
            email=email,
            name=name,
            status="active",
            created_at=now,
            updated_at=now,
        )
        user.set_password(DEMO_PASSWORD)
        db.add(user)
        db.flush()
        changed = True
    au = AccountUser.find_by(db, user_id=user.id, account_id=account_id)
    if not au:
        au = AccountUser(
            account_id=account_id,
            user_id=user.id,
            status="active",
            joined_at=now,
            created_at=now,
        )
        db.add(au)
        db.flush()
        changed = True
    role = _get_or_create_role(db, account_id, role_slug, now)
    link = AccountUserRole.find_by(db, account_user_id=au.id, role_id=role.id)
    if not link:
        db.add(AccountUserRole(account_user_id=au.id, role_id=role.id))
        changed = True
    return changed


def _ensure_superadmin_role_for_admin(db, account_id: int, now: datetime) -> bool:
    from app.models.account_user import AccountUser
    from app.models.account_user_role import AccountUserRole
    from app.models.role import Role
    from app.models.user import User

    user = User.find_by(db, email="admin@example.com")
    if not user:
        return False
    au = AccountUser.find_by(db, user_id=user.id, account_id=account_id)
    if not au:
        return False
    role = Role.find_by(db, account_id=account_id, slug="superadmin")
    if not role:
        role = Role(
            account_id=account_id,
            name="Super Admin",
            slug="superadmin",
            description="Highest workspace access",
            created_at=now,
        )
        db.add(role)
        db.flush()
    existing = AccountUserRole.find_by(db, account_user_id=au.id, role_id=role.id)
    if not existing:
        db.add(AccountUserRole(account_user_id=au.id, role_id=role.id))
        return True
    return False


def run_seeds() -> None:
    from app.models.account import Account
    from app.models.account_user import AccountUser
    from app.models.account_user_role import AccountUserRole
    from app.models.role import Role
    from app.models.user import User
    from config.database import SessionLocal

    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        if User.find_by(db, email="admin@example.com"):
            acct = Account.find_by(db, slug="acme-corp")
            if acct:
                changed = _ensure_superadmin_role_for_admin(db, acct.id, now)
                changed = _ensure_role_permissions_for_account(db, acct.id, now) or changed
                for email, name, slug in DEMO_WORKSPACE_USERS:
                    if _ensure_demo_user(db, acct.id, email, name, slug, now):
                        changed = True
                if changed:
                    db.commit()
                    print("Seeds: workspace roles, permissions, and demo users updated.")
                else:
                    print("Seeds: already seeded, skipping.")
            else:
                print("Seeds: already seeded, skipping.")
            return

        account = Account(
            name="Acme Corp",
            slug="acme-corp",
            plan="pro",
            status="active",
            settings={},
            created_at=now,
            updated_at=now,
        )
        db.add(account)
        db.flush()

        role = Role(
            account_id=account.id,
            name="Admin",
            slug="admin",
            description="Full access",
            created_at=now,
        )
        db.add(role)
        db.flush()

        user = User(
            email="admin@example.com",
            name="Admin User",
            status="active",
            created_at=now,
            updated_at=now,
        )
        user.set_password("password123")
        db.add(user)
        db.flush()

        au = AccountUser(
            account_id=account.id,
            user_id=user.id,
            status="active",
            joined_at=now,
            created_at=now,
        )
        db.add(au)
        db.flush()

        db.add(AccountUserRole(account_user_id=au.id, role_id=role.id))

        super_role = Role(
            account_id=account.id,
            name="Super Admin",
            slug="superadmin",
            description="Highest workspace access",
            created_at=now,
        )
        db.add(super_role)
        db.flush()
        db.add(AccountUserRole(account_user_id=au.id, role_id=super_role.id))

        _ensure_role_permissions_for_account(db, account.id, now)
        for email, name, slug in DEMO_WORKSPACE_USERS:
            _ensure_demo_user(db, account.id, email, name, slug, now)

        db.commit()

        print(f"Seeds: created account '{account.name}', user '{user.email}' with role '{role.name}'")
        print("Login: admin@example.com / password123")
        print(
            "Demo users: recruiter@, hm@, coordinator@, interviewer@, sourcer@, approver@, jobadmin@, basic@ "
            "— all @example.com, password password123."
        )
    finally:
        db.close()
