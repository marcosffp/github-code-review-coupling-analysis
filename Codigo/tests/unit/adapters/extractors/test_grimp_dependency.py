import grimp


def test_grimp_is_importable() -> None:
    assert callable(grimp.build_graph)
