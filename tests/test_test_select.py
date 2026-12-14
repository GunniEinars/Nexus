"""Targeted test selection (test_select.py): every rule and every refusal/edge case, on miniature repositories.

The selector is read-only and purely static; these tests build small repository layouts in ``tmp_path`` so no real
project file is read and nothing is executed. D26: the legitimate path (a targeted set that runs the right tests) is
tested beside each refusal (full suite on core/package/large changes) and the edge cases (comments, strings,
unparsable files, path normalization, deletions).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from test_select import SMOKE, select

SMOKE_LIST = list(SMOKE)


def write(repo: Path, rel: str, text: str = "") -> Path:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "mini"
    root.mkdir()
    return root


def assert_targeted(result: dict) -> None:
    assert result["full"] is False
    assert result["reason"].startswith("targeted tests:")
    assert result["vitest"] == sorted(set(result["vitest"]))
    assert result["pytest"] == sorted(set(result["pytest"]))
    for path in SMOKE_LIST:
        assert path in result["pytest"]


# --------------------------------------------------------------------------- shape and the smoke set


def test_no_changes_returns_only_the_smoke_set(repo):
    result = select(repo, [])
    assert result == {"pytest": sorted(SMOKE_LIST), "vitest": [], "full": False,
                      "reason": "targeted tests: no changed files; smoke set only"}


def test_result_has_exactly_the_contract_keys_and_types(repo):
    result = select(repo, ["docs/readme.md"])
    assert set(result) == {"pytest", "vitest", "full", "reason"}
    assert isinstance(result["pytest"], list) and all(isinstance(p, str) for p in result["pytest"])
    assert isinstance(result["vitest"], list) and all(isinstance(p, str) for p in result["vitest"])
    assert isinstance(result["full"], bool)
    assert isinstance(result["reason"], str) and result["reason"]


# --------------------------------------------------------------------------- changed python module


def test_python_module_pulls_every_test_that_imports_it(repo):
    write(repo, "src/command_center/alpha.py", "VALUE = 1\n")
    write(repo, "tests/test_alpha_import.py", "import alpha\n")
    write(repo, "tests/test_alpha_from.py", "from alpha import VALUE\n")
    write(repo, "tests/test_alpha_package.py", "from command_center import alpha\n")
    write(repo, "tests/test_alpha_package_alias.py", "from command_center import alpha as a\n")
    write(repo, "tests/test_alpha_dotted.py", "import command_center.alpha\n")
    write(repo, "tests/test_alpha_dotted_from.py", "from command_center.alpha import VALUE\n")
    write(repo, "tests/test_alpha_commented.py", "# import alpha\nVALUE = 2\n")
    write(repo, "tests/test_alpha_string.py", 'DOC = "import alpha"\n')
    write(repo, "tests/test_alphabeta.py", "import alphabeta\n")
    write(repo, "tests/test_unrelated.py", "import beta\n")

    result = select(repo, ["src/command_center/alpha.py"])
    assert_targeted(result)
    assert result["pytest"] == sorted({
        "tests/test_alpha_import.py", "tests/test_alpha_from.py", "tests/test_alpha_package.py",
        "tests/test_alpha_package_alias.py", "tests/test_alpha_dotted.py", "tests/test_alpha_dotted_from.py",
        *SMOKE_LIST,
    })


def test_named_test_file_is_added_even_without_an_import(repo):
    write(repo, "src/command_center/alpha.py", "VALUE = 1\n")
    write(repo, "tests/test_alpha.py", "import os\n")
    result = select(repo, ["src/command_center/alpha.py"])
    assert_targeted(result)
    assert "tests/test_alpha.py" in result["pytest"]


def test_named_test_file_is_optional(repo):
    write(repo, "src/command_center/alpha.py", "VALUE = 1\n")
    write(repo, "tests/test_alpha_importer.py", "import alpha\n")
    result = select(repo, ["src/command_center/alpha.py"])
    assert_targeted(result)
    assert "tests/test_alpha.py" not in result["pytest"]  # never named when it does not exist
    assert result["pytest"] == sorted({"tests/test_alpha_importer.py", *SMOKE_LIST})


def test_unparsable_test_still_contributes_its_import(repo):
    write(repo, "src/command_center/alpha.py", "VALUE = 1\n")
    write(repo, "tests/test_alpha_broken.py", "import alpha\nthis is not valid python\n")
    result = select(repo, ["src/command_center/alpha.py"])
    assert_targeted(result)
    assert "tests/test_alpha_broken.py" in result["pytest"]


def test_nested_python_module_is_not_matched_by_the_flat_rule(repo):
    write(repo, "src/command_center/sub/inner.py", "VALUE = 1\n")
    write(repo, "tests/test_inner_import.py", "from sub.inner import VALUE\n")
    result = select(repo, ["src/command_center/sub/inner.py"])
    assert_targeted(result)
    assert result["pytest"] == sorted(SMOKE_LIST)


# --------------------------------------------------------------------------- changed python test


def test_changed_test_file_is_selected(repo):
    write(repo, "tests/test_beta.py", "def test_beta():\n    assert True\n")
    write(repo, "tests/helper.py", "VALUE = 1\n")
    result = select(repo, ["tests/test_beta.py"])
    assert_targeted(result)
    assert "tests/test_beta.py" in result["pytest"]
    assert "tests/helper.py" not in result["pytest"]  # not a test_*.py file
    assert result["pytest"] == sorted({"tests/test_beta.py", *SMOKE_LIST})


def test_deleted_test_file_is_not_named(repo):
    result = select(repo, ["tests/test_gone.py"])
    assert_targeted(result)
    assert "tests/test_gone.py" not in result["pytest"]
    assert result["pytest"] == sorted(SMOKE_LIST)


# --------------------------------------------------------------------------- changed desktop source


def test_desktop_change_runs_the_directory_tests_and_importers(repo):
    write(repo, "apps/desktop/src/widgets/Card.tsx", "export const Card = () => null\n")
    write(repo, "apps/desktop/src/widgets/Card.test.tsx", "it('renders', () => {})\n")
    write(repo, "apps/desktop/src/widgets/Other.test.ts", "it('works', () => {})\n")
    write(repo, "apps/desktop/src/widgets/Card.stories.tsx", "export default {}\n")
    write(repo, "apps/desktop/src/widgets/Card.spec.tsx", "it('spec', () => {})\n")
    write(repo, "apps/desktop/src/widgets/sub/Deep.test.tsx",
          'import { Card } from "../Card";\nit("deep", () => {})\n')
    write(repo, "apps/desktop/src/pages/Page.test.tsx",
          'import { Card } from "../widgets/Card";\nit("page", () => {})\n')
    write(repo, "apps/desktop/src/pages/Alias.test.tsx",
          'import { Card } from "@/widgets/Card";\nit("alias", () => {})\n')
    write(repo, "apps/desktop/src/pages/Unrelated.test.tsx",
          'import { Other } from "../widgets/OtherThing";\nit("other", () => {})\n')
    write(repo, "apps/desktop/src/pages/helper.ts", 'import { Card } from "../widgets/Card";\n')

    result = select(repo, ["apps/desktop/src/widgets/Card.tsx"])
    assert_targeted(result)
    assert result["vitest"] == [
        "apps/desktop/src/pages/Alias.test.tsx",
        "apps/desktop/src/pages/Page.test.tsx",
        "apps/desktop/src/widgets/Card.test.tsx",
        "apps/desktop/src/widgets/Other.test.ts",
        "apps/desktop/src/widgets/sub/Deep.test.tsx",
    ]


def test_desktop_directory_import_resolves_index_file(repo):
    write(repo, "apps/desktop/src/widgets/index.ts", "export const Card = 1\n")
    write(repo, "apps/desktop/src/pages/Page.test.tsx",
          'import { Card } from "../widgets";\nit("page", () => {})\n')
    result = select(repo, ["apps/desktop/src/widgets/index.ts"])
    assert_targeted(result)
    assert result["vitest"] == ["apps/desktop/src/pages/Page.test.tsx"]


def test_changed_desktop_test_selects_itself(repo):
    write(repo, "apps/desktop/src/widgets/Card.test.tsx", "it('renders', () => {})\n")
    write(repo, "apps/desktop/src/widgets/Card.tsx", "export const Card = 1\n")
    result = select(repo, ["apps/desktop/src/widgets/Card.test.tsx"])
    assert_targeted(result)
    assert result["vitest"] == ["apps/desktop/src/widgets/Card.test.tsx"]


def test_spec_files_are_not_desktop_test_files(repo):
    write(repo, "apps/desktop/src/widgets/Card.ts", "export const Card = 1\n")
    write(repo, "apps/desktop/src/widgets/Card.spec.ts", "it('spec', () => {})\n")
    write(repo, "apps/desktop/src/widgets/Other.test.ts", "it('other', () => {})\n")
    write(repo, "apps/desktop/src/pages/Importer.spec.ts",
          'import { Card } from "../widgets/Card";\n')
    result = select(repo, ["apps/desktop/src/widgets/Card.ts"])
    assert_targeted(result)
    assert result["vitest"] == ["apps/desktop/src/widgets/Other.test.ts"]  # the directory neighbour only
    assert "apps/desktop/src/widgets/Card.spec.ts" not in result["vitest"]
    assert "apps/desktop/src/pages/Importer.spec.ts" not in result["vitest"]


def test_missing_desktop_file_does_not_crash(repo):
    result = select(repo, ["apps/desktop/src/gone/Removed.tsx"])
    assert result["full"] is True
    assert "a change could not be mapped to tests: apps/desktop/src/gone/Removed.tsx" in result["reason"]
    assert result["vitest"] == []
    assert result["pytest"] == sorted(SMOKE_LIST)


def test_desktop_import_forms_and_package_imports(repo):
    write(repo, "apps/desktop/src/lib/tool.ts", "export const tool = 1\n")
    write(repo, "apps/desktop/src/other/require.test.ts",
          'const { tool } = require("../lib/tool");\nit("require", () => {})\n')
    write(repo, "apps/desktop/src/other/side.test.ts", 'import "../lib/tool";\nit("side", () => {})\n')
    write(repo, "apps/desktop/src/other/reexport.test.ts",
          'export { tool } from "../lib/tool";\nit("reexport", () => {})\n')
    write(repo, "apps/desktop/src/other/package.test.ts",
          'import React from "react";\nimport { it } from "vitest";\nit("package", () => {})\n')

    result = select(repo, ["apps/desktop/src/lib/tool.ts"])
    assert_targeted(result)
    assert result["vitest"] == [
        "apps/desktop/src/other/reexport.test.ts",
        "apps/desktop/src/other/require.test.ts",
        "apps/desktop/src/other/side.test.ts",
    ]


# --------------------------------------------------------------------------- full-suite triggers


@pytest.mark.parametrize("rel", [
    "conftest.py",
    "tests/conftest.py",
    "src/command_center/orch.py",
    "src/command_center/api.py",
    "src/command_center/store.py",
    "src/command_center/commands.py",
    "src/command_center/dcc.py",
    "src/command_center/contracts.py",
    "apps/desktop/src/api/bridge.ts",
    "apps/desktop/src/App.tsx",
])
def test_core_file_asks_for_the_full_suite(repo, rel):
    result = select(repo, [rel])
    assert result["full"] is True
    assert result["reason"].startswith("full test suite:")
    assert rel in result["reason"]
    assert result["pytest"] == sorted(SMOKE_LIST)


@pytest.mark.parametrize("rel", [
    "package.json",
    "apps/desktop/package.json",
    "apps/desktop/package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "apps/desktop/src-tauri/Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "requirements.txt",
])
def test_package_and_lock_files_ask_for_the_full_suite(repo, rel):
    result = select(repo, [rel])
    assert result["full"] is True
    assert "package or lock file" in result["reason"]
    assert rel in result["reason"]


@pytest.mark.parametrize("rel", [
    "src/command_center/test_select.py",
    "src/command_center/targeted_gate.py",
    "src/command_center/review_guard.py",
    "tests/flaky_plugin.py",
    "tests/mutations.json",
    "runtime/snapshot/test_select.py",
])
def test_gate_file_asks_for_the_full_suite(repo, rel):
    result = select(repo, [rel])
    assert result["full"] is True
    assert result["reason"].startswith("full test suite:")
    assert f"the test selection or gate changed ({rel})" in result["reason"]
    assert result["pytest"] == sorted(SMOKE_LIST)
    assert result["vitest"] == []


@pytest.mark.parametrize("rel", [
    "apps/desktop/src-tauri/src/main.rs",
    "apps/desktop/src-tauri/build.rs",
    "apps/desktop/src-tauri/tauri.conf.json",
    "apps/desktop/src-tauri/capabilities/default.json",
    "apps/desktop/src-tauri/icons/icon.ico",
    "apps/desktop/src-tauri",
    "apps/desktop/src-tauri/",
])
def test_desktop_launcher_change_asks_for_the_full_suite(repo, rel):
    result = select(repo, [rel])
    assert result["full"] is True
    assert result["reason"].startswith("full test suite:")
    assert "the desktop launcher (Rust)" in result["reason"]
    assert "apps/desktop/src-tauri" in result["reason"]
    assert result["pytest"] == sorted(SMOKE_LIST)
    assert result["vitest"] == []


def test_full_suite_triggers_win_over_a_targeted_desktop_selection(repo):
    write(repo, "apps/desktop/src/widgets/Card.test.tsx", "it('renders', () => {})\n")
    result = select(repo, ["apps/desktop/src/widgets/Card.test.tsx", "apps/desktop/src-tauri/src/lib.rs"])
    assert result["full"] is True
    assert "the desktop launcher (Rust) changed (apps/desktop/src-tauri/src/lib.rs)" in result["reason"]
    assert result["vitest"] == []
    assert result["pytest"] == sorted(SMOKE_LIST)


def test_gate_and_launcher_lookalikes_are_unmapped_not_gate_or_launcher_reasons(repo):
    lookalikes = [
        "tests/mutations.json.bak",
        "apps/desktop/src-tauri-notes/readme.md",
        "src/command_center/test_selection.py",
    ]
    result = select(repo, ["tests/flaky_plugin_helpers.py", *lookalikes])
    assert result["full"] is True
    assert "the test selection or gate changed" not in result["reason"]
    assert "the desktop launcher (Rust)" not in result["reason"]
    for rel in lookalikes:
        assert f"a change could not be mapped to tests: {rel}" in result["reason"]
    assert result["pytest"] == sorted(SMOKE_LIST)
    assert result["vitest"] == []


def test_more_than_25_changed_files_asks_for_the_full_suite(repo):
    changed = [f"docs/file{i}.md" for i in range(26)]
    result = select(repo, changed)
    assert result["full"] is True
    assert "26 files changed (more than 25)" in result["reason"]


def test_exactly_25_changed_files_stays_targeted(repo):
    changed = [f"docs/file{i}.md" for i in range(25)]
    result = select(repo, changed)
    assert_targeted(result)


def test_duplicate_changed_paths_do_not_count_towards_the_limit(repo):
    changed = ["docs/one.md", "docs/two.md"] * 20  # 40 entries, 2 distinct files
    result = select(repo, changed)
    assert_targeted(result)
    assert "for 2 changed file(s)" in result["reason"]  # only distinct paths count
    assert result["reason"].startswith("targeted tests:")


# --------------------------------------------------------------------------- path handling and edges


def test_backslashes_and_leading_dot_are_normalized(repo):
    write(repo, "src/command_center/alpha.py", "VALUE = 1\n")
    write(repo, "tests/test_alpha.py", "import alpha\n")
    result = select(repo, ["src/command_center/alpha.py"])  # create the file first
    changed = [r".\src\command_center\alpha.py", "src/command_center/./alpha.py"]
    assert select(repo, changed)["pytest"] == result["pytest"]


def test_absolute_path_inside_the_repository_is_normalized(repo):
    write(repo, "src/command_center/alpha.py", "VALUE = 1\n")
    write(repo, "tests/test_alpha.py", "import alpha\n")
    absolute = str(repo / "src" / "command_center" / "alpha.py")
    assert select(repo, [absolute])["pytest"] == select(repo, ["src/command_center/alpha.py"])["pytest"]


def test_path_outside_the_repository_is_ignored(repo, tmp_path):
    result = select(repo, [str(tmp_path / "outside.py"), "../outside.py"])
    assert_targeted(result)
    assert result["pytest"] == sorted(SMOKE_LIST)


def test_duplicate_results_are_collapsed(repo):
    write(repo, "src/command_center/alpha.py", "VALUE = 1\n")
    write(repo, "tests/test_alpha.py", "import alpha\n")
    result = select(repo, ["src/command_center/alpha.py", "src/command_center/alpha.py"])
    assert_targeted(result)
    assert result["pytest"] == sorted({"tests/test_alpha.py", *SMOKE_LIST})
    assert result["pytest"].count("tests/test_alpha.py") == 1


def test_documentation_changes_select_only_the_smoke_set(repo):
    result = select(repo, ["docs/readme.md", "docs/operations/EVIDENCE.md", "reports/R1.md"])
    assert_targeted(result)
    assert result["pytest"] == sorted(SMOKE_LIST)
    assert result["vitest"] == []


# --------------------------------------------------------------------------- an unmapped change runs the full suite (F01)


def test_unmapped_script_change_asks_for_the_full_suite(repo):
    result = select(repo, ["scripts/x.ps1"])
    assert result["full"] is True
    assert result["reason"].startswith("full test suite:")
    assert "a change could not be mapped to tests: scripts/x.ps1" in result["reason"]
    assert result["pytest"] == sorted(SMOKE_LIST)
    assert result["vitest"] == []


def test_new_module_without_tests_or_importers_asks_for_the_full_suite(repo):
    write(repo, "src/command_center/new_module.py", "VALUE = 1\n")
    result = select(repo, ["src/command_center/new_module.py"])
    assert result["full"] is True
    assert "a change could not be mapped to tests: src/command_center/new_module.py" in result["reason"]
    assert result["pytest"] == sorted(SMOKE_LIST)


def test_new_module_with_an_importer_stays_targeted(repo):
    write(repo, "src/command_center/new_module.py", "VALUE = 1\n")
    write(repo, "tests/test_new_module_user.py", "from command_center import new_module\n")
    result = select(repo, ["src/command_center/new_module.py"])
    assert_targeted(result)
    assert result["pytest"] == sorted({"tests/test_new_module_user.py", *SMOKE_LIST})


def test_new_module_with_a_direct_test_stays_targeted(repo):
    write(repo, "src/command_center/new_module.py", "VALUE = 1\n")
    write(repo, "tests/test_new_module.py", "import os\n")
    result = select(repo, ["src/command_center/new_module.py"])
    assert_targeted(result)
    assert "tests/test_new_module.py" in result["pytest"]


def test_markdown_outside_docs_and_reports_is_unmapped(repo):
    result = select(repo, ["README.md"])
    assert result["full"] is True
    assert "a change could not be mapped to tests: README.md" in result["reason"]


def test_non_markdown_file_under_docs_is_unmapped(repo):
    result = select(repo, ["docs/diagram.png"])
    assert result["full"] is True
    assert "a change could not be mapped to tests: docs/diagram.png" in result["reason"]


def test_every_unmapped_change_is_named_in_the_reason(repo):
    changed = ["scripts/a.ps1", "tools/b.js", "src/command_center/kilo_plugins/plugin.js"]
    result = select(repo, changed)
    assert result["full"] is True
    for rel in changed:
        assert f"a change could not be mapped to tests: {rel}" in result["reason"]


def test_unmapped_change_beats_a_targeted_selection(repo):
    write(repo, "src/command_center/alpha.py", "VALUE = 1\n")
    write(repo, "tests/test_alpha.py", "import alpha\n")
    result = select(repo, ["src/command_center/alpha.py", "scripts/x.ps1"])
    assert result["full"] is True
    assert "a change could not be mapped to tests: scripts/x.ps1" in result["reason"]
    assert result["pytest"] == sorted(SMOKE_LIST)  # a full run names only the smoke set
