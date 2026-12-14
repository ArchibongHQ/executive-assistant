"""One-tap emergency pack. Owner-token gated export; honest gaps.

The pack holds only what the owner recorded. Missing sections are named
as missing, never filled in. Export refuses without the owner's token
(EA_OWNER_TOKEN env var, compared in constant time).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import asdict, dataclass, field

MEDICAL_FIELDS = ("blood_type", "allergies", "conditions", "medications",
                  "doctor", "insurance")


@dataclass
class EmergencyPack:
    contacts: list[dict] = field(default_factory=list)    # {name, relation, phone}
    documents: list[dict] = field(default_factory=list)   # {name, kind, location, expires?}
    medical: dict = field(default_factory=dict)           # MEDICAL_FIELDS, owner-supplied
    notes: str = ""

    def completeness(self) -> dict:
        present, missing = [], []
        (present if self.contacts else missing).append("contacts")
        (present if self.documents else missing).append("documents")
        for f in MEDICAL_FIELDS:
            (present if self.medical.get(f) else missing).append(f"medical.{f}")
        return {"present": present, "missing": missing,
                "ready": bool(self.contacts and self.documents)}

    def summary_view(self) -> dict:
        """Dashboard-safe: counts and gaps only, no personal values."""
        c = self.completeness()
        return {"contacts": len(self.contacts), "documents": len(self.documents),
                "medical_fields_filled": sum(1 for f in MEDICAL_FIELDS if self.medical.get(f)),
                "missing": c["missing"], "ready": c["ready"]}

    def manifest(self, generated_at: str) -> dict:
        body = {"generated_at": generated_at,
                "contacts": self.contacts, "documents": self.documents,
                "medical": {f: self.medical.get(f) for f in MEDICAL_FIELDS
                            if self.medical.get(f)},
                "notes": self.notes, "completeness": self.completeness()}
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
        body["sha256"] = hashlib.sha256(canonical.encode()).hexdigest()
        return body


def export_bundle(pack: EmergencyPack, owner_token: str | None,
                  generated_at: str) -> dict:
    """Share/export is a high-risk action: owner token or nothing."""
    expected = os.environ.get("EA_OWNER_TOKEN")
    if not expected or not owner_token or not hmac.compare_digest(owner_token, expected):
        return {"error": "owner token required: emergency pack export needs the owner"}
    return {"bundle": pack.manifest(generated_at),
            "warning": "Contains personal data. Share only with people you trust, "
                       "for the emergency at hand."}
