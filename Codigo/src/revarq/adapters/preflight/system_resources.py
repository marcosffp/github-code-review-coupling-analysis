"""Núcleos e disco da máquina."""

import os
import shutil
from pathlib import Path

__all__ = ["LocalSystemResources"]

_GIB = 1024**3


class LocalSystemResources:
    def cpu_count(self) -> int:
        return os.cpu_count() or 1

    def free_disk_gb(self, path: Path) -> float:
        """Espaço livre do volume onde ``path`` ficará; sobe até a pasta que já existe."""
        probe = path
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent
        return shutil.disk_usage(probe).free / _GIB
