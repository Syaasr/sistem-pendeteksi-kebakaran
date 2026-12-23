"""Shared Blynk Cloud API client and telemetry mapping for local & Vercel runtimes."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PLACEHOLDER_TOKEN = "ISI_BLYNK_AUTH_TOKEN_KAMU"
MQ2_THRESHOLD = 1800
TEMP_ALARM_C = 50.0

ALLOWED_BLYNK_HOSTS = (
    "blynk.cloud",
    "sgp1.blynk.cloud",
    "blr1.blynk.cloud",
    "fra1.blynk.cloud",
    "ny3.blynk.cloud",
    "lon1.blynk.cloud",
)

PIN_ENV_MAP = {
    "level": "BLYNK_PIN_LEVEL",
    "temp": "BLYNK_PIN_TEMP",
    "hum": "BLYNK_PIN_HUM",
    "flame": "BLYNK_PIN_FLAME",
    "gas": "BLYNK_PIN_GAS",
    "flameAO": "BLYNK_PIN_FLAME_AO",
    "gasAO": "BLYNK_PIN_GAS_AO",
    "rssi": "BLYNK_PIN_RSSI",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "token": PLACEHOLDER_TOKEN,
    "server": "auto",
    "pollIntervalMs": 1500,
    "nodeId": "TX-01",
    "pins": {
        "level": "v0",
        "temp": "v1",
        "hum": "v2",
        "flame": "v3",
        "gas": "v4",
        "flameAO": "v5",
        "gasAO": "v6",
        "rssi": "v7",
    },
}

_RESOLVED_HOST_CACHE: dict[str, str] = {}


def is_vercel_runtime() -> bool:
    """Detect whether execution is inside a Vercel serverless environment."""
    return os.environ.get("VERCEL") == "1" or bool(os.environ.get("VERCEL_ENV"))


def normalize_pin(pin: Any) -> str:
    """Normalize Virtual Pin names such as 'V1', '1', or ' v1 ' to 'v1'."""
    if pin is None:
        return ""
    text = str(pin).strip().lower()
    if not text:
        return ""
    if text.isdigit():
        return f"v{text}"
    if re.fullmatch(r"v\d+", text):
        return text
    return ""


def sanitize_server(server: Any) -> str:
    """Validate and normalize Blynk Cloud server hostname or 'auto'."""
    text = str(server or "auto").strip().lower()
    text = re.sub(r"^https?://", "", text).rstrip("/")
    if not text or text == "auto":
        return "auto"
    if text in ALLOWED_BLYNK_HOSTS or re.fullmatch(r"[a-z0-9-]+\.blynk\.cloud", text):
        return text
    return "auto"


def _resolve_monitoring_dir(monitoring_dir: Path | None = None) -> Path:
    if monitoring_dir is not None:
        return monitoring_dir
    repo_root = Path(__file__).resolve().parents[2]
    candidate = repo_root / "monitoring"
    if candidate.is_dir():
        return candidate
    return Path.cwd() / "monitoring"


def load_config(monitoring_dir: Path | None = None) -> dict[str, Any]:
    """Load merged config from defaults, JSON config files, and environment variables."""
    cfg = {
        **DEFAULT_CONFIG,
        "pins": dict(DEFAULT_CONFIG["pins"]),
    }

    base_dir = _resolve_monitoring_dir(monitoring_dir)
    for path in (base_dir / "blynk-config.json", base_dir / "blynk-config.local.json"):
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        for key in ("token", "server", "pollIntervalMs", "nodeId"):
            if key in data and data[key] is not None:
                cfg[key] = data[key]
        if isinstance(data.get("pins"), dict):
            for pin_key, pin_val in data["pins"].items():
                if pin_key in cfg["pins"]:
                    cfg["pins"][pin_key] = normalize_pin(pin_val)

    env_token = os.environ.get("BLYNK_AUTH_TOKEN", "").strip()
    if env_token:
        cfg["token"] = env_token
    env_server = os.environ.get("BLYNK_SERVER", "").strip()
    if env_server:
        cfg["server"] = env_server
    env_poll = os.environ.get("BLYNK_POLL_INTERVAL_MS", "").strip()
    if env_poll:
        cfg["pollIntervalMs"] = env_poll
    env_node = os.environ.get("BLYNK_NODE_ID", "").strip()
    if env_node:
        cfg["nodeId"] = env_node

    for pin_key, env_name in PIN_ENV_MAP.items():
        if env_name in os.environ:
            cfg["pins"][pin_key] = normalize_pin(os.environ.get(env_name, ""))

    cfg["server"] = sanitize_server(cfg.get("server"))
    try:
        cfg["pollIntervalMs"] = max(500, min(60000, int(cfg.get("pollIntervalMs", 1500))))
    except (TypeError, ValueError):
        cfg["pollIntervalMs"] = 1500
    cfg["nodeId"] = str(cfg.get("nodeId") or "TX-01").strip()[:24] or "TX-01"
    return cfg


def apply_pin_overrides(cfg: dict[str, Any], query_params: dict[str, list[str]]) -> dict[str, Any]:
    """Return a shallow copy of cfg with optional pin_<field> query overrides applied."""
    updated = {
        **cfg,
        "pins": dict(cfg["pins"]),
    }
    for pin_key in cfg["pins"]:
        qname = f"pin_{pin_key}"
        if qname in query_params:
            updated["pins"][pin_key] = normalize_pin(query_params[qname][0])
    return updated


def save_local_config(payload: dict[str, Any], local_config_path: Path) -> dict[str, Any]:
    """Persist user Blynk settings into blynk-config.local.json (local runtime only)."""
    current = load_config(local_config_path.parent)

    token = payload.get("token")
    if isinstance(token, str):
        token = token.strip()
        if token and not set(token).issubset({"*"}):
            current["token"] = token

    if "server" in payload:
        current["server"] = sanitize_server(payload["server"])

    if "pollIntervalMs" in payload:
        try:
            current["pollIntervalMs"] = max(500, min(60000, int(payload["pollIntervalMs"])))
        except (TypeError, ValueError):
            pass

    if "nodeId" in payload and isinstance(payload["nodeId"], str):
        cleaned_node = payload["nodeId"].strip()[:24]
        if cleaned_node:
            current["nodeId"] = cleaned_node

    if isinstance(payload.get("pins"), dict):
        for key in list(current["pins"].keys()):
            if key in payload["pins"]:
                current["pins"][key] = normalize_pin(payload["pins"][key])

    _RESOLVED_HOST_CACHE.clear()
    local_config_path.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
    return current


def mask_token(token: str) -> str:
    """Return a non-sensitive masked preview of a Blynk token."""
    if not token or token == PLACEHOLDER_TOKEN:
        return ""
    if len(token) <= 8:
        return "*" * len(token)
    return f"{token[:4]}{'*' * (len(token) - 8)}{token[-4:]}"


def is_token_configured(token: str) -> bool:
    """Check whether a real Blynk Auth Token has been provided."""
    return bool(token and token.strip() and token.strip() != PLACEHOLDER_TOKEN)


def blynk_http_get(host: str, endpoint: str, token: str) -> tuple[int, str]:
    """Perform a GET request against Blynk Cloud HTTPS API."""
    query = urllib.parse.urlencode({"token": token})
    url = f"https://{host}/external/api/{endpoint}?{query}"
    req = urllib.request.Request(url, headers={"User-Agent": "FireGuard-BlynkProxy/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")
        return err.code, body


def parse_blynk_error(body: str, status: int) -> str:
    """Extract a readable message from a Blynk HTTP error payload."""
    try:
        parsed = json.loads(body)
        if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
            msg = parsed["error"].get("message")
            if msg:
                return str(msg)
    except json.JSONDecodeError:
        pass
    return f"HTTP {status}: {body.strip() or 'Unknown error'}"


def fetch_blynk_state(token: str, configured_server: str) -> dict[str, Any]:
    """Fetch all datastreams and hardware connection status from Blynk Cloud."""
    if configured_server != "auto":
        candidates = [configured_server]
    elif token in _RESOLVED_HOST_CACHE:
        cached = _RESOLVED_HOST_CACHE[token]
        candidates = [cached] + [h for h in ALLOWED_BLYNK_HOSTS if h != cached]
    else:
        candidates = list(ALLOWED_BLYNK_HOSTS)

    last_error = "Gagal menghubungi server Blynk."
    for host in candidates:
        try:
            status, body = blynk_http_get(host, "getAll", token)
        except urllib.error.URLError as err:
            last_error = f"Koneksi ke {host} gagal: {err.reason}"
            continue
        except OSError as err:
            last_error = f"Koneksi ke {host} error: {err}"
            continue

        if status == 200:
            try:
                raw_json = json.loads(body)
            except json.JSONDecodeError:
                return {"ok": False, "server": host, "error": "Respons Blynk bukan JSON valid."}

            if not isinstance(raw_json, dict):
                return {"ok": False, "server": host, "error": "Format getAll Blynk tidak dikenali."}

            _RESOLVED_HOST_CACHE[token] = host

            hw_connected: bool | None = None
            try:
                hw_status, hw_body = blynk_http_get(host, "isHardwareConnected", token)
                if hw_status == 200:
                    hw_connected = hw_body.strip().lower() == "true"
            except (urllib.error.URLError, OSError):
                hw_connected = None

            normalized_raw = {str(k).lower(): v for k, v in raw_json.items()}
            return {
                "ok": True,
                "server": host,
                "hardwareConnected": hw_connected,
                "rawPins": normalized_raw,
            }

        err_msg = parse_blynk_error(body, status)
        last_error = f"{host}: {err_msg}"
        if configured_server != "auto" or "invalid token" not in err_msg.lower():
            break

    return {"ok": False, "server": candidates[0], "error": last_error}


def to_float(value: Any, default: float = 0.0) -> float:
    """Parse float safely from Blynk datastream values."""
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return default
    return default


def to_int(value: Any, default: int = 0) -> int:
    """Parse int safely from Blynk datastream values."""
    return int(round(to_float(value, float(default))))


def to_bool_int(value: Any) -> int:
    """Convert Blynk pin values (1/0, true/false, 'ADA', etc.) into 0 or 1."""
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, (int, float)):
        return 1 if value != 0 else 0
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("1", "true", "on", "yes", "ada", "api", "bahaya", "detected"):
            return 1
        if lowered in ("0", "false", "off", "no", "padam", "aman", ""):
            return 0
        try:
            return 1 if float(lowered) != 0 else 0
        except ValueError:
            return 0
    return 0


def map_telemetry(raw_pins: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """Map Blynk Virtual Pins to FireGuard SensorPacket structure."""
    pins = cfg["pins"]

    def get_pin(field: str) -> tuple[bool, Any]:
        pin_name = normalize_pin(pins.get(field, ""))
        if pin_name and pin_name in raw_pins:
            return True, raw_pins[pin_name]
        return False, None

    has_temp, raw_temp = get_pin("temp")
    has_hum, raw_hum = get_pin("hum")
    has_gas_ao, raw_gas_ao = get_pin("gasAO")
    has_flame_ao, raw_flame_ao = get_pin("flameAO")
    has_flame, raw_flame = get_pin("flame")
    has_gas, raw_gas = get_pin("gas")
    has_level, raw_level = get_pin("level")
    has_rssi, raw_rssi = get_pin("rssi")

    temp = round(to_float(raw_temp, 0.0), 1) if has_temp else 0.0
    hum = round(to_float(raw_hum, 0.0), 1) if has_hum else 0.0
    gas_ao = to_int(raw_gas_ao, 0) if has_gas_ao else 0
    flame_ao = to_int(raw_flame_ao, 3900) if has_flame_ao else 3900

    flame = to_bool_int(raw_flame) if has_flame else 0
    if has_gas:
        gas = to_bool_int(raw_gas)
    elif has_gas_ao:
        gas = 1 if gas_ao >= MQ2_THRESHOLD else 0
    else:
        gas = 0

    dht_ok = 1 if (has_temp or has_hum) else 0

    if has_level:
        level = max(0, min(2, to_int(raw_level, 0)))
    else:
        hot = bool(dht_ok and temp >= TEMP_ALARM_C)
        if flame == 1:
            level = 2
        elif gas == 1 and hot:
            level = 2
        elif gas == 1 or hot:
            level = 1
        else:
            level = 0

    rssi = to_int(raw_rssi, -70) if has_rssi else -70

    return {
        "nodeId": cfg["nodeId"],
        "level": level,
        "flame": flame,
        "gas": gas,
        "dhtOk": dht_ok,
        "flameAO": flame_ao,
        "gasAO": gas_ao,
        "temp": temp,
        "hum": hum,
        "rssi": rssi,
    }


def send_json_response(req_handler: Any, status: int, payload: dict[str, Any]) -> None:
    """Write a UTF-8 JSON response with no-store caching headers."""
    body = json.dumps(payload).encode("utf-8")
    req_handler.send_response(status)
    req_handler.send_header("Content-Type", "application/json; charset=utf-8")
    req_handler.send_header("Cache-Control", "no-store")
    req_handler.send_header("Content-Length", str(len(body)))
    req_handler.end_headers()
    req_handler.wfile.write(body)


def build_config_response(cfg: dict[str, Any], *, read_only: bool | None = None) -> dict[str, Any]:
    """Build sanitized JSON payload for /api/blynk/config."""
    token = str(cfg.get("token", ""))
    is_ro = is_vercel_runtime() if read_only is None else read_only
    return {
        "configured": is_token_configured(token),
        "tokenMasked": mask_token(token),
        "runtime": "vercel" if is_ro else "local",
        "readOnlyConfig": is_ro,
        "server": cfg["server"],
        "pollIntervalMs": cfg["pollIntervalMs"],
        "nodeId": cfg["nodeId"],
        "pins": cfg["pins"],
    }


def build_telemetry_response(
    cfg: dict[str, Any],
    query_params: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Fetch Blynk Cloud state and build JSON payload for /api/blynk/telemetry."""
    effective_cfg = apply_pin_overrides(cfg, query_params) if query_params else cfg
    token = str(effective_cfg.get("token", ""))
    if not is_token_configured(token):
        hint = (
            "BLYNK_AUTH_TOKEN belum diatur di Vercel Environment Variables."
            if is_vercel_runtime()
            else "Blynk Auth Token belum diatur. Klik 'Pengaturan Blynk' untuk mengisi token."
        )
        return {
            "configured": False,
            "ok": False,
            "runtime": "vercel" if is_vercel_runtime() else "local",
            "error": hint,
        }

    result = fetch_blynk_state(token, effective_cfg["server"])
    if not result["ok"]:
        return {
            "configured": True,
            "ok": False,
            "runtime": "vercel" if is_vercel_runtime() else "local",
            "server": result.get("server"),
            "error": result.get("error", "Gagal mengambil data dari Blynk."),
        }

    telemetry = map_telemetry(result["rawPins"], effective_cfg)
    return {
        "configured": True,
        "ok": True,
        "runtime": "vercel" if is_vercel_runtime() else "local",
        "server": result["server"],
        "hardwareConnected": result["hardwareConnected"],
        "data": telemetry,
        "rawPins": result["rawPins"],
    }
