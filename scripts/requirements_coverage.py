"""Report requirements traceability and test outcomes from pytest."""

from collections import Counter
from collections.abc import Generator
from dataclasses import dataclass, field
from pathlib import Path
import re

from _pytest.terminal import TerminalReporter
import pytest
from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

REQUIREMENT_ID = re.compile(r"REQ-[A-Z][A-Z0-9]*-\d{3,}")
CATALOG_STATUS = {
    "Abgedeckt": "Complete",
    "Teilweise": "Partial",
    "Offen": "Open",
}
OUTCOMES = ("passed", "failed", "error", "skipped", "xfailed", "xpassed", "not run")


@dataclass(frozen=True)
class Requirement:
    """Represent one requirement from the documented catalog."""

    identifier: str
    status: str
    tests: frozenset[str]


def load_requirements(path: Path) -> dict[str, Requirement]:
    """Read and validate the requirement rows of the Markdown catalog.

    Read the UTF-8 file at path and extract active requirement IDs, their
    coverage classifications and documented test function names. For example,
    a row beginning with REQ-MODEL-009 is included, while a retired-ID row
    with a backticked ID is excluded.

    Return requirements keyed by ID. Raise OSError if the file cannot be read
    or ValueError for malformed rows, duplicate IDs or descriptions, invalid
    coverage classifications, unknown references or an empty catalog.
    """
    requirements: dict[str, Requirement] = {}
    descriptions: dict[str, str] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.startswith("| REQ-"):
            continue
        columns = re.split(r"(?<!\\)\|", line)
        if len(columns) != 6:
            raise ValueError(f"Invalid requirement row at {path}:{number}")
        identifier, description, tests, coverage = (
            column.strip() for column in columns[1:-1]
        )
        if not REQUIREMENT_ID.fullmatch(identifier):
            raise ValueError(
                f"Invalid requirement ID {identifier!r} at {path}:{number}"
            )
        if identifier in requirements:
            raise ValueError(
                f"Duplicate requirement ID {identifier} at {path}:{number}"
            )
        description = " ".join(description.split())
        if not description:
            raise ValueError(f"Empty requirement description for {identifier}")
        if description in descriptions:
            raise ValueError(
                f"Duplicate requirement text for {identifier} and "
                f"{descriptions[description]}"
            )
        descriptions[description] = identifier
        status = coverage.split()[0].rstrip(".") if coverage else ""
        if status not in CATALOG_STATUS:
            raise ValueError(
                f"Invalid coverage status for {identifier} at {path}:{number}"
            )
        requirements[identifier] = Requirement(
            identifier,
            CATALOG_STATUS[status],
            frozenset(re.findall(r"`(test_\w+)`", tests)),
        )
    if not requirements:
        raise ValueError(f"No requirements found in {path}")
    for description, identifier in descriptions.items():
        unknown = set(REQUIREMENT_ID.findall(description)) - requirements.keys()
        if unknown:
            raise ValueError(
                f"Unknown requirement reference in {identifier}: "
                f"{', '.join(sorted(unknown))}"
            )
    return requirements


@dataclass
class TestCase:
    """Track the three pytest phases of one collected test case."""

    name: str
    requirements: set[str]
    phases: dict[str, str] = field(default_factory=dict)

    def record(self, report: pytest.TestReport) -> None:
        """Record an outcome, distinguishing errors and expected failures.

        Store the outcome under report.when (setup, call or teardown). A failed
        setup or teardown becomes an error, and pytest's wasxfail metadata
        distinguishes expected failures and unexpected passes from skips and
        ordinary passes. The case is updated in place.
        """
        outcome = report.outcome
        if report.failed and report.when != "call":
            outcome = "error"
        elif hasattr(report, "wasxfail"):
            if report.skipped:
                outcome = "xfailed"
            elif report.passed:
                outcome = "xpassed"
        self.phases[report.when] = outcome

    @property
    def outcome(self) -> str:
        """Return the worst outcome, counting a pass only after teardown.

        Prefer errors and failures over unexpected passes, expected failures
        and skips. Return passed only when all three phases passed. A collected
        case without complete phase results is reported as not run.
        """
        for outcome in ("error", "failed", "xpassed", "xfailed", "skipped"):
            if outcome in self.phases.values():
                return outcome
        if all(
            self.phases.get(phase) == "passed"
            for phase in ("setup", "call", "teardown")
        ):
            return "passed"
        return "not run"


@dataclass
class RequirementResult:
    """Summarize collected evidence for one requirement."""

    requirement: Requirement
    cases: list[TestCase]
    verification_available: bool

    @property
    def counts(self) -> Counter[str]:
        """Count every parametrized case once for this requirement.

        Return a Counter keyed by final case outcome. For example, two passing
        variants and one failing variant produce passed=2 and failed=1.
        """
        return Counter(case.outcome for case in self.cases)

    @property
    def outcome(self) -> str:
        """Return the aggregate outcome of the linked test cases.

        A failure or error in any linked case produces Failed. Return Passed
        only if every linked case passed and the collected function names match
        the documented assignments. Missing or unfinished evidence produces
        Incomplete, while a requirement without documented or collected tests
        produces No tests.
        """
        if not self.cases:
            return "Incomplete" if self.requirement.tests else "No tests"
        counts = self.counts
        if counts["failed"] or counts["error"]:
            return "Failed"
        if counts["passed"] == len(self.cases) and self.requirement.tests == {
            case.name for case in self.cases
        }:
            return "Passed"
        return "Incomplete"

    @property
    def verified(self) -> bool:
        """Require both complete documented coverage and passing evidence.

        Return True only when traceability and collection are valid, the
        catalog classifies coverage as Complete and the aggregate test outcome
        is Passed. A partially covered requirement remains unverified even if
        all its linked cases pass.
        """
        return (
            self.verification_available
            and self.requirement.status == "Complete"
            and self.outcome == "Passed"
        )


def _percentage(count: int, total: int) -> str:
    """Return count as a percentage of total, rounded to one decimal place.

    For example, 207 of 237 yields '87.3%'. A zero total yields '0.0%' so the
    summary can also represent an empty set of results.
    """
    return f"{100 * count / total:.1f}%" if total else "0.0%"


def _percentage_style(share: str) -> str:
    """Return the Rich style for a formatted coverage percentage.

    Percentages at least 90 are green, percentages at least 75 but below 90
    are yellow, and lower values are red. For example, '87.3%' produces
    'bold yellow'. Raise ValueError if share cannot be parsed as a number.
    """
    percentage = float(share.removesuffix("%"))
    if percentage >= 90:
        return "bold green"
    if percentage >= 75:
        return "bold yellow"
    return "bold red"


@dataclass(frozen=True)
class SummaryTable:
    """Render the same summary data as either Markdown or a terminal table."""

    headers: tuple[str, ...]
    rows: list[tuple[str, ...]]

    def markdown(self) -> str:
        """Format the table for the Markdown reports.

        Return the header, column alignment and data rows as a Markdown table.
        Align the first column to the left and subsequent columns to the right.
        Empty data cells remain empty in the exported text.
        """
        alignment = ("---",) + ("---:",) * (len(self.headers) - 1)
        return "\n".join(
            [
                "| " + " | ".join(self.headers) + " |",
                "|" + "|".join(alignment) + "|",
                *("| " + " | ".join(row).rstrip() + " |" for row in self.rows),
            ]
        )

    def rich_table(self) -> Table:
        """Format the table with aligned numbers and colored percentage values.

        Return a Rich Table using the same headers and rows as the Markdown
        export. Right-align numerical columns, highlight percentage cells
        according to the coverage thresholds and show unavailable cells as an
        em dash. The caller's console configuration determines color support.
        """
        table = Table(box=box.ROUNDED, header_style="bold cyan", border_style="dim")
        for index, header in enumerate(self.headers):
            table.add_column(header, justify="right" if index else "left")
        for row in self.rows:
            table.add_row(
                *(
                    Text(value, style=_percentage_style(value))
                    if value.endswith("%")
                    else Text(value or "—")
                    for value in row
                )
            )
        return table


class RequirementsReporter:
    """Collect marker assignments and render Markdown reports at session end."""

    def __init__(
        self,
        requirements: dict[str, Requirement],
        report_path: Path,
        summary_path: Path | None,
    ) -> None:
        """Initialize an empty report for the current pytest session.

        Store the requirement catalog, mandatory detailed report path and
        optional compact summary path. Initialize the collected cases, errors
        and summary sections for this run. Files are created at session finish.
        """
        self.requirements = requirements
        self.report_path = report_path
        self.summary_path = summary_path
        self.cases: dict[str, TestCase] = {}
        self.errors: set[str] = set()
        self.collection_failed = False
        self.summary_sections: list[str | SummaryTable] = []

    @pytest.hookimpl(hookwrapper=True)
    def pytest_collection_modifyitems(
        self, items: list[pytest.Item]
    ) -> Generator[None, None, None]:
        """Capture marker assignments before pytest deselects any test cases.

        Inspect every collected pytest item, including parameter-specific
        markers, and store its function name and distinct requirement IDs by
        node ID. Record invalid marker arguments and unknown IDs as errors.
        Yield once to allow pytest's remaining collection hooks to run after
        the complete set of cases has been saved.
        """
        # Auch später abgewählte Fälle zählen zur Rückverfolgbarkeit, bleiben
        # aber ohne Testergebnis, wenn pytest sie nicht ausführt.
        for item in items:
            ids: set[str] = set()
            for marker in item.iter_markers("requirement"):
                if not marker.args or marker.kwargs:
                    self.errors.add(
                        f"{item.nodeid}: use @pytest.mark.requirement(*ids)"
                    )
                for identifier in marker.args:
                    if (
                        not isinstance(identifier, str)
                        or identifier not in self.requirements
                    ):
                        self.errors.add(
                            f"{item.nodeid}: unknown requirement {identifier!r}"
                        )
                        continue
                    ids.add(identifier)
            name = getattr(item, "originalname", None) or item.name.split("[", 1)[0]
            self.cases[item.nodeid] = TestCase(name, ids)
        yield

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        """Mark verification incomplete when any test module fails collection.

        Set the session's collection failure flag if the collection report
        failed. This prevents a partial collection from verifying requirements,
        even if every collected test passes.
        """
        if report.failed:
            self.collection_failed = True

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """Record setup, execution and teardown outcomes for collected cases.

        Match the pytest report's node ID to a case saved during collection
        and update its phase outcome. Ignore reports that have no matching case.
        """
        if (case := self.cases.get(report.nodeid)) is not None:
            case.record(report)

    def _results(self) -> list[RequirementResult]:
        """Validate the documented test assignments and create requirement results.

        Group collected cases by requirement ID and compare their function
        names with the catalog. Record missing or undocumented links and
        inconsistent coverage classifications as traceability errors.

        Return one result per catalog requirement, including those without
        tests. A collection or traceability error disables verification for
        every result so an incomplete test set cannot imply full coverage.
        """
        linked: dict[str, list[TestCase]] = {
            identifier: [] for identifier in self.requirements
        }
        for case in self.cases.values():
            for identifier in case.requirements:
                linked[identifier].append(case)

        for identifier, requirement in self.requirements.items():
            actual = {case.name for case in linked[identifier]}
            missing = requirement.tests - actual
            undocumented = actual - requirement.tests
            if missing:
                self.errors.add(
                    f"{identifier}: missing collected markers for "
                    f"{', '.join(sorted(missing))}"
                )
            if undocumented:
                self.errors.add(
                    f"{identifier}: undocumented tests "
                    f"{', '.join(sorted(undocumented))}"
                )
            if requirement.status == "Complete" and not actual:
                self.errors.add(
                    f"{identifier}: complete coverage requires linked tests"
                )
            if requirement.status == "Open" and actual:
                self.errors.add(f"{identifier}: open coverage has linked tests")

        available = not self.collection_failed and not self.errors
        return [
            RequirementResult(requirement, linked[identifier], available)
            for identifier, requirement in self.requirements.items()
        ]

    def _summary(
        self, results: list[RequirementResult], exitstatus: int
    ) -> list[str | SummaryTable]:
        """Build the shared requirements coverage and verification summary.

        Aggregate the supplied requirement results and saved case outcomes
        into tables of linked, passed and verified requirements, catalog
        classifications and test results. Include the pytest exit status and
        any traceability errors.

        Return ordered text and SummaryTable sections used by both the terminal
        and Markdown renderers, so the two formats report identical metrics.
        """
        total = len(results)
        linked = sum(bool(result.cases) for result in results)
        passed = sum(result.outcome == "Passed" for result in results)
        verified = sum(result.verified for result in results)
        outcomes = Counter(result.outcome for result in results)
        catalog = Counter(result.requirement.status for result in results)
        cases = Counter(case.outcome for case in self.cases.values())
        unlinked_cases = sum(not case.requirements for case in self.cases.values())
        sections: list[str | SummaryTable] = [
            "## Requirements coverage",
            "",
            SummaryTable(
                ("Metric", "Count", "Share"),
                [
                    ("Defined requirements", str(total), ""),
                    ("Linked to pytest cases", str(linked), _percentage(linked, total)),
                    (
                        "All linked cases passed",
                        str(passed),
                        _percentage(passed, total),
                    ),
                    (
                        "Verified requirements",
                        str(verified),
                        _percentage(verified, total),
                    ),
                ],
            ),
            "",
            "Verification requires complete coverage in the catalog and all linked "
            "test cases passing. Partial coverage remains partial even if every "
            "linked test passes. Requirements without pytest links, including "
            "external verification, are not counted as verified here.",
            "Parameter cases are counted only for their own requirement markers "
            "and any requirement markers shared by the test function.",
            "",
            SummaryTable(
                ("Catalog coverage", "Requirements"),
                [(status, str(catalog[status])) for status in CATALOG_STATUS.values()],
            ),
            "",
            SummaryTable(
                ("Linked test result", "Requirements"),
                [
                    (outcome, str(outcomes[outcome]))
                    for outcome in ("Passed", "Failed", "Incomplete", "No tests")
                ],
            ),
            "",
            SummaryTable(
                ("Test case result", "Cases"),
                [
                    *(
                        (outcome.capitalize(), str(cases[outcome]))
                        for outcome in OUTCOMES
                    ),
                    ("Collected cases", str(len(self.cases))),
                    ("Cases without requirement links", str(unlinked_cases)),
                ],
            ),
            "",
            f"Pytest exit code: {exitstatus}.",
        ]
        if self.collection_failed or self.errors:
            sections.extend(
                [
                    "",
                    "**Verification unavailable due to collection or "
                    "traceability errors.**",
                ]
            )
        if self.errors:
            sections.extend(
                [
                    "",
                    "### Traceability errors",
                    "",
                    *(f"- `{error}`" for error in sorted(self.errors)),
                ]
            )
        return sections

    def _details(self, results: list[RequirementResult]) -> str:
        """Render per-requirement results and cases that did not pass.

        Return Markdown containing one row per supplied requirement result,
        with its catalog status, verification result, individual outcome counts
        and linked function names. Append the node IDs and linked requirements
        of all non-passing cases, including skips, expected failures and
        unexpected passes.
        """
        lines = [
            "",
            "### Results by requirement",
            "",
            "| Requirement | Catalog | Result | Verified | Passed | Failed | "
            "Errors | Skipped | Xfail | Xpass | Not run | Linked tests |",
            "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
        for result in results:
            counts = result.counts
            values = [
                result.requirement.identifier,
                result.requirement.status,
                result.outcome,
                "Yes" if result.verified else "No",
                *(str(counts[outcome]) for outcome in OUTCOMES),
                ", ".join(
                    f"`{name}`" for name in sorted({case.name for case in result.cases})
                )
                or "–",
            ]
            lines.append("| " + " | ".join(values) + " |")
        unsuccessful = [
            (nodeid, case)
            for nodeid, case in self.cases.items()
            if case.outcome != "passed"
        ]
        if unsuccessful:
            lines.extend(["", "### Cases that did not pass", ""])
            for nodeid, case in unsuccessful:
                identifiers = (
                    ", ".join(sorted(case.requirements)) or "No requirement links"
                )
                lines.append(f"- **{case.outcome}** `{nodeid}` ({identifiers})")
        return "\n".join(lines) + "\n"

    def pytest_sessionfinish(self, session: pytest.Session, exitstatus: int) -> None:
        """Write reports even on failures and fail the run for invalid traceability.

        Evaluate the collected results once pytest finishes. If the run would
        otherwise succeed but has invalid traceability, change its exit status
        to TESTS_FAILED. Build the summary for the terminal, write the full
        UTF-8 Markdown report and optionally write the compact summary.

        Create missing report parent directories. File system errors propagate
        if a report cannot be written.
        """
        results = self._results()
        if self.errors and exitstatus == pytest.ExitCode.OK:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
        self.summary_sections = self._summary(results, session.exitstatus)
        summary_text = (
            "\n".join(
                section.markdown() if isinstance(section, SummaryTable) else section
                for section in self.summary_sections
            )
            + "\n"
        )
        self.report_path.parent.mkdir(parents=True, exist_ok=True)
        self.report_path.write_text(
            summary_text + self._details(results), encoding="utf-8"
        )
        if self.summary_path is not None:
            self.summary_path.parent.mkdir(parents=True, exist_ok=True)
            self.summary_path.write_text(summary_text, encoding="utf-8")

    def pytest_terminal_summary(self, terminalreporter: TerminalReporter) -> None:
        """Display the same compact requirements summary in the console.

        Render the saved sections as Rich tables and plain text through the
        pytest terminal reporter. Respect pytest's color setting and display
        the path of the full Markdown report. If no summary has been produced,
        return without writing anything.
        """
        if not self.summary_sections:
            return
        console = Console(
            force_terminal=terminalreporter.hasmarkup,
            color_system="standard" if terminalreporter.hasmarkup else None,
            no_color=not terminalreporter.hasmarkup,
            highlight=False,
        )
        terminalreporter.section("Requirements coverage")
        for section in self.summary_sections[1:]:
            if isinstance(section, SummaryTable):
                with console.capture() as capture:
                    console.print(section.rich_table())
                terminalreporter.write(capture.get())
            else:
                terminalreporter.write_line(section)
        terminalreporter.write_line(
            f"Full requirements report: {self.report_path.resolve()}"
        )


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register requirements reporting configuration and command-line arguments.

    Extend pytest's parser with the automatic report path, explicit detailed
    and compact report paths, catalog override and reporting opt-out. These
    options allow the same plugin to serve local runs and CI workflows.
    """
    parser.addini(
        "requirements_auto_report",
        "Default Markdown report path for a complete serial test collection",
        default="",
    )
    group = parser.getgroup("requirements coverage")
    group.addoption(
        "--requirements-report", type=Path, help="Write the full Markdown report"
    )
    group.addoption(
        "--requirements-summary", type=Path, help="Write the compact Markdown summary"
    )
    group.addoption(
        "--requirements-catalog",
        type=Path,
        help="Path to the Markdown requirements catalog",
    )
    group.addoption(
        "--no-requirements-report",
        action="store_true",
        help="Disable automatic requirements reporting for this run",
    )


def _is_full_collection(config: pytest.Config) -> bool:
    """Detect the configured product test paths without collecting a subset.

    Compare the resolved pytest invocation paths to the configured testpaths.
    Return True only when the nonempty sets match exactly. For example, pytest
    tests matches testpaths=tests, whereas pytest tests/unit does not. A -k
    expression does not change the path comparison.
    """
    testpaths = config.getini("testpaths")
    expected = {(config.rootpath / path).resolve() for path in testpaths}
    selected = {(config.invocation_params.dir / path).resolve() for path in config.args}
    return bool(expected) and selected == expected


def pytest_configure(config: pytest.Config) -> None:
    """Activate automatic reporting for full runs or an explicitly requested report.

    Resolve the report paths from explicit options or the configured default
    for complete serial collections. Load the selected requirement catalog and
    register a RequirementsReporter when reporting is enabled.

    Raise pytest.UsageError for conflicting flags, duplicate output paths,
    explicitly requested parallel reporting or an unreadable or invalid catalog.
    Automatic reporting is skipped for partial, collection-only and parallel
    runs to avoid evaluating incomplete evidence against the full catalog.
    """
    report = config.getoption("--requirements-report")
    summary = config.getoption("--requirements-summary")
    if config.getoption("--no-requirements-report"):
        if report is not None or summary is not None:
            raise pytest.UsageError(
                "--no-requirements-report cannot be combined with report paths"
            )
        return
    parallel = config.getoption("numprocesses", default=0)
    default_report = config.getini("requirements_auto_report")
    if (
        report is None
        and default_report
        and not config.getoption("collectonly")
        and not parallel
        and _is_full_collection(config)
    ):
        report = config.rootpath / default_report
    if report is None:
        if summary is not None:
            raise pytest.UsageError(
                "--requirements-summary requires --requirements-report"
            )
        return
    if parallel:
        raise pytest.UsageError("Requirements coverage requires a serial pytest run")
    if summary is not None and report.resolve() == summary.resolve():
        raise pytest.UsageError(
            "Requirements report and summary paths must be different"
        )
    try:
        catalog = config.getoption("--requirements-catalog") or (
            config.rootpath / "docs/requirements.md"
        )
        requirements = load_requirements(catalog)
    except (OSError, ValueError) as err:
        raise pytest.UsageError(str(err)) from err
    config.pluginmanager.register(RequirementsReporter(requirements, report, summary))
