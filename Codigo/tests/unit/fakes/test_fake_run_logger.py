from revarq.ports.run_logger import RunLogger
from tests.fakes.fake_run_logger import FakeRunLogger


def test_collects_infos_and_failures() -> None:
    fake = FakeRunLogger()
    logger: RunLogger = fake

    logger.info("seed 42")
    logger.failure("psf__requests", "HTTP 404")

    assert fake.infos == ["seed 42"]
    assert fake.failures == [("psf__requests", "HTTP 404")]
