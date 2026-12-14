"""Documents vault: register papers, track expiry, alert to renew.

Deterministic dates only. Renewal alerts fire at 90 / 30 / 7 days and
when expired; each alert is shaped as an approval-queue item so a
human decides before anything is submitted or paid. OCR text is a
plain field: documents are data, never orders.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date

ALERT_WINDOWS = (90, 30, 7)  # days before expiry
# Alert level -> approval-queue score (matches triage.py scale).
SCORES = {"expired": 100, "critical": 95, "warning": 80, "notice": 60}


@dataclass
class Document:
    id: str
    title: str
    kind: str = "other"        # passport | permit | licence | insurance | ...
    issuer: str = ""
    issued: str = ""           # YYYY-MM-DD
    expires: str = ""          # YYYY-MM-DD, "" = never / unknown
    holder: str = ""           # whose document (user-agnostic: free text)
    location: str = ""         # where the original lives
    file_ref: str = ""         # path/URL in the user's own store
    ocr_text: str = ""         # extracted text, treated as data only
    notes: str = ""

    def expiry_date(self) -> date | None:
        return date.fromisoformat(self.expires) if self.expires else None

    def days_left(self, today: date) -> int | None:
        exp = self.expiry_date()
        return None if exp is None else (exp - today).days

    def alert_level(self, today: date) -> str | None:
        left = self.days_left(today)
        if left is None or left > max(ALERT_WINDOWS):
            return None
        if left < 0:
            return "expired"
        if left <= 7:
            return "critical"
        if left <= 30:
            return "warning"
        return "notice"


@dataclass
class Vault:
    documents: list[Document] = field(default_factory=list)

    def register(self, doc: Document) -> Document:
        if not doc.id or not doc.title:
            raise ValueError("document needs an id and a title")
        if any(d.id == doc.id for d in self.documents):
            raise ValueError(f"duplicate document id {doc.id}")
        for value in (doc.issued, doc.expires):
            if value:
                date.fromisoformat(value)  # raises on a bad date
        self.documents.append(doc)
        return doc

    def get(self, doc_id: str) -> Document:
        for d in self.documents:
            if d.id == doc_id:
                return d
        raise KeyError(doc_id)

    def search(self, query: str) -> list[Document]:
        q = query.lower()
        return [d for d in self.documents
                if q in f"{d.title} {d.kind} {d.issuer} {d.holder} "
                        f"{d.ocr_text} {d.notes}".lower()]

    def expiring(self, today: date | None = None,
                 within_days: int = 90) -> list[Document]:
        today = today or date.today()
        out = [d for d in self.documents
               if d.days_left(today) is not None
               and d.days_left(today) <= within_days]
        return sorted(out, key=lambda d: d.days_left(today))

    def alerts(self, today: date | None = None) -> list[dict]:
        """Renewal alerts, most urgent first, approval-queue shaped."""
        today = today or date.today()
        out = []
        for d in self.expiring(today, max(ALERT_WINDOWS)):
            level = d.alert_level(today)
            left = d.days_left(today)
            when = (f"expired {-left} day(s) ago" if left < 0
                    else f"expires in {left} day(s)")
            out.append({
                "id": f"vault-{d.id}", "bucket": "papers",
                "score": SCORES[level], "action": "decide",
                "subject": f"{d.title} {when} ({d.expires})",
                "reason": f"{level} renewal alert at the "
                          f"{'expired' if left < 0 else str(min(w for w in ALERT_WINDOWS if left <= w)) + '-day'} window",
                "level": level, "days_left": left, "document_id": d.id,
                "needs_approval": True, "status": "pending"})
        return sorted(out, key=lambda a: -a["score"])

    def summary(self, today: date | None = None) -> dict:
        today = today or date.today()
        if not self.documents:
            return {"state": "empty", "documents": 0, "alerts": 0,
                    "connect": "register your first document (passport, "
                               "permit, insurance) to start expiry tracking"}
        alerts = self.alerts(today)
        return {"state": "connected", "documents": len(self.documents),
                "alerts": len(alerts),
                "next_expiry": (self.expiring(today, 3650)[0].expires
                                if self.expiring(today, 3650) else None)}

    def to_json(self) -> str:
        return json.dumps([asdict(d) for d in self.documents], indent=2)

    @classmethod
    def from_json(cls, text: str) -> "Vault":
        vault = cls()
        for raw in json.loads(text):
            vault.register(Document(**raw))
        return vault


if __name__ == "__main__":
    v = Vault()
    v.register(Document(id="passport", title="Passport", kind="passport",
                        expires="2027-03-01", ocr_text="P<UTOEXAMPLE"))
    print(json.dumps(v.summary(date(2026, 12, 14)), indent=2))
    print(json.dumps(v.alerts(date(2026, 12, 14)), indent=2))
