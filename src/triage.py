"""Deterministic Gmail triage + approval queue + heartbeat.

No model in this loop. Rules classify, rank, and queue; a human approves
anything that writes, sends, spends, or deletes.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field

BUCKETS = {
    "deadline": r"\b(deadline|expires?|expiry|renew|renewal|due|overdue|final notice|action required)\b",
    "money": r"\b(invoice|receipt|payment|refund|charge|billing|bank|statement|tax|salary)\b",
    "papers": r"\b(passport|visa|permit|licen[cs]e|insurance|policy|certificate|registration)\b",
    "security": r"\b(verification|one-time|pass ?code|password|sign-in|security alert|oauth)\b",
    "health": r"\b(lab|clinic|doctor|appointment|prescription|vitamin|health)\b",
    "work": r"\b(interview|application|offer|meeting|contract|proposal)\b",
    "newsletter": r"\b(newsletter|digest|unsubscribe|webinar|join us|last chance)\b",
}
PRIORITY = {"deadline": 100, "security": 90, "money": 80, "papers": 75,
            "health": 70, "work": 60, "newsletter": 10, "other": 30}
# Actions that always need a human yes, whatever the score.
ALWAYS_APPROVE = {"send", "delete", "trash", "pay", "submit", "share"}


@dataclass
class Item:
    id: str
    subject: str
    sender: str = ""
    bucket: str = "other"
    score: int = 0
    action: str = "review"
    reason: str = ""
    status: str = "pending"  # pending | approved | rejected | done

    def needs_approval(self) -> bool:
        return self.action in ALWAYS_APPROVE or self.score >= 60


def classify(subject: str, sender: str = "", snippet: str = "") -> Item:
    text = f"{subject} {sender} {snippet}".lower()
    hits = [b for b, pat in BUCKETS.items() if re.search(pat, text)]
    bucket = max(hits, key=lambda b: PRIORITY[b]) if hits else "other"
    action = {"deadline": "decide", "security": "verify", "money": "review",
              "papers": "file", "health": "review", "work": "reply",
              "newsletter": "archive", "other": "review"}[bucket]
    return Item(id="", subject=subject, sender=sender, bucket=bucket,
                score=PRIORITY[bucket], action=action,
                reason=f"matched {bucket} rules" if hits else "no rule matched")


@dataclass
class ApprovalQueue:
    items: list[Item] = field(default_factory=list)

    def add(self, item: Item) -> Item:
        item.id = item.id or f"q{len(self.items) + 1:04d}"
        self.items.append(item)
        self.items.sort(key=lambda i: -i.score)
        return item

    def pending(self) -> list[Item]:
        return [i for i in self.items if i.status == "pending"]

    def decide(self, item_id: str, approve: bool) -> Item:
        for i in self.items:
            if i.id == item_id:
                i.status = "approved" if approve else "rejected"
                return i
        raise KeyError(item_id)

    def to_json(self) -> str:
        return json.dumps([asdict(i) for i in self.items], indent=2)


class Heartbeat:
    """One ping per minute. 3 misses = amber, 10 = alert."""

    def __init__(self, interval_s: int = 60):
        self.interval_s = interval_s
        self.last_ping: float | None = None
        self.misses = 0

    def ping(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        if self.last_ping is not None:
            gap = now - self.last_ping
            self.misses = max(0, int(gap // self.interval_s) - 1)
        self.last_ping = now
        state = "alert" if self.misses >= 10 else "amber" if self.misses >= 3 else "ok"
        return {"state": state, "misses": self.misses,
                "next_ping_in_s": self.interval_s}


if __name__ == "__main__":
    demo = [("Passport renewal window opens", "gov@example.com"),
            ("Invoice #42 due Friday", "billing@example.com"),
            ("Weekly digest", "news@example.com")]
    q = ApprovalQueue()
    for s, f in demo:
        q.add(classify(s, f))
    print(q.to_json())
    print(Heartbeat().ping())
