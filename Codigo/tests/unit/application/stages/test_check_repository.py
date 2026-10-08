from pathlib import Path

from revarq.application.release_lookup import ReleaseLookup
from revarq.application.stages.check_repository import RepositoryCheck, check_repository
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.errors import PermanentError
from revarq.domain.models.language import Language
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.rules.production_files import production_files_for
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from tests.fakes.fake_local_code import FakeCheckout, FakeExtractor, FakeLayoutDetector
from tests.fakes.scenario import MODULES, Scenario


def _lookup(scenario: Scenario) -> ReleaseLookup:
    selector = ReleaseSelector(StableTagPolicy(), 6)
    return ReleaseLookup(selector.select(scenario.repo_id, scenario.tags))


def _latest_root(scenario: Scenario) -> Path:
    latest = _lookup(scenario).of(scenario.repo_id)[-1]
    return Path(f"/fake/{scenario.repo_id}/{latest.commit_sha}")


def _check(
    scenario: Scenario,
    *,
    min_modules: int = 5,
    detector: FakeLayoutDetector | None = None,
    extractor: FakeExtractor | None = None,
    checkout: FakeCheckout | None = None,
) -> RepositoryCheck:
    chosen_detector = detector or scenario.detector
    chosen_extractor = extractor or scenario.extractor
    return check_repository(
        scenario.repo_id,
        Language.PYTHON,
        _lookup(scenario),
        checkout or scenario.checkout,
        lambda _language: chosen_detector,
        lambda _language: chosen_extractor,
        production_files_for,
        AcceptanceThresholds(min_modules=min_modules),
    )


def test_passes_with_enough_modules_and_a_working_extractor() -> None:
    scenario = Scenario()

    result = _check(scenario)

    assert result == RepositoryCheck(len(MODULES), None, None)
    assert len(scenario.checkout.calls) == 1
    assert scenario.checkout.calls[0][1] == _lookup(scenario).of(scenario.repo_id)[-1].commit_sha


def test_fails_c11_when_there_are_too_few_modules() -> None:
    scenario = Scenario()

    result = _check(scenario, min_modules=6)

    assert result.failed == "C11"
    assert result.module_count == len(MODULES)
    assert result.reason is not None
    assert "5" in result.reason
    assert scenario.extractor.calls == []


def test_c11_counts_only_modules_with_production_files() -> None:
    scenario = Scenario()
    roots = {**scenario.layout.roots, "tests": "test-suite"}
    detector = FakeLayoutDetector({_latest_root(scenario): ModuleLayout(roots)})

    result = _check(scenario, min_modules=6, detector=detector)

    assert result.failed == "C11"
    assert result.module_count == len(MODULES)


def test_fails_c12_with_the_reason_when_the_extractor_fails() -> None:
    scenario = Scenario()
    root = _latest_root(scenario)
    extractor = FakeExtractor({}, failures={root: PermanentError("extractor crashed")})

    result = _check(scenario, extractor=extractor)

    assert result == RepositoryCheck(len(MODULES), "C12", "extractor crashed")


def test_fails_c12_when_the_checkout_fails() -> None:
    scenario = Scenario()

    result = _check(scenario, checkout=FakeCheckout({}))

    assert result.failed == "C12"
    assert result.module_count == 0
    assert result.reason is not None
    assert "unknown commit" in result.reason


def test_fails_c12_when_the_layout_detector_fails() -> None:
    scenario = Scenario()

    result = _check(scenario, detector=FakeLayoutDetector({}))

    assert result.failed == "C12"
    assert result.module_count == 0
    assert result.reason is not None
    assert "unknown checkout" in result.reason
