"""Lê do sistema o hash do código e as versões das ferramentas (protocolo 7.11)."""

import platform
import re
from importlib import metadata
from pathlib import Path
from typing import Final

from revarq.domain.errors import ConfigurationError, PermanentError
from revarq.domain.models.run_metadata import UNKNOWN, RunEnvironment
from revarq.ports.command_runner import CommandRunner

__all__ = ["SystemEnvironmentProbe"]

_TIMEOUT_SECONDS: Final = 15.0
_COMMIT = re.compile(r"[0-9a-f]{40}")


class SystemEnvironmentProbe:
    """Hash do commit do código, versão do Python, do Node e do grimp.

    O dependency-cruiser e o TypeScript rodam via ``npx`` em versão fixada na configuração,
    então a versão registrada é a fixada (não custa uma chamada ao ``npx``, que poderia
    baixar o pacote). O que não puder ser lido (fora de um repositório git, sem ``node``,
    pacote ausente) vira ``desconhecida`` e nunca derruba a execução.
    """

    def __init__(  # noqa: PLR0913 - uma versão fixada por ferramenta
        self,
        runner: CommandRunner,
        *,
        code_root: Path,
        git_executable: str,
        node_executable: str,
        dependency_cruiser_version: str,
        typescript_version: str,
    ) -> None:
        self._runner = runner
        self._code_root = code_root
        self._git = git_executable
        self._node = node_executable
        self._dependency_cruiser = dependency_cruiser_version
        self._typescript = typescript_version

    def probe(self) -> RunEnvironment:
        return RunEnvironment(
            self._code_hash(),
            {
                "python": platform.python_version(),
                "node": self._command_output([self._node, "--version"]),
                "grimp": _package_version("grimp"),
                "dependency_cruiser": self._dependency_cruiser,
                "typescript": self._typescript,
            },
        )

    def node_version(self) -> str | None:
        """Saída de ``node --version``; ``None`` se o Node está ausente ou não responde."""
        output = self._command_output([self._node, "--version"])
        return None if output == UNKNOWN else output

    def git_version(self) -> str | None:
        """Saída de ``git --version``; ``None`` se o git está ausente ou não responde."""
        output = self._command_output([self._git, "--version"])
        return None if output == UNKNOWN else output

    def _code_hash(self) -> str:
        output = self._command_output([self._git, "rev-parse", "HEAD"])
        return output if _COMMIT.fullmatch(output) else UNKNOWN

    def _command_output(self, args: list[str]) -> str:
        try:
            result = self._runner.run(args, self._code_root, _TIMEOUT_SECONDS)
        except (ConfigurationError, PermanentError):
            return UNKNOWN
        return result.stdout.strip() or UNKNOWN


def _package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return UNKNOWN
