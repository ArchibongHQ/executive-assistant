"""Fixture tests for smarthome.py — no network, no real devices."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import smarthome as sh

REQUIRED_BRANDS = {
    "philips_hue", "aqara", "switchbot", "tp_link_kasa",
    "samsung_smartthings", "google_home", "apple_home", "home_assistant",
    "crestron", "savant", "control4", "patobe", "lead_automation",
    "delan", "adt", "vivint", "simplisafe",
}


def test_registry_complete_and_honest():
    assert REQUIRED_BRANDS <= set(sh.BRANDS)
    assert len(sh.BRANDS) == 17
    # Integrator brands must be labelled integrator-only, never direct.
    for key in ("crestron", "savant", "control4", "patobe",
                "lead_automation", "delan"):
        assert sh.BRANDS[key].tier == sh.TIER_INTEGRATOR, key
    # Voice platforms: no fake direct API claim.
    assert sh.BRANDS["google_home"].tier == sh.TIER_MATTER
    assert sh.BRANDS["apple_home"].tier == sh.TIER_MATTER
    # Security brands route via HA community integrations, honestly.
    for key in ("adt", "vivint", "simplisafe"):
        assert sh.BRANDS[key].tier == sh.TIER_HOME_ASSISTANT, key
    # Every brand declares protocols, capabilities, control model.
    for b in sh.BRANDS.values():
        assert b.protocols and b.capabilities and b.control


def test_auth_env_names_only():
    for b in sh.BRANDS.values():
        for name in b.auth_env:
            assert name.isupper() and " " not in name
    try:
        sh.Brand("x", "X", "lighting", ("wifi",), "local", "a",
                 ("lowercase=value",), ("lights",), sh.TIER_DIRECT)
        raise AssertionError("secret-looking auth_env accepted")
    except ValueError:
        pass


def _devices():
    return {
        "lamp": sh.Device("lamp", "Living lamp", "philips_hue", "light", "living"),
        "plug": sh.Device("plug", "TV plug", "tp_link_kasa", "plug", "living"),
        "door": sh.Device("door", "Front door", "aqara", "lock", "hall"),
        "cam": sh.Device("cam", "Gate camera", "simplisafe", "camera", "gate"),
    }


def test_security_devices_always_need_approval():
    devs = _devices()
    assert devs["door"].requires_approval and devs["cam"].requires_approval
    assert not devs["lamp"].requires_approval
    scene = sh.Scene("night", "Night lock-up", [
        sh.SceneAction("lamp", "turn_off"),
        sh.SceneAction("door", "lock"),
    ])
    assert sh.scene_needs_approval(scene, devs)
    # Blocked without owner approval, even though scene is otherwise fine.
    out = sh.run_scene(scene, devs, dry_run=False, owner_approved=False)
    assert out["status"] == "blocked_needs_approval"
    # With approval + dry-run: plans, sends nothing.
    out = sh.run_scene(scene, devs, dry_run=True, owner_approved=True)
    assert out["status"] == "dry_run" and len(out["commands"]) == 2
    # Automation config can add approval but never remove the security rule.
    auto = sh.Automation("a1", "22:00 lock-up", "time:22:00", "night",
                         requires_approval=False)
    assert sh.automation_needs_approval(auto, scene, devs)


def test_plain_scene_dry_run_default():
    devs = _devices()
    scene = sh.Scene("movie", "Movie", [sh.SceneAction("lamp", "set_brightness",
                                                        {"brightness": 20})])
    out = sh.run_scene(scene, devs)  # defaults: dry_run=True
    assert out["status"] == "dry_run" and out["needs_approval"] is False
    out = sh.run_scene(scene, devs, dry_run=False)
    assert out["status"] == "ready"


def test_unknown_device_in_scene_rejected():
    devs = _devices()
    scene = sh.Scene("bad", "Bad", [sh.SceneAction("ghost", "turn_on")])
    try:
        sh.run_scene(scene, devs)
        raise AssertionError("unknown device accepted")
    except ValueError:
        pass


def test_hue_command_builder():
    hue = sh.HueCommands()
    req = hue.set_light("192.168.1.50", "abc-123", on=True, brightness=60)
    assert req["method"] == "PUT"
    assert req["url"] == "https://192.168.1.50/clip/v2/resource/light/abc-123"
    assert req["body"] == {"on": {"on": True}, "dimming": {"brightness": 60.0}}
    # Header carries the env-var placeholder, never a real key.
    assert req["headers"]["hue-application-key"] == "${HUE_APP_KEY}"
    assert req["auth_env"] == ["HUE_APP_KEY"]
    scene = hue.recall_scene("192.168.1.50", "scene-1")
    assert scene["body"] == {"recall": {"action": "active"}}
    try:
        hue.set_light("192.168.1.50", "x", brightness=101)
        raise AssertionError("brightness 101 accepted")
    except ValueError:
        pass


def test_kasa_cipher_round_trip_and_commands():
    # Known fixture: sysinfo command encrypts/decrypts losslessly, framed.
    text = '{"system":{"get_sysinfo":{}}}'
    frame = sh.kasa_encrypt(text)
    assert int.from_bytes(frame[:4], "big") == len(text)
    assert sh.kasa_decrypt(frame) == text
    # First cipher byte: '{' (0x7B) XOR 0xAB = 0xD0.
    assert frame[4] == 0xD0
    kasa = sh.KasaCommands()
    cmd = kasa.set_relay("192.168.1.60", True)
    assert cmd["transport"] == "tcp" and cmd["port"] == 9999
    assert json.loads(sh.kasa_decrypt(cmd["frame"])) == \
        {"system": {"set_relay_state": {"state": 1}}}
    assert json.loads(kasa.energy("192.168.1.60")["payload_json"]) == \
        {"emeter": {"get_realtime": {}}}


def test_home_assistant_builder_and_config():
    ha = sh.HomeAssistantCommands()
    cfg = ha.config("http://homelab.local:8123")
    assert cfg["rest_base"] == "http://homelab.local:8123/api"
    assert cfg["websocket"] == "ws://homelab.local:8123/api/websocket"
    assert cfg["mqtt"]["discovery_prefix"] == "homeassistant"
    req = ha.turn_on("http://homelab.local:8123", "light.living_room")
    assert req["url"].endswith("/api/services/light/turn_on")
    assert req["body"] == {"entity_id": "light.living_room"}
    assert req["headers"]["Authorization"] == "Bearer ${HOME_ASSISTANT_TOKEN}"
    lock = ha.lock("http://homelab.local:8123", "lock.front_door")
    assert lock["url"].endswith("/api/services/lock/lock")
    try:
        ha.call_service("http://x", "Light; rm", "turn_on")
        raise AssertionError("bad domain accepted")
    except ValueError:
        pass


def test_homelab_status_honest():
    empty = sh.homelab_status({})
    assert empty["home_assistant"] == "not_connected"
    assert empty["mqtt"] == "not_connected"
    assert empty["brands_total"] == 17
    assert empty["direct_api"] + empty["via_home_assistant"] + \
        empty["via_matter"] + empty["integrator_only"] == 17
    ready = sh.homelab_status({"HOME_ASSISTANT_URL": True,
                               "HOME_ASSISTANT_TOKEN": True,
                               "MQTT_BROKER_URL": True})
    assert ready["home_assistant"] == "configured"
    assert ready["mqtt"] == "configured"
    # URL without token is not "connected".
    half = sh.homelab_status({"HOME_ASSISTANT_URL": True})
    assert half["home_assistant"] == "not_connected"


if __name__ == "__main__":
    import traceback
    passed = failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); passed += 1; print(f"PASS {name}")
            except Exception:
                failed += 1; print(f"FAIL {name}"); traceback.print_exc()
    print(f"{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
