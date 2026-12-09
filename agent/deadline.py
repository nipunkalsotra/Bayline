"""One absolute monotonic deadline per request, shared by every tool and model call."""

import time
from dataclasses import dataclass, field


@dataclass
class Deadline:
    budget_s: float
    write_reserve_s: float
    started: float = field(default_factory=time.monotonic)

    def remaining(self) -> float:
        return self.budget_s - (time.monotonic() - self.started)

    def remaining_before_write(self) -> float:
        """Time left for lookups and model work while the final write stays affordable."""
        return self.remaining() - self.write_reserve_s

    def elapsed_ms(self) -> int:
        return round((time.monotonic() - self.started) * 1000)
