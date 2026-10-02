from revarq.domain.models.language import Language


def test_language_values_match_data_contract() -> None:
    assert [language.value for language in Language] == ["java", "typescript", "python"]
