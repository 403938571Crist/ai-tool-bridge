"""Configuration loading helpers for bridge applications."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


_DEFAULTS: dict[str, Any] = {
    "provider": "kimi",
    "kimi_api_key": "",
    "kimi_model": "moonshot-v1-32k",
    "kimi_base_url": "https://api.moonshot.cn/v1",
    "service_port": 8000,
    "log_path": "logs/service.log",
    "log_level": "INFO",
}


def load_config(exe_dir: Path, filename: str = "config.json") -> dict:
    """Load bridge configuration from ``exe_dir / filename`` with defaults."""

    config: dict[str, Any] = dict(_DEFAULTS)
    config_path = exe_dir / filename
    if config_path.exists():
        try:
            with config_path.open(encoding="utf-8") as file_obj:
                config.update(json.load(file_obj))
        except Exception:
            pass
    return config
