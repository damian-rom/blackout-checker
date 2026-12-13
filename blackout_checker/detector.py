from typing import Literal

from .config import Config


GridStatus = Literal["outage", "restored"]


class CurrentDetector:
    def __init__(self, config: Config, confirmed: GridStatus | None = None) -> None:
        self.config = config
        self.confirmed: GridStatus | None = confirmed
        self.pending: GridStatus | None = None
        self.pending_since = 0.0

    def reset_pending(self) -> None:
        self.pending = None
        self.pending_since = 0.0

    def observe(self, current: float, now: float) -> tuple[GridStatus | None, GridStatus] | None:
        detected: GridStatus | None
        if current <= self.config.outage_current_amps:
            detected = "outage"
        elif current >= self.config.restoration_current_amps:
            detected = "restored"
        else:
            detected = None

        if detected is None or detected == self.confirmed:
            self.reset_pending()
            return None
        if detected != self.pending:
            self.pending = detected
            self.pending_since = now
            return None
        if now - self.pending_since < self.config.confirm_seconds:
            return None

        previous = self.confirmed
        self.confirmed = detected
        self.reset_pending()
        return previous, detected
