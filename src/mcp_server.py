"""Agent-native tool surface (MCP-shaped, stdlib only).

Any agent that speaks MCP or JSON-over-stdio can drive the EA:
Muse, Grok, Dots, Claude, Claude Code, Codex, OpenCode, or any other.
Read tools are open to the driving agent. Write/send/pay tools refuse
without the user's own token (EA_USER_TOKEN env var).
"""
from __future__ import annotations
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from triage import ApprovalQueue, Heartbeat, classify
from health import HealthData, summarize as health_summarize
from money import domain_status as money_domain_status
from vault import Vault
from emergency import EmergencyPack

QUEUE = ApprovalQueue(); BEAT = Heartbeat(60)
WRITE_TOOLS = {"decide_approval", "send", "pay", "delete", "submit"}

def call(tool: str, args: dict) -> dict:
    token = os.environ.get("EA_USER_TOKEN")
    if tool in WRITE_TOOLS and (not token or args.get("user_token") != token):
        return {"error": "user token required: this action needs the owner"}
    if tool == "triage_message":
        i = QUEUE.add(classify(args.get("subject", ""), args.get("sender", ""),
                               args.get("snippet", "")))
        return {"bucket": i.bucket, "score": i.score, "action": i.action,
                "needs_approval": i.needs_approval(), "id": i.id}
    if tool == "list_approvals":
        return {"pending": [vars(i) for i in QUEUE.pending()]}
    if tool == "decide_approval":
        i = QUEUE.decide(args["id"], bool(args.get("approve")))
        return {"id": i.id, "status": i.status}
    if tool == "heartbeat":
        return BEAT.ping()
    if tool == "domain_status":
        return {"domains": "see README; unconnected domains report honestly"}
    if tool == "health_summary":
        return health_summarize(HealthData())
    if tool == "money_status":
        return money_domain_status([])
    if tool == "vault_alerts":
        return {"alerts": Vault().alerts()}
    if tool == "emergency_summary":
        return EmergencyPack().summary_view()
    return {"error": f"unknown tool {tool}"}

TOOLS = ["triage_message", "list_approvals", "decide_approval",
         "heartbeat", "domain_status", "health_summary", "money_status",
         "vault_alerts", "emergency_summary"]

if __name__ == "__main__":  # JSON lines over stdio
    for line in sys.stdin:
        req = json.loads(line)
        print(json.dumps(call(req.get("tool", ""), req.get("args", {}))), flush=True)
