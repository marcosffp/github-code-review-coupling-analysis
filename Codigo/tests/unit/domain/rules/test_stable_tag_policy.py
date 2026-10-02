import pytest

from revarq.domain.rules.stable_tag_policy import StableTagPolicy


@pytest.mark.parametrize(
    "name",
    ["v1.2.3", "1.0", "release-2.4.0", "spring-boot-3.2.0", "v10.0.0", "1.0.0.Final", "abc-1.0"],
)
def test_stable_tags(name: str) -> None:
    assert StableTagPolicy().is_stable(name)


@pytest.mark.parametrize(
    "name",
    [
        "v1.0.0-rc1",
        "1.0.0.RC2",
        "3.0.0-M1",
        "2.0.0-beta.1",
        "v1.0-alpha",
        "1.0b1",
        "1.0a2",
        "1.0.0.dev0",
        "1.0-SNAPSHOT",
        "v2-preview",
        "nightly-2024",
        "latest",
        "main",
        "1.0.0rc1",
        "2.0-canary.3",
        "1.0-pre1",
        "1.0.0.CR1",
        "21-ea",
        "17-eap2",
        "3.0-milestone-2",
        "2.0-candidate",
        "",
    ],
)
def test_unstable_tags(name: str) -> None:
    assert not StableTagPolicy().is_stable(name)
