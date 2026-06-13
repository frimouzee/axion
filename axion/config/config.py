from __future__ import annotations

import os
from dotenv import load_dotenv

load_dotenv()


class BotConfigClass:
    def __init__(self) -> None:
        self.DASHBOARD_BASE_URL = os.getenv("DASHBOARD_BASE_URL", os.getenv("BASE_URL", "http://localhost:8000"))
        self.DISCORD_CLIENT_ID = os.getenv("DISCORD_CLIENT_ID", "")
        self.DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "")
        self.PREFIX = os.getenv("PREFIX", ".")
        self.WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0")
        self.WEB_PORT = int(os.getenv("WEB_PORT", "8000"))

    def __repr__(self) -> str:
        return (
            f"BotConfigClass(DASHBOARD_BASE_URL={self.DASHBOARD_BASE_URL!r}, "
            f"DISCORD_CLIENT_ID={'***' if self.DISCORD_CLIENT_ID else ''}, "
            f"DISCORD_CLIENT_SECRET={'***' if self.DISCORD_CLIENT_SECRET else ''}, "
            f"PREFIX={self.PREFIX!r}, WEB_HOST={self.WEB_HOST!r}, WEB_PORT={self.WEB_PORT})"
        )


class Types:
    redeem_code_types = {
        "no_prefix": "No Prefix",
        "premium": "Premium",
        "basic": "Basic",
    }


BotConfig = BotConfigClass()