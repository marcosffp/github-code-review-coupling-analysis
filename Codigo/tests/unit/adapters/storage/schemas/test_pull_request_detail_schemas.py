from typing import Any

import pytest

from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_inline_comments import INLINE_COMMENTS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.domain.models.file_status import FileStatus
from revarq.domain.rules.file_classification import ExclusionReason
from tests.fakes.detail_builders import (
    commit_row,
    conversation_row,
    file_row,
    inline_row,
    review_row,
)

_HARD_TEXT = 'ação — 日本語 \U0001f600, "aspas", vírgula;\n\tlinha nova\r\n\r fim,'


def test_file_table_header_and_key() -> None:
    assert PULL_REQUEST_FILES_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "caminho",
        "status",
        "caminho_anterior",
        "linhas_adicionadas",
        "linhas_removidas",
        "e_producao",
        "modulo",
        "motivo_exclusao",
    )
    assert PULL_REQUEST_FILES_SCHEMA.key == ("repo_id", "pr_id", "caminho")
    assert PULL_REQUEST_FILES_SCHEMA.name == "pr_arquivos"


def test_review_table_header_and_key() -> None:
    assert REVIEWS_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "review_id",
        "autor_login",
        "autor_tipo",
        "autor_associacao",
        "autor_e_bot",
        "autor_e_autor_pr",
        "estado",
        "corpo",
        "enviado_em",
        "commit_id",
    )
    assert REVIEWS_SCHEMA.key == ("repo_id", "pr_id", "review_id")
    assert REVIEWS_SCHEMA.name == "reviews"


def test_inline_comment_table_header_and_key() -> None:
    assert INLINE_COMMENTS_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "comentario_id",
        "review_id",
        "thread_id",
        "autor_login",
        "autor_tipo",
        "autor_associacao",
        "autor_e_bot",
        "autor_e_autor_pr",
        "corpo",
        "caminho",
        "linha",
        "criado_em",
        "em_resposta_a",
        "desatualizado",
        "resolvido",
        "resolvido_por",
    )
    assert INLINE_COMMENTS_SCHEMA.key == ("repo_id", "pr_id", "comentario_id")
    assert INLINE_COMMENTS_SCHEMA.name == "comentarios_inline"


def test_conversation_comment_table_header_and_key() -> None:
    assert CONVERSATION_COMMENTS_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "comentario_id",
        "autor_login",
        "autor_tipo",
        "autor_associacao",
        "autor_e_bot",
        "autor_e_autor_pr",
        "corpo",
        "criado_em",
    )
    assert CONVERSATION_COMMENTS_SCHEMA.key == ("repo_id", "pr_id", "comentario_id")
    assert CONVERSATION_COMMENTS_SCHEMA.name == "comentarios_conversa"


def test_commit_table_header_and_key() -> None:
    assert PULL_REQUEST_COMMITS_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "sha",
        "posicao",
        "commit_em",
        "autor_login",
    )
    assert PULL_REQUEST_COMMITS_SCHEMA.key == ("repo_id", "pr_id", "sha")
    assert PULL_REQUEST_COMMITS_SCHEMA.name == "commits_pr"


@pytest.mark.parametrize(
    ("schema", "record"),
    [
        (PULL_REQUEST_FILES_SCHEMA, file_row()),
        (
            PULL_REQUEST_FILES_SCHEMA,
            file_row(
                path=f"dir/{_HARD_TEXT}.py",
                status=FileStatus.RENAMED,
                previous_path="old/a.py",
                is_production=False,
                module=None,
                exclusion_reason=ExclusionReason.TEST,
            ),
        ),
        (REVIEWS_SCHEMA, review_row(body=_HARD_TEXT)),
        (REVIEWS_SCHEMA, review_row(body="", state=None, commit_sha=None, author_association=None)),
        (INLINE_COMMENTS_SCHEMA, inline_row(body=_HARD_TEXT)),
        (
            INLINE_COMMENTS_SCHEMA,
            inline_row(
                body="",
                review_id=None,
                thread_id=None,
                line=None,
                in_reply_to="c0",
                resolved=True,
                resolved_by="carol",
                outdated=True,
            ),
        ),
        (CONVERSATION_COMMENTS_SCHEMA, conversation_row(body=_HARD_TEXT)),
        (CONVERSATION_COMMENTS_SCHEMA, conversation_row(body="")),
        (PULL_REQUEST_COMMITS_SCHEMA, commit_row()),
        (PULL_REQUEST_COMMITS_SCHEMA, commit_row(author_login=None)),
    ],
)
def test_every_table_round_trips(schema: Schema[Any], record: object) -> None:
    assert schema.decode(schema.encode(record)) == record


def test_flags_and_enums_are_written_as_the_contract_text() -> None:
    row = INLINE_COMMENTS_SCHEMA.encode(inline_row(resolved=True, resolved_by="carol"))

    assert (row["resolvido"], row["desatualizado"], row["autor_tipo"]) == ("1", "0", "user")
    assert PULL_REQUEST_FILES_SCHEMA.encode(file_row())["status"] == "modified"
    assert PULL_REQUEST_FILES_SCHEMA.encode(file_row())["motivo_exclusao"] == ""
