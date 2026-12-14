"""06:00 daily brief composer: overnight changes, approvals waiting,
coming up 7/30/90 days, heartbeat status. Plain text + HTML.
Empty sections say so; nothing is invented to fill space."""
from __future__ import annotations

import html
from datetime import date


def _bucket(events: list[dict], today: date) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {7: [], 30: [], 90: []}
    for e in sorted(events, key=lambda x: x["date"]):
        days = (date.fromisoformat(e["date"]) - today).days
        if days < 0:
            continue
        for window in (7, 30, 90):
            if days <= window:
                out[window].append({**e, "in_days": days})
                break
    return out


def compose_brief(today: date, overnight: list[str] | None = None,
                  approvals: list[dict] | None = None,
                  coming_up: list[dict] | None = None,
                  heartbeat: dict | None = None,
                  predictions: list[dict] | None = None) -> dict:
    overnight, approvals = overnight or [], approvals or []
    coming_up, predictions = coming_up or [], predictions or []
    heartbeat = heartbeat or {"state": "unknown", "misses": None}
    buckets = _bucket(coming_up, today)

    lines = [f"Daily brief — {today.isoformat()}",
             f"Heartbeat: {heartbeat['state']}"
             + (f" ({heartbeat['misses']} missed pings)" if heartbeat.get("misses") else ""),
             "", "Overnight:"]
    lines += [f"- {o}" for o in overnight] or ["- Nothing new recorded overnight."]
    lines += ["", f"Waiting for your yes ({len(approvals)}):"]
    lines += [f"- [{a.get('bucket', 'review')}] {a['subject']}" for a in approvals] \
        or ["- Nothing waiting. Queue is clear."]
    for window in (7, 30, 90):
        lines += ["", f"Coming up in {window} days:"]
        lines += [f"- {e['date']} ({e['in_days']}d): {e['name']}" for e in buckets[window]] \
            or ["- Nothing recorded in this window."]
    if predictions:
        lines += ["", "Forecasts (not advice):"]
        lines += [f"- {p['title']} [confidence {p['confidence']}]" for p in predictions]

    text = "\n".join(lines)
    html_doc = ("<!doctype html><meta charset='utf-8'>"
                f"<title>Daily brief {today.isoformat()}</title>"
                "<pre style='font:14px/1.5 system-ui;white-space:pre-wrap'>"
                f"{html.escape(text)}</pre>")
    return {"text": text, "html": html_doc,
            "counts": {"overnight": len(overnight), "approvals": len(approvals),
                       "next_7": len(buckets[7]), "next_30": len(buckets[30]),
                       "next_90": len(buckets[90]),
                       "heartbeat_state": heartbeat["state"]}}
