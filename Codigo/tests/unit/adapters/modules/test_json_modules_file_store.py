import json
from pathlib import Path

from revarq.adapters.modules.json_modules_file_store import JsonModulesFileStore
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from tests.fakes.module_builders import consistent_modules, module_row, module_summary


def _store(tmp_path: Path) -> JsonModulesFileStore:
    return JsonModulesFileStore(tmp_path / "modulos")


def _path(tmp_path: Path, repo: str = "o__r") -> Path:
    return tmp_path / "modulos" / repo / "modules.json"


def test_writes_one_json_file_per_repository(tmp_path: Path) -> None:
    modules, (summary,) = consistent_modules()

    _store(tmp_path).write(Language.PYTHON, modules, summary)

    assert json.loads(_path(tmp_path).read_text(encoding="utf-8")) == {
        "repositorio": "o__r",
        "linguagem": "python",
        "snapshot": {"janela": 24, "sha": "a" * 40},
        "modulos": [
            {"modulo": "core", "raiz": "src/pkg", "regra": "python_core", "n_arquivos": 3},
            {
                "modulo": "pkg.api",
                "raiz": "src/pkg/api",
                "regra": "python_subpacote",
                "n_arquivos": 2,
            },
        ],
        "estatisticas": {
            "n_modulos": 2,
            "n_arquivos_producao": 5,
            "n_arquivos_sem_dono": 0,
            "fracao_maior_modulo": 0.6,
        },
    }


def test_the_content_is_deterministic_whatever_the_order_of_the_modules(tmp_path: Path) -> None:
    modules, (summary,) = consistent_modules()
    store = _store(tmp_path)

    store.write(Language.PYTHON, modules, summary)
    first = _path(tmp_path).read_bytes()
    store.write(Language.PYTHON, tuple(reversed(modules)), summary)

    assert _path(tmp_path).read_bytes() == first


def test_the_file_is_readable_text_with_a_final_newline(tmp_path: Path) -> None:
    modules = (module_row("pkg.ção", root="src/pkg/ção", rule=ModuleRule.PYTHON_SUBPACKAGE),)

    _store(tmp_path).write(Language.PYTHON, modules, module_summary(module_count=1))

    text = _path(tmp_path).read_text(encoding="utf-8")
    assert text.endswith("}\n")
    assert "ção" in text
    assert text.startswith('{\n  "repositorio"')


def test_a_repository_without_modules_gets_an_empty_list_and_no_share(tmp_path: Path) -> None:
    summary = module_summary(module_count=0, production_files=0, largest_share=None)

    _store(tmp_path).write(Language.TYPESCRIPT, (), summary)

    data = json.loads(_path(tmp_path).read_text(encoding="utf-8"))
    assert data["modulos"] == []
    assert data["estatisticas"]["fracao_maior_modulo"] is None


def test_rewriting_replaces_the_previous_content_and_leaves_no_temporary(tmp_path: Path) -> None:
    modules, (summary,) = consistent_modules()
    store = _store(tmp_path)
    store.write(Language.PYTHON, modules, summary)

    store.write(Language.PYTHON, modules[:1], module_summary(module_count=1, production_files=3))

    data = json.loads(_path(tmp_path).read_text(encoding="utf-8"))
    assert [m["modulo"] for m in data["modulos"]] == ["core"]
    assert sorted(path.name for path in _path(tmp_path).parent.iterdir()) == ["modules.json"]


def test_repositories_do_not_share_a_file(tmp_path: Path) -> None:
    modules, (summary,) = consistent_modules("a/a")
    other_modules, (other_summary,) = consistent_modules("b/b")
    store = _store(tmp_path)

    store.write(Language.PYTHON, modules, summary)
    store.write(Language.PYTHON, other_modules, other_summary)

    assert _path(tmp_path, "a__a").exists()
    assert _path(tmp_path, "b__b").exists()
