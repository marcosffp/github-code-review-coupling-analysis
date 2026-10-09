import pytest

from revarq.adapters.storage.codecs.member_codec import MemberCodec
from revarq.adapters.storage.schemas.candidates_rejected import CANDIDATE_REJECTIONS_SCHEMA
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.rejection_record import RejectionRecord
from revarq.domain.models.repo_id import RepoId

_REPO = RepoId("psf", "requests")


def test_header_has_the_reason_value_threshold_and_position() -> None:
    assert CANDIDATE_REJECTIONS_SCHEMA.header == (
        "repo_id",
        "linguagem",
        "criterio",
        "valor",
        "limiar",
        "posicao_percurso",
    )
    assert CANDIDATE_REJECTIONS_SCHEMA.name == "candidatos_rejeitados"


def test_a_measured_rejection_round_trips() -> None:
    record = RejectionRecord(_REPO, Language.PYTHON, "R2", "0.45", "< 0.2", 7)

    row = CANDIDATE_REJECTIONS_SCHEMA.encode(record)

    assert row["posicao_percurso"] == "7"
    assert CANDIDATE_REJECTIONS_SCHEMA.decode(row) == record


def test_a_terminal_rejection_has_no_value_or_threshold() -> None:
    record = RejectionRecord(_REPO, Language.PYTHON, "INDISPONIVEL", None, None, 1)

    row = CANDIDATE_REJECTIONS_SCHEMA.encode(record)

    assert (row["valor"], row["limiar"]) == ("", "")
    assert CANDIDATE_REJECTIONS_SCHEMA.decode(row) == record


def test_the_position_starts_at_one() -> None:
    with pytest.raises(ContractViolation):
        RejectionRecord(_REPO, Language.PYTHON, "R1", None, None, 0)


def test_member_codec_round_trips_and_refuses_invalid_names() -> None:
    codec = MemberCodec()

    assert codec.decode(codec.encode(Member("ana"))) == Member("ana")
    with pytest.raises(ContractViolation):
        codec.decode("not valid")
