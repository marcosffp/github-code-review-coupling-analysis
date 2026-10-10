import pytest

from revarq.adapters.storage.schemas.candidates_funnel import CANDIDATE_FUNNEL_SCHEMA
from revarq.adapters.storage.schemas.candidates_list import CANDIDATE_LIST_SCHEMA
from revarq.domain.errors import ContractViolation
from revarq.domain.models.candidate_list_entry import CandidateListEntry
from revarq.domain.models.funnel_record import FunnelRecord
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_funnel_evidence import passing_measures

_REPO = RepoId("psf", "requests")


def test_list_schema_is_dated_by_the_file_suffix() -> None:
    assert CANDIDATE_LIST_SCHEMA.header == ("repo_id", "linguagem")
    assert (CANDIDATE_LIST_SCHEMA.name, CANDIDATE_LIST_SCHEMA.folder) == (
        "candidatos_lista",
        "dados",
    )
    entry = CandidateListEntry(_REPO, Language.PYTHON)
    assert CANDIDATE_LIST_SCHEMA.decode(CANDIDATE_LIST_SCHEMA.encode(entry)) == entry


def test_funnel_schema_round_trips_a_fully_measured_candidate() -> None:
    record = FunnelRecord.of(_REPO, Language.PYTHON, 2000, passing_measures())

    row = CANDIDATE_FUNNEL_SCHEMA.encode(record)

    assert row["n_prs_janela"] == "2000"
    assert row["mediana_revisados_por_janela"] == "60.00"
    assert CANDIDATE_FUNNEL_SCHEMA.decode(row) == record


def test_funnel_schema_round_trips_a_candidate_rejected_before_any_count() -> None:
    record = FunnelRecord.of(_REPO, Language.PYTHON, None, None)

    row = CANDIDATE_FUNNEL_SCHEMA.encode(record)

    assert row["n_prs_janela"] == ""
    assert row["n_prs_medidos"] == ""
    assert CANDIDATE_FUNNEL_SCHEMA.decode(row) == record


def test_funnel_record_requires_all_measures_or_none() -> None:
    with pytest.raises(ContractViolation):
        FunnelRecord(_REPO, Language.PYTHON, 10, merged_prs=5)
