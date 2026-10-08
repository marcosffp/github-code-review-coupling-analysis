from revarq.domain.rules.jsonc import parse_jsonc


def test_comment_markers_inside_strings_are_kept() -> None:
    text = '{"url": "http://x//y", "glob": "a/*.ts", "q": "say \\"hi\\" // not a comment"}'

    assert parse_jsonc(text) == {
        "url": "http://x//y",
        "glob": "a/*.ts",
        "q": 'say "hi" // not a comment',
    }


def test_comments_and_trailing_commas_are_removed() -> None:
    text = '// head\n{"a": [1, 2,], /* mid */ "b": {"c": 3,},}\n/* tail'

    assert parse_jsonc(text) == {"a": [1, 2], "b": {"c": 3}}


def test_a_comma_inside_a_string_before_a_bracket_is_kept() -> None:
    assert parse_jsonc('{"a": ",}"}') == {"a": ",}"}


def test_invalid_documents_give_none() -> None:
    assert parse_jsonc("{ nope") is None
    assert parse_jsonc("") is None


def test_an_unterminated_string_gives_none() -> None:
    assert parse_jsonc('{"a": "open') is None
