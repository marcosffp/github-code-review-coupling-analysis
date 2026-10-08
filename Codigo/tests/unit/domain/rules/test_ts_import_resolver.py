import json
from collections.abc import Mapping

import pytest

from revarq.domain.models.import_edges import OutEdges, Unresolved, UnresolvedKind
from revarq.domain.rules.ts_import_resolver import TsImportResolver, config_paths


def _resolver(
    files: tuple[str, ...], configs: Mapping[str, object] | None = None
) -> TsImportResolver:
    texts = {
        path: content if isinstance(content, str) else json.dumps(content)
        for path, content in (configs or {}).items()
    }
    return TsImportResolver(files, texts)


def _one(resolver: TsImportResolver, source: str, specifier: str) -> OutEdges:
    return resolver.resolve_all(source, [specifier])


# --- relativos -------------------------------------------------------------


def test_relative_import_with_omitted_extension() -> None:
    resolver = _resolver(("src/a.ts", "src/b.ts"))

    assert _one(resolver, "src/a.ts", "./b").targets == ("src/b.ts",)


def test_relative_import_prefers_ts_then_tsx_then_js() -> None:
    resolver = _resolver(("src/a.ts", "src/b.js", "src/b.tsx", "src/b.ts"))

    assert _one(resolver, "src/a.ts", "./b").targets == ("src/b.ts",)


def test_relative_import_of_a_directory_uses_index() -> None:
    resolver = _resolver(("src/a.ts", "src/lib/index.ts", "src/ui/index.tsx"))

    assert _one(resolver, "src/a.ts", "./lib").targets == ("src/lib/index.ts",)
    assert _one(resolver, "src/a.ts", "./ui/").targets == ("src/ui/index.tsx",)


def test_relative_dot_and_dotdot_resolve_to_index_of_the_directory() -> None:
    resolver = _resolver(("src/index.ts", "src/lib/x.ts", "src/lib/index.ts", "index.ts"))

    assert _one(resolver, "src/lib/x.ts", ".").targets == ("src/lib/index.ts",)
    assert _one(resolver, "src/lib/x.ts", "..").targets == ("src/index.ts",)
    assert _one(resolver, "src/lib/x.ts", "../..").targets == ("index.ts",)


def test_esm_style_js_extension_maps_to_the_typescript_source() -> None:
    resolver = _resolver(("src/a.ts", "src/b.ts", "src/c.mts", "src/d.tsx"))

    assert _one(resolver, "src/a.ts", "./b.js").targets == ("src/b.ts",)
    assert _one(resolver, "src/a.ts", "./c.mjs").targets == ("src/c.mts",)
    assert _one(resolver, "src/a.ts", "./d.jsx").targets == ("src/d.tsx",)


def test_explicit_js_file_that_exists_is_used() -> None:
    resolver = _resolver(("src/a.js", "src/b.js"))

    assert _one(resolver, "src/a.js", "./b.js").targets == ("src/b.js",)


def test_file_with_a_dot_in_its_name_gets_an_extension_appended() -> None:
    resolver = _resolver(("src/a.ts", "src/foo.config.ts"))

    assert _one(resolver, "src/a.ts", "./foo.config").targets == ("src/foo.config.ts",)


def test_non_code_assets_are_neither_edges_nor_unresolved() -> None:
    resolver = _resolver(("src/a.ts", "src/data.json", "src/style.css"))

    result = resolver.resolve_all("src/a.ts", ["./data.json", "./style.css?inline"])

    assert result.targets == ()
    assert result.unresolved == ()


def test_missing_relative_target_is_unresolved_external() -> None:
    resolver = _resolver(("src/a.ts",))

    assert _one(resolver, "src/a.ts", "./gone").unresolved == (
        Unresolved(UnresolvedKind.EXTERNAL, "./gone"),
    )


def test_relative_import_that_leaves_the_repository_is_unresolved() -> None:
    resolver = _resolver(("a.ts",))

    assert _one(resolver, "a.ts", "../outside").unresolved == (
        Unresolved(UnresolvedKind.EXTERNAL, "../outside"),
    )


def test_node_builtins_and_url_schemes_are_ignored() -> None:
    resolver = _resolver(("a.ts",))

    result = resolver.resolve_all("a.ts", ["node:fs", "fs", "path", "fs/promises", "data:x"])

    assert result == OutEdges("a.ts", (), ())


def test_npm_packages_are_unresolved_external() -> None:
    resolver = _resolver(("a.ts",))

    result = resolver.resolve_all("a.ts", ["react", "@scope/pkg/deep"])

    assert result.unresolved == (
        Unresolved(UnresolvedKind.EXTERNAL, "@scope/pkg/deep"),
        Unresolved(UnresolvedKind.EXTERNAL, "react"),
    )


# --- tsconfig --------------------------------------------------------------


def test_paths_with_wildcard_relative_to_the_tsconfig_without_base_url() -> None:
    resolver = _resolver(
        ("tsconfig.json", "src/a.ts", "src/lib/x.ts"),
        {"tsconfig.json": {"compilerOptions": {"paths": {"@lib/*": ["./src/lib/*"]}}}},
    )

    assert _one(resolver, "src/a.ts", "@lib/x").targets == ("src/lib/x.ts",)


def test_paths_are_relative_to_base_url_when_present() -> None:
    resolver = _resolver(
        ("tsconfig.json", "src/a.ts", "src/lib/x.ts"),
        {"tsconfig.json": {"compilerOptions": {"baseUrl": "src", "paths": {"@lib/*": ["lib/*"]}}}},
    )

    assert _one(resolver, "src/a.ts", "@lib/x").targets == ("src/lib/x.ts",)


def test_exact_paths_pattern_and_the_longest_prefix_wins() -> None:
    resolver = _resolver(
        ("tsconfig.json", "a.ts", "one.ts", "deep/two.ts", "gen/x.ts"),
        {
            "tsconfig.json": {
                "compilerOptions": {
                    "paths": {"@": ["./one.ts"], "@/*": ["./gen/*"], "@/deep/*": ["./deep/*"]}
                }
            }
        },
    )

    assert _one(resolver, "a.ts", "@").targets == ("one.ts",)
    assert _one(resolver, "a.ts", "@/deep/two").targets == ("deep/two.ts",)
    assert _one(resolver, "a.ts", "@/x").targets == ("gen/x.ts",)


def test_paths_try_each_substitution_in_order() -> None:
    resolver = _resolver(
        ("tsconfig.json", "a.ts", "second/x.ts"),
        {"tsconfig.json": {"compilerOptions": {"paths": {"~/*": ["first/*", "second/*"]}}}},
    )

    assert _one(resolver, "a.ts", "~/x").targets == ("second/x.ts",)


def test_base_url_alone_resolves_non_relative_specifiers() -> None:
    resolver = _resolver(
        ("tsconfig.json", "src/a.ts", "src/utils/index.ts"),
        {"tsconfig.json": {"compilerOptions": {"baseUrl": "src"}}},
    )

    assert _one(resolver, "src/a.ts", "utils").targets == ("src/utils/index.ts",)


def test_the_nearest_tsconfig_of_each_file_wins() -> None:
    resolver = _resolver(
        ("tsconfig.json", "pkg/tsconfig.json", "a.ts", "pkg/b.ts", "x/t.ts", "pkg/y/t.ts"),
        {
            "tsconfig.json": {"compilerOptions": {"paths": {"@t": ["./x/t.ts"]}}},
            "pkg/tsconfig.json": {"compilerOptions": {"paths": {"@t": ["./y/t.ts"]}}},
        },
    )

    assert _one(resolver, "a.ts", "@t").targets == ("x/t.ts",)
    assert _one(resolver, "pkg/b.ts", "@t").targets == ("pkg/y/t.ts",)


def test_extends_is_followed_and_paths_resolve_from_the_declaring_config() -> None:
    resolver = _resolver(
        (
            "tsconfig.base.json",
            "packages/app/tsconfig.json",
            "packages/app/src/a.ts",
            "libs/core/index.ts",
        ),
        {
            "tsconfig.base.json": {
                "compilerOptions": {"baseUrl": ".", "paths": {"@core": ["libs/core/index.ts"]}}
            },
            "packages/app/tsconfig.json": {"extends": "../../tsconfig.base.json"},
        },
    )

    assert _one(resolver, "packages/app/src/a.ts", "@core").targets == ("libs/core/index.ts",)


def test_extends_without_the_json_suffix_and_array_form() -> None:
    resolver = _resolver(
        ("base.json", "tsconfig.json", "a.ts", "m.ts"),
        {
            "base.json": {"compilerOptions": {"paths": {"@m": ["./m.ts"]}}},
            "tsconfig.json": {"extends": ["./base"]},
        },
    )

    assert _one(resolver, "a.ts", "@m").targets == ("m.ts",)


def test_a_child_paths_replaces_the_parents_paths() -> None:
    resolver = _resolver(
        ("base.json", "tsconfig.json", "a.ts", "m.ts", "n.ts"),
        {
            "base.json": {"compilerOptions": {"paths": {"@m": ["./m.ts"]}}},
            "tsconfig.json": {
                "extends": "./base.json",
                "compilerOptions": {"paths": {"@n": ["./n.ts"]}},
            },
        },
    )

    result = resolver.resolve_all("a.ts", ["@m", "@n"])

    assert result.targets == ("n.ts",)
    assert result.unresolved == (Unresolved(UnresolvedKind.EXTERNAL, "@m"),)


def test_extends_cycles_and_missing_parents_do_not_raise() -> None:
    resolver = _resolver(
        ("tsconfig.json", "other.json", "a.ts", "m.ts"),
        {
            "tsconfig.json": {
                "extends": "./other.json",
                "compilerOptions": {"paths": {"@m": ["m.ts"]}},
            },
            "other.json": {
                "extends": ["./tsconfig.json", "./missing.json", "@tsconfig/node/tsconfig.json"]
            },
        },
    )

    assert _one(resolver, "a.ts", "@m").targets == ("m.ts",)


def test_tsconfig_accepts_comments_trailing_commas_and_bom() -> None:
    text = (
        '﻿{\n  // comment\n  "compilerOptions": {\n    /* block */\n'
        '    "paths": {"@m": ["./m.ts",],},\n  },\n}\n'
    )
    resolver = _resolver(("tsconfig.json", "a.ts", "m.ts"), {"tsconfig.json": text})

    assert _one(resolver, "a.ts", "@m").targets == ("m.ts",)


def test_invalid_tsconfig_is_ignored_without_raising() -> None:
    resolver = _resolver(("tsconfig.json", "a.ts"), {"tsconfig.json": "{ not json"})

    assert _one(resolver, "a.ts", "@m").unresolved == (Unresolved(UnresolvedKind.EXTERNAL, "@m"),)


def test_jsconfig_is_used_when_there_is_no_tsconfig() -> None:
    resolver = _resolver(
        ("jsconfig.json", "a.js", "m.js"),
        {"jsconfig.json": {"compilerOptions": {"paths": {"@m": ["./m.js"]}}}},
    )

    assert _one(resolver, "a.js", "@m").targets == ("m.js",)


def test_alias_that_matches_paths_but_has_no_file_is_unresolved_alias() -> None:
    resolver = _resolver(
        ("tsconfig.json", "a.ts"),
        {"tsconfig.json": {"compilerOptions": {"paths": {"@lib/*": ["./lib/*"]}}}},
    )

    assert _one(resolver, "a.ts", "@lib/gone").unresolved == (
        Unresolved(UnresolvedKind.ALIAS, "@lib/gone"),
    )


@pytest.mark.parametrize("specifier", ["@/x", "~/x", "~", "#internal"])
def test_alias_shaped_specifiers_without_a_mapping_are_unresolved_alias(specifier: str) -> None:
    resolver = _resolver(("a.ts",))

    assert _one(resolver, "a.ts", specifier).unresolved == (
        Unresolved(UnresolvedKind.ALIAS, specifier),
    )


# --- workspace -------------------------------------------------------------

_WORKSPACE_FILES = (
    "package.json",
    "packages/ui/package.json",
    "packages/ui/src/index.ts",
    "packages/ui/src/button.tsx",
    "packages/ui/src/util/index.ts",
    "packages/core/package.json",
    "packages/core/lib.ts",
    "packages/app/package.json",
    "packages/app/src/main.ts",
)

_WORKSPACE_CONFIGS: dict[str, object] = {
    "package.json": {"name": "root", "workspaces": ["packages/*"]},
    "packages/ui/package.json": {"name": "@acme/ui", "main": "dist/index.js"},
    "packages/core/package.json": {"name": "@acme/core", "main": "lib.ts"},
    "packages/app/package.json": {"name": "@acme/app"},
}


def test_workspace_package_name_resolves_to_its_entry_without_node_modules() -> None:
    resolver = _resolver(_WORKSPACE_FILES, _WORKSPACE_CONFIGS)

    assert _one(resolver, "packages/app/src/main.ts", "@acme/ui").targets == (
        "packages/ui/src/index.ts",
    )
    assert _one(resolver, "packages/app/src/main.ts", "@acme/core").targets == (
        "packages/core/lib.ts",
    )


def test_workspace_subpath_resolves_inside_the_package() -> None:
    resolver = _resolver(_WORKSPACE_FILES, _WORKSPACE_CONFIGS)

    result = resolver.resolve_all(
        "packages/app/src/main.ts", ["@acme/ui/button", "@acme/ui/util", "@acme/ui/button.js"]
    )

    assert result.targets == ("packages/ui/src/button.tsx", "packages/ui/src/util/index.ts")


def test_workspace_package_without_a_file_is_unresolved_workspace() -> None:
    resolver = _resolver(_WORKSPACE_FILES, _WORKSPACE_CONFIGS)

    result = resolver.resolve_all("packages/ui/src/index.ts", ["@acme/app", "@acme/ui/gone"])

    assert result.unresolved == (
        Unresolved(UnresolvedKind.WORKSPACE, "@acme/app"),
        Unresolved(UnresolvedKind.WORKSPACE, "@acme/ui/gone"),
    )


def test_the_longest_package_name_wins() -> None:
    files = ("a/package.json", "a/index.ts", "b/package.json", "b/index.ts", "b/inner.ts", "x.ts")
    resolver = _resolver(
        files, {"a/package.json": {"name": "core"}, "b/package.json": {"name": "core/inner"}}
    )

    assert _one(resolver, "x.ts", "core/inner").targets == ("b/index.ts",)
    assert _one(resolver, "x.ts", "core").targets == ("a/index.ts",)


def test_workspace_exports_map_with_conditions_and_patterns() -> None:
    files = (
        "pkg/package.json",
        "pkg/src/index.ts",
        "pkg/src/feature.ts",
        "pkg/src/lib/a.ts",
        "pkg/src/lib/b.ts",
        "x.ts",
    )
    configs = {
        "pkg/package.json": {
            "name": "pkg",
            "exports": {
                ".": {"types": "./dist/index.d.ts", "import": "./dist/index.js"},
                "./feature": "./dist/feature.js",
                "./lib/*": {"default": "./dist/lib/*.js"},
            },
        }
    }
    resolver = _resolver(files, configs)

    result = resolver.resolve_all("x.ts", ["pkg", "pkg/feature", "pkg/lib/a", "pkg/lib/b"])

    assert result.targets == (
        "pkg/src/feature.ts",
        "pkg/src/index.ts",
        "pkg/src/lib/a.ts",
        "pkg/src/lib/b.ts",
    )


def test_exports_target_that_is_a_source_file_is_used_directly() -> None:
    files = ("pkg/package.json", "pkg/entry.ts", "x.ts")
    resolver = _resolver(
        files, {"pkg/package.json": {"name": "pkg", "exports": {".": "./entry.ts"}}}
    )

    assert _one(resolver, "x.ts", "pkg").targets == ("pkg/entry.ts",)


def test_the_root_manifest_is_not_a_workspace_package() -> None:
    resolver = _resolver(
        ("package.json", "index.ts", "src/a.ts"),
        {"package.json": {"name": "root", "main": "index.ts"}},
    )

    assert _one(resolver, "src/a.ts", "root").unresolved == (
        Unresolved(UnresolvedKind.EXTERNAL, "root"),
    )


def test_manifests_under_node_modules_are_not_workspace_packages() -> None:
    files = ("node_modules/dep/package.json", "node_modules/dep/index.ts", "a.ts")
    resolver = _resolver(files, {"node_modules/dep/package.json": {"name": "dep"}})

    assert _one(resolver, "a.ts", "dep").unresolved == (Unresolved(UnresolvedKind.EXTERNAL, "dep"),)


def test_invalid_manifests_are_ignored_without_raising() -> None:
    files = ("pkg/package.json", "other/package.json", "a.ts")
    resolver = _resolver(files, {"pkg/package.json": "{ broken", "other/package.json": [1]})

    assert _one(resolver, "a.ts", "pkg").unresolved == (Unresolved(UnresolvedKind.EXTERNAL, "pkg"),)


# --- package.json imports (#alias) ----------------------------------------


def test_hash_imports_map_to_files_of_the_nearest_package() -> None:
    files = (
        "pkg/package.json",
        "pkg/src/a.ts",
        "pkg/src/internal/x.ts",
        "pkg/src/utils/y.ts",
        "pkg/src/utils/z.ts",
    )
    configs = {
        "pkg/package.json": {
            "name": "pkg",
            "imports": {
                "#internal": "./src/internal/x.js",
                "#utils/*": {"types": "./src/utils/*.ts", "default": "./dist/utils/*.js"},
            },
        }
    }
    resolver = _resolver(files, configs)

    result = resolver.resolve_all("pkg/src/a.ts", ["#internal", "#utils/y", "#utils/z"])

    assert result.targets == (
        "pkg/src/internal/x.ts",
        "pkg/src/utils/y.ts",
        "pkg/src/utils/z.ts",
    )


def test_hash_import_not_declared_is_unresolved_alias() -> None:
    files = ("pkg/package.json", "pkg/a.ts")
    resolver = _resolver(files, {"pkg/package.json": {"name": "pkg", "imports": {"#x": "./x.ts"}}})

    assert _one(resolver, "pkg/a.ts", "#y").unresolved == (Unresolved(UnresolvedKind.ALIAS, "#y"),)
    assert _one(resolver, "pkg/a.ts", "#x").unresolved == (Unresolved(UnresolvedKind.ALIAS, "#x"),)


def test_hash_import_to_a_bare_package_target_is_resolved_as_a_specifier() -> None:
    files = ("package.json", "libs/p/package.json", "libs/p/index.ts", "a.ts")
    configs: dict[str, object] = {
        "package.json": {"imports": {"#p": "p"}},
        "libs/p/package.json": {"name": "p"},
    }
    resolver = _resolver(files, configs)

    assert _one(resolver, "a.ts", "#p").targets == ("libs/p/index.ts",)


def test_hash_import_conditions_array_picks_the_first_resolvable() -> None:
    files = ("package.json", "a.ts", "b.ts")
    configs = {"package.json": {"imports": {"#x": ["./missing.ts", "./b.ts"]}}}
    resolver = _resolver(files, configs)

    assert _one(resolver, "a.ts", "#x").targets == ("b.ts",)


# --- API -------------------------------------------------------------------


def test_resolve_all_dedupes_and_sorts_and_keeps_the_source() -> None:
    resolver = _resolver(("a.ts", "b.ts", "c.ts"))

    result = resolver.resolve_all("a.ts", ["./c", "./b", "./c", "./a"])

    assert result == OutEdges("a.ts", ("b.ts", "c.ts"), ())


def test_resolve_returns_target_unresolved_or_none() -> None:
    resolver = _resolver(("a.ts", "b.ts", "d.json"))

    assert resolver.resolve("a.ts", "./b") == "b.ts"
    assert resolver.resolve("a.ts", "./nope") == Unresolved(UnresolvedKind.EXTERNAL, "./nope")
    assert resolver.resolve("a.ts", "./d.json") is None
    assert resolver.resolve("a.ts", "fs") is None


def test_config_paths_selects_manifests_and_ts_configs() -> None:
    files = (
        "package.json",
        "a/package.json",
        "a/tsconfig.json",
        "tsconfig.base.json",
        "jsconfig.json",
        "src/x.ts",
        "tsconfig-notes.md",
        "node_modules/p/package.json",
        "data.json",
    )

    assert config_paths(files) == (
        "a/package.json",
        "a/tsconfig.json",
        "jsconfig.json",
        "package.json",
        "tsconfig.base.json",
    )
