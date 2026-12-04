"""Write-scope overlap detection (scope.py): normalization, conservative overlap and task conflict selection."""
import os

import pytest

from scope import ACTIVE_STATES, conflicts, normalize_pattern, overlap

_MISSING = object()


# --------------------------------------------------------------------------- normalization


@pytest.mark.parametrize("raw,expected", [
    ("src/a.py", "src/a.py"),
    ("  src/a.py  ", "src/a.py"),
    (r"src\a.py", "src/a.py"),
    (r"src\\nested\a.py", "src/nested/a.py"),
    ("./src/a.py", "src/a.py"),
    ("././src/a.py", "src/a.py"),
    ("src//a.py", "src/a.py"),
    ("src///nested//a.py", "src/nested/a.py"),
    ("docs/", "docs/**"),
    ("docs//", "docs/**"),
    ("docs/nested/", "docs/nested/**"),
    ("SRC/A.py", "SRC/A.py"),
])
def test_normalize_pattern_canonical_form(raw, expected):
    assert normalize_pattern(raw, case_insensitive=False) == expected


def test_normalize_pattern_lowercases_when_case_insensitive():
    assert normalize_pattern("SRC/A.py", case_insensitive=True) == "src/a.py"
    assert normalize_pattern("SRC/A.py", case_insensitive=False) == "SRC/A.py"


def test_normalize_pattern_default_follows_platform():
    got = normalize_pattern("SRC/A.py")
    assert got == ("src/a.py" if os.name == "nt" else "SRC/A.py")


@pytest.mark.parametrize("bad", [
    "",
    "   ",
    "\t\n",
    "../x",
    "src/../x",
    r"src\..\x",
    "/abs",
    "/",
    "C:/x",
    "C:x",
    "c:/x",
    "c:x",
    r"\\srv\share",
    "//srv/share",
    None,
    1,
    1.5,
    ["src"],
    b"src",
])
def test_invalid_patterns_raise_value_error(bad):
    with pytest.raises(ValueError):
        normalize_pattern(bad)


# --------------------------------------------------------------------------- one pair


@pytest.mark.parametrize("a,b,expected", [
    # identical literals
    ("src/a.py", "src/a.py", True),
    # a literal and its directory (both directions)
    ("src/a.py", "src", True),
    ("src", "src/a.py", True),
    ("src", "src/a/b.py", True),
    # sibling sharing a string prefix is still disjoint at the path boundary
    ("src/a.py", "src/a.pyc", False),
    ("src/a", "src/ab", False),
    ("src", "src2", False),
    ("src", "src2/a.py", False),
    # glob vs matching literal, glob vs disjoint directory
    ("src/*.py", "src/a.py", True),
    ("src/*.py", "tests/a.py", False),
    ("src/a*", "src/abc.py", True),
    ("src/a*", "tests/*", False),
    ("src/a?.py", "src/ab.py", True),
    ("src/a?.py", "tests/ab.py", False),
    ("src/[ab].py", "src/a.py", True),
    ("src/[ab].py", "tests/a.py", False),
    ("src/{a,b}.py", "src/a.py", True),
    # boundary cases for the literal-prefix rule
    ("src/*", "src2/x", False),
    ("src*", "src2/x", True),
    # ** patterns
    ("src/**", "src/a/b.py", True),
    ("src/**", "src/a.py", True),
    ("src/**", "tests/a.py", False),
    ("**", "anything/x", True),
    ("**", "src/*", True),
    ("**/a.py", "tests/a.py", True),
    # a trailing slash means everything below
    ("docs/", "docs/a.md", True),
    ("docs/", "docs/a/b.md", True),
    ("docs/", "docs", True),
    ("docs/", "docs2/a.md", False),
    # normalization is applied before comparison
    (r"src\a.py", "src/a.py", True),
    ("./src/a.py", "src/a.py", True),
    ("src//a.py", "src/a.py", True),
])
def test_pair_overlap(a, b, expected):
    assert bool(overlap([a], [b], case_insensitive=False)) is expected
    assert bool(overlap([b], [a], case_insensitive=False)) is expected


@pytest.mark.parametrize("case_insensitive,expected", [
    (True, True),
    (False, False),
])
def test_case_sensitivity(case_insensitive, expected):
    assert bool(overlap(["SRC/A.py"], ["src/a.py"], case_insensitive=case_insensitive)) is expected


def test_default_case_insensitive_follows_platform():
    assert bool(overlap(["SRC/A.py"], ["src/a.py"])) is (os.name == "nt")


# --------------------------------------------------------------------------- overlap()


def test_overlap_returns_original_patterns_in_order():
    a = ["SRC/*", "src/a*"]
    b = ["src/abc.py", "SRC/A.PY", "tests/x"]
    assert overlap(a, b, case_insensitive=True) == [
        ("SRC/*", "src/abc.py"),
        ("SRC/*", "SRC/A.PY"),
        ("src/a*", "src/abc.py"),
        ("src/a*", "SRC/A.PY"),
    ]


def test_overlap_empty_inputs_are_empty():
    assert overlap([], ["src"]) == []
    assert overlap(["src"], []) == []
    assert overlap([], []) == []


def test_overlap_validates_every_pattern_even_unused():
    with pytest.raises(ValueError):
        overlap(["src/a.py"], ["tests/*", 5])
    with pytest.raises(ValueError):
        overlap(["../x"], [])
    with pytest.raises(ValueError):
        overlap([], ["/abs"])


# --------------------------------------------------------------------------- conflicts()


def test_active_states_contract():
    assert ACTIVE_STATES == frozenset({"RUNNING", "CONTINUE", "READY"})


def test_conflicts_selects_only_active_other_tasks():
    task = {"id": "T", "state": "AWAITING_REVIEW", "write_scope": ["src/a.py"]}
    others = [
        {"id": "A", "state": "RUNNING", "write_scope": ["src/a.py"]},
        {"id": "B", "state": "CONTINUE", "write_scope": ["src"]},
        {"id": "C", "state": "READY", "write_scope": ["tests/x.py"]},
        {"id": "D", "state": "MERGED", "write_scope": ["src/a.py"]},
        {"id": "E", "state": "PARKED", "write_scope": ["src"]},
        {"id": "F", "state": "AWAITING_REVIEW", "write_scope": ["src/a.py"]},
    ]
    assert conflicts(task, others) == ["A", "B"]


def test_conflicts_excludes_self_and_duplicate_ids():
    task = {"id": "T", "state": "RUNNING", "write_scope": ["src/a.py"]}
    others = [
        {"id": "T", "state": "READY", "write_scope": ["src/a.py"]},
        {"id": "A", "state": "RUNNING", "write_scope": ["src/a.py"]},
        {"id": "A", "state": "READY", "write_scope": ["src"]},
        {"id": "B", "state": "RUNNING", "write_scope": ["tests/x.py"]},
    ]
    assert conflicts(task, others) == ["A"]


@pytest.mark.parametrize("task_scope", [_MISSING, None, []])
def test_missing_none_or_empty_scope_on_task_conflicts_with_every_active_task(task_scope):
    task = {"id": "T", "state": "RUNNING"}
    if task_scope is not _MISSING:
        task["write_scope"] = task_scope
    others = [
        {"id": "A", "state": "RUNNING", "write_scope": ["src/a.py"]},
        {"id": "B", "state": "READY"},
        {"id": "C", "state": "MERGED", "write_scope": ["src/a.py"]},
    ]
    assert conflicts(task, others) == ["A", "B"]


def test_missing_none_or_empty_scope_on_other_conflicts_with_scoped_task():
    task = {"id": "T", "state": "RUNNING", "write_scope": ["src/a.py"]}
    others = [
        {"id": "A", "state": "RUNNING"},
        {"id": "B", "state": "CONTINUE", "write_scope": None},
        {"id": "C", "state": "READY", "write_scope": []},
        {"id": "D", "state": "MERGED"},
        {"id": "E", "state": "RUNNING", "write_scope": ["tests/x.py"]},
    ]
    assert conflicts(task, others) == ["A", "B", "C"]


@pytest.mark.parametrize("case_insensitive,expected", [
    (True, ["A"]),
    (False, []),
])
def test_conflicts_honors_case_insensitive(case_insensitive, expected):
    task = {"id": "T", "state": "RUNNING", "write_scope": ["SRC/A.py"]}
    others = [{"id": "A", "state": "RUNNING", "write_scope": ["src/a.py"]}]
    assert conflicts(task, others, case_insensitive=case_insensitive) == expected


def test_conflicts_validates_task_scope():
    with pytest.raises(ValueError):
        conflicts({"id": "T", "state": "RUNNING", "write_scope": ["../x"]}, [])


def test_conflicts_validates_active_other_scope():
    with pytest.raises(ValueError):
        conflicts(
            {"id": "T", "state": "RUNNING", "write_scope": ["src"]},
            [{"id": "A", "state": "RUNNING", "write_scope": [123]}],
        )


def test_conflicts_never_inspects_inactive_scope():
    task = {"id": "T", "state": "RUNNING", "write_scope": ["src/a.py"]}
    others = [
        {"id": "A", "state": "MERGED", "write_scope": [123]},
        {"id": "B", "state": "PARKED"},
    ]
    assert conflicts(task, others) == []


# --------------------------------------------------------------------------- the mission's own scopes

#: One entry per wave-1 package. Only the cancellation package owns the shared research document; the other
#: packages must not list it, otherwise their scopes would overlap by design.
WAVE1_PACKAGES = [
    {"module": "scope", "task": "W1"},
    {"module": "cancellation", "task": "W2", "research": True},
    {"module": "provider_events", "task": "W3"},
    {"module": "scheduling", "task": "W4"},
    {"module": "review", "task": "W5"},
    {"module": "reporting", "task": "W6"},
]


def _package_scope(package):
    scope = [
        f"src/command_center/{package['module']}.py",
        f"tests/test_{package['module']}.py",
        f"reports/{package['task']}.md",
    ]
    if package.get("research"):
        scope.append("docs/research/PROVIDER_CANCELLATION.md")
    return scope


def test_mission_package_scopes_are_mutually_non_conflicting():
    scopes = [_package_scope(package) for package in WAVE1_PACKAGES]
    for index, left in enumerate(scopes):
        for right in scopes[index + 1:]:
            assert overlap(left, right, case_insensitive=False) == []
            assert overlap(right, left, case_insensitive=False) == []
