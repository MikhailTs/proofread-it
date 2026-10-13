# Development

Development uses `uv` with the repository-local `.venv`.

```powershell
uv sync --dev
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\check.ps1
```

The verification script fails fast and reports per-stage and total durations. It validates specification links using full pytest collection, runs the offline suite with revision-bound evidence, generates the specification report, runs Ruff and mypy (application and development tooling), and checks `git diff --check`. A failed pytest run still produces its report before the script returns the failing exit code. To run an individual check:

```powershell
uv run pytest
uv run ruff check .
uv run mypy src tools
```

## Git hooks

Enable the repository-managed hooks once after cloning:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\install-hooks.ps1
```

The installer sets the checkout-local `core.hooksPath` to `.githooks` and refuses to replace a different existing value unless `-Force` is supplied. The `pre-commit` hook runs the fast offline checks: specification structure and full test collection (no execution), whole-checkout Ruff and mypy, then `git diff --cached --check` for the staged diff. The `pre-push` hook runs the complete `scripts/check.ps1`, including the offline pytest suite and specification report. Both hooks can be bypassed with Git's `--no-verify` option and therefore complement human review; this repository currently has no hosted CI workflow. Whole-checkout validation does not certify a partially staged commit: stage a coherent change and review its staged diff.

The fast checks can also be run directly:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\check-fast.ps1
```

## Specification requirements and verification

The full format and change policy are in `specs/SPEC-PROTOCOL.md`, section `atomic-requirements`. The current migration review table is [spec-requirement-migration.md](spec-requirement-migration.md). The product specification remains the sole source of required behavior; reports and test mappings are derived evidence.

```powershell
uv run --no-sync python -m tools.spec_traceability check
uv run --no-sync python -m tools.spec_traceability report
uv run --no-sync python -m tools.spec_traceability report --requirement PR-095
uv run --no-sync pytest -q -p no:cacheprovider --spec-report artifacts/spec-traceability
uv run --no-sync python -m tools.spec_traceability report
```

The default output directory is `artifacts/spec-traceability/` (ignored by Git). `run.json` contains actual execution outcomes; `report.json` and `report.md` combine the complete test inventory, requirement text, manual scenarios, known gaps and matching evidence. A filtered report uses the same default filenames; rerun without `--requirement` for the full view, or use `--output` to keep a separate filtered view. `check` and `report` collect live/native-store cases but never execute tests or fixtures. They do not read API credentials or make API requests. Test modules must keep side effects out of import/collection.

To add or change a requirement:

1. Find the canonical decision section, retain all published addresses, and assign the next unused permanent `PR-*` ID. Put one independently verifiable obligation in a leaf. Declare `Normative`, concrete `Verification`, `Method` and `Applies`; inherit the remaining decision fields. Use `Manual rationale` for `manual` or `mixed`.
2. Inspect actual test assertions. Add a full address to the individual function, or use parameter-specific marks when cases assert different rules:

   ```python
   @pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-095")
   def test_context_intersection():
       ...

   pytest.param(value, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-037"))
   ```

3. Use `spec_exempt(reason="...")` only for a test without a normative product obligation, such as packaging or tooling. Do not use module/class blanket marks. A test may reference several requirements only when its assertions provide evidence for each; a passing file is not evidence for all requirements in a section.
4. For manual verification, add a `manual_cases` record in `specs/verification.toml` with stable ID, full `requirements`, `title`, `owner`, `reason`, `steps` and `expected`. `mixed` requires both a test link and a manual procedure. A procedure's existence is not a recorded pass.
5. Run `check`, the affected tests with `--spec-report`, and `report`. Review whether the assertions cover the changed behavior and its failure cases, not merely whether links resolve. Run the complete check script before handoff. Record semantic acceptance separately in WAL.

Initial gaps are explicit `baseline` allowances plus open `gaps` records. Each names an immutable original requirement/verification fingerprint and a missing dimension (`auto`, `manual`, or known `partial` coverage); the open record adds owner, reason and closure condition. Do not regenerate or silently expand this inventory. New missing links fail checks, and changed requirement criteria invalidate their old allowance. The baseline is compared to the committed HEAD and may only shrink in normal work. Expanding it requires a separate owner decision and an explicitly reviewed change to this baseline guard; it cannot be accomplished by adding an ordinary gap row. Close a gap only after verifying the new evidence; remove its open record and allowance together so it cannot be reopened accidentally.

Manual results use this record shape (replace illustrative values with actual observed evidence):

```toml
[[manual_results]]
id = "MR-20261013-001"
case = "MAN-PR-130"
result = "PASS" # PASS, FAIL, BLOCKED or NOT_RUN
timestamp = "2026-10-13T12:00:00Z"
reviewer = "Project owner"
head = "<HEAD from the report>"
fingerprint = "<input fingerprint from the report>"
evidence = "<recorded observations, command results and relevant application/entry-mode matrix>"
```

Evidence identity includes HEAD and normalized content of specs, source, tests, tools, configuration, automation, scripts, working acceptance docs and dependency/toolchain manifests. WAL, generated reports, caches and manual result records are excluded to avoid self-invalidation. A changed relevant input or revision makes old evidence `STALE`; a run whose inputs change while it executes is also stale. Partial runs leave other cases `NOT_RUN`. `SKIP`, `XFAIL`, `XPASS`, `ERROR` and `FAIL` are not `PASS`. Summaries count links/procedures/gaps and deliberately do not claim a percentage of proven semantic coverage. Historical MVP acceptance records are retained on their original basis and are not imported as current manual results.

## Running the desktop application

Install AutoHotkey v2 and configure the API credential. The shipped schema-version-2 settings use the generic Windows Credential Manager target `ProofreadIt/OpenAIApiKey`. Store or replace it through the hidden interactive prompt:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage-credential.ps1 `
    -Action Set
```

Then launch the application with:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

The startup script does not read or inject the API credential. It only detects standard per-user and system AutoHotkey v2 installations and starts the automation without the key in its environment. If AutoHotkey is in a custom location, pass `-AutoHotkeyPath C:\path\to\AutoHotkey64.exe`. The automation can also be started directly or loaded from an existing AutoHotkey v2 host with `#Include`; all three modes expose the development bindings:

- `Ctrl+Alt+E` uses `default_profile` from `config/settings.json` with `show_full` and opens the validated result window.
- `Ctrl+Alt+Shift+E` uses the same default profile with `copy_final` and places only the validated final text on the clipboard.

The shipped default is `proofread`. Changing `default_profile` changes the profile used by both hotkeys without editing the AutoHotkey script. A custom binding may still select a named profile explicitly with `Invoke("profile_name", "show_full")`; `InvokeDefault("show_full")` uses the configured default. The backend and source-check commands also use `default_profile` when `--profile` is omitted, and `scripts/invoke.ps1` forwards `-Profile` only when supplied.

Each hotkey preserves the current clipboard, copies the selected text with the active application's standard copy command, restores the clipboard, and passes non-empty text to the Python backend. Before touching the clipboard, it checks the editable exclusion lists in `config/settings.json`. `context.exclusions.process_names` contains exact executable basenames, while `context.exclusions.window_title_words` contains whole words to match in window titles; both checks ignore case. The shipped lists block `KeePass.exe` and any window title containing the word `password`. Add, remove, or edit list entries to customize the blocked sources. A blocked action shows a notification, logs the observed source and matched rule, and does not copy the selection, read the API credential, or start the API backend. If the active window, process, or title changes during the check, the action stops and asks the user to select the text and try again. Only one invocation may run at a time. A repeated hotkey is rejected immediately, before the active window or clipboard is read, and shows a short tooltip with `Proofreading is already in progress.` Direct execution and `#Include` hosts share the session-local Windows mutex `Local\ProofreadIt.Invocation`, acquired before source checks or clipboard capture and released when the action ends. The Python backend also holds the non-blocking operating-system lock configured by `concurrency.lock_path`, so direct backend launches cannot overlap. The lock file is a persistent coordination file; its presence alone does not mean an invocation is active, and it does not need to be deleted after a normal or failed run. The backend loads the selected profile, builds one stateless strict-schema request, calls the OpenAI Responses API, validates the returned corrections and final text, and performs the selected action. If copying does not produce text within one second, the backend is not started and a concise error is shown.

Every completed or failed API invocation is appended to `logs/proofread-it.jsonl`. Failures before an API request, including missing credentials and an empty selection, are also recorded when the configured log path can be read. The event contains the selected text and source context, complete logical request, request duration, API status, model output, raw API response, normalized result, SDK retry observations, or safe error detail. Each item in `retry_events` identifies the one-based retry number and whether it followed an HTTP response (including its status code) or a transport failure with no response. Request bodies, headers, and credentials are never copied into retry observations. API keys and authorization fields are redacted, but the remaining log is intentionally sensitive. Keep it private and delete it according to your needs. The `logs/` directory is ignored by Git.

## Development API credential

Python reads the configured credential directly after configuration, concurrency, source, profile, and selection checks pass. The key is passed directly to the OpenAI client; AutoHotkey, PowerShell, `uv`, command arguments, and process environment variables do not receive it.

To remove the configured generic credential, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage-credential.ps1 `
    -Action Remove
```

The same entry can be managed manually in **Credential Manager → Windows Credentials → Generic Credentials**. Use `ProofreadIt/OpenAIApiKey` as the Internet or network address, `OPENAI_API_KEY` as the non-secret username label, and the API key as the password. If a custom schema-version-2 settings file selects another `credential.target`, use that exact target instead.

The retained plaintext-file mode is explicit:

```json
"credential": {"source": "file"}
```

It reads `$env:USERPROFILE\.secrets\openai_token.txt` directly from Python. Existing schema-version-1 settings also select this file for compatibility; their `api_key_env` field is validated but no longer used. Protect the file so only the current Windows user can read it, and never commit it. There is no fallback: manager mode does not read the file when its target is missing, and file mode does not read Credential Manager. Neither source is imported into or deleted from the other.

Run the live checks with:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\test-live.ps1
```

This command verifies direct credential resolution and makes a real, billable OpenAI Responses API request using the model and limits in `config/settings.json`. The network test checks the response envelope and strict proofreading shape without asserting nondeterministic wording. A normal `uv run pytest` remains offline, reads neither real source, and excludes tests marked `live` or `credential_store`. The native store round-trip uses only a unique temporary target and can be run explicitly with:

```powershell
uv run --no-sync pytest -q -p no:cacheprovider -m credential_store `
    tests/windows/test_credential_store.py
```
