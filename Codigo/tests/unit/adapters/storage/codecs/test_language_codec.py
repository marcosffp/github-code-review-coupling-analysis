import pytest

from revarq.adapters.storage.codecs.language_codec import LanguageCodec
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language


@pytest.mark.parametrize("language", list(Language))
def test_round_trips_every_supported_language(language: Language) -> None:
    codec = LanguageCodec()

    assert codec.decode(codec.encode(language)) is language


@pytest.mark.parametrize("raw", ["java", "Java"])
def test_java_is_rejected_citing_the_protocol(raw: str) -> None:
    with pytest.raises(ContractViolation, match=r"Java.*L15/D1.*new data_dir"):
        LanguageCodec().decode(raw)


def test_unknown_language_is_rejected_like_any_enum() -> None:
    with pytest.raises(ContractViolation, match="invalid Language"):
        LanguageCodec().decode("cobol")
