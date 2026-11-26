# /app/backend/services/permissions.py
# Team members & custom roles — permission catalogue, presets and helpers.
#
# A business owner (merchant, or an individual 'basic' account) can create roles
# made of these permissions and invite team members. Members act for the owner
# by sending the `X-Act-As: <owner_id>` header (see dependencies.get_actor).
# Owners always hold the wildcard "*".

from typing import Iterable, Optional

WILDCARD = "*"

# key -> metadata. phase: 1 = live now, 2 = reserved for Phase-2 (not assignable yet).
PERMISSIONS: dict[str, dict] = {
    "orders:view":         {"label": "View orders",                 "group": "Orders",       "phase": 1},
    "orders:create":       {"label": "Create orders",               "group": "Orders",       "phase": 1},
    "orders:cancel":       {"label": "Cancel orders",               "group": "Orders",       "phase": 1},
    "orders:dispatch":     {"label": "Manage driver offers",        "group": "Orders",       "phase": 1},
    "drivers:view":        {"label": "View drivers",                "group": "Drivers",      "phase": 1},
    "wallet:view":         {"label": "View wallet & top up",        "group": "Wallet",       "phase": 1},
    "wallet:withdraw":     {"label": "Withdraw & change bank",      "group": "Wallet",       "phase": 1},
    "api_keys:manage":     {"label": "Manage API keys",             "group": "Developers",   "phase": 1},
    "integrations:manage": {"label": "Manage store integrations",   "group": "Developers",   "phase": 1},
    "stores:manage":       {"label": "Manage stores / pickup points", "group": "Stores",     "phase": 1},
    "team:manage":         {"label": "Manage team & roles",         "group": "Team",         "phase": 1},
    "reports:view":        {"label": "View reports & analytics",    "group": "Reports",      "phase": 1},
    # ── Phase 2 (reserved) ──
    "fleet:view":          {"label": "View fleet",                  "group": "Fleet",        "phase": 2},
    "fleet:manage":        {"label": "Manage fleet",                "group": "Fleet",        "phase": 2},
    "carriers:manage":     {"label": "Manage carriers",             "group": "Fleet",        "phase": 2},
}

PHASE1_PERMISSIONS = [k for k, v in PERMISSIONS.items() if v["phase"] == 1]

PRESETS: dict[str, dict] = {
    "Owner": {
        "description": "Full access to everything, including team and withdrawals.",
        "permissions": [WILDCARD],
    },
    "Manager": {
        "description": "Runs day-to-day operations. Cannot withdraw money or manage the team.",
        "permissions": [p for p in PHASE1_PERMISSIONS if p not in ("wallet:withdraw", "team:manage")],
    },
    "Agent": {
        "description": "Books deliveries and follows them up.",
        "permissions": ["orders:view", "orders:create", "drivers:view"],
    },
    "Dispatcher": {
        "description": "Books deliveries, manages driver offers and cancellations.",
        "permissions": ["orders:view", "orders:create", "orders:dispatch", "orders:cancel", "drivers:view"],
    },
    "Finance": {
        "description": "Sees the wallet, reports and orders.",
        "permissions": ["wallet:view", "reports:view", "orders:view"],
    },
}

# Preset roles seeded (as is_system roles) for each owner. "Owner" is implicit — the
# account holder — so it is not assignable to invited members.
SEEDED_PRESETS = ["Manager", "Agent", "Dispatcher", "Finance"]


def has_permission(perms: Optional[Iterable[str]], perm: str) -> bool:
    """True if `perms` grants `perm` ('*' grants everything; 'orders:*' grants the group)."""
    if not perms:
        return False
    perms = set(perms)
    if WILDCARD in perms or perm in perms:
        return True
    area = perm.split(":", 1)[0]
    return f"{area}:*" in perms


def validate_permissions(perms: Optional[Iterable[str]]) -> list[str]:
    """Return the cleaned, de-duplicated list; raise ValueError on unknown / non-assignable perms."""
    cleaned: list[str] = []
    for p in perms or []:
        p = (p or "").strip()
        if not p:
            continue
        if p == WILDCARD:
            raise ValueError("'*' (full access) is reserved for the account owner")
        meta = PERMISSIONS.get(p)
        if not meta:
            raise ValueError(f"Unknown permission '{p}'")
        if meta["phase"] != 1:
            raise ValueError(f"Permission '{p}' is not available yet")
        if p not in cleaned:
            cleaned.append(p)
    return cleaned


def catalogue() -> dict:
    """Shape served by GET /api/team/permissions."""
    groups: dict[str, list] = {}
    for key, meta in PERMISSIONS.items():
        groups.setdefault(meta["group"], []).append(
            {"key": key, "label": meta["label"], "phase": meta["phase"], "available": meta["phase"] == 1}
        )
    return {
        "permissions": [{"key": k, **v, "available": v["phase"] == 1} for k, v in PERMISSIONS.items()],
        "groups": [{"name": name, "permissions": items} for name, items in groups.items()],
        "presets": [{"name": name, **data} for name, data in PRESETS.items()],
    }

