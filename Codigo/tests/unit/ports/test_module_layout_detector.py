from pathlib import Path

from revarq.domain.models.module_layout import ModuleLayout
from revarq.ports.module_layout_detector import ModuleLayoutDetector


class _RootDetector:
    def detect(self, root: Path, files: tuple[str, ...]) -> ModuleLayout:
        return ModuleLayout({".": "<root>"})


def test_structural_implementation_satisfies_port() -> None:
    port: ModuleLayoutDetector = _RootDetector()

    layout = port.detect(Path("/work"), ("a.py",))

    assert layout.module_of("a.py") == "<root>"


def test_docstring_defines_failures() -> None:
    doc = ModuleLayoutDetector.detect.__doc__ or ""

    assert "PermanentError" in doc
    assert "ConfigurationError" in doc
