"""
strapQ platform-admin bootstrap (the internal admin console at /admin).

Run on the server with the same environment (DATABASE_URL) as the backend
(Render: Shell tab · Docker: `docker run --env-file .env strapq-api python manage_admin.py …`).

    python manage_admin.py bootstrap-super owner@strapq.com   # ONE-TIME: create the single super admin
    python manage_admin.py list                               # who are the admins
    python manage_admin.py transfer-super new-owner@strapq.com  # hand the super-admin seat to someone else
    python manage_admin.py set-password owner@strapq.com      # set a new password (when email isn't set up yet)

bootstrap-super: if no account exists for that email it is CREATED — you'll be asked for a name,
phone and password (typed twice, hidden). If the account already exists it's promoted and keeps
its password. Non-interactive (CI / no TTY): set STRAPQ_ADMIN_NAME, STRAPQ_ADMIN_PHONE and
STRAPQ_ADMIN_PASSWORD in the environment for that one command.

After bootstrap, the super admin adds and removes other admins from the dashboard
(/admin/admins). These break-glass commands also exist for recovery:

    python manage_admin.py grant  ops@strapq.com
    python manage_admin.py revoke ops@strapq.com              # refuses for the super admin

Other admins must register a normal strapQ account first; the super admin then adds them from
/admin/admins. Works against SQLite (local) and Postgres / Supabase (production) — whichever
DATABASE_URL is set when you run it.
"""
import asyncio
import getpass
import os
import re
import sys

from sqlalchemy import select, func

from database import AsyncSessionLocal
from models import User


async def _find(db, email: str) -> User | None:
    return (await db.execute(select(User).where(func.lower(User.email) == email.strip().lower()))).scalars().first()


async def _super_admins(db) -> list[User]:
    users = (await db.execute(select(User))).scalars().all()
    return [u for u in users if "super_admin" in (u.roles or [])]


async def _audit(db, user: User, action: str, summary: str) -> None:
    try:
        from services.audit import record
        record(db, None, action, target_type="user", target_id=user.id, summary=summary, meta={"via": "cli"})
    except Exception:  # noqa: BLE001 — never block the CLI on logging
        pass


MIN_PASSWORD = 10


def _password_problem(pw: str) -> str | None:
    if len(pw) < MIN_PASSWORD:
        return f"Use at least {MIN_PASSWORD} characters."
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "Mix letters and numbers."
    return None


def _ask_password() -> str | None:
    env_pw = os.environ.get("STRAPQ_ADMIN_PASSWORD")
    if env_pw:
        problem = _password_problem(env_pw)
        if problem:
            print(f"STRAPQ_ADMIN_PASSWORD is too weak: {problem}")
            return None
        return env_pw
    if not sys.stdin.isatty():
        print("No terminal to type a password in. Set STRAPQ_ADMIN_PASSWORD for this command.")
        return None
    for _ in range(3):
        pw = getpass.getpass("Password (hidden): ")
        problem = _password_problem(pw)
        if problem:
            print(problem)
            continue
        if getpass.getpass("Repeat password: ") != pw:
            print("Passwords don't match.")
            continue
        return pw
    return None


def _ask(label: str, env: str, validate=None) -> str | None:
    value = os.environ.get(env) or (input(f"{label}: ").strip() if sys.stdin.isatty() else "")
    if not value or (validate and not validate(value)):
        print(f"{label} is required (or set {env}).")
        return None
    return value.strip()


async def _create_account(db, email: str) -> User | None:
    from dependencies import hash_password
    print(f"No account for {email} yet — creating it.")
    name = _ask("Full name", "STRAPQ_ADMIN_NAME", lambda v: len(v.split()) >= 2)
    phone = _ask("Phone (e.g. 08031234567)", "STRAPQ_ADMIN_PHONE",
                 lambda v: len(re.sub(r"\D", "", v)) >= 10)
    if not (name and phone):
        return None
    password = _ask_password()
    if not password:
        return None
    user = User(email=email.strip().lower(), password_hash=hash_password(password), full_name=name,
                phone=phone, roles=["basic"], active_role="basic", intended_role="basic")
    db.add(user)
    await db.flush()
    return user


async def bootstrap_super(email: str) -> int:
    async with AsyncSessionLocal() as db:
        existing = await _super_admins(db)
        if existing:
            print(f"A super admin already exists ({existing[0].email}). Use transfer-super to hand it over.")
            return 1
        user = await _find(db, email)
        if not user:
            user = await _create_account(db, email)
            if not user:
                print("Nothing changed.")
                return 1
        roles = [r for r in (user.roles or []) if r not in ("admin", "super_admin")]
        user.roles = roles + ["admin", "super_admin"]
        await _audit(db, user, "admin.bootstrap_super", f"{user.email} bootstrapped as super admin")
        await db.commit()
        print(f"{user.email} is now the strapQ super admin. Log in again and open /admin.")
        return 0


async def transfer_super(email: str) -> int:
    async with AsyncSessionLocal() as db:
        user = await _find(db, email)
        if not user:
            print(f"No user with email {email}.")
            return 1
        for old in await _super_admins(db):
            if old.id != user.id:
                old.roles = [r for r in old.roles if r != "super_admin"]   # stays a normal admin
        roles = list(user.roles or [])
        for r in ("admin", "super_admin"):
            if r not in roles:
                roles.append(r)
        user.roles = roles
        await _audit(db, user, "admin.transfer_super", f"Super admin seat transferred to {user.email}")
        await db.commit()
        print(f"{user.email} is now the super admin.")
        return 0


async def set_password(email: str) -> int:
    from dependencies import hash_password
    async with AsyncSessionLocal() as db:
        user = await _find(db, email)
        if not user:
            print(f"No user with email {email}.")
            return 1
        password = _ask_password()
        if not password:
            print("Nothing changed.")
            return 1
        user.password_hash = hash_password(password)
        await _audit(db, user, "admin.set_password", f"Password set from the server for {user.email}")
        await db.commit()
        print(f"Password updated for {user.email}.")
        return 0


async def grant(email: str) -> int:
    async with AsyncSessionLocal() as db:
        user = await _find(db, email)
        if not user:
            print(f"No user with email {email}. They must register first.")
            return 1
        roles = list(user.roles or [])
        if "admin" in roles:
            print(f"{user.email} is already an admin.")
            return 0
        user.roles = roles + ["admin"]
        await _audit(db, user, "admin.add", f"{user.email} granted admin")
        await db.commit()
        print(f"Granted admin to {user.email}. They can open /admin after logging in again.")
        return 0


async def revoke(email: str) -> int:
    async with AsyncSessionLocal() as db:
        user = await _find(db, email)
        if not user or "admin" not in (user.roles or []):
            print(f"{email} is not an admin.")
            return 1
        if "super_admin" in (user.roles or []):
            print("That account is the super admin. Use transfer-super to move the seat first.")
            return 1
        user.roles = [r for r in user.roles if r != "admin"]
        if user.active_role == "admin":
            user.active_role = user.roles[0] if user.roles else "basic"
        await _audit(db, user, "admin.remove", f"{user.email} admin revoked")
        await db.commit()
        print(f"Revoked admin from {user.email}.")
        return 0


async def list_admins() -> int:
    async with AsyncSessionLocal() as db:
        users = (await db.execute(select(User))).scalars().all()
        admins = [u for u in users if "admin" in (u.roles or [])]
        for u in admins:
            flag = "  [SUPER ADMIN]" if "super_admin" in (u.roles or []) else ""
            print(f"- {u.email} ({u.full_name}){flag}")
        if not admins:
            print("No admins yet. Run: python manage_admin.py bootstrap-super you@yourcompany.com")
        return 0


COMMANDS = {"bootstrap-super": bootstrap_super, "transfer-super": transfer_super,
            "set-password": set_password, "grant": grant, "revoke": revoke}


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "list":
        return asyncio.run(list_admins())
    if len(argv) < 3 or argv[1] not in COMMANDS:
        print(__doc__)
        return 2
    from database import DATABASE_URL
    host = re.sub(r"//[^@]*@", "//***@", DATABASE_URL)        # never print the password
    print(f"Database: {host}")
    return asyncio.run(COMMANDS[argv[1]](argv[2]))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
