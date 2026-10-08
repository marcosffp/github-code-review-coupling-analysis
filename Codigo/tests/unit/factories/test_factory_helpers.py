from pathlib import Path

import httpx
import pytest

from revarq.adapters.github.http.http_types import HttpRequest
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.domain.errors import ConfigurationError, ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.factories.github_http_stack import build_http_client
from revarq.factories.member_files import MemberFiles
from revarq.factories.roster_layout_detector import RosterLayoutDetector
from revarq.factories.validation_files import justifications_reader, report_writer, text_writer
from tests.fakes.fake_clock import FakeClock, FakeSleeper
from tests.fakes.fake_local_code import FakeLayoutDetector
from tests.fakes.github_config_builders import build_github_config
from tests.fakes.scenario import Scenario


def _record(name: str, language: Language) -> RepositoryRecord:
    return RepositoryRecord(RepoId("acme", name), Member.P5, language, RepositoryStatus.STARTER)


def test_member_files_use_the_member_as_suffix(tmp_path: Path) -> None:
    files = MemberFiles(CsvStorageBackend(tmp_path), Member.P3)

    files.writer(REPOS_SCHEMA).overwrite([_record("a", Language.PYTHON)])

    assert (tmp_path / "dados" / "repos_P3.csv").is_file()
    assert [r.repo_id.name for r in files.reader(REPOS_SCHEMA).read_all()] == ["a"]


def test_roster_detector_picks_the_detector_of_the_single_language() -> None:
    scenario = Scenario()
    root = Path("/fake/acme__widgets")
    chosen: list[Language] = []

    def detector_for(language: Language) -> FakeLayoutDetector:
        chosen.append(language)
        return FakeLayoutDetector({root: scenario.layout})

    detector = RosterLayoutDetector(
        [_record("a", Language.PYTHON), _record("b", Language.PYTHON)], detector_for
    )

    assert detector.detect(root, ()) == scenario.layout
    assert chosen == [Language.PYTHON]


def test_roster_detector_refuses_several_languages_when_built() -> None:
    records = [_record("a", Language.PYTHON), _record("b", Language.TYPESCRIPT)]

    with pytest.raises(ContractViolation, match="single language, found: python, typescript"):
        RosterLayoutDetector(records, lambda _language: FakeLayoutDetector({}))


def test_roster_detector_with_no_repository_fails_only_when_used() -> None:
    detector = RosterLayoutDetector([], lambda _language: FakeLayoutDetector({}))

    with pytest.raises(ContractViolation, match="single language, found: none"):
        detector.detect(Path("/x"), ())


def test_report_writer_replaces_the_report(tmp_path: Path) -> None:
    path = tmp_path / "logs" / "validacao_P1.txt"
    write = report_writer(path)

    write("first")
    write("OK")

    assert path.read_text(encoding="utf-8") == "OK\n"


def test_text_writer_keeps_the_text_as_it_came(tmp_path: Path) -> None:
    path = tmp_path / "logs" / "extratibilidade_P1.csv"
    write = text_writer(path)

    write("old\n")
    write("a,b\n")

    assert path.read_text(encoding="utf-8") == "a,b\n"


def test_justifications_are_empty_when_the_file_is_missing(tmp_path: Path) -> None:
    assert justifications_reader(tmp_path / "missing.txt")() == frozenset()


def test_justifications_are_parsed_from_the_file(tmp_path: Path) -> None:
    path = tmp_path / "j.txt"
    path.write_text("acme__widgets: small team\n", encoding="utf-8")

    assert justifications_reader(path)() == {RepoId("acme", "widgets")}


def test_justifications_that_cannot_be_read_are_a_configuration_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="cannot read"):
        justifications_reader(tmp_path)()


def test_http_stack_uses_the_client_it_is_given(tmp_path: Path) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["authorization"])
        return httpx.Response(200, json={"ok": True})

    clock = FakeClock()
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        client = build_http_client(
            build_github_config(), ("tok",), tmp_path, clock, FakeSleeper(clock), client=http
        )
        client.send(HttpRequest(method="POST", url="https://api.github.com/graphql", scope="a__b"))

    assert seen == ["Bearer tok"]
