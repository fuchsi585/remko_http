# AGENTS.md

Read `README.md` or `README.de.md` for supported devices, setup, and documented
behavior. Integration code lives in `custom_components/remko_http/`.

## Code changes

- Change code only when the user explicitly asks you to apply a change.
- When the user reports a problem, investigate it and show the proposed fix in
  chat. Explain why it addresses the problem, then wait for the user to ask you
  to apply it before editing any code.

## Requirements-first development

- Start functional changes and bug fixes in the integration by identifying the
  affected software requirements in `docs/requirements.md`. Prefer existing,
  general requirements.
  Update them before implementation when the intended behavior changes. Add a
  requirement only for a distinct obligation not already covered. For
  refactoring without behavior changes, retain the requirement text and IDs
  and adjust test assignments and coverage assessments as needed.
- Keep requirements independently verifiable. Split unrelated obligations,
  specify shared rules once, and reference them by their stable IDs. Document
  replaced IDs in the change history without counting them again.
- Derive the relevant tests and expected results from the requirements. Assign
  them using `pytest.mark.requirement`; use parameter-specific markers when
  individual cases verify different requirements.
- Keep the catalog, test assignments, and coverage assessments consistent. A
  passing test does not establish full verification if the requirement is only
  partially covered. Record remaining test gaps explicitly.
- After changes to code or tests outside the example dashboards, run the full
  test suite and review its Requirements Coverage, Requirements Verification,
  and code coverage reports. Include these results and any failing tests in the
  implementation summary.

## Registers and model support

- Check `SMT_Werteuebersicht.xlsx` and available device diagnostics for the
  relevant model and firmware before adding or reassigning a register. Verify
  the register ID, data type, signedness, scale, and unit. A mapping for one
  model does not establish support on another.
- Keep entity definitions in `definitions.py` and message definitions in
  `messages.py`. Reuse the types in `models.py`, the enums in `remko_enums.py`,
  and the codecs in `utils.py`. Use `register_id` for the protocol ID and `key`
  for the entity. Definitions sharing a register ID must use consistent decoding.
- Use `supported_models` to limit entity setup and `register_id_by_model` when
  the same sensor uses different IDs. Use `register_id_by_state` when register
  selection depends on device state. Poll all readable register candidates
  for the supported model. Decoding, entity attributes, and writes must
  resolve the same active ID for the current model and state.
- Group directly read energy sensors in `ENERGY_SENSORS` and calculated energy
  sensors in `CALCULATED_ENERGY_SENSORS`. Poll the readable register definitions
  and calculate derived energy values in `energy.py`.

## Device access and diagnostics

- Contact a physical heat pump or send writes only when asked. Use mocked HTTP
  responses and redacted diagnostic downloads for development. State in the PR
  when a write change was tested only with mocks.
- Keep HTTP communication and response validation in `api.py`. The coordinator
  is responsible for device locking, register resolution, value encoding and
  decoding, verification, and publication. Send entity writes through
  `RemkoCoordinator.async_write_to_pump` and hold the device lock from register
  resolution through readback verification and any publication.
- Keep diagnostic register reads on demand and preserve redaction of the host
  and device identifiers, including the serial number in register `5700`.
- For changes to calculated electrical energy or its storage, check
  `tests/component/test_coordinator.py` and the electrical energy section of the
  README. Preserve the accumulated value through missing readings and verify
  recovery from the saved snapshot and device counter after a restart.

## Entities and documentation

- Update `strings.json` and all files in `translations/` together. Keep the
  climate mode labels in sync with the corresponding select. Update the English
  entity reference in `docs/entities.md` when entities are added, removed, or
  their documented behavior changes. Update README content when changes
  materially affect the documented setup or user-facing behavior. Check
  `docs/remko_dashboard.yaml` and `docs/dashboard_advanced/` when a change
  affects the example dashboards.

## Code conventions

- Keep `try` blocks small. Catch expected exceptions as close as possible to the
  operation that can raise them.
- Rely on Home Assistant's existing validation for action inputs. Add checks
  when data bypasses that validation or when later transformations can make
  previously valid data invalid.
- Put general constants used by multiple modules in `const.py`. Keep constants
  specific to entity definitions or messages in their corresponding module.
  Keep constants used by a single module in that module.
- Write new docstrings in English. For every new function or method, provide
  a detailed docstring describing its purpose and relevant behavior. Document
  parameters, return values, expected exceptions, and side effects where
  applicable. Include examples or explain relevant edge cases when helpful.
- Write comments for new or modified code in German. Explain why the code
  behaves as it does, including the reasoning behind relevant decisions.
  Where applicable, reference the corresponding requirement ID from
  `docs/requirements.md` in the comment.

## Checks and tests

- For changes to code or tests outside the example dashboards, run
  `python -m pip install -r requirements_test.txt` in the project virtual
  environment, then `python -m pytest` and
  `prek run --all-files` from the repository root. Prek runs Ruff linting and
  formatting using the repository configuration. A regular `pytest` run also
  prints the coverage summaries and writes the Markdown reports to
  `.pytest_cache/requirements-coverage.md` and `.pytest_cache/code-coverage.md`.
- Changes limited to the example dashboards and their documentation do not
  require a test run or requirements coverage update. This includes
  `docs/remko_dashboard.yaml` and the YAML package and JavaScript card in
  `docs/dashboard_advanced/`. Review the content, local links, formatting, and
  entity references as applicable.
- For documentation-only changes, check the content, local links, and formatting.
- Tests use `pytest-homeassistant` with the matching Home Assistant version.
  Pure unit tests call register selection, codecs, energy calculation, and
  other pure functions directly. Test HTTP API functions with mocked clients
  in unit tests. Test levels are organized in `tests/unit/`,
  `tests/component/`, `tests/integration/`, and `tests/consistency/`. For Home
  Assistant API changes, follow
  `.github/workflows/compatibility.yml` and run
  `python -m scripts.check_home_assistant_imports` with Home Assistant installed.
  The matrix covers Home Assistant 2024.12.0 with Python 3.12 and latest stable
  with Python 3.14. The regular test workflow uses Python 3.14.
- When changing the requirements reporting code, also run
  `python -m pytest scripts/tests --no-cov` to check the reporting itself.
- Keep the consistency checks for register decoding, entity keys, and
  translations. Fix the underlying mismatch when one fails.
- Use concrete types for parameters in new or modified tests where possible.
  Use `@pytest.mark.usefixtures` when a fixture is needed for setup and the test
  does not use its return value.
- Parametrize tests when several cases exercise the same behavior. Give the
  cases descriptive IDs so failures are easy to identify.

## Git and pull requests

- Use imperative commit subjects. Once a PR is open, coordinate with reviewers
  before amending, squashing, or rebasing commits already pushed to its branch.
- Follow `.github/pull_request_template.md`, including its `manifest.json`
  version checklist for code changes. Retain every section and checklist item,
  including unchecked items.
- Limit dependency bump PRs to changes required by the bump.
- Mark breaking changes in the PR. Describe which existing installations are
  affected and any steps users need to take when upgrading.
- A release tag must point to a commit in the history of `main`. For beta tags,
  the numeric version must match the manifest version (e.g. `1.8.0-beta.4`
  uses manifest version `1.8.0`). Other release tags must match the manifest
  version.
