from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True)
class Config:
    battery_address: str = ""
    battery_name: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    poll_seconds: float = 5
    confirm_seconds: float = 20
    outage_current_amps: float = -1
    restoration_current_amps: float = 1
    alert_timezone: str = "America/Havana"

    def validate(self, require_battery: bool, require_telegram: bool) -> None:
        for name in ("battery_address", "battery_name", "telegram_bot_token", "telegram_chat_id", "alert_timezone"):
            if not isinstance(getattr(self, name), str):
                raise ValueError(f"{name} must be a string.")
        if require_battery and not (self.battery_address or self.battery_name):
            raise ValueError("Set battery_address or battery_name in config.json.")
        for name in ("poll_seconds", "confirm_seconds", "outage_current_amps", "restoration_current_amps"):
            value: object = getattr(self, name)
            if (type(value) is not int and type(value) is not float) or not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number.")
        if self.poll_seconds <= 0 or self.confirm_seconds <= 0:
            raise ValueError("poll_seconds and confirm_seconds must be greater than zero.")
        if not self.outage_current_amps <= 0 < self.restoration_current_amps:
            raise ValueError("Use an outage threshold at or below zero and a restoration threshold above zero.")
        if require_telegram:
            if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", self.telegram_bot_token):
                raise ValueError("Set telegram_bot_token to the token from BotFather.")
            if not re.fullmatch(r"-?[0-9]+", self.telegram_chat_id):
                raise ValueError("Set telegram_chat_id to the numeric chat ID as a string.")
            try:
                ZoneInfo(self.alert_timezone)
            except (ZoneInfoNotFoundError, ValueError):
                raise ValueError("Set alert_timezone to a valid IANA time zone and install tzdata.") from None


def load_config(path: Path) -> Config:
    settings: object = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(settings, dict):
        raise ValueError("The configuration must be a JSON object.")
    return Config(**settings)
