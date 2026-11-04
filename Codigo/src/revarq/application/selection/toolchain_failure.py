"""Distingue falha de ambiente (ferramenta) de falha legítima de extratibilidade do candidato."""

from typing import Final

from revarq.domain.errors import ConfigurationError, PermanentError

__all__ = ["as_toolchain_failure"]

_NETWORK: Final = ("ENOTFOUND", "EAI_AGAIN", "ECONNRESET", "ECONNREFUSED")


def as_toolchain_failure(error: PermanentError) -> ConfigurationError | None:
    """``ConfigurationError`` se ``error`` vem do ambiente; ``None`` se vem do candidato.

    O texto do erro carrega o final do stderr do comando. ``EBADENGINE`` basta; "node version"
    junto de "not supported" (a mensagem do dependency-cruiser) também. Falhas de resolução
    de rede do ``npx`` (instalação dos pacotes) contam como ambiente. Import irresolvível,
    arquivo não analisável e repositório sem TypeScript analisável não casam e continuam sendo
    reprovação do candidato.
    """
    text = str(error)
    environmental = (
        "EBADENGINE" in text
        or ("node version" in text and "is not supported" in text)
        or any(marker in text for marker in _NETWORK)
    )
    if not environmental:
        return None
    return ConfigurationError(
        "falha de ambiente na extração (não é reprovação do candidato; corrija o ambiente e "
        f"retome, o candidato ficou sem veredito): {text}"
    )
