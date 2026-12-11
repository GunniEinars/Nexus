"""G1: the stronger principal review for merge, data and safety paths, and the UI wiring check (review_guard)."""
import subprocess
from pathlib import Path

import orch
import review_guard as rg


def git(wt, *a):
    subprocess.run(["git", "-C", str(wt), *a], check=True, capture_output=True, text=True)


def repo_with_branch(tmp_path, files_base: dict, files_task: dict) -> Path:
    wt = tmp_path / "wt"
    wt.mkdir()
    git(wt, "init", "-q", "-b", "main")
    git(wt, "config", "user.email", "t@example.invalid")
    git(wt, "config", "user.name", "t")
    for rel, text in files_base.items():
        (wt / rel).parent.mkdir(parents=True, exist_ok=True)
        (wt / rel).write_text(text, encoding="utf-8")
    git(wt, "add", "-A")
    git(wt, "commit", "-q", "-m", "base")
    git(wt, "checkout", "-q", "-b", "task")
    for rel, text in files_task.items():
        (wt / rel).parent.mkdir(parents=True, exist_ok=True)
        (wt / rel).write_text(text, encoding="utf-8")
    git(wt, "add", "-A")
    git(wt, "commit", "-q", "-m", "task")
    return wt


UI_BASE = {
    "apps/desktop/src/main.tsx": 'import App from "./App";\n',
    "apps/desktop/src/App.tsx": 'import { Shell } from "./shell/Shell";\nexport default function App() { return null }\n',
    "apps/desktop/src/shell/Shell.tsx": "export function Shell() { return null }\n",
}


def test_c3a_replay_the_worktree_overwrite_gets_the_stronger_review(tmp_path):
    """Last night's miss (C3A): `git read-tree --reset -u` over the owner's worktree must trigger the checklist."""
    wt = repo_with_branch(tmp_path, {"src/command_center/x.py": "pass\n"},
                          {"src/command_center/x.py": 'run(["git", "read-tree", "--reset", "-u", ref])\n'})
    section = rg.review_section("C3A", wt, "main")
    assert "stronger review required" in section
    assert "overwrites a worktree or the index" in section
    assert "test that fails without this change" in section


def test_a_risky_path_is_flagged_by_file_even_without_risky_lines(tmp_path):
    wt = repo_with_branch(tmp_path, {"src/command_center/integrate_flow.py": "a = 1\n"},
                          {"src/command_center/integrate_flow.py": "a = 2\n"})
    f = rg.inspect(wt, "main")
    assert any("merge / git / update path" in r for r in f["risks"])


def test_c12b_replay_an_unmounted_panel_is_a_blocking_wiring_finding(tmp_path):
    """Last night's miss (C12B): a new panel imported only by its own test is not reachable from App."""
    task = {"apps/desktop/src/usage/UsagePanel.tsx": "export function UsagePanel() { return null }\n",
            "apps/desktop/src/usage/UsagePanel.test.tsx": 'import { UsagePanel } from "./UsagePanel";\n'}
    wt = repo_with_branch(tmp_path, UI_BASE, task)
    f = rg.inspect(wt, "main")
    assert f["unreachable"] == ["apps/desktop/src/usage/UsagePanel.tsx"]
    assert "Wiring: blocking" in rg.review_section("C12B", wt, "main")


def test_legitimate_path_a_mounted_ui_change_needs_no_extra_review(tmp_path):
    """D26: a plain UI task whose component App reaches (through an index file) gets no finding at all."""
    base = dict(UI_BASE)
    base["apps/desktop/src/App.tsx"] = ('import { Shell } from "./shell/Shell";\nimport { UsagePanel } from "./usage";\n'
                                        "export default function App() { return null }\n")
    task = {"apps/desktop/src/usage/index.ts": 'export { UsagePanel } from "./UsagePanel";\n',
            "apps/desktop/src/usage/UsagePanel.tsx": "export function UsagePanel() { return <div>usage</div> }\n",
            "apps/desktop/src/usage/UsagePanel.test.tsx": 'import { UsagePanel } from "./UsagePanel";\n'}
    wt = repo_with_branch(tmp_path, base, task)
    assert rg.inspect(wt, "main") == {"risks": [], "unreachable": [], "changed": 3}
    assert rg.review_section("N13", wt, "main") == ""


def test_a_test_file_import_never_counts_as_mounting(tmp_path):
    """The reachability walk ignores imports made by tests, even a test imported from an entry by mistake."""
    base = dict(UI_BASE)
    base["apps/desktop/src/App.tsx"] = 'import "./App.test";\nexport default function App() { return null }\n'
    base["apps/desktop/src/App.test.tsx"] = 'import { Lost } from "./Lost";\n'
    wt = repo_with_branch(tmp_path, base, {"apps/desktop/src/Lost.tsx": "export function Lost() { return null }\n"})
    assert rg.inspect(wt, "main")["unreachable"] == ["apps/desktop/src/Lost.tsx"]


def test_usage_token_counts_do_not_trigger_the_secret_rule():
    assert rg.risk_reasons(["src/command_center/usage_report.py"], ["total = r['input_tokens'] + r['output_tokens']"]) == []
    assert rg.risk_reasons([], ["headers['Authorization'] = token"])


def test_comments_and_docstrings_do_not_trigger_the_privilege_or_secret_rule():
    """N36: a comment or a docstring that says "token" is prose, not code that uses a secret."""
    prose = ["# integrity of the token store: keep the secret",
             "// api_key and token live here",
             "/* credential handling */",
             " * secret token",
             '"""Reads the token and the secret."""',
             "    '''No api_key here.'''"]
    assert rg.risk_reasons([], prose) == []
    assert rg.risk_reasons([], ['def f():', '    """Helper.', '    Uses the token.', '    """', "    return 1"]) == []


def test_a_test_file_path_literal_does_not_trigger_the_privilege_or_secret_rule():
    """N36: a list entry naming a test file is test data, even when the file name contains "integrity" or "token"."""
    literals = ['    "tests/test_docs_integrity.py",',
                '"tests/test_secret_guard.py"',
                "'src/command_center/test_token_reader.py'"]
    assert rg.risk_reasons([], literals) == []
    assert rg.risk_reasons([], [("src/command_center/x.py", 'open("tests/test_docs_integrity.py")')])


def test_the_privilege_filter_does_not_hide_destructive_rules_in_prose():
    """N36: comments, docstrings and test-path literals still trigger overwrite, delete, push and merge."""
    for line in ["# shutil.rmtree(owner_dir)",
                 "// os.remove(path)",
                 '"""git push --force origin main"""',
                 "/* merge --strategy ours */"]:
        assert rg.risk_reasons([], [line]), line


def test_ts_private_fields_and_code_after_comments_still_fire():
    """N36 fix 1: `#name` in TS/JS is code, and anything after a closing block comment is code."""
    for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"):
        reasons = rg.risk_reasons([], [(f"app{ext}", "#token = getSecret();")])
        assert any(f"app{ext}: " in r and "privilege, labels or secrets" in r for r in reasons), ext
    for path, line in [("app.ts", "#token = getSecret();"),
                       ("app.ts", "/* note */ const token = getSecret();"),
                       ("app.ts", "*/ icacls(path, '/grant');")]:
        reasons = rg.risk_reasons([], [(path, line)])
        assert any(r.startswith(f"{path}: ") and "privilege, labels or secrets" in r for r in reasons), line


def test_comment_prose_stays_silent():
    """D26 other way: real comments, block-comment prose and Python comments do not fire the privilege rule."""
    silent = [("app.ts", "// the token is read elsewhere"),
              ("app.ts", "/* the token */"),
              ("app.ts", "/* opening a block"),
              ("app.ts", " * continuation token"),
              ("app.ts", "*/"),
              ("app.ts", "# token comment"),
              ("app.ts", "#!/usr/bin/env node"),
              ("src/command_center/x.py", "# a python token comment")]
    for path, line in silent:
        assert rg.risk_reasons([], [(path, line)]) == [], (path, line)


def test_a_real_privilege_use_still_fires():
    """D26: a code line that really uses the words still gets the finding (this kills the comment-filter mutation)."""
    for code in ["subprocess.run(['icacls', path])",
                 "secret = get_secret(root)",
                 "headers['Authorization'] = token",
                 "token = read_value()",
                 "value = 1  # token stays",
                 '"""label""" + token']:
        reasons = rg.risk_reasons([], [("src/command_center/x.py", code)])
        assert any(r.startswith("src/command_center/x.py: ") and "privilege, labels or secrets" in r
                   for r in reasons), code


def test_a_finding_names_its_file_path():
    assert rg.risk_reasons([], [("src/command_center/x.py", "os.remove(path)")]) == [
        "src/command_center/x.py: added code deletes files: `os.remove(path)`"]


def test_a_real_diff_names_each_file_and_ignores_prose(tmp_path):
    """N36: inspect attributes each added-line finding to its path, and a comment/docstring/test-path diff is quiet."""
    wt = repo_with_branch(tmp_path, {"a.py": "x = 1\n", "b.py": "y = 1\n"},
                          {"a.py": "shutil.rmtree(a)\n", "b.py": "shutil.rmtree(b)\n"})
    risks = rg.inspect(wt, "main")["risks"]
    assert any(r.startswith("a.py: ") and "deletes files" in r for r in risks)
    assert any(r.startswith("b.py: ") and "deletes files" in r for r in risks)
    prose = {"src/command_center/notes.py": '# integrity token secret\n'
                                            '"""Reads the api_key for the owner.\n\n'
                                            'Uses the token.\n"""\n'
                                            "NAMES = [\n"
                                            '    "tests/test_docs_integrity.py",\n'
                                            "]\n"}
    prose_root = tmp_path / "prose-wt"
    prose_root.mkdir()
    quiet_wt = repo_with_branch(prose_root, {"keep.py": "pass\n"}, prose)
    assert rg.inspect(quiet_wt, "main")["risks"] == []


def test_the_principal_prompt_carries_the_findings_for_finished_tasks(make_env, tmp_path, monkeypatch):
    """Wiring: a worker_done activation's prompt contains the mechanical findings; an owner-message-free activation
    without them stays the base prompt."""
    make_env()
    wt = repo_with_branch(tmp_path, {"a.py": "x = 1\n"}, {"a.py": "shutil.rmtree(owner_dir)\n"})
    monkeypatch.setattr(orch, "load_tasks", lambda: {"T1": {"id": "T1", "worktree": str(wt)}})
    monkeypatch.setattr(orch, "goal_brief", lambda: "")
    monkeypatch.setattr(orch.S, "base_branch", "main")
    base = tmp_path / "base.md"
    base.write_text("BASE", encoding="utf-8")
    composed, _ = orch.compose_principal_prompt(base, [{"kind": "worker_done", "task": "T1", "id": "e1"}],
                                                tmp_path / "a.jsonl")
    text = composed.read_text(encoding="utf-8")
    assert text.startswith("BASE") and "T1: stronger review required" in text and "deletes files" in text
    plain, _ = orch.compose_principal_prompt(base, [{"kind": "gate_finished", "id": "e2"}], tmp_path / "b.jsonl")
    assert plain == base
