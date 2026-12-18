"""Konfigurasi Orca: API key, base URL, model.

Disimpan di ~/.config/orca-agent/config.json (izin 0600),
tidak pernah masuk repo. ORCA_CONFIG bisa menimpa lokasinya
(untuk tes).
"""

import json
import os
from pathlib import Path

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"


def config_path() -> Path:
    env = os.environ.get("ORCA_CONFIG")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".config" / "orca-agent" / "config.json"


def data_dir() -> Path:
    env = os.environ.get("ORCA_DATA_DIR")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".local" / "share" / "orca-agent"


def load_config() -> dict:
    path = config_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}


def save_config(cfg: dict) -> Path:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def is_configured(cfg: dict) -> bool:
    return bool(cfg.get("api_key") and cfg.get("model"))


def masked_key(cfg: dict) -> str:
    key = cfg.get("api_key", "")
    if len(key) <= 8:
        return "••••" if key else ""
    return key[:4] + "••••" + key[-4:]
