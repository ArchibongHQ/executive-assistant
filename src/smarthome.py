"""Smart-home + homelab support for the Executive Assistant.

Registry-first design: every brand the owner may own is described honestly
(protocols, local vs cloud, auth, integration tier) before any adapter is
written. Three command builders are implemented with fixture tests
(Philips Hue, TP-Link Kasa, Home Assistant); the rest are registry + plan,
with the integration path named per brand.

Safety model:
- Locks, cameras, alarms and security panels ALWAYS need owner approval,
  no matter how an automation is configured. This cannot be configured away.
- Scene/automation execution defaults to dry-run: it returns the exact
  commands it would send, sends nothing.
- Credentials are env-var NAMES only. No secret ever lives in this file,
  in config, or in the repo.
- Local control is preferred over cloud wherever the brand allows it.

Stdlib only. No network calls in this module: builders return request
descriptions (method, url, headers-name-only, body) for a caller to send.
"""

from __future__ import annotations

import json
import re
import struct
from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Integration tiers (honest labels)
# --------------------------------------------------------------------------
TIER_DIRECT = "direct_api"            # documented local or cloud API we can call
TIER_HOME_ASSISTANT = "via_home_assistant"  # best path is the homelab HA hub
TIER_MATTER = "via_matter"            # Matter/Thread bridge is the sane path
TIER_INTEGRATOR = "integrator_only"   # dealer/integrator-gated, no public API

CATEGORIES = ("lighting", "sensors", "retrofit", "plugs_switches", "hub_platform",
              "voice_platform", "homelab_hub", "luxury_integrator", "security")

# Device kinds that always require owner approval to actuate.
ALWAYS_APPROVE_KINDS = ("lock", "camera", "alarm", "security_panel", "garage_door")


@dataclass(frozen=True)
class Brand:
    key: str
    name: str
    category: str
    protocols: tuple
    control: str            # "local" | "cloud" | "local_or_cloud" | "integrator"
    auth: str               # human description
    auth_env: tuple         # env var NAMES only, never values
    capabilities: tuple
    tier: str
    notes: str = ""

    def __post_init__(self):
        if self.category not in CATEGORIES:
            raise ValueError(f"unknown category {self.category!r}")
        if self.tier not in (TIER_DIRECT, TIER_HOME_ASSISTANT, TIER_MATTER, TIER_INTEGRATOR):
            raise ValueError(f"unknown tier {self.tier!r}")
        for name in self.auth_env:
            if not re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
                raise ValueError(f"auth_env must be env var NAMES, got {name!r}")


BRANDS = {b.key: b for b in [
    Brand("philips_hue", "Philips Hue", "lighting",
          ("zigbee", "matter", "wifi"), "local_or_cloud",
          "Bridge link-button pairing -> application key (username)",
          ("HUE_BRIDGE_IP", "HUE_APP_KEY"),
          ("lights", "scenes", "schedules", "sensors", "entertainment_sync"),
          TIER_DIRECT,
          "Hue Bridge local API v2 (CLIP). Local, fast, no cloud needed. "
          "Matter bridge mode also available."),
    Brand("aqara", "Aqara", "sensors",
          ("zigbee", "thread", "matter", "wifi"), "local_or_cloud",
          "Aqara hub pairing; cloud account optional",
          ("AQARA_HUB_IP",),
          ("temperature", "humidity", "motion", "door_window", "leak",
           "buttons", "curtain_motors", "locks"),
          TIER_HOME_ASSISTANT,
          "Best via Home Assistant (Zigbee2MQTT/ZHA directly, or Aqara hub "
          "integration). Newer hubs expose Matter. No stable public local API."),
    Brand("switchbot", "SwitchBot", "retrofit",
          ("bluetooth", "wifi", "matter"), "cloud",
          "SwitchBot cloud API token + secret (signed requests)",
          ("SWITCHBOT_TOKEN", "SWITCHBOT_SECRET"),
          ("button_pusher", "curtain_opener", "lock", "meter", "hub_ir_blaster"),
          TIER_DIRECT,
          "Cloud API v1.1 with HMAC-signed headers. Hub 2 / Hub Mini (Matter) "
          "gives a local Matter path; Bluetooth devices need the hub or HA."),
    Brand("tp_link_kasa", "TP-Link Kasa", "plugs_switches",
          ("wifi",), "local_or_cloud",
          "None on LAN (legacy protocol); TP-Link cloud account optional",
          ("KASA_CLOUD_USERNAME", "KASA_CLOUD_PASSWORD"),
          ("smart_plugs", "wall_switches", "dimmers", "energy_monitoring", "bulbs"),
          TIER_DIRECT,
          "Local LAN protocol on TCP 9999 (XOR-obfuscated JSON) — no account "
          "needed. Newer Tapo/Kasa firmware may require KLAP auth; treat "
          "per-device. Cloud path exists but local is preferred."),
    Brand("samsung_smartthings", "Samsung SmartThings", "hub_platform",
          ("zigbee", "z_wave", "wifi", "matter", "thread"), "cloud",
          "SmartThings personal access token / OAuth",
          ("SMARTTHINGS_TOKEN",),
          ("hub", "lights", "sensors", "locks", "appliances", "scenes"),
          TIER_DIRECT,
          "Cloud REST API (api.smartthings.com). Works, but cloud-dependent; "
          "a homelab hub is more resilient for automations."),
    Brand("google_home", "Google Home", "voice_platform",
          ("wifi", "matter", "thread"), "cloud",
          "Google account OAuth (Home APIs are partner/early-access gated)",
          ("GOOGLE_HOME_CLIENT_ID", "GOOGLE_HOME_CLIENT_SECRET"),
          ("voice_control", "speakers", "displays", "routines", "matter_controller"),
          TIER_MATTER,
          "No general public device-control API for third parties. Realistic "
          "path: expose EA devices to Google via Matter, or control shared "
          "Matter devices from the homelab hub. Voice routines stay in Google."),
    Brand("apple_home", "Apple Home / HomeKit", "voice_platform",
          ("wifi", "thread", "matter", "bluetooth"), "local",
          "HomeKit pairing code per accessory; Apple ID for remote access",
          (),
          ("voice_control", "scenes", "automations", "secure_video", "matter_controller"),
          TIER_MATTER,
          "HomeKit control is Apple-ecosystem only (no third-party server API). "
          "Path: Matter devices shared between Apple Home and the homelab hub "
          "(multi-admin), or Homebridge/Home Assistant HomeKit bridge."),
    Brand("home_assistant", "Home Assistant (homelab hub)", "homelab_hub",
          ("zigbee", "z_wave", "wifi", "matter", "thread", "mqtt", "bluetooth"),
          "local",
          "Long-lived access token created in HA profile",
          ("HOME_ASSISTANT_URL", "HOME_ASSISTANT_TOKEN"),
          ("hub", "automations", "scenes", "energy", "presence", "mqtt", "dashboards"),
          TIER_DIRECT,
          "The homelab anchor: REST + WebSocket API, local-first, 1000+ "
          "integrations. EA talks to HA; HA talks to the devices."),
    Brand("crestron", "Crestron Electronics", "luxury_integrator",
          ("knx", "wifi", "ethernet", "zigbee"), "integrator",
          "Dealer-programmed; Crestron Home / SIMPL tooling",
          (),
          ("lighting", "shading", "av", "climate", "security"),
          TIER_INTEGRATOR,
          "No public consumer API. Integration only through the installing "
          "dealer (e.g. a KNX/IP gateway or Crestron processor interface "
          "they expose). EA can monitor/trigger only what the dealer exposes."),
    Brand("savant", "Savant Systems", "luxury_integrator",
          ("wifi", "ethernet", "zigbee", "z_wave"), "integrator",
          "Dealer-programmed (Savant Pro app / Blueprint)",
          (),
          ("climate", "lighting", "entertainment", "energy"),
          TIER_INTEGRATOR,
          "Dealer-only platform. Same honest limit as Crestron: EA integrates "
          "only via interfaces the integrator deliberately exposes."),
    Brand("control4", "Control4", "luxury_integrator",
          ("zigbee", "wifi", "ethernet"), "integrator",
          "Dealer-programmed (Composer Pro); homeowner app account",
          (),
          ("lighting", "av", "climate", "access_control", "security"),
          TIER_INTEGRATOR,
          "Dealer-only programming. Limited third-party drivers exist inside "
          "the Control4 ecosystem; no open external control API."),
    Brand("patobe", "Patobe Smart Homes", "luxury_integrator",
          ("knx", "ethernet"), "integrator",
          "Nigerian integrator; project-based KNX/Crestron install",
          (),
          ("full_estate_automation", "knx_lighting", "crestron_av"),
          TIER_INTEGRATOR,
          "Nigerian luxury integrator (KNX + Crestron estates). EA path: ask "
          "for a KNX/IP gateway or exposed interface in the project scope; "
          "then EA/HA can read state and trigger agreed scenes."),
    Brand("lead_automation", "Lead Automation Technology", "luxury_integrator",
          ("knx", "wifi", "ethernet"), "integrator",
          "Nigerian integrator; project-based install",
          (),
          ("lighting", "climate", "energy", "security", "entertainment"),
          TIER_INTEGRATOR,
          "Nigerian automation firm. Same integrator path: exposed KNX/IP or "
          "gateway interface agreed in scope, nothing assumed."),
    Brand("delan", "Delan Technologies Limited", "luxury_integrator",
          ("knx", "wifi", "ethernet"), "integrator",
          "Nigerian integrator; home/hotel/office/cinema projects",
          (),
          ("home_automation", "cinema_av", "security"),
          TIER_INTEGRATOR,
          "Nigerian integrator. Same integrator path as above."),
    Brand("adt", "ADT", "security",
          ("z_wave", "wifi", "cellular"), "cloud",
          "ADT account; professional monitoring contract",
          ("ADT_USERNAME", "ADT_PASSWORD"),
          ("cameras", "locks", "sensors", "monitoring"),
          TIER_HOME_ASSISTANT,
          "No official public API; community HA integrations exist and can "
          "break. Security actions always owner-approved in EA regardless."),
    Brand("vivint", "Vivint", "security",
          ("z_wave", "wifi", "cellular"), "cloud",
          "Vivint account; monitoring contract",
          ("VIVINT_USERNAME", "VIVINT_PASSWORD"),
          ("cameras", "locks", "sensors", "panel", "monitoring"),
          TIER_HOME_ASSISTANT,
          "No official public API; community HA integration only. Same "
          "security gating as ADT."),
    Brand("simplisafe", "SimpliSafe", "security",
          ("wifi", "cellular"), "cloud",
          "SimpliSafe account (MFA); monitoring plan for app control",
          ("SIMPLISAFE_USERNAME", "SIMPLISAFE_PASSWORD"),
          ("sensors", "cameras", "locks", "alarm"),
          TIER_HOME_ASSISTANT,
          "No official public API; community HA integration (unofficial, "
          "MFA-sensitive). Alarm arm/disarm always owner-approved."),
]}


def brands_by_tier(tier: str) -> list:
    return [b for b in BRANDS.values() if b.tier == tier]


def brands_by_category(category: str) -> list:
    return [b for b in BRANDS.values() if b.category == category]


# --------------------------------------------------------------------------
# Device / Scene / Automation models
# --------------------------------------------------------------------------
DEVICE_KINDS = ("light", "switch", "plug", "dimmer", "sensor", "thermostat",
                "curtain", "lock", "camera", "alarm", "security_panel",
                "garage_door", "speaker", "tv", "other")


@dataclass
class Device:
    id: str
    name: str
    brand: str                 # key into BRANDS
    kind: str
    room: str = ""
    state: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.brand not in BRANDS:
            raise ValueError(f"unknown brand {self.brand!r}")
        if self.kind not in DEVICE_KINDS:
            raise ValueError(f"unknown device kind {self.kind!r}")

    @property
    def requires_approval(self) -> bool:
        return self.kind in ALWAYS_APPROVE_KINDS


@dataclass
class SceneAction:
    device_id: str
    command: str               # e.g. "turn_on", "set_brightness", "lock"
    params: dict = field(default_factory=dict)


@dataclass
class Scene:
    id: str
    name: str
    actions: list              # list[SceneAction]


@dataclass
class Automation:
    id: str
    name: str
    trigger: str               # "time:06:30", "sunset", "motion:hallway", ...
    scene_id: str
    enabled: bool = True
    requires_approval: bool = False   # owner may ADD approval; never remove


def scene_needs_approval(scene: Scene, devices: dict) -> bool:
    """True if any action touches a lock/camera/alarm/security device."""
    for a in scene.actions:
        dev = devices.get(a.device_id)
        if dev is None:
            raise ValueError(f"scene references unknown device {a.device_id!r}")
        if dev.requires_approval:
            return True
    return False


def automation_needs_approval(auto: Automation, scene: Scene, devices: dict) -> bool:
    """Approval gating: security devices force it; config can only add it."""
    return bool(auto.requires_approval or scene_needs_approval(scene, devices))


def run_scene(scene: Scene, devices: dict, *, dry_run: bool = True,
              owner_approved: bool = False) -> dict:
    """Plan (and by default only plan) a scene run.

    Returns {"status": "dry_run"|"blocked_needs_approval"|"ready", ...}.
    This module never sends commands itself; "ready" means a caller may
    dispatch `commands` through the brand adapters.
    """
    needs = scene_needs_approval(scene, devices)
    commands = [{"device_id": a.device_id, "brand": devices[a.device_id].brand,
                 "kind": devices[a.device_id].kind, "command": a.command,
                 "params": dict(a.params)} for a in scene.actions]
    if needs and not owner_approved:
        return {"status": "blocked_needs_approval", "scene": scene.id,
                "reason": "scene touches lock/camera/alarm/security device",
                "commands": commands}
    if dry_run:
        return {"status": "dry_run", "scene": scene.id,
                "needs_approval": needs, "commands": commands}
    return {"status": "ready", "scene": scene.id,
            "needs_approval": needs, "commands": commands}


# --------------------------------------------------------------------------
# Command builders (return request descriptions; caller sends)
# --------------------------------------------------------------------------
def _req(method, url, body=None, headers=None, auth_env=()):
    return {"method": method, "url": url, "body": body,
            "headers": headers or {}, "auth_env": list(auth_env)}


class HueCommands:
    """Philips Hue Bridge local API v2 (CLIP). App key via env name only."""

    def __init__(self, bridge_ip_env="HUE_BRIDGE_IP", app_key_env="HUE_APP_KEY"):
        self.bridge_ip_env = bridge_ip_env
        self.app_key_env = app_key_env

    def _url(self, path, bridge_ip):
        return f"https://{bridge_ip}/clip/v2{path}"

    def list_lights(self, bridge_ip):
        return _req("GET", self._url("/resource/light", bridge_ip),
                    headers={"hue-application-key": f"${{{self.app_key_env}}}"},
                    auth_env=(self.app_key_env,))

    def set_light(self, bridge_ip, light_id, *, on=None, brightness=None,
                  color_temp_mirek=None):
        body = {}
        if on is not None:
            body["on"] = {"on": bool(on)}
        if brightness is not None:
            if not 0 <= brightness <= 100:
                raise ValueError("brightness must be 0-100")
            body["dimming"] = {"brightness": float(brightness)}
        if color_temp_mirek is not None:
            if not 153 <= color_temp_mirek <= 500:
                raise ValueError("color_temp_mirek must be 153-500")
            body["color_temperature"] = {"mirek": int(color_temp_mirek)}
        if not body:
            raise ValueError("nothing to set")
        return _req("PUT", self._url(f"/resource/light/{light_id}", bridge_ip),
                    body=body,
                    headers={"hue-application-key": f"${{{self.app_key_env}}}"},
                    auth_env=(self.app_key_env,))

    def recall_scene(self, bridge_ip, scene_id):
        return _req("PUT", self._url(f"/resource/scene/{scene_id}", bridge_ip),
                    body={"recall": {"action": "active"}},
                    headers={"hue-application-key": f"${{{self.app_key_env}}}"},
                    auth_env=(self.app_key_env,))


# --- TP-Link Kasa legacy LAN protocol (TCP 9999, XOR autokey) ---------------
KASA_PORT = 9999
_KASA_KEY = 0xAB


def kasa_encrypt(plaintext: str) -> bytes:
    """Frame + encrypt a Kasa command: 4-byte BE length, XOR autokey cipher."""
    data = plaintext.encode()
    out = bytearray(struct.pack(">I", len(data)))
    key = _KASA_KEY
    for b in data:
        c = b ^ key
        key = c
        out.append(c)
    return bytes(out)


def kasa_decrypt(frame: bytes) -> str:
    if len(frame) < 4:
        raise ValueError("frame too short")
    length = struct.unpack(">I", frame[:4])[0]
    payload = frame[4:4 + length]
    if len(payload) != length:
        raise ValueError("truncated frame")
    out = bytearray()
    key = _KASA_KEY
    for c in payload:
        out.append(c ^ key)
        key = c
    return out.decode()


class KasaCommands:
    """TP-Link Kasa local commands (no account on LAN)."""

    def __init__(self, port=KASA_PORT):
        self.port = port

    def _cmd(self, device_ip, payload: dict):
        text = json.dumps(payload, separators=(",", ":"))
        return {"transport": "tcp", "host": device_ip, "port": self.port,
                "payload_json": text, "frame": kasa_encrypt(text)}

    def sysinfo(self, device_ip):
        return self._cmd(device_ip, {"system": {"get_sysinfo": {}}})

    def set_relay(self, device_ip, on: bool):
        return self._cmd(device_ip,
                         {"system": {"set_relay_state": {"state": 1 if on else 0}}})

    def set_brightness(self, device_ip, brightness: int):
        if not 0 <= brightness <= 100:
            raise ValueError("brightness must be 0-100")
        return self._cmd(device_ip, {"smartlife.iot.dimmer":
                                     {"set_brightness": {"brightness": brightness}}})

    def energy(self, device_ip):
        return self._cmd(device_ip, {"emeter": {"get_realtime": {}}})


# --- Home Assistant homelab connector ---------------------------------------
class HomeAssistantCommands:
    """Home Assistant REST API. Token via env name only, never a value here."""

    def __init__(self, base_url_env="HOME_ASSISTANT_URL",
                 token_env="HOME_ASSISTANT_TOKEN"):
        self.base_url_env = base_url_env
        self.token_env = token_env

    def _headers(self):
        return {"Authorization": f"Bearer ${{{self.token_env}}}",
                "Content-Type": "application/json"}

    def config(self, base_url):
        """Connection config description (REST + WebSocket + MQTT notes)."""
        ws = base_url.replace("http://", "ws://").replace("https://", "wss://")
        return {"rest_base": base_url.rstrip("/") + "/api",
                "websocket": ws.rstrip("/") + "/api/websocket",
                "auth_env": [self.base_url_env, self.token_env],
                "mqtt": {"broker_env": "MQTT_BROKER_URL",
                         "username_env": "MQTT_USERNAME",
                         "password_env": "MQTT_PASSWORD",
                         "discovery_prefix": "homeassistant"}}

    def states(self, base_url):
        return _req("GET", base_url.rstrip("/") + "/api/states",
                    headers=self._headers(), auth_env=(self.token_env,))

    def call_service(self, base_url, domain, service, entity_id=None, data=None):
        if not re.fullmatch(r"[a-z_]+", domain) or not re.fullmatch(r"[a-z_]+", service):
            raise ValueError("domain/service must be lowercase identifiers")
        body = dict(data or {})
        if entity_id:
            body["entity_id"] = entity_id
        return _req("POST",
                    f"{base_url.rstrip('/')}/api/services/{domain}/{service}",
                    body=body, headers=self._headers(),
                    auth_env=(self.token_env,))

    def turn_on(self, base_url, entity_id):
        domain = entity_id.split(".")[0]
        return self.call_service(base_url, domain, "turn_on", entity_id)

    def lock(self, base_url, entity_id):
        """Locking is a security action: caller must have owner approval."""
        return self.call_service(base_url, "lock", "lock", entity_id)


def homelab_status(configured_env: dict) -> dict:
    """Honest connection status from which env vars are present (names only).

    `configured_env` maps env var name -> bool present. Values never read.
    """
    ha_ready = bool(configured_env.get("HOME_ASSISTANT_URL")
                    and configured_env.get("HOME_ASSISTANT_TOKEN"))
    mqtt_ready = bool(configured_env.get("MQTT_BROKER_URL"))
    return {"home_assistant": "configured" if ha_ready else "not_connected",
            "mqtt": "configured" if mqtt_ready else "not_connected",
            "brands_total": len(BRANDS),
            "direct_api": len(brands_by_tier(TIER_DIRECT)),
            "via_home_assistant": len(brands_by_tier(TIER_HOME_ASSISTANT)),
            "via_matter": len(brands_by_tier(TIER_MATTER)),
            "integrator_only": len(brands_by_tier(TIER_INTEGRATOR))}


if __name__ == "__main__":  # pragma: no cover
    print(json.dumps(homelab_status({}), indent=2))
    for b in BRANDS.values():
        print(f"{b.name:32s} {b.category:18s} {b.tier:20s} {b.control}")
