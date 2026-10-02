"""Espera real."""

import time

__all__ = ["SystemSleeper"]


class SystemSleeper:
    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)
