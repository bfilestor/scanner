"""Settings manager: load/save API configuration from setting.json."""

import json
import sys
import os

if getattr(sys, 'frozen', False):
    # Running as compiled exe
    BASE_DIR = os.path.dirname(sys.executable)
else:
    # Running as script
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SETTINGS_FILE = os.path.join(BASE_DIR, "setting.json")

DEFAULT_SETTINGS = {
    "api_url": "https://api.openai.com/v1",
    "api_key": "",
    "models": ["gpt-5.2-codex", "gpt-4o", "gpt-4o-mini"],
    "selected_model": "gpt-5.2-codex",
    "use_proxy": False,
    "proxy_type": "socks5",
    "proxy_host": "127.0.0.1",
    "proxy_port": "1080",
    "proxy_username": "",
    "proxy_password": "",
}


def load_settings() -> dict:
    """Load settings from setting.json, return defaults if not found."""
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Merge with defaults so new keys are always present
            merged = {**DEFAULT_SETTINGS, **data}
            return merged
        except (json.JSONDecodeError, IOError):
            pass
    return dict(DEFAULT_SETTINGS)


def save_settings(settings: dict) -> None:
    """Save settings dict to setting.json."""
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=4, ensure_ascii=False)


def get_proxies(settings: dict) -> dict | None:
    """Build requests-compatible proxies dict from settings. Returns None if proxy disabled."""
    if not settings.get("use_proxy", False):
        return None

    proxy_type = settings.get("proxy_type", "socks5")
    host = settings.get("proxy_host", "127.0.0.1")
    port = settings.get("proxy_port", "1080")
    username = settings.get("proxy_username", "")
    password = settings.get("proxy_password", "")

    if username and password:
        auth = f"{username}:{password}@"
    else:
        auth = ""

    # socks5h resolves DNS through the proxy (important for bypassing DNS blocks)
    scheme = "socks5h" if proxy_type == "socks5" else proxy_type
    proxy_url = f"{scheme}://{auth}{host}:{port}"

    return {
        "http": proxy_url,
        "https": proxy_url,
    }
