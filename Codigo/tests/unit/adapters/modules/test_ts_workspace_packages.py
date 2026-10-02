import json
import re
from pathlib import Path

import pytest

from revarq.adapters.modules.ts_workspace_packages import WorkspacePackage, workspace_packages
from revarq.domain.errors import PermanentError


def _write(root: Path, relative: str, content: str) -> str:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return relative


def _package_json(root: Path, directory: str, **fields: object) -> str:
    return _write(root, f"{directory}/package.json", json.dumps(fields))


def _paths(packages: tuple[WorkspacePackage, ...]) -> list[str]:
    return [package.path for package in packages]


def test_npm_workspaces_list(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["packages/*"]})),
        _package_json(tmp_path, "packages/b", name="@x/b"),
        _package_json(tmp_path, "packages/a", name="@x/a"),
        _package_json(tmp_path, "tools/c", name="c"),
    ]

    packages = workspace_packages(tmp_path, files)

    assert packages == (
        WorkspacePackage("@x/a", "packages/a", None),
        WorkspacePackage("@x/b", "packages/b", None),
    )


def test_yarn_workspaces_object(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": {"packages": ["libs/*"]}})),
        _package_json(tmp_path, "libs/a", name="a"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["libs/a"]


def test_workspaces_object_without_packages_has_no_workspace(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": {"nohoist": ["x"]}})),
        _package_json(tmp_path, "libs/a"),
    ]

    assert workspace_packages(tmp_path, files) == ()


def test_pnpm_workspace_with_quotes_and_comments(tmp_path: Path) -> None:
    yaml = (
        "# workspace\n"
        "packages:\n"
        "  # apps\n"
        "  - 'apps/*'\n"
        '  - "libs/*"  # libs\n'
        "  - tools/*\n"
        "\n"
        "catalog:\n"
        "  - ignored/*\n"
    )
    files = [
        _write(tmp_path, "pnpm-workspace.yaml", yaml),
        _package_json(tmp_path, "apps/web"),
        _package_json(tmp_path, "libs/ui"),
        _package_json(tmp_path, "tools/cli"),
        _package_json(tmp_path, "ignored/x"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["apps/web", "libs/ui", "tools/cli"]


def test_pnpm_items_at_key_indentation(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "pnpm-workspace.yaml", "packages:\n- a\n- b\n"),
        _package_json(tmp_path, "a"),
        _package_json(tmp_path, "b"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["a", "b"]


def test_pnpm_without_packages_key_has_no_workspace(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "pnpm-workspace.yaml", "onlyBuiltDependencies:\n  - esbuild\n"),
        _package_json(tmp_path, "a"),
    ]

    assert workspace_packages(tmp_path, files) == ()


@pytest.mark.parametrize(
    "yaml",
    [
        "packages:\n  - 'a\n",
        "packages:\n  - 'a' junk\n",
        "packages:\n  -\n",
        "packages:\n  - # only a comment\n",
    ],
)
def test_pnpm_unsupported_syntax_is_rejected(tmp_path: Path, yaml: str) -> None:
    files = [_write(tmp_path, "pnpm-workspace.yaml", yaml)]

    with pytest.raises(PermanentError, match=r"pnpm-workspace\.yaml"):
        workspace_packages(tmp_path, files)


def test_lerna_packages(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "lerna.json", json.dumps({"packages": ["modules/*"]})),
        _package_json(tmp_path, "modules/a", name="a"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["modules/a"]


def test_patterns_from_all_sources_are_united(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["a/*"]})),
        _write(tmp_path, "pnpm-workspace.yaml", "packages:\n  - b/*\n"),
        _write(tmp_path, "lerna.json", json.dumps({"packages": ["c/*", "a/*"]})),
        _package_json(tmp_path, "a/1"),
        _package_json(tmp_path, "b/2"),
        _package_json(tmp_path, "c/3"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["a/1", "b/2", "c/3"]


def test_negation_excludes_matches(tmp_path: Path) -> None:
    patterns = ["packages/*", "!packages/legacy", "!**/fixtures"]
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": patterns})),
        _package_json(tmp_path, "packages/a"),
        _package_json(tmp_path, "packages/legacy"),
        _package_json(tmp_path, "packages/fixtures"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["packages/a"]


def test_double_star_matches_zero_or_more_segments(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["packages/**"]})),
        _package_json(tmp_path, "packages"),
        _package_json(tmp_path, "packages/a"),
        _package_json(tmp_path, "packages/a/b/c"),
        _package_json(tmp_path, "other/d"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == [
        "packages",
        "packages/a",
        "packages/a/b/c",
    ]


def test_leading_double_star_and_segment_wildcards(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["**/pkg-?", "./x*/ui/"]})),
        _package_json(tmp_path, "pkg-a"),
        _package_json(tmp_path, "deep/er/pkg-b"),
        _package_json(tmp_path, "pkg-long"),
        _package_json(tmp_path, "xy/ui"),
        _package_json(tmp_path, "xy/ui/inner"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["deep/er/pkg-b", "pkg-a", "xy/ui"]


def test_star_does_not_cross_directories(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["packages/*"]})),
        _package_json(tmp_path, "packages/a/nested"),
    ]

    assert workspace_packages(tmp_path, files) == ()


def test_only_tracked_package_json_files_count(tmp_path: Path) -> None:
    files = [_write(tmp_path, "package.json", json.dumps({"workspaces": ["packages/*"]}))]
    _package_json(tmp_path, "packages/untracked")

    assert workspace_packages(tmp_path, files) == ()


def test_root_package_is_not_a_workspace_package(tmp_path: Path) -> None:
    files = [_write(tmp_path, "package.json", json.dumps({"workspaces": ["*", "."]}))]

    assert workspace_packages(tmp_path, files) == ()


def test_entry_from_types(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _package_json(tmp_path, "p/a", types="./dist/index.d.ts"),
        "p/a/src/index.ts",
    ]

    (package,) = workspace_packages(tmp_path, files)

    assert package.entry == "p/a/src/index.ts"


def test_entry_from_main_maps_dist_js_to_src_tsx(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _package_json(tmp_path, "p/a", main="lib/main.js"),
        "p/a/src/main.tsx",
    ]

    (package,) = workspace_packages(tmp_path, files)

    assert package.entry == "p/a/src/main.tsx"


def test_entry_field_order_is_source_types_typings_main(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _package_json(
            tmp_path,
            "p/a",
            main="main.js",
            typings="typings.d.ts",
            types="types.d.ts",
            source="s.ts",
        ),
        "p/a/main.ts",
        "p/a/typings.ts",
        "p/a/types.ts",
    ]

    (package,) = workspace_packages(tmp_path, files)

    assert package.entry == "p/a/types.ts"


def test_entry_uses_source_field_as_is(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _package_json(tmp_path, "p/a", source="lib/entry.ts", main="x.js"),
        "p/a/lib/entry.ts",
        "p/a/x.ts",
    ]

    (package,) = workspace_packages(tmp_path, files)

    assert package.entry == "p/a/lib/entry.ts"


def test_entry_falls_back_to_the_unmapped_path(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _package_json(tmp_path, "p/a", main="dist/index.js"),
        "p/a/dist/index.ts",
    ]

    (package,) = workspace_packages(tmp_path, files)

    assert package.entry == "p/a/dist/index.ts"


def _single_entry(tmp_path: Path, tracked: list[str], **fields: object) -> str | None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _package_json(tmp_path, "p/a", **fields),
        *(f"p/a/{path}" for path in tracked),
    ]
    (package,) = workspace_packages(tmp_path, files)
    return package.entry


def test_entry_never_picks_a_declaration_or_build_artifact_over_a_source(tmp_path: Path) -> None:
    entry = _single_entry(
        tmp_path,
        ["index.d.ts", "index.js", "src/index.ts"],
        types="index.d.ts",
        main="index.js",
    )

    assert entry == "p/a/src/index.ts"


def test_entry_ignores_build_directory_artifacts(tmp_path: Path) -> None:
    assert _single_entry(tmp_path, ["build/index.js"], main="build/index.js") is None


def test_entry_ignores_a_raw_declaration_file(tmp_path: Path) -> None:
    assert _single_entry(tmp_path, ["types/x.d.ts"], types="types/x.d.ts") is None


@pytest.mark.parametrize("raw", ["bin/cli.ts", "bin/cli.tsx", "bin/cli.mts", "bin/cli.cts"])
def test_entry_accepts_a_raw_typescript_path_as_a_last_resort(tmp_path: Path, raw: str) -> None:
    assert _single_entry(tmp_path, [raw], main=raw) == f"p/a/{raw}"


def test_entry_fallbacks_come_before_a_raw_declared_path(tmp_path: Path) -> None:
    entry = _single_entry(tmp_path, ["bin/cli.cts", "src/index.ts"], main="bin/cli.cts")

    assert entry == "p/a/src/index.ts"


def test_entry_fallback_accepts_src_index_mts(tmp_path: Path) -> None:
    assert _single_entry(tmp_path, ["src/index.mts"]) == "p/a/src/index.mts"


def test_entry_fallback_order_puts_mts_after_tsx(tmp_path: Path) -> None:
    entry = _single_entry(tmp_path, ["index.ts", "src/index.mts", "src/index.tsx"])

    assert entry == "p/a/src/index.tsx"


def test_entry_path_starting_with_dots_in_a_name_is_not_an_escape(tmp_path: Path) -> None:
    entry = _single_entry(tmp_path, ["..foo/index.ts"], main="..foo/index.js")

    assert entry == "p/a/..foo/index.ts"


def test_entry_from_exports_string(tmp_path: Path) -> None:
    entry = _single_entry(tmp_path, ["src/a.ts"], exports="./dist/a.js")

    assert entry == "p/a/src/a.ts"


def test_entry_from_exports_dot_string(tmp_path: Path) -> None:
    entry = _single_entry(tmp_path, ["src/a.ts"], exports={".": "./dist/a.js"})

    assert entry == "p/a/src/a.ts"


def test_entry_from_exports_dot_conditions(tmp_path: Path) -> None:
    entry = _single_entry(tmp_path, ["src/a.ts"], exports={".": {"import": "./dist/a.js"}})

    assert entry == "p/a/src/a.ts"


def test_entry_from_exports_conditions_in_order(tmp_path: Path) -> None:
    exports = {"default": "./d.js", "import": "./i.js", "types": "./t.d.ts"}

    assert _single_entry(tmp_path, ["d.ts", "i.ts", "t.ts"], exports=exports) == "p/a/t.ts"
    assert _single_entry(tmp_path, ["d.ts", "i.ts"], exports=exports) == "p/a/i.ts"
    assert _single_entry(tmp_path, ["d.ts"], exports=exports) == "p/a/d.ts"


def test_entry_from_exports_nested_one_level(tmp_path: Path) -> None:
    exports = {"import": {"types": "./n.d.ts"}}

    assert _single_entry(tmp_path, ["n.ts"], exports=exports) == "p/a/n.ts"


def test_entry_from_exports_nested_two_levels_is_not_followed(tmp_path: Path) -> None:
    exports = {"import": {"node": {"default": "./deep.js"}}}

    assert _single_entry(tmp_path, ["deep.ts"], exports=exports) is None


def test_entry_exports_subpaths_without_a_root_entry_are_not_followed(tmp_path: Path) -> None:
    assert _single_entry(tmp_path, ["f.ts"], exports={"./feature": "./f.js"}) is None


def test_entry_exports_come_before_source_types_and_main(tmp_path: Path) -> None:
    entry = _single_entry(tmp_path, ["a.ts", "b.ts"], exports="./a.js", source="b.ts")

    assert entry == "p/a/a.ts"


def test_entry_exports_of_unsupported_shape_fall_through(tmp_path: Path) -> None:
    entry = _single_entry(tmp_path, ["src/index.ts"], exports=["./x.js"])

    assert entry == "p/a/src/index.ts"


def test_lerna_without_packages_defaults_to_packages_star(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "lerna.json", "{}"),
        _package_json(tmp_path, "packages/a"),
        _package_json(tmp_path, "other/b"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["packages/a"]


def test_lerna_default_does_not_apply_when_other_sources_declare_patterns(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["x/*"]})),
        _write(tmp_path, "lerna.json", "{}"),
        _package_json(tmp_path, "packages/a"),
        _package_json(tmp_path, "x/b"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["x/b"]


def test_lerna_default_does_not_apply_when_pnpm_declares_patterns(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "pnpm-workspace.yaml", "packages:\n  - x/*\n"),
        _write(tmp_path, "lerna.json", "{}"),
        _package_json(tmp_path, "packages/a"),
        _package_json(tmp_path, "x/b"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["x/b"]


def test_lerna_default_does_not_apply_when_packages_is_declared_empty(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "lerna.json", json.dumps({"packages": []})),
        _package_json(tmp_path, "packages/a"),
    ]

    assert workspace_packages(tmp_path, files) == ()


def test_node_modules_directories_are_always_excluded(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["**"]})),
        _package_json(tmp_path, "a"),
        _package_json(tmp_path, "node_modules/dep"),
        _package_json(tmp_path, "a/node_modules/dep"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["a"]


def test_dot_segments_need_a_dot_in_the_pattern(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["**", "*/*"]})),
        _package_json(tmp_path, "a"),
        _package_json(tmp_path, ".hidden"),
        _package_json(tmp_path, ".hidden/x"),
        _package_json(tmp_path, "a/.cache/y"),
        _package_json(tmp_path, "b/.cache"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["a"]


def test_dot_segments_match_when_the_pattern_segment_starts_with_a_dot(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": [".tools/*", "x/.*"]})),
        _package_json(tmp_path, ".tools/a"),
        _package_json(tmp_path, "x/.b"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == [".tools/a", "x/.b"]


@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        ("{apps,libs}/*", ["apps/a", "libs/l"]),
        ("pkg-{a,b}", ["pkg-a", "pkg-b"]),
        ("{apps,libs}/{a,l}", ["apps/a", "libs/l"]),
        ("{apps}/*", ["apps/a"]),
    ],
)
def test_simple_brace_groups_are_expanded(
    tmp_path: Path, pattern: str, expected: list[str]
) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": [pattern]})),
        _package_json(tmp_path, "apps/a"),
        _package_json(tmp_path, "libs/l"),
        _package_json(tmp_path, "pkg-a"),
        _package_json(tmp_path, "pkg-b"),
        _package_json(tmp_path, "pkg-c"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == expected


def test_brace_groups_work_in_negations(tmp_path: Path) -> None:
    patterns = ["packages/*", "!packages/{b,c}"]
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": patterns})),
        _package_json(tmp_path, "packages/a"),
        _package_json(tmp_path, "packages/b"),
        _package_json(tmp_path, "packages/c"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["packages/a"]


@pytest.mark.parametrize("pattern", ["{a,{b,c}}", "{a,b", "a}", "a/{b,c}}", "}{"])
def test_nested_or_malformed_braces_are_rejected_naming_the_file(
    tmp_path: Path, pattern: str
) -> None:
    sources = {
        "package.json": json.dumps({"workspaces": [pattern]}),
        "lerna.json": json.dumps({"packages": [pattern]}),
        "pnpm-workspace.yaml": f"packages:\n  - '{pattern}'\n",
    }
    for relative, content in sources.items():
        files = [_write(tmp_path, relative, content)]

        with pytest.raises(PermanentError, match=re.escape(relative)):
            workspace_packages(tmp_path, files)


@pytest.mark.parametrize(
    "yaml",
    [
        "packages: ['a/*', \"b\", c]\n",
        "packages: [ 'a/*' , \"b\" , c , ]  # comment\n",
        "packages:   ['a/*', \"b\", c]\n",
    ],
)
def test_pnpm_flow_sequence(tmp_path: Path, yaml: str) -> None:
    files = [
        _write(tmp_path, "pnpm-workspace.yaml", yaml),
        _package_json(tmp_path, "a/x"),
        _package_json(tmp_path, "b"),
        _package_json(tmp_path, "c"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["a/x", "b", "c"]


def test_pnpm_flow_sequence_with_comma_inside_quotes(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "pnpm-workspace.yaml", "packages: ['a,b', c]\n"),
        _package_json(tmp_path, "a,b"),
        _package_json(tmp_path, "c"),
    ]

    assert _paths(workspace_packages(tmp_path, files)) == ["a,b", "c"]


def test_pnpm_empty_flow_sequence_has_no_workspace(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "pnpm-workspace.yaml", "packages: []\n"),
        _package_json(tmp_path, "a"),
    ]

    assert workspace_packages(tmp_path, files) == ()


@pytest.mark.parametrize("yaml", ["packages: [a\n", "packages: a\n", "packages: ['a' x]\n"])
def test_pnpm_malformed_flow_sequence_is_rejected(tmp_path: Path, yaml: str) -> None:
    files = [_write(tmp_path, "pnpm-workspace.yaml", yaml)]

    with pytest.raises(PermanentError, match=r"pnpm-workspace\.yaml"):
        workspace_packages(tmp_path, files)


@pytest.mark.parametrize("yaml", ["packages: [a,,b]\n", "packages: [,]\n", "packages: ['a'] x\n"])
def test_pnpm_flow_sequence_with_empty_items_or_junk_is_rejected(tmp_path: Path, yaml: str) -> None:
    files = [_write(tmp_path, "pnpm-workspace.yaml", yaml)]

    with pytest.raises(PermanentError, match=r"pnpm-workspace\.yaml"):
        workspace_packages(tmp_path, files)


@pytest.mark.parametrize("fallback", ["src/index.ts", "src/index.tsx", "index.ts"])
def test_entry_fallbacks(tmp_path: Path, fallback: str) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _package_json(tmp_path, "p/a", main="missing.js"),
        f"p/a/{fallback}",
    ]

    (package,) = workspace_packages(tmp_path, files)

    assert package.entry == f"p/a/{fallback}"


def test_entry_fallback_order(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _package_json(tmp_path, "p/a"),
        "p/a/index.ts",
        "p/a/src/index.tsx",
        "p/a/src/index.ts",
    ]

    (package,) = workspace_packages(tmp_path, files)

    assert package.entry == "p/a/src/index.ts"


def test_entry_is_none_when_nothing_exists(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _package_json(tmp_path, "p/a", main="x.js"),
    ]

    (package,) = workspace_packages(tmp_path, files)

    assert package == WorkspacePackage(None, "p/a", None)


def test_entry_cannot_escape_the_package(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _package_json(tmp_path, "p/a", main="../b/index.js"),
        "p/b/index.ts",
    ]

    (package,) = workspace_packages(tmp_path, files)

    assert package.entry is None


def test_no_workspace_returns_empty(tmp_path: Path) -> None:
    files = [_write(tmp_path, "package.json", "{}"), _package_json(tmp_path, "a")]

    assert workspace_packages(tmp_path, files) == ()


def test_no_files_returns_empty(tmp_path: Path) -> None:
    assert workspace_packages(tmp_path, []) == ()


@pytest.mark.parametrize(
    ("relative", "content"),
    [
        ("package.json", "{not json"),
        ("lerna.json", "{not json"),
        ("package.json", "[]"),
        ("package.json", json.dumps({"workspaces": "packages/*"})),
        ("package.json", json.dumps({"workspaces": [1]})),
        ("package.json", json.dumps({"workspaces": {"packages": "a"}})),
        ("lerna.json", json.dumps({"packages": ["a", 2]})),
        ("lerna.json", json.dumps({"packages": "a"})),
    ],
)
def test_invalid_workspace_declarations_are_rejected(
    tmp_path: Path, relative: str, content: str
) -> None:
    files = [_write(tmp_path, relative, content)]

    with pytest.raises(PermanentError, match=relative):
        workspace_packages(tmp_path, files)


@pytest.mark.parametrize(
    "fields",
    [{"name": 3}, {"main": 3}, {"types": ["a"]}, {"typings": None}],
)
def test_package_with_wrongly_typed_fields_is_rejected(
    tmp_path: Path, fields: dict[str, object]
) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _package_json(tmp_path, "p/a", **fields),
    ]

    with pytest.raises(PermanentError, match=r"p/a/package\.json"):
        workspace_packages(tmp_path, files)


def test_malformed_member_package_json_names_the_file(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _write(tmp_path, "p/a/package.json", "{oops"),
    ]

    with pytest.raises(PermanentError, match=r"p/a/package\.json"):
        workspace_packages(tmp_path, files)


def test_member_package_json_that_is_not_an_object_is_rejected(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, "package.json", json.dumps({"workspaces": ["p/*"]})),
        _write(tmp_path, "p/a/package.json", "[]"),
    ]

    with pytest.raises(PermanentError, match=r"p/a/package\.json"):
        workspace_packages(tmp_path, files)


def test_tracked_file_missing_on_disk_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(PermanentError, match=r"package\.json"):
        workspace_packages(tmp_path, ["package.json"])


def test_undecodable_file_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_bytes(b"\xff\xfe")

    with pytest.raises(PermanentError, match=r"package\.json"):
        workspace_packages(tmp_path, ["package.json"])
