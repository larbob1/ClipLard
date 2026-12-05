"""Typed, non-secret resource preferences; no publishing or account controls."""
import json
import sqlite3

DEFAULTS = {
    "resource_mode": "balanced",
    "max_local_jobs": 1,
    "min_free_disk_gb": 20,
    "min_free_ram_gb": 4,
    "gpu_busy_percent": 75,
    "min_free_vram_gb": 1,
    "pause_while_gaming": True,
}


def validate(key: str, value: object) -> None:
    if key not in DEFAULTS:
        raise ValueError("Unknown setting")
    if key == "resource_mode":
        valid = isinstance(value, str) and value in {"eco", "balanced", "performance", "idle_only", "gaming"}
    elif key == "pause_while_gaming":
        valid = type(value) is bool
    else:
        low, high = {
            "max_local_jobs": (1, 8),
            "min_free_disk_gb": (1, 10000),
            "min_free_ram_gb": (1, 1024),
            "gpu_busy_percent": (1, 100),
            "min_free_vram_gb": (1, 128),
        }[key]
        valid = type(value) is int and low <= value <= high
    if not valid:
        raise ValueError("Invalid setting value")


def read_settings(conn: sqlite3.Connection) -> dict:
    values = DEFAULTS.copy()
    for key, raw in conn.execute("SELECT key, value_json FROM settings"):
        # Separate typed preference namespace; validate but do not expose it to resource admission.
        if key == "cost_assumptions_v1":
            from .cost_preferences import decode
            decode(raw)
            continue
        value = json.loads(raw)
        validate(key, value)
        values[key] = value
    return values


def write_setting(conn: sqlite3.Connection, key: str, value: object) -> None:
    validate(key, value)
    conn.execute("""INSERT INTO settings(key, value_json) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json""",
        (key, json.dumps(value)))
