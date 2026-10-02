"""Decide se uma tag é de release estável (C5, 5.2)."""

import re

__all__ = ["StableTagPolicy"]

_TOKEN_SEPARATORS = re.compile(r"[^a-z0-9]+")
_PRE_RELEASE_TOKEN = re.compile(
    r"[0-9]*(?:rc|cr|alpha|beta|snapshot|pre|preview|dev|nightly|canary|ea|eap|milestone|candidate)[0-9]*"
    r"|m[0-9]+"
    r"|[0-9]+[ab][0-9]+"
)


class StableTagPolicy:
    def is_stable(self, name: str) -> bool:
        lowered = name.lower()
        if not any(char.isdigit() for char in lowered):
            return False
        tokens = _TOKEN_SEPARATORS.split(lowered)
        return not any(_PRE_RELEASE_TOKEN.fullmatch(token) for token in tokens)
