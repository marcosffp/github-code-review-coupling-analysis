"""Verificação prévia das ferramentas externas, antes de avaliar qualquer candidato."""

from collections.abc import Iterable

from revarq.domain.errors import ConfigurationError
from revarq.domain.models.language import Language
from revarq.domain.rules.node_support import node_major, supported_node_range
from revarq.ports.toolchain_probe import ToolchainProbe

__all__ = ["check_toolchain"]


def check_toolchain(
    probe: ToolchainProbe, languages: Iterable[Language], dependency_cruiser_version: str
) -> None:
    """Aborta com ``ConfigurationError`` se a estrutura não puder ser extraída neste ambiente.

    O git é exigido sempre (o portão de estrutura clona). O Node só é exigido com TypeScript
    entre as ``languages``, e precisa estar no intervalo do dependency-cruiser fixado. Versão
    do dependency-cruiser sem intervalo conhecido não é conferida aqui: o portão ainda
    distingue, na extração, a falha de ferramenta da reprovação do candidato.
    """
    if probe.git_version() is None:
        raise ConfigurationError(
            "git não encontrado: o portão de estrutura clona cada candidato. "
            "Instale o git ou ajuste extractors.git_executable."
        )
    if Language.TYPESCRIPT not in set(languages):
        return
    supported = supported_node_range(dependency_cruiser_version)
    required = supported.spec if supported else "compatível"
    found = probe.node_version()
    if found is None:
        raise ConfigurationError(
            "node não encontrado, mas o percurso inclui TypeScript e o dependency-cruiser "
            f"{dependency_cruiser_version} exige Node {required}. "
            "Instale uma versão suportada (por exemplo `nvm install 24`)."
        )
    if supported is not None and not supported.accepts(node_major(found)):
        raise ConfigurationError(
            f"Node {found.strip()} não é suportado pelo dependency-cruiser "
            f"{dependency_cruiser_version} (aceita {supported.spec}). Troque a versão antes de "
            "rodar (por exemplo `nvm install 24 && nvm use 24`); nenhum candidato foi avaliado. "
            "Não há opção de rodar só Python: a seleção percorre as duas linguagens, então "
            "o ambiente precisa de um Node suportado."
        )
