# /app/backend/services/kyc.py
# Identity verification (KYC) rules — the single source of truth for BOTH the API and the web form
# (the form renders whatever GET /api/verification/requirements returns).
#
# Profiles (who must provide what):
#   personal               Personal sender (role "basic") — no verification
#   business_unregistered  owner's name (as on NIN) + NIN + NIN card/slip FRONT and BACK + face photo
#                          — every photo with the in-app CAMERA (no uploads)
#   business_registered    director's name (as on NIN) + NIN + NIN card/slip (camera OR upload)
#                          + business registration number + registration document (camera OR upload)
#   driver                 legal first/last name (as on NIN) + NIN + NIN photo + selfie + licence number
#                          + licence photo (+ optional vehicle registration / proof of ownership)
#                          — every photo with the CAMERA; optional BVN helps open the wallet account
#   managed_driver         NIN + NIN photo + selfie (camera)
#   provider_registered    CAC number + CAC document + owner's name + NIN + NIN photo + selfie (all CAMERA)
#   provider_unregistered  owner's name + NIN + NIN photo + selfie (all CAMERA)
#
# "Camera" is enforced end to end: the web form only offers a live camera for those fields, the upload
# API records the capture source in the stored object key (services/storage_service.capture_source),
# and submit() rejects files for camera-only fields that weren't captured live.
#
# Name vs NIN: checked by the reviewing admin, who cannot approve until every item of the checklist
# for the profile (name matches NIN, face matches ID, …) is ticked. An automatic NIN lookup can be
# added later behind a flag.

from __future__ import annotations

import re
from typing import Optional

from fastapi import HTTPException

from services import storage_service as storage

PROFILES = ("personal", "business_unregistered", "business_registered", "driver", "managed_driver",
            "provider_registered", "provider_unregistered")

PROFILE_LABELS = {
    "personal": "Personal sender",
    "business_unregistered": "Business (not registered with CAC)",
    "business_registered": "Registered business",
    "driver": "Independent driver",
    "managed_driver": "Fleet driver",
    "provider_registered": "Registered provider",
    "provider_unregistered": "Provider (not registered with CAC)",
}

# field key → (User column, upload category or None)
COLUMNS = {
    "owner_name": ("director_name", None),
    "legal_first_name": ("legal_first_name", None),
    "legal_last_name": ("legal_last_name", None),
    "nin_number": ("nin_number", None),
    "nin_front": ("nin_doc_url", "nin"),
    "nin_back": ("nin_doc_back_url", "nin"),
    "selfie": ("selfie_photo_url", "selfies"),
    "cac_number": ("cac_number", None),
    "cac_doc": ("cac_doc_url", "cac"),
    "licence_number": ("licence_number", None),
    "licence_doc": ("driver_licence_url", "licences"),
    "vehicle_reg_doc": ("vehicle_reg_doc_url", "vehicle_papers"),
    "bvn": ("bvn", None),
}

CAMERA = "camera"                       # live camera only
CAMERA_OR_UPLOAD = "camera_or_upload"   # live camera, or upload a photo / PDF


def _f(key, label, kind, required=True, capture=None, help=None, placeholder=None, side=None):
    d = {"key": key, "label": label, "kind": kind, "required": required}
    if capture:
        d["capture"] = capture
        d["category"] = COLUMNS[key][1]
        d["facing"] = "user" if key == "selfie" else "environment"
    if help:
        d["help"] = help
    if placeholder:
        d["placeholder"] = placeholder
    return d


NIN = _f("nin_number", "NIN (National Identification Number)", "nin", placeholder="11 digits")


def _owner_name(director: bool):
    who = "Director" if director else "Owner"
    return _f("owner_name", f"{who}'s full name (exactly as on the NIN)", "name",
              help="We compare this with the name on the NIN card/slip — it must match.")


def requirements(profile: str) -> list[dict]:
    if profile == "personal":
        return []
    if profile == "business_unregistered":
        return [
            _owner_name(False), NIN,
            _f("nin_front", "NIN card / slip — FRONT", "photo", capture=CAMERA,
               help="Use your camera. Place the card on a flat surface with good light."),
            _f("nin_back", "NIN card / slip — BACK", "photo", capture=CAMERA),
            _f("selfie", "Your face (live photo)", "selfie", capture=CAMERA,
               help="Look straight at the camera. No hats or sunglasses."),
        ]
    if profile == "business_registered":
        return [
            _owner_name(True), NIN,
            _f("nin_front", "Director's NIN card / slip — FRONT", "document", capture=CAMERA_OR_UPLOAD),
            _f("nin_back", "Director's NIN card — BACK (if it's a card)", "document", required=False,
               capture=CAMERA_OR_UPLOAD),
            _f("cac_number", "Business registration number (RC / BN)", "cac_number", placeholder="e.g. RC 1234567"),
            _f("cac_doc", "Business registration document (CAC certificate)", "document",
               capture=CAMERA_OR_UPLOAD),
        ]
    if profile == "driver":
        return [
            _f("legal_first_name", "First name (as on NIN)", "name_part",
               help="Used for your wallet account number — must match your NIN and bank."),
            _f("legal_last_name", "Last name (as on NIN)", "name_part"),
            NIN,
            _f("nin_front", "NIN card / slip", "photo", capture=CAMERA),
            _f("selfie", "Selfie (live photo)", "selfie", capture=CAMERA),
            _f("licence_number", "Driver's licence number", "licence"),
            _f("licence_doc", "Driver's licence (photo)", "photo", capture=CAMERA),
            _f("vehicle_reg_doc", "Vehicle registration / proof of ownership", "photo", required=False,
               capture=CAMERA),
            _f("bvn", "BVN (optional — speeds up your wallet account number)", "bvn", required=False,
               placeholder="11 digits", help="Encrypted. Only used to confirm your identity with Paystack."),
        ]
    if profile == "managed_driver":
        return [
            NIN,
            _f("nin_front", "NIN card / slip", "photo", capture=CAMERA),
            _f("selfie", "Selfie (live photo)", "selfie", capture=CAMERA),
        ]
    if profile == "provider_registered":
        return [
            _f("cac_number", "CAC registration number (RC / BN)", "cac_number", placeholder="e.g. RC 1234567"),
            _f("cac_doc", "CAC certificate (photo)", "photo", capture=CAMERA),
            _owner_name(False), NIN,
            _f("nin_front", "Owner's NIN card / slip", "photo", capture=CAMERA),
            _f("selfie", "Owner's selfie (live photo)", "selfie", capture=CAMERA),
        ]
    if profile == "provider_unregistered":
        return [
            _owner_name(False), NIN,
            _f("nin_front", "Owner's NIN card / slip", "photo", capture=CAMERA),
            _f("selfie", "Owner's selfie (live photo)", "selfie", capture=CAMERA),
        ]
    raise HTTPException(status_code=400, detail=f"Unknown verification profile '{profile}'")


# What the reviewing admin must confirm before approving
CHECKS = {
    "docs_legible": "All photos/documents are clear, complete and not edited",
    "nin_number_matches": "The NIN typed matches the NIN on the card/slip",
    "name_matches_nin": "The name provided matches the name on the NIN exactly",
    "face_matches_id": "The live face photo matches the photo on the NIN",
    "captured_live": "Camera photos look live (not a photo of a screen or a photocopy)",
    "cac_matches": "The registration number matches the CAC document and business name",
    "licence_valid": "The driver's licence is valid (not expired) and in the same name",
}


def checklist(profile: str) -> list[dict]:
    if profile == "personal":
        return []
    fields = {f["key"]: f for f in requirements(profile)}
    keys = ["docs_legible", "nin_number_matches"]
    if "owner_name" in fields or "legal_first_name" in fields:
        keys.append("name_matches_nin")
    if "selfie" in fields:
        keys.append("face_matches_id")
    if any(f.get("capture") == CAMERA for f in fields.values()):
        keys.append("captured_live")
    if "cac_number" in fields:
        keys.append("cac_matches")
    if "licence_number" in fields:
        keys.append("licence_valid")
    return [{"key": k, "label": CHECKS[k]} for k in keys]


def profile_for(user, registered: Optional[bool] = None) -> str:
    role = user.active_role or user.intended_role or "merchant"
    if role == "basic":
        return "personal"
    if role == "driver":
        return "managed_driver" if user.driver_type == "managed" else "driver"
    reg = bool(user.business_registered) if registered is None else bool(registered)
    if role == "provider":
        return "provider_registered" if reg else "provider_unregistered"
    return "business_registered" if reg else "business_unregistered"


# ── validation ──────────────────────────────────────────────────────────────

_DIGITS = re.compile(r"\D")
_CAC = re.compile(r"^(RC|BN|IT|LP|LLP)?[- ]?\d{4,9}$", re.I)
_LICENCE = re.compile(r"^[A-Z0-9][A-Z0-9\-/ ]{4,29}$", re.I)
_NAME_PART = re.compile(r"^[A-Za-zÀ-ÿ'’\-. ]{2,100}$")


def _clean_text(kind: str, value) -> str:
    v = re.sub(r"\s+", " ", str(value or "")).strip()
    if kind == "nin":
        v = _DIGITS.sub("", v)
        if len(v) != 11:
            raise ValueError("NIN must be exactly 11 digits")
    elif kind == "bvn":
        v = _DIGITS.sub("", v)
        if len(v) != 11:
            raise ValueError("BVN must be exactly 11 digits")
    elif kind == "cac_number":
        v = v.upper()
        if not _CAC.match(v):
            raise ValueError("Enter the registration number as on the certificate, e.g. RC 1234567 or BN 1234567")
    elif kind == "licence":
        v = v.upper()
        if not _LICENCE.match(v):
            raise ValueError("Enter the licence number as printed on the licence")
    elif kind == "name":
        if len(v) < 5 or len(v.split(" ")) < 2 or len(v) > 255:
            raise ValueError("Enter the full name (first and last name) exactly as on the NIN")
    elif kind == "name_part":
        if not _NAME_PART.match(v):
            raise ValueError("Use letters only, as on your NIN")
    return v


def _check_file(field: dict, ref: str, user_id: str) -> None:
    label = field["label"]
    if not storage.key_from_ref(ref):
        raise ValueError(f"{label}: please capture it again in the app")
    if storage.owner_id_from_ref(ref) != user_id:
        raise ValueError(f"{label}: this file wasn't uploaded from your account")
    if field["category"] and storage.category_of(ref) not in (field["category"], "documents"):
        raise ValueError(f"{label}: wrong document type")
    if field["capture"] == CAMERA:
        if storage.capture_source(ref) != "camera":
            raise ValueError(f"{label}: must be taken with your camera — uploads aren't accepted")
        if not storage.is_image_ref(ref):
            raise ValueError(f"{label}: must be a photo")
    elif field["kind"] in ("photo", "selfie") and not storage.is_image_ref(ref):
        raise ValueError(f"{label}: must be a photo (JPG/PNG)")


def apply_submission(user, profile: str, data: dict) -> list[str]:
    """Validate a submission against the profile and write it to the user.

    Values already on file count (a resubmission only needs what changed), but every file is
    re-checked against today's rules. Returns the list of problems (empty = OK); writes nothing
    when there are problems.
    """
    problems: list[str] = []
    updates: dict = {}
    for field in requirements(profile):
        key = field["key"]
        column = COLUMNS[key][0]
        sent = data.get(key)
        value = sent if sent not in (None, "") else getattr(user, column, None)
        if value in (None, ""):
            if field["required"]:
                problems.append(f"{field['label']} is required")
            continue
        try:
            if field.get("capture"):
                _check_file(field, str(value), user.id)
                clean = str(value)
            else:
                clean = _clean_text(field["kind"], value)
        except ValueError as e:
            problems.append(str(e))
            continue
        updates[column] = clean
    if problems:
        return problems
    for column, value in updates.items():
        setattr(user, column, value)
    return []


def submission_view(user, profile: str) -> dict:
    """What the user has on file for each field (masked / booleans + capture source)."""
    from services.field_crypto import mask
    out = {}
    for field in requirements(profile):
        column = COLUMNS[field["key"]][0]
        value = getattr(user, column, None)
        if field.get("capture"):
            out[field["key"]] = {"provided": bool(value), "capture": storage.capture_source(value) if value else None}
        elif field["kind"] in ("nin", "bvn", "licence"):
            out[field["key"]] = {"provided": bool(value), "masked": mask(value) if value else None}
        else:
            out[field["key"]] = {"provided": bool(value), "value": value}
    return out


def admin_view(user, profile: str) -> list[dict]:
    """Every field with its real value (decrypted) and a short-lived signed URL for files."""
    flagged = flagged_fields_of(user)
    approved = set(approved_fields_of(user))
    rows = []
    for field in requirements(profile):
        column = COLUMNS[field["key"]][0]
        value = getattr(user, column, None)
        key = field["key"]
        row = {"key": key, "label": field["label"], "kind": field["kind"],
               "required": field["required"], "capture_rule": field.get("capture"),
               "flagged_note": flagged.get(key), "previously_approved": key in approved}
        if field.get("capture"):
            row.update(provided=bool(value), url=storage.resolve_url(value) if value else None,
                       capture=storage.capture_source(value) if value else None,
                       is_pdf=bool(value and str(value).lower().endswith(".pdf")))
        else:
            row.update(provided=bool(value), value=value)
        rows.append(row)
    return rows


def flagged_fields_of(user) -> dict[str, str]:
    cl = user.kyc_checklist if isinstance(user.kyc_checklist, dict) else {}
    raw = cl.get("_flagged")
    return {str(k): str(v) for k, v in raw.items()} if isinstance(raw, dict) else {}


def approved_fields_of(user) -> list[str]:
    cl = user.kyc_checklist if isinstance(user.kyc_checklist, dict) else {}
    raw = cl.get("_approved")
    return [str(k) for k in raw] if isinstance(raw, list) else []


def field_statuses(user, profile: str) -> dict[str, dict]:
    """Per-field review state so users only fix flagged items instead of starting over."""
    flagged = flagged_fields_of(user)
    approved = set(approved_fields_of(user))
    vs = user.verification_status
    out: dict[str, dict] = {}
    for field in requirements(profile):
        key = field["key"]
        column = COLUMNS[key][0]
        provided = bool(getattr(user, column, None))
        if vs == "verified":
            st, note = ("approved" if provided else "missing"), None
        elif key in flagged:
            st, note = "needs_fix", flagged[key]
        elif key in approved and provided:
            st, note = "approved", None
        elif vs == "under_review" and provided:
            st, note = "under_review", None
        elif provided:
            st, note = "provided", None
        else:
            st, note = "missing", None
        out[key] = {"status": st, "note": note}
    return out


def progress_steps(user, profile: str) -> list[dict]:
    """4-step verification progress tracker shown on /verification."""
    vs = user.verification_status or "pending"
    flagged_n = len(flagged_fields_of(user))
    if vs == "verified":
        return [
            {"key": "account", "label": "Account created", "state": "done"},
            {"key": "documents", "label": "Documents submitted", "state": "done"},
            {"key": "review", "label": "Admin review", "state": "done"},
            {"key": "verified", "label": "Verified", "state": "done"},
        ]
    if vs == "under_review":
        return [
            {"key": "account", "label": "Account created", "state": "done"},
            {"key": "documents", "label": "Documents submitted", "state": "done"},
            {"key": "review", "label": "Admin review", "state": "current"},
            {"key": "verified", "label": "Verified", "state": "upcoming"},
        ]
    if vs in ("changes_requested", "rejected"):
        doc_label = f"Fix {flagged_n} flagged item{'s' if flagged_n != 1 else ''}" if flagged_n else "Update documents"
        return [
            {"key": "account", "label": "Account created", "state": "done"},
            {"key": "documents", "label": doc_label, "state": "action_needed"},
            {"key": "review", "label": "Admin review", "state": "upcoming"},
            {"key": "verified", "label": "Verified", "state": "upcoming"},
        ]
    return [
        {"key": "account", "label": "Account created", "state": "done"},
        {"key": "documents", "label": "Submit documents", "state": "current"},
        {"key": "review", "label": "Admin review", "state": "upcoming"},
        {"key": "verified", "label": "Verified", "state": "upcoming"},
    ]
