# Smart Home + Homelab — Support Plan

How the Executive Assistant connects to the home: which brands, by which
path, with what honesty about limits. Companion code: `src/smarthome.py`
(registry, models, approval gating, Hue/Kasa/Home Assistant command
builders). This document is the plan; the registry in code is the source
of truth and the two must agree.

## Principles

1. **Local first.** If a device can be controlled on the LAN, that is the
   path. Cloud is a fallback, never the default, so automations keep
   working when the internet or a vendor cloud is down.
2. **One hub, many brands.** The homelab runs **Home Assistant** as the
   anchor. The assistant talks to Home Assistant; Home Assistant talks to
   Zigbee/Z-Wave/Matter/MQTT devices. Direct adapters (Hue, Kasa) exist
   where they are simpler than going through the hub.
3. **Security actions always need the owner.** Locks, cameras, alarms,
   security panels and garage doors require explicit owner approval for
   every actuation — scenes and automations included. This rule is in
   code (`ALWAYS_APPROVE_KINDS`) and cannot be configured away.
4. **Dry-run by default.** A scene/automation first returns the exact
   commands it would send. Nothing moves until the owner (or an approved
   automation) says go.
5. **Secrets are env-var names only.** Tokens/passwords live in the
   owner's vault/environment. Code and config carry names like
   `HUE_APP_KEY`, never values.
6. **Honest tiers.** Every brand is labelled by how it can really be
   integrated. Dealer-only platforms are labelled dealer-only. No brand
   is claimed "supported" beyond what its tier allows.

## Integration tiers

| Tier | Meaning |
|---|---|
| `direct_api` | Documented local or cloud API the assistant can call itself. |
| `via_home_assistant` | Best path is a Home Assistant integration on the homelab. |
| `via_matter` | Matter/Thread multi-admin sharing is the realistic path. |
| `integrator_only` | Dealer/integrator-gated. Integration only via interfaces the installer deliberately exposes (e.g. KNX/IP gateway). |

## Brand plan

### DIY consumer & smart ecosystem

| Brand | Protocols | Control | Tier | Plan |
|---|---|---|---|---|
| Philips Hue | Zigbee, Matter, Wi-Fi | Local or cloud | direct_api | **Implemented builder.** Bridge CLIP API v2 on LAN; link-button pairing creates `HUE_APP_KEY`. Lights, scenes, sensors. |
| Aqara | Zigbee, Thread, Matter, Wi-Fi | Local or cloud | via_home_assistant | Pair sensors directly to HA (ZHA/Zigbee2MQTT) or via Aqara hub integration; newer hubs via Matter. No stable public local API, so no direct adapter. |
| SwitchBot | Bluetooth, Wi-Fi, Matter | Cloud | direct_api | Cloud API v1.1, HMAC-signed (`SWITCHBOT_TOKEN`/`SWITCHBOT_SECRET`). Retrofit button pushers/curtains. Hub 2 gives Matter path to HA for local control. Builder is a follow-up slice. |
| TP-Link Kasa | Wi-Fi | Local or cloud | direct_api | **Implemented builder.** Legacy LAN protocol TCP 9999, no account needed; plugs/switches/dimmers/energy. Watch for newer KLAP-auth firmware per device. |
| Samsung SmartThings | Zigbee, Z-Wave, Wi-Fi, Matter, Thread | Cloud | direct_api | Cloud REST with `SMARTTHINGS_TOKEN`. Works, but cloud-dependent — prefer HA for automations that must not fail. Builder is a follow-up slice. |

### Voice platforms

| Brand | Protocols | Control | Tier | Plan |
|---|---|---|---|---|
| Google Home | Wi-Fi, Matter, Thread | Cloud | via_matter | No general public device-control API. Expose assistant-managed devices to Google via Matter; keep Google routines in Google. Do not promise direct control. |
| Apple Home / HomeKit | Wi-Fi, Thread, Matter, Bluetooth | Local | via_matter | HomeKit control is Apple-ecosystem only. Share Matter devices multi-admin between Apple Home and HA, or bridge via HA's HomeKit integration. |

### Homelab hub

| Brand | Protocols | Control | Tier | Plan |
|---|---|---|---|---|
| Home Assistant | Zigbee, Z-Wave, Wi-Fi, Matter, Thread, MQTT, Bluetooth | Local | direct_api | **Implemented builder + connector config.** REST (`/api/services/...`) for commands, WebSocket (`/api/websocket`) for live state, long-lived token `HOME_ASSISTANT_TOKEN`, base `HOME_ASSISTANT_URL`. MQTT broker (`MQTT_BROKER_URL` etc.) with `homeassistant` discovery prefix for DIY/homelab devices. This is the default path for everything not directly adapted. |

### Whole-home & luxury integrators (global + Nigerian)

Crestron, Savant and Control4 are dealer-programmed platforms with no
public consumer control API. The Nigerian integrators — **Patobe Smart
Homes** (full-estate KNX/Crestron), **Lead Automation Technology**
(lighting, climate, energy, security, entertainment) and **Delan
Technologies Limited** (home/hotel/office/cinema, AV, security) — install
those platforms and KNX systems project by project.

Honest plan for all six (`integrator_only`):

- The assistant does **not** claim control of these systems.
- At project scope time, ask the integrator for an exposed interface:
  a **KNX/IP gateway** (then HA/EA can read group addresses and trigger
  agreed scenes), a Crestron processor interface, or documented
  third-party driver hooks.
- Only the scenes/points the integrator exposes are wired in, and they
  are labelled integrator-provided in the registry.
- Security points exposed this way still sit behind owner approval.

### Security & monitoring

| Brand | Protocols | Control | Tier | Plan |
|---|---|---|---|---|
| ADT | Z-Wave, Wi-Fi, cellular | Cloud | via_home_assistant | No official public API; community HA integration only, may break. Monitoring contract stays with ADT. |
| Vivint | Z-Wave, Wi-Fi, cellular | Cloud | via_home_assistant | Same as ADT: unofficial HA path only. |
| SimpliSafe | Wi-Fi, cellular | Cloud | via_home_assistant | Unofficial HA integration, MFA-sensitive. Arm/disarm always owner-approved. |

For all three: read-only status (armed/disarmed, sensor state) is the
first step; any arm/disarm/lock/unlock action goes through the approval
queue, every time, no standing permission.

## Models in code

- `Brand` — registry entry: category, protocols, local/cloud, auth
  description + env-var names, capabilities, tier, honest notes.
- `Device` — id, name, brand, kind, room, state. `requires_approval`
  is derived from kind (lock/camera/alarm/security_panel/garage_door).
- `Scene` / `SceneAction` — named bundle of device commands.
- `Automation` — trigger + scene; `requires_approval` can only add
  gating, never remove the security rule.
- `run_scene(...)` — dry-run by default; returns `blocked_needs_approval`,
  `dry_run`, or `ready` with the exact command list. This module never
  sends commands itself; dispatch is the caller's job after approval.

## Command builders implemented now

- **Hue** (`HueCommands`): list lights, set on/brightness/colour
  temperature, recall scene — CLIP v2 request descriptions with the
  app-key header as an env placeholder.
- **Kasa** (`KasaCommands`): sysinfo, relay on/off, dimmer brightness,
  energy meter — framed XOR-autokey TCP payloads for port 9999, with
  encrypt/decrypt round-trip tested against a fixture.
- **Home Assistant** (`HomeAssistantCommands`): connection config
  (REST + WebSocket + MQTT), states, generic `call_service`, turn_on,
  lock. Token as env placeholder in the Authorization header.

## Security rules

1. Locks/cameras/alarms/panels/garage doors: owner approval per action,
   enforced in `run_scene` and `automation_needs_approval`.
2. Dry-run first for every new scene/automation; show the command list.
3. Env-var names only in code/config/docs; values in the vault.
4. Local control preferred; cloud adapters (SwitchBot, SmartThings,
   security brands) are labelled cloud in the registry so the owner
   sees the dependency.
5. Camera feeds are never pulled into the assistant by default; status
   only, unless the owner explicitly wires a feed.
6. Integrator-exposed points are inventoried; nothing is assumed
   controllable because it exists in the house.
7. Every dispatched command is audit-logged by the caller (who/what/
   when/approval reference) — wiring requirement for the dispatch slice.

## Rollout order

1. **Homelab anchor:** Home Assistant up, `HOME_ASSISTANT_URL` +
   `HOME_ASSISTANT_TOKEN` set, MQTT broker if DIY devices exist.
2. **Direct wins:** Hue bridge pairing, Kasa devices on LAN.
3. **Sensors/retrofit:** Aqara via HA Zigbee; SwitchBot cloud or Matter hub.
4. **Voice platforms:** Matter multi-admin sharing with Google/Apple Home.
5. **Security brands:** read-only status via HA; approval-gated actions.
6. **Integrator systems:** only with an exposed KNX/IP or processor
   interface agreed with Patobe / Lead Automation / Delan (or the
   Crestron/Savant/Control4 dealer) — scope it into the project.

## Coordinator wiring (next slices, not in this staging)

- MCP tools: `smarthome_status`, `list_devices`, `run_scene` (dry-run
  default, approval queue for security scenes).
- Dispatch layer that actually sends builder requests (HTTP/TCP) after
  approval, with audit log + undo where the device supports it.
- Dashboard: rooms/devices panel, scene buttons, automation list,
  honest per-brand tier badges from `homelab_status()`.
- SwitchBot + SmartThings builders; Aqara/ADT/Vivint/SimpliSafe remain
  HA-side integrations, surfaced read-only first.
