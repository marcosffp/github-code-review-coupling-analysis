"""Carrega ``revarq.toml`` para ``AppConfig``."""

from pathlib import Path

from revarq.config.app_config import AppConfig, RunConfig, StorageConfig
from revarq.config.toml_section import TomlSection
from revarq.domain.models.member import Member

__all__ = ["load_config"]


def load_config(path: Path) -> AppConfig:
    root = TomlSection.load(path)
    return AppConfig(
        run=_parse_run(root.section("run"), path.parent),
        storage=_parse_storage(root.section("storage")),
    )


def _parse_run(section: TomlSection, base_dir: Path) -> RunConfig:
    return RunConfig(
        member=section.choice("member", Member),
        data_dir=(base_dir / section.string("data_dir")).resolve(),
        seed=section.integer("seed"),
    )


def _parse_storage(section: TomlSection) -> StorageConfig:
    return StorageConfig(adapter=section.string("adapter"))
