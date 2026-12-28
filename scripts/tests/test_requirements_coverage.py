"""Exercise the requirements reporter using real pytest sessions."""

import os
from pathlib import Path
import re
import subprocess
import sys
import textwrap

import pytest

from scripts.requirements_coverage import load_requirements

ROOT = Path(__file__).resolve().parents[2]
CATALOG = """\
| REQ-TEST-001 | One passing test | `test_pass` | Abgedeckt |
| REQ-TEST-002 | Partial coverage | `test_pass` | Teilweise. More cases needed. |
| REQ-TEST-003 | Mixed parameter outcomes | `test_mixed` | Abgedeckt |
| REQ-TEST-004 | Error in setup | `test_setup_error` | Abgedeckt |
| REQ-TEST-005 | Error in teardown | `test_teardown_error` | Abgedeckt |
| REQ-TEST-006 | Test skipped | `test_skip` | Abgedeckt |
| REQ-TEST-007 | Expected failure | `test_xfail` | Abgedeckt |
| REQ-TEST-008 | Unexpected pass | `test_xpass` | Abgedeckt |
| REQ-TEST-009 | No test | – | Offen. |
| REQ-TEST-010 | External verification | – | Teilweise. External workflow. |
"""
TESTS = """\
import pytest

@pytest.mark.requirement("REQ-TEST-001", "REQ-TEST-002")
def test_pass():
    assert True

@pytest.mark.requirement("REQ-TEST-003")
@pytest.mark.parametrize("value", [True, False])
def test_mixed(value):
    assert value

@pytest.fixture
def broken_setup():
    raise RuntimeError("setup failed")

@pytest.mark.requirement("REQ-TEST-004")
@pytest.mark.usefixtures("broken_setup")
def test_setup_error():
    pass

@pytest.fixture
def broken_teardown():
    yield
    raise RuntimeError("teardown failed")

@pytest.mark.requirement("REQ-TEST-005")
@pytest.mark.usefixtures("broken_teardown")
def test_teardown_error():
    pass

@pytest.mark.requirement("REQ-TEST-006")
@pytest.mark.skip(reason="not available")
def test_skip():
    pass

@pytest.mark.requirement("REQ-TEST-007")
@pytest.mark.xfail(reason="known failure")
def test_xfail():
    assert False

@pytest.mark.requirement("REQ-TEST-008")
@pytest.mark.xfail(reason="unexpected success", strict=False)
def test_xpass():
    pass

def test_unlinked():
    pass
"""


def _run_pytest(
    directory: Path, catalog: str, tests: str, *args: str
) -> tuple[subprocess.CompletedProcess[str], str, str]:
    """Run a standalone pytest suite using the production reporting plugin.

    Write the supplied catalog and test source to directory, configure a
    minimal pytest project and pass any additional args to the subprocess.
    Disable automatic plugin loading to isolate the requirements reporter.

    Return the completed subprocess, full Markdown report and compact summary.
    The subprocess has a timeout of 30 seconds; fail if either report is missing.
    """
    (directory / "requirements.md").write_text(catalog, encoding="utf-8")
    (directory / "test_example.py").write_text(textwrap.dedent(tests), encoding="utf-8")
    (directory / "pytest.ini").write_text(
        "[pytest]\nmarkers =\n    requirement(*ids): Links tests to requirements.\n",
        encoding="utf-8",
    )
    report = directory / "report.md"
    summary = directory / "summary.md"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--color=no",
            "--strict-markers",
            "-p",
            "scripts.requirements_coverage",
            "--requirements-catalog=requirements.md",
            "--requirements-report=report.md",
            "--requirements-summary=summary.md",
            *args,
        ],
        cwd=directory,
        env={
            **os.environ,
            "PYTHONPATH": str(ROOT),
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert report.exists(), result.stdout + result.stderr
    assert summary.exists(), result.stdout + result.stderr
    return (
        result,
        report.read_text(encoding="utf-8"),
        summary.read_text(encoding="utf-8"),
    )


def test_reports_multiple_requirements_and_all_pytest_outcomes(tmp_path: Path) -> None:
    """Count each case once and verify complete requirements with passing tests.

    Exercise passes, failures, setup and teardown errors, skips and xfail
    outcomes in a nine-case suite against ten catalog requirements. Verify that only
    one completely covered requirement is verified and that both Markdown and
    terminal summaries report the same results.
    """
    run, report, summary = _run_pytest(tmp_path, CATALOG, TESTS)

    assert run.returncode == pytest.ExitCode.TESTS_FAILED
    assert report.startswith(summary)
    assert "| Defined requirements | 10 | |" in summary
    assert "| Linked to pytest cases | 8 | 80.0% |" in summary
    assert "| All linked cases passed | 2 | 20.0% |" in summary
    assert "| Verified requirements | 1 | 10.0% |" in summary
    assert re.search(r"Verified requirements\s*│\s*1\s*│\s*10\.0%", run.stdout)
    assert "Full requirements report:" in run.stdout
    # Zwei zugeordnete und ein nicht zugeordneter Testfall bestehen.
    assert "| Passed | 3 |" in summary
    assert "| Failed | 1 |" in summary
    assert "| Error | 2 |" in summary
    assert "| Skipped | 1 |" in summary
    assert "| Xfailed | 1 |" in summary
    assert "| Xpassed | 1 |" in summary
    assert "| Collected cases | 9 |" in summary
    assert "| Cases without requirement links | 1 |" in summary
    assert "| REQ-TEST-001 | Complete | Passed | Yes | 1 |" in report
    assert "| REQ-TEST-002 | Partial | Passed | No | 1 |" in report
    assert "| REQ-TEST-003 | Complete | Failed | No | 1 | 1 |" in report
    assert "| REQ-TEST-004 | Complete | Failed | No | 0 | 0 | 1 |" in report
    assert "| REQ-TEST-005 | Complete | Failed | No | 0 | 0 | 1 |" in report
    assert "| REQ-TEST-006 | Complete | Incomplete | No |" in report
    assert "| REQ-TEST-009 | Open | No tests | No |" in report
    assert "| REQ-TEST-010 | Partial | No tests | No |" in report
    assert "test_example.py::test_mixed[False]" in report
    assert "**error** `test_example.py::test_teardown_error`" in report
    assert "**xfailed** `test_example.py::test_xfail`" in report
    assert "**xpassed** `test_example.py::test_xpass`" in report
    assert "### Results by requirement" not in summary


@pytest.mark.parametrize("color", ["yes", "no"])
def test_terminal_summary_percentage_colors(tmp_path: Path, color: str) -> None:
    """Use colored coverage values only when pytest enables terminal colors.

    Run with color set to yes or no and produce coverage shares of 100%, 75%
    and 25%. Check the green, yellow and red ANSI styles when enabled and
    confirm that exported Markdown never contains ANSI escape codes.
    """
    catalog = """\
| REQ-TEST-001 | Full passing | `test_pass` | Abgedeckt |
| REQ-TEST-002 | Partial passing A | `test_pass` | Teilweise |
| REQ-TEST-003 | Partial passing B | `test_pass` | Teilweise |
| REQ-TEST-004 | Failed | `test_fail` | Abgedeckt |
"""
    tests = """\
import pytest

@pytest.mark.requirement("REQ-TEST-001", "REQ-TEST-002", "REQ-TEST-003")
def test_pass(): pass

@pytest.mark.requirement("REQ-TEST-004")
def test_fail(): assert False
"""
    run, report, summary = _run_pytest(tmp_path, catalog, tests, f"--color={color}")

    assert run.returncode == pytest.ExitCode.TESTS_FAILED
    assert "| Linked to pytest cases | 4 | 100.0% |" in summary
    assert "| All linked cases passed | 3 | 75.0% |" in summary
    assert "| Verified requirements | 1 | 25.0% |" in summary
    assert "\x1b[" not in report
    if color == "yes":
        assert re.search(r"\x1b\[1;32m\s*100\.0%\x1b\[0m", run.stdout)
        assert re.search(r"\x1b\[1;33m\s*75\.0%\x1b\[0m", run.stdout)
        assert re.search(r"\x1b\[1;31m\s*25\.0%\x1b\[0m", run.stdout)
    else:
        assert "\x1b[" not in run.stdout
        assert re.search(r"Verified requirements\s*│\s*1\s*│\s*25\.0%", run.stdout)


def test_deselected_parameter_is_not_verified(tmp_path: Path) -> None:
    """Keep the complete collection in the report when only some cases run.

    Select one passing parameter with pytest's -k option. Confirm that the
    linked requirement stays incomplete because the other parameter was
    collected but not executed, without generating a traceability error.
    """
    run, report, summary = _run_pytest(
        tmp_path, CATALOG, TESTS, "-k", "test_mixed and True"
    )

    assert run.returncode == pytest.ExitCode.OK
    assert "| Linked to pytest cases | 8 | 80.0% |" in summary
    assert "| Verified requirements | 0 | 0.0% |" in summary
    assert "| Not run | 8 |" in summary
    assert (
        "| REQ-TEST-003 | Complete | Incomplete | No | 1 | 0 | 0 | 0 | 0 | 0 | 1 |"
        in report
    )
    assert "**not run** `test_example.py::test_mixed[False]`" in report
    assert "Traceability errors" not in summary


def test_parameter_requirements_have_independent_outcomes(tmp_path: Path) -> None:
    """Only associate the outcome of a parameter case with its own requirements.

    Assign different requirements to passing and failing parameters and a
    shared requirement to the test function. Verify that a failing variant
    affects its own and the shared requirement, and check that retired IDs are
    excluded from the report.
    """
    catalog = """\
| REQ-TEST-001 | Successful variant | `test_example` | Abgedeckt |
| REQ-TEST-002 | Failing variant | `test_example` | Abgedeckt |
| REQ-TEST-003 | Shared behavior | `test_example` | Abgedeckt |
| `REQ-TEST-004` (retired) | `REQ-TEST-001` |
"""
    tests = """\
import pytest

@pytest.mark.requirement("REQ-TEST-003")
@pytest.mark.parametrize("value", [
    pytest.param(True, marks=pytest.mark.requirement("REQ-TEST-001"), id="passing"),
    pytest.param(False, marks=pytest.mark.requirement("REQ-TEST-002"), id="failing"),
])
def test_example(value):
    assert value
"""

    run, report, summary = _run_pytest(tmp_path, catalog, tests)

    assert run.returncode == pytest.ExitCode.TESTS_FAILED
    assert "| Defined requirements | 3 | |" in summary
    assert "| Linked to pytest cases | 3 | 100.0% |" in summary
    assert "| Verified requirements | 1 | 33.3% |" in summary
    assert "| REQ-TEST-001 | Complete | Passed | Yes | 1 | 0 |" in report
    assert "| REQ-TEST-002 | Complete | Failed | No | 0 | 1 |" in report
    assert "| REQ-TEST-003 | Complete | Failed | No | 1 | 1 |" in report
    assert (
        "`test_example.py::test_example[failing]` (REQ-TEST-002, REQ-TEST-003)"
        in report
    )
    assert "REQ-TEST-004" not in report


def test_open_requirement_is_allowed(tmp_path: Path) -> None:
    """Report incomplete coverage without making a successful test run fail.

    Create a two-requirement catalog with one passing test and one open
    requirement. Expect a successful pytest exit and 50% verification.
    """
    run, _, summary = _run_pytest(
        tmp_path,
        "| REQ-I18N-001 | Passing test | `test_example` | Abgedeckt |\n"
        "| REQ-I18N-002 | Next requirement | – | Offen |\n",
        'import pytest\n@pytest.mark.requirement("REQ-I18N-001")\n'
        "def test_example(): pass\n",
    )

    assert run.returncode == pytest.ExitCode.OK
    assert "| Verified requirements | 1 | 50.0% |" in summary


def test_repository_catalog_can_be_parsed() -> None:
    """Ensure the parser accepts all documented requirement IDs and row formats.

    Load the repository catalog to check that changes to its Markdown syntax
    or referenced IDs remain valid with the production parser. Confirm that
    at least the known localization requirement is present in the result.
    """
    requirements = load_requirements(ROOT / "docs/requirements.md")

    assert requirements
    assert "REQ-I18N-001" in requirements


@pytest.fixture
def automatic_reporting_project(tmp_path: Path) -> Path:
    """Set up a project with reporting enabled in its pytest configuration.

    Write two test files with one passing requirement each, a Markdown catalog
    and a pytest.ini with automatic reporting enabled. Return the temporary
    project directory for tests of default, selective and explicit invocations.
    """
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/requirements.md").write_text(
        "| REQ-TEST-001 | Behavior one | `test_one` | Abgedeckt |\n"
        "| REQ-TEST-002 | Behavior two | `test_two` | Abgedeckt |\n",
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()
    for number, name in enumerate(("one", "two"), start=1):
        (tmp_path / f"tests/test_{name}.py").write_text(
            f'import pytest\n@pytest.mark.requirement("REQ-TEST-{number:03}")\n'
            f"def test_{name}(): pass\n",
            encoding="utf-8",
        )
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\ntestpaths = tests\n"
        "addopts = -p scripts.requirements_coverage --strict-markers\n"
        "requirements_auto_report = .pytest_cache/requirements-coverage.md\n"
        "markers =\n    requirement(*ids): Links tests to requirements.\n",
        encoding="utf-8",
    )
    return tmp_path


@pytest.mark.parametrize(
    ("args", "expected_verified"),
    [
        pytest.param((), "2 | 100.0%", id="default"),
        pytest.param(("tests",), "2 | 100.0%", id="full-path"),
        pytest.param(("-k", "test_one"), "1 | 50.0%", id="deselected"),
        pytest.param(("tests/test_one.py",), None, id="partial-path"),
        pytest.param(("--no-requirements-report",), None, id="disabled"),
        pytest.param(("--collect-only",), None, id="collect-only"),
        pytest.param(
            ("--requirements-report=custom/report.md",),
            "2 | 100.0%",
            id="explicit-path",
        ),
    ],
)
def test_automatic_reporting(
    automatic_reporting_project: Path,
    args: tuple[str, ...],
    expected_verified: str | None,
) -> None:
    """Enable reporting for full runs and preserve reports during partial runs.

    Invoke pytest with the supplied args in the fixture project. A non-None
    expected_verified value specifies the expected count and share in both
    the report and terminal output. Otherwise, check that the existing report
    remains untouched. Also check that explicit output paths override the
    configured automatic path.
    """
    directory = automatic_reporting_project
    report = directory / ".pytest_cache/requirements-coverage.md"
    report.parent.mkdir()
    report.write_text("previous report", encoding="utf-8")
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--color=no", *args],
        cwd=directory,
        env={
            **os.environ,
            "PYTHONPATH": str(ROOT),
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )

    assert run.returncode == pytest.ExitCode.OK, run.stdout + run.stderr
    if expected_verified is None:
        assert "Full requirements report:" not in run.stdout
        assert report.read_text(encoding="utf-8") == "previous report"
        return

    if "--requirements-report=custom/report.md" in args:
        assert report.read_text(encoding="utf-8") == "previous report"
        report = directory / "custom/report.md"
    expected = f"| Verified requirements | {expected_verified} |"
    count, share = expected_verified.split(" | ")
    assert re.search(
        rf"Verified requirements\s*│\s*{count}\s*│\s*{re.escape(share)}",
        run.stdout,
    )
    assert expected in report.read_text(encoding="utf-8")
    assert f"Full requirements report: {report}" in run.stdout


@pytest.mark.parametrize(
    ("catalog", "marker", "expected"),
    [
        (
            "| REQ-TEST-001 | Missing link | `test_example` | Abgedeckt |",
            '"REQ-TEST-999"',
            "unknown requirement 'REQ-TEST-999'",
        ),
        (
            "| REQ-TEST-001 | Missing link | `test_other` | Abgedeckt |",
            '"REQ-TEST-001"',
            "missing collected markers for test_other",
        ),
        (
            "| REQ-TEST-001 | Undocumented link | – | Teilweise. |",
            '"REQ-TEST-001"',
            "undocumented tests test_example",
        ),
    ],
    ids=["unknown-id", "missing-marker", "undocumented-marker"],
)
def test_invalid_traceability_fails_successful_suite(
    tmp_path: Path, catalog: str, marker: str, expected: str
) -> None:
    """Report inconsistent assignments and return a failed exit code.

    Run a passing test with the supplied inconsistent catalog and marker.
    Expect TESTS_FAILED, the requested traceability error text and zero
    verified requirements despite the successful test assertion.
    """
    run, _, summary = _run_pytest(
        tmp_path,
        catalog,
        f"import pytest\n@pytest.mark.requirement({marker})\n"
        "def test_example(): pass\n",
    )

    assert run.returncode == pytest.ExitCode.TESTS_FAILED
    assert "### Traceability errors" in summary
    assert expected in summary
    assert "| Verified requirements | 0 | 0.0% |" in summary


def test_collection_failure_does_not_verify_requirements(tmp_path: Path) -> None:
    """Report incomplete verification when pytest cannot collect the suite.

    Simulate a test module that raises RuntimeError during import. Check the
    interrupted exit status, the verification warning and the incomplete
    requirement result written even though no tests were executed.
    """
    run, report, summary = _run_pytest(
        tmp_path, CATALOG, "raise RuntimeError('import failed')"
    )

    assert run.returncode == pytest.ExitCode.INTERRUPTED
    assert (
        "Verification unavailable due to collection or traceability errors" in summary
    )
    assert "| Verified requirements | 0 | 0.0% |" in summary
    assert "| REQ-TEST-001 | Complete | Incomplete | No |" in report


@pytest.mark.parametrize(
    ("catalog", "message"),
    [
        ("# Empty catalog", "No requirements found"),
        ("| REQ-TEST-001 | Incorrect format |", "Invalid requirement row"),
        (CATALOG + CATALOG, "Duplicate requirement ID"),
        (
            "| REQ-TEST-001 | Same requirement | – | Offen |\n"
            "| REQ-TEST-002 | Same requirement | – | Offen |",
            "Duplicate requirement text",
        ),
        (
            "| REQ-TEST-001 | Follow REQ-TEST-999 | – | Offen |",
            "Unknown requirement reference",
        ),
        (
            "| REQ-TEST-001 | Invalid coverage | – | Unknown |",
            "Invalid coverage status",
        ),
    ],
    ids=[
        "empty",
        "malformed",
        "duplicate-id",
        "duplicate-text",
        "unknown-reference",
        "invalid-status",
    ],
)
def test_catalog_validation(tmp_path: Path, catalog: str, message: str) -> None:
    """Reject invalid catalogs before any misleading coverage can be reported.

    Write the supplied malformed or inconsistent catalog to a temporary file
    and assert that parsing raises ValueError matching the expected message.
    Cases cover empty catalogs, malformed rows, duplicates, unknown requirement
    references and invalid coverage classifications.
    """
    path = tmp_path / "requirements.md"
    path.write_text(catalog, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_requirements(path)
