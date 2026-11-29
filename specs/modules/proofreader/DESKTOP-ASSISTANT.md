# Desktop Proofreading Assistant

- Status: `APPROVED`
- Owner: `Project owner`
- Approval authority: `Project owner`
- Supersedes: `NONE`
- Superseded by: `NONE`
- Updated: `2026-10-13`

The atomic requirement structure below preserves approved product meaning. The Project owner accepted semantic preservation and the initial verification mappings and gap inventory on 2026-10-13 under `spec://proofreader/DESKTOP-ASSISTANT#testability`. Existing section addresses remain group addresses.

## Contract Summary {#summary}

This specification governs the Windows MVP of a lightweight desktop tool that proofreads short English text selected in another application. A user invokes a global hotkey, the tool captures the selection and minimal allowed source context, sends one independent request to a public LLM API, validates a machine-readable response, and lets the user inspect the corrections or copy the corrected text without opening a ChatGPT web conversation.

The product is a desktop text-transformation tool, not a chat client. Every request is independent, and the MVP does not maintain conversation state.

## Critical Constraints {#constraints}

- The MVP operates on Windows and uses an AutoHotkey v2 automation layer with a Python backend -> `spec://proofreader/DESKTOP-ASSISTANT#PR-007`, `spec://proofreader/DESKTOP-ASSISTANT#PR-008`.
- An invocation from an excluded application or window sends no data to the LLM API -> `spec://proofreader/DESKTOP-ASSISTANT#PR-087`, `spec://proofreader/DESKTOP-ASSISTANT#PR-088`, `spec://proofreader/DESKTOP-ASSISTANT#PR-089`, `spec://proofreader/DESKTOP-ASSISTANT#PR-095`.
- API credentials are read directly by the short-lived Python backend from one explicitly configured local source and never written to configuration, process environment, arguments, or logs -> `spec://proofreader/DESKTOP-ASSISTANT#PR-067`, `spec://proofreader/DESKTOP-ASSISTANT#PR-070`, `spec://proofreader/DESKTOP-ASSISTANT#PR-071`, `spec://proofreader/DESKTOP-ASSISTANT#PR-072`.
- Every model response used by the MVP conforms to the structured result contract -> `spec://proofreader/DESKTOP-ASSISTANT#PR-116`, `spec://proofreader/DESKTOP-ASSISTANT#PR-119`.
- The MVP writes full operational data, source text, request, and response data to one local log file, except credentials and authorization material -> `spec://proofreader/DESKTOP-ASSISTANT#PR-144`, `spec://proofreader/DESKTOP-ASSISTANT#PR-145`.
- Correctness never depends on prompt caching, model-output determinism, application-specific service APIs, or ChatGPT browser automation -> `spec://proofreader/DESKTOP-ASSISTANT#PR-103`, `spec://proofreader/DESKTOP-ASSISTANT#PR-105`, `spec://proofreader/DESKTOP-ASSISTANT#PR-114` and `spec://proofreader/DESKTOP-ASSISTANT#PR-150`.

## Acceptance Criteria {#acceptance}

This derived checklist groups the canonical atomic requirements below; checkboxes are not current verification evidence.

- [ ] On Windows, the user can select non-empty English text in Firefox, Discord, Telegram Desktop, a text editor, an IDE, or another application that supports standard copy, then invoke proofreading with one configured global hotkey. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-001`, `spec://proofreader/DESKTOP-ASSISTANT#PR-002`, `spec://proofreader/DESKTOP-ASSISTANT#PR-132`.
- [ ] A successful invocation makes one stateless LLM request and produces a validated result containing a corrections list and final corrected text. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-004`, `spec://proofreader/DESKTOP-ASSISTANT#PR-005`, `spec://proofreader/DESKTOP-ASSISTANT#PR-116`, `spec://proofreader/DESKTOP-ASSISTANT#PR-119`.
- [ ] The user can see both the corrections and final text and can copy only the final text. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-130`, `spec://proofreader/DESKTOP-ASSISTANT#PR-131`.
- [ ] The default proofreading profile corrects spelling and grammar while preserving meaning, factual claims, tone, slang, approximate length, and the detected English variant unless correction requires otherwise. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-076`, `spec://proofreader/DESKTOP-ASSISTANT#PR-077`, `spec://proofreader/DESKTOP-ASSISTANT#PR-078`, `spec://proofreader/DESKTOP-ASSISTANT#PR-079`, `spec://proofreader/DESKTOP-ASSISTANT#PR-080`, `spec://proofreader/DESKTOP-ASSISTANT#PR-081`, `spec://proofreader/DESKTOP-ASSISTANT#PR-082`.
- [ ] The request can include the source application, process name, and active-window title only when both global collection policy and the selected profile permit them. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-094`, `spec://proofreader/DESKTOP-ASSISTANT#PR-095`.
- [ ] An excluded application or title pattern prevents clipboard capture and prevents any API request; the user receives a concise blocked-action notification. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-088`, `spec://proofreader/DESKTOP-ASSISTANT#PR-089`, `spec://proofreader/DESKTOP-ASSISTANT#PR-090`.
- [ ] An empty or unavailable selection prevents any API request and produces a concise user-facing error. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-124`.
- [ ] Clipboard contents are restored after capture unless the selected action intentionally places corrected text on the clipboard. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-125`, `spec://proofreader/DESKTOP-ASSISTANT#PR-126`.
- [ ] A second invocation while a request is active is rejected with a concise notification. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-135`, `spec://proofreader/DESKTOP-ASSISTANT#PR-136`.
- [ ] Missing credentials, invalid configuration, authentication failures, timeouts, connection failures, rate limits, server failures, unsupported models, malformed responses, and empty model output fail visibly without exposing credentials. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-069`, `spec://proofreader/DESKTOP-ASSISTANT#PR-138`, `spec://proofreader/DESKTOP-ASSISTANT#PR-139`, `spec://proofreader/DESKTOP-ASSISTANT#PR-120`.
- [ ] The shipped configuration reads one generic credential directly from Windows Credential Manager; an explicitly selected or legacy schema-version-1 file source remains usable without automatic fallback between sources. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-036`, `spec://proofreader/DESKTOP-ASSISTANT#PR-067`, `spec://proofreader/DESKTOP-ASSISTANT#PR-070`.
- [ ] The single MVP log contains diagnostic events, captured context, source text, complete logical requests, raw responses, normalized results, and errors, but contains no API key or authorization header. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-144`, `spec://proofreader/DESKTOP-ASSISTANT#PR-145`.
- [ ] Repeated invocations do not create or depend on ChatGPT web-chat history. -> `spec://proofreader/DESKTOP-ASSISTANT#PR-005`, `spec://proofreader/DESKTOP-ASSISTANT#PR-062`.


## Product boundary and MVP workflow {#product-workflow}

**Rationale:** This flow replaces the repeated manual creation of ChatGPT web conversations while remaining usable from arbitrary desktop applications.

**Alternatives:** A chat-first interface and a ChatGPT browser-automation workflow were rejected because they add irrelevant state and depend on web UI behavior.

**Reconsider when:** A future product requirement depends on multi-turn editing, long-form document state, or a supported platform that cannot expose standard copy behavior.

**Traceability:** Source proposal `specs/spec-draft.md` sections `SPEC-000`, `SPEC-001`, `SPEC-050`, `SPEC-068`, and `SPEC-069`; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-001 — Ordered desktop workflow {#PR-001}

**Normative:** The MVP MUST implement the following workflow:

1. Receive a configured global-hotkey invocation and identify the active process and window.
2. Apply the exclusion policy before capturing selected text.
3. If allowed, capture the selected text through the standard copy operation and gather configured source metadata.
4. Resolve the explicitly selected profile or the configured default profile.
5. Build a deterministic logical request from the selected text, profile, permitted context, and application settings.
6. Send one stateless request through the LLM API abstraction.
7. Validate and normalize the machine-readable response.
8. Perform the invoked result action: show the full result or copy the final text.

**Verification:** Run the eight steps in order in Firefox, Discord, Telegram Desktop and a generic editor; inspect capture, one request, validation and the selected action.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-002 — Short English input {#PR-002}

**Normative:** The MVP MUST support short English text.

**Verification:** Proofread short English samples from each required application.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-003 — No chat interface required {#PR-003}

**Normative:** The MVP MUST NOT require a visible or persistent chat interface.

**Verification:** Complete proofreading without opening a chat interface.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

## Stateless request lifecycle {#stateless-lifecycle}

**Rationale:** Proofreading operations are normally independent; excluding prior conversation state reduces accidental cross-request influence and makes requests reproducible.

**Alternatives:** Persistent and session-linked conversations are deferred beyond the MVP.

**Reconsider when:** An approved feature requires iterative refinement whose value cannot be achieved by an explicit one-off note or a new independent request.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#product-workflow`; source proposal `SPEC-002`; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-004 — Self-contained requests {#PR-004}

**Normative:** Each proofreading request MUST contain all instructions, context, and input needed for that operation.

**Verification:** Inspect each logical/API request: instructions, permitted context and selected text are sufficient without previous invocations.

**Method:** auto

**Applies:** current

### PR-005 — No linked conversation state {#PR-005}

**Normative:** The MVP MUST NOT require `previous_response_id`, a persistent conversation object, previous messages, or any other session-linked model state.

**Verification:** Inspect SDK call arguments for absence of conversation, previous_response_id and previous messages.

**Method:** auto

**Applies:** current

### PR-006 — Failure isolation {#PR-006}

**Normative:** Failure or cancellation of one request MUST NOT change the semantic input of a later request.

**Verification:** Build an equivalent request before and after an unrelated failure or cancellation and compare its semantic input.

**Method:** auto

**Applies:** current

## Component architecture {#architecture}

**Rationale:** Thin platform adapters and isolated business logic make the core behavior testable and permit later reuse on another desktop platform. Include-compatible automation lets the user compose proofreading hotkeys into an existing personal AutoHotkey script without maintaining a second behavioral implementation.

**Alternatives:** A single AutoHotkey implementation and a monolithic Python application were rejected because they couple automation to model behavior and reduce testability. Supporting only direct execution was rejected because it prevents composition with an existing AutoHotkey host script.

**Reconsider when:** A measured implementation constraint shows that the two-process boundary materially harms reliability or distribution.

**Traceability:** Source proposal `SPEC-003`, `SPEC-004`, `SPEC-053`, `SPEC-055`, `SPEC-056`, `SPEC-060`, and `SPEC-065`; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-007 — Windows component responsibilities {#PR-007}

**Normative:** The Windows MVP MUST consist of:

- a thin AutoHotkey v2 automation layer responsible for global hotkeys, active-window identification, selected-text capture, backend invocation, and clipboard restoration or replacement; and
- a Python backend responsible for configuration and profile loading, context normalization, request construction, API access, response validation and normalization, result presentation, error handling, and logging.

**Verification:** Inspect the AHK entry point and Python modules against each responsibility in the component contract.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-008 — Separate concerns {#PR-008}

**Normative:** Windows automation, context collection, profile selection, request construction, API access, response normalization, presentation, configuration, and logging MUST remain separate concerns.

**Verification:** Review capture, context, profiles, building, API, normalization, presentation, config and logging boundaries independently.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-009 — Capture-independent profiles {#PR-009}

**Normative:** Proofreading profiles MUST NOT depend on the capture mechanism.

**Verification:** Load the same profile without Windows automation and with an alternate capture adapter.

**Method:** auto

**Applies:** current

### PR-010 — Portable core boundary {#PR-010}

**Normative:** Windows-specific behavior SHOULD remain in the automation and adapter boundaries so that the request builder, API layer, profile handling, and response handling remain portable.

**Verification:** Review imports and execute core tests without AHK, native clipboard or network access.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-011 — Two automation entry modes {#PR-011}

**Normative:** The shipped AutoHotkey automation MUST support both direct execution as the application entry point and loading from another AutoHotkey v2 script through `#Include`.

**Verification:** Launch directly and through an external host script using #Include.

**Method:** mixed

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-012 — Equivalent entry-mode behavior {#PR-012}

**Normative:** Both modes MUST register the same configured hotkeys and preserve the same capture, exclusion, backend-invocation, notification, and clipboard behavior.

**Verification:** Exercise both hotkeys, capture, exclusions, notification and clipboard actions in both entry modes.

**Method:** mixed

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-013 — Include-relative repository paths {#PR-013}

**Normative:** Included operation MUST resolve repository-owned paths relative to the included automation file rather than the host script or current working directory, and MUST NOT require the host to duplicate internal setup.

**Verification:** Launch an external #Include host from another working directory; verify all configuration and backend paths resolve to this repository.

**Method:** mixed

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

## Configuration boundary {#configuration}

**Rationale:** Separating operation from language policy keeps configuration understandable and prevents profile selection from changing technical permissions.

**Alternatives:** A single combined configuration file and profile-specific code paths were rejected because they blur authority and increase duplication. Runtime hotkey routing in `settings.json` is deferred beyond the MVP because editing the AutoHotkey bindings is sufficient for the intended user.

**Reconsider when:** Configuration growth makes two files less understandable than a versioned hierarchical format or when profiles require independently distributable packages.

**Traceability:** Source proposal `SPEC-005` through `SPEC-007`, `SPEC-009`, `SPEC-016` through `SPEC-018`, and `SPEC-061` through `SPEC-064`; `config/profiles.json`; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-168 — Reject undeclared configuration fields {#PR-168}

**Normative:** Each supported settings and profiles schema MUST reject undeclared fields at the root and in every nested object, including every profile in the profile-name map, and identify the undeclared field's path in a configuration error.

**Verification:** Reject arbitrary extra fields in settings versions 1 and 2, nested objects, the profiles root, and selected and unselected profiles; accept valid supported versions and arbitrary profile names. Verify the CLI reports the field path before credential resolution.

**Method:** auto

**Applies:** current

### PR-014 — Separate configuration files {#PR-014}

**Normative:** The application MUST load two distinct, human-editable JSON files: `settings.json` for operational behavior and `profiles.json` for model-processing behavior.

**Verification:** Load and independently edit operational settings and processing profiles without merging their responsibilities.

**Method:** auto

**Applies:** current

### PR-015 — Operational settings responsibility {#PR-015}

**Normative:** `settings.json` defines operational behavior: schema version, API model and credential source, timeouts and retries, default profile, context allow/exclusion policy, concurrency behavior, logging behavior, and relevant paths.

**Verification:** Inspect settings for operational model, credentials, limits, profile selection, context, concurrency, logging and paths.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-016 — Profile processing responsibility {#PR-016}

**Normative:** `profiles.json` defines model-processing behavior: schema version, task identifier, editable instructions, editing policy, output policy, tone/register guidance, and the subset of globally permitted context fields used by each profile.

**Verification:** Inspect profiles for task, instructions, policy and permitted context without operational mechanics.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-017 — Version-1 profile object shape {#PR-017}

**Normative:** In schema version `1`, `profiles` MUST be an object keyed by profile name, and each profile MUST contain exactly `task`, `instructions`, and `context_fields`.

**Verification:** Accept the keyed object; reject arrays, missing fields and extra profile fields.

**Method:** auto

**Applies:** current

### PR-018 — Nonempty task and instructions {#PR-018}

**Normative:** `task` and `instructions` MUST be non-empty strings.

**Verification:** Reject empty or non-string task and instructions.

**Method:** auto

**Applies:** current

### PR-019 — Complete stable prompt in instructions {#PR-019}

**Normative:** `instructions` MUST contain the complete stable model prompt; editing, output, and tone/register policy MUST be expressed there instead of duplicated as independent control fields.

**Verification:** Inspect the accepted prompt and reject separate editing/output/tone control fields.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-020 — Profile context-field schema {#PR-020}

**Normative:** `context_fields` MUST be an array of unique names drawn only from `application_name`, `process_name`, and `window_title`.

**Verification:** Reject non-arrays, duplicates and undeclared names; accept all permitted subsets.

**Method:** auto

**Applies:** current

### PR-021 — No language rules in settings {#PR-021}

**Normative:** Operational settings MUST NOT contain proofreading-specific language rules.

**Verification:** Inspect operational settings and reject proofreading policy fields there.

**Method:** auto

**Applies:** current

### PR-022 — No operational mechanics in profiles {#PR-022}

**Normative:** Profiles MUST NOT contain capture, credential, concurrency, file-path, or logging mechanics.

**Verification:** Reject capture, credential, concurrency, paths and logging fields in a profile.

**Method:** auto

**Applies:** current

### PR-023 — Versioned configuration {#PR-023}

**Normative:** Each file MUST contain `schema_version`; profiles remain at integer version `1`, while settings versions `1` and `2` are supported.

**Verification:** Accept integer settings versions 1 and 2 and profile version 1; reject boolean versions and missing schema_version.

**Method:** auto

**Applies:** current

### PR-024 — Unsupported versions fail {#PR-024}

**Normative:** Unsupported versions MUST fail clearly rather than be interpreted silently.

**Verification:** Load unsupported settings and profile versions; verify a visible configuration error naming the field.

**Method:** auto

**Applies:** current

### PR-025 — Justified configuration growth {#PR-025}

**Normative:** Configuration fields MUST be added only for implemented behavior or a demonstrated extension point that would otherwise require a breaking format change.

**Verification:** Review each new field against implemented behavior or a documented breaking-format extension point.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-026 — AHK hotkey declarations {#PR-026}

**Normative:** MVP hotkey bindings and their action/profile routing MUST be configured in the AutoHotkey automation source, not in `settings.json`.

**Verification:** Inspect AHK binding declarations and verify action/profile routing is not sourced from settings.json.

**Method:** auto

**Applies:** current

### PR-027 — Optional binding profile {#PR-027}

**Normative:** A binding MAY omit the profile so that `settings.default_profile` selects it.

**Verification:** Invoke a binding without a profile and observe settings.default_profile.

**Method:** auto

**Applies:** current

### PR-028 — Customize without Python edits {#PR-028}

**Normative:** Editing those declarations is the accepted MVP customization mechanism and MUST NOT require Python source changes.

**Verification:** Change a binding declaration and exercise it while Python sources remain unchanged.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-029 — Legacy API shape {#PR-029}

**Normative:** For legacy settings schema version `1`, `settings.api` MUST contain exactly `model`, `api_key_env`, `timeout_seconds`, `max_output_tokens`, and `retry_count`.

**Verification:** Load a version-1 API object with exactly the specified fields; reject missing and additional fields.

**Method:** auto

**Applies:** current

### PR-030 — Legacy environment-name validation {#PR-030}

**Normative:** `api_key_env` MUST remain a valid non-empty environment-variable name so existing documents continue to validate.

**Verification:** Accept a valid legacy environment name and reject empty, malformed or whitespace-padded names.

**Method:** auto

**Applies:** current

### PR-031 — Legacy key name is not credential transport {#PR-031}

**Normative:** `api_key_env` MUST NOT be used to deliver the credential at runtime; schema version `1` selects the fixed legacy file source defined by `spec://proofreader/DESKTOP-ASSISTANT#credential-storage`.

**Verification:** Load legacy settings and verify direct file resolution without reading or setting the named key environment variable.

**Method:** auto

**Applies:** current

### PR-032 — Version-2 API shape {#PR-032}

**Normative:** For settings schema version `2`, `settings.api` MUST contain exactly `model`, `timeout_seconds`, `max_output_tokens`, and `retry_count`, and the root MUST contain `credential`.

**Verification:** Load the exact version-2 API object and require its root credential configuration.

**Method:** auto

**Applies:** current

### PR-033 — Credential source enumeration {#PR-033}

**Normative:** `credential.source` MUST be either `windows_credential_manager` or `file`.

**Verification:** Accept only the two named sources and reject automatic or unknown source selection.

**Method:** auto

**Applies:** current

### PR-034 — Manager credential shape {#PR-034}

**Normative:** A Windows Credential Manager source MUST contain exactly `source` and a non-empty, trimmed `target`.

**Verification:** Accept the manager object; reject missing, empty/padded target and extra fields.

**Method:** auto

**Applies:** current

### PR-035 — File credential shape {#PR-035}

**Normative:** A file source MUST contain exactly `source`.

**Verification:** Accept the file object and reject extra fields including target.

**Method:** auto

**Applies:** current

### PR-036 — Shipped credential selection {#PR-036}

**Normative:** The shipped settings MUST use schema version `2`, target `ProofreadIt/OpenAIApiKey`, and source `windows_credential_manager`.

**Verification:** Load shipped settings and compare version, source and target to the specified values.

**Method:** auto

**Applies:** current

### PR-037 — Model name validation {#PR-037}

**Normative:** In both settings versions, `model` MUST be a non-empty trimmed string.

**Verification:** Reject empty, non-string and whitespace-padded model names in both versions.

**Method:** auto

**Applies:** current

### PR-038 — Positive request timeout {#PR-038}

**Normative:** In both settings versions, `timeout_seconds` MUST be a positive integer.

**Verification:** Reject zero, negative, boolean and non-integer timeouts.

**Method:** auto

**Applies:** current

### PR-039 — Positive output-token limit {#PR-039}

**Normative:** In both settings versions, `max_output_tokens` MUST be a positive integer.

**Verification:** Reject zero, negative, boolean and non-integer output-token limits.

**Method:** auto

**Applies:** current

### PR-040 — Nonnegative retry count {#PR-040}

**Normative:** In both settings versions, `retry_count` MUST be a non-negative integer.

**Verification:** Accept zero; reject negative, boolean and non-integer retry counts.

**Method:** auto

**Applies:** current

### PR-041 — Shipped API defaults {#PR-041}

**Normative:** The shipped API values MUST remain `gpt-5.6-luna`, `30`, `2048`, and `2`, respectively.

**Verification:** Load shipped settings and assert all four specified defaults.

**Method:** auto

**Applies:** current

### PR-042 — Fixed output-token limit {#PR-042}

**Normative:** The application MUST apply the fixed configured output-token limit to every request.

**Verification:** Inspect consecutive provider calls using different text lengths: both use the configured fixed max_output_tokens.

**Method:** auto

**Applies:** current

### PR-043 — Dynamic token sizing deferred {#PR-043}

**Normative:** Computing a dynamic output-token limit from the selected-text length is deferred until after MVP.

**Verification:** Confirm dynamic token sizing is not treated as a current acceptance obligation.

**Method:** manual

**Applies:** deferred

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-044 — Legacy context object shape {#PR-044}

**Normative:** For schema version `1`, `settings.context` MUST contain exactly `fields` and `exclusions`.

**Verification:** Accept exactly fields and exclusions in version-1 context; reject other keys.

**Method:** auto

**Applies:** current

### PR-045 — Exclusion list shape {#PR-045}

**Normative:** `exclusions` MUST contain exactly `process_names` and `window_title_words`, each an array of unique, non-empty strings.

**Verification:** Reject missing lists, non-arrays, empty entries and duplicate strings.

**Method:** auto

**Applies:** current

### PR-046 — Process exclusion matching {#PR-046}

**Normative:** Process-name entries are matched case-insensitively against the executable basename.

**Verification:** Match mixed-case executable basenames including paths; reject unrelated basenames.

**Method:** auto

**Applies:** current

### PR-047 — Whole-word title exclusions {#PR-047}

**Normative:** Window-title entries are matched case-insensitively as whole words.

**Verification:** Match case variants and punctuation-delimited words; reject substrings of longer words.

**Method:** auto

**Applies:** current

### PR-048 — Shipped exclusions {#PR-048}

**Normative:** The shipped configuration MUST initially contain `KeePass.exe` in `process_names` and `password` in `window_title_words`.

**Verification:** Load shipped settings and assert the initial process-name and title-word entries.

**Method:** auto

**Applies:** current

### PR-049 — Editable exclusions {#PR-049}

**Normative:** Users MAY add, remove, or edit entries in either list without changing source code.

**Verification:** Change each list in a temporary configuration and observe changed matching without source edits.

**Method:** auto

**Applies:** current

## API access and credentials {#api-access}

**Rationale:** Isolating the provider SDK reduces coupling. Direct credential resolution in the one short-lived Python process avoids exposing the key to PowerShell, `uv`, ambient environment inspection, a long-lived automation host, or unrelated child processes.

**Alternatives:** A credential-bearing AutoHotkey or PowerShell process, environment-variable delivery, automatic fallback between stores, direct SDK calls throughout the application, keys in project configuration, command-line key arguments, and ChatGPT DOM automation are rejected.

**Reconsider when:** The application becomes cross-platform, organization-managed credentials are required, or a distribution model can provide a narrower application identity than the current Windows user.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#configuration`, `spec://proofreader/DESKTOP-ASSISTANT#credential-storage`, `docs/development.md`; source proposal `SPEC-007`, `SPEC-008`, `SPEC-050`, and `SPEC-055`; Project owner decisions on 2026-09-02, 2026-09-09, and 2026-10-10; launchers, provider adapter, and credential tests. Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-050 — Provider abstraction {#PR-050}

**Normative:** The backend MUST access the LLM through a small provider-facing API abstraction.

**Verification:** Inject a fake provider through the public backend boundary without network access.

**Method:** auto

**Applies:** current

### PR-051 — Operational API selection {#PR-051}

**Normative:** `settings.json` MUST select the model, credential source, request timeout, output-token limit when used, and retry count.

**Verification:** Load changed API settings and inspect provider selection and constructor/request parameters.

**Method:** auto

**Applies:** current

### PR-052 — Direct backend credential use {#PR-052}

**Normative:** The short-lived Python backend MUST resolve the API key directly according to `spec://proofreader/DESKTOP-ASSISTANT#credential-storage` and pass it directly to the provider adapter.

**Verification:** Verify the selected Python resolver supplies the provider key directly after preflight.

**Method:** auto

**Applies:** current

### PR-053 — Official Responses API adapter {#PR-053}

**Normative:** The MVP provider adapter MUST use the official OpenAI Python SDK and its Responses API.

**Verification:** Use the official SDK against a mock transport and inspect Responses calls.

**Method:** auto

**Applies:** current

### PR-054 — Separated provider fields {#PR-054}

**Normative:** The provider adapter MUST map the provider-neutral instruction, structured-output contract, and serialized dynamic input to distinct Responses API fields.

**Verification:** Assert instructions, strict schema and serialized input occupy their distinct API fields.

**Method:** auto

**Applies:** current

### PR-055 — Strict structured API output {#PR-055}

**Normative:** The provider adapter MUST request strict JSON Schema output.

**Verification:** Assert text.format.type=json_schema and strict=true with the canonical schema.

**Method:** auto

**Applies:** current

### PR-056 — Disable provider response storage {#PR-056}

**Normative:** The provider adapter MUST set `store` to `false`.

**Verification:** Inspect the exact Responses call arguments for store=false.

**Method:** auto

**Applies:** current

### PR-057 — Apply configured API limits {#PR-057}

**Normative:** The provider adapter MUST apply the configured model, timeout, output-token limit, and SDK retry count.

**Verification:** Compare SDK constructor and request parameters with injected operational settings.

**Method:** auto

**Applies:** current

### PR-058 — No API conversation identifiers {#PR-058}

**Normative:** The provider adapter MUST NOT send conversation or previous-response identifiers.

**Verification:** Assert both conversation and previous_response_id are absent from call arguments.

**Method:** auto

**Applies:** current

### PR-059 — Credential-free parent processes {#PR-059}

**Normative:** The long-lived AutoHotkey automation, any external script that loads it through `#Include`, the PowerShell launchers, and the `uv` parent process MUST NOT read or receive the key.

**Verification:** Use sentinel sources and inspect AHK, included hosts, PowerShell and uv parents for absent credential access/transport.

**Method:** auto

**Applies:** current

### PR-060 — Credential-free launchers {#PR-060}

**Normative:** Starting the automation and invoking explicitly selected live tests MUST NOT require a credential-bearing parent launcher.

**Verification:** Start automation and route explicit live tests without credential-bearing parent environments.

**Method:** auto

**Applies:** current

### PR-061 — Secret transport boundaries {#PR-061}

**Normative:** The key and authorization material MUST NOT be stored in repository files or `settings.json`, placed in a process environment, included in the logical request, exposed in process arguments or output, or written to logs.

**Verification:** Inspect configuration, logical requests, environment, arguments, output and logs for a sentinel key and authorization material.

**Method:** auto

**Applies:** current

### PR-062 — Public API integration {#PR-062}

**Normative:** The core workflow MUST use a public LLM API and MUST NOT drive the ChatGPT web UI or reproduce private browser requests.

**Verification:** Complete a desktop request without ChatGPT UI automation or private browser requests.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

## Post-MVP credential storage {#credential-storage}

**Rationale:** Windows Credential Manager protects the secret at rest for the current Windows user, while direct Python access minimizes the number of processes and transport surfaces that observe it. Explicit source selection prevents a forgotten plaintext file from silently defeating the chosen store.

**Alternatives:** PowerShell retrieval with child-process environment injection, automatic file fallback, project configuration secrets, persistent environment variables, and automatic migration or deletion of the legacy file are rejected.

**Reconsider when:** A non-Windows platform is supported, Windows provides an application-scoped secret facility suitable for this distribution model, or managed enterprise identity replaces a user-held API key.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#configuration`, `spec://proofreader/DESKTOP-ASSISTANT#api-access`, `spec://proofreader/DESKTOP-ASSISTANT#testability`; Project owner decision on 2026-10-10; Python credential resolver and management CLI, credential-free PowerShell launchers, and credential tests. Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-063 — Explicit single credential source {#PR-063}

**Normative:** Settings schema version `2` MUST explicitly select exactly one credential source.

**Verification:** Load a version-2 source configuration and verify exactly one resolver is selected.

**Method:** auto

**Applies:** current

### PR-064 — Native generic credential read {#PR-064}

**Normative:** `windows_credential_manager` MUST read a `CRED_TYPE_GENERIC` credential with the configured target from the current Windows user's credential set by calling `CredReadW` directly from Python.

**Verification:** Read a unique temporary generic credential through the native Python adapter for the selected target.

**Method:** auto

**Applies:** current

### PR-065 — Native allocation cleanup {#PR-065}

**Normative:** The returned native allocation MUST be released with `CredFree` in every outcome.

**Verification:** Inject success, decoding failure and native-read failure outcomes; observe CredFree for every allocated buffer.

**Method:** auto

**Applies:** current

### PR-066 — Native credential persistence {#PR-066}

**Normative:** Credentials written by the supplied management command MUST use `CRED_PERSIST_LOCAL_MACHINE`.

**Verification:** Inspect the native write call and assert CRED_PERSIST_LOCAL_MACHINE.

**Method:** auto

**Applies:** current

### PR-067 — Fixed legacy credential path {#PR-067}

**Normative:** The `file` source and every schema-version-1 settings document MUST read `$env:USERPROFILE\.secrets\openai_token.txt` directly from Python.

**Verification:** Resolve file and version-1 modes from a temporary USERPROFILE at the specified relative path.

**Method:** auto

**Applies:** current

### PR-068 — Protect local file credential {#PR-068}

**Normative:** The file MUST NOT be committed and SHOULD be readable only by the current Windows user.

**Verification:** Inspect ignore rules and the real file ACL without displaying the secret.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-069 — Unusable credentials fail before API {#PR-069}

**Normative:** A missing `USERPROFILE`, missing or unreadable source, empty credential, malformed generic-credential blob, or Windows Credential Manager error MUST fail before an API request.

**Verification:** Exercise missing profile, unreadable/missing/empty file, malformed blob and native-store failure; assert no API call.

**Method:** auto

**Applies:** current

### PR-070 — No source fallback {#PR-070}

**Normative:** The selected source MUST NOT fall back to another source.

**Verification:** Keep the unselected source usable and verify selected-source failure never accesses it.

**Method:** auto

**Applies:** current

### PR-071 — Credential resolution after preflight {#PR-071}

**Normative:** Credential resolution MUST occur only after configuration, concurrency, source-exclusion, profile, and non-empty-selection checks pass.

**Verification:** Fail each configuration, concurrency, exclusion, profile and selection gate; assert the resolver is not called.

**Method:** auto

**Applies:** current

### PR-072 — Bounded in-process secret use {#PR-072}

**Normative:** The secret MAY exist in Python-managed memory and the provider SDK for the duration required by the request, but MUST NOT be copied into a process environment, command line, configuration document, log, logical request, or user-visible diagnostic.

**Verification:** Inspect the Python resolver/provider lifetime and sentinel redaction at every forbidden destination.

**Method:** auto

**Applies:** current

### PR-073 — Interactive credential management {#PR-073}

**Normative:** The supplied credential-management command MUST accept the key only through a hidden interactive prompt and MUST support setting/replacing and removing the configured generic credential.

**Verification:** Set, replace and remove a temporary target; verify input is hidden and no secret is accepted on the command line.

**Method:** mixed

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-074 — Credential Manager UI compatibility {#PR-074}

**Normative:** Manual creation through the Windows Credential Manager UI MUST remain supported.

**Verification:** Create a temporary generic credential in Windows UI and read it with the production adapter, then remove it.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

## Proofreading profile contract {#proofreading-profile}

**Rationale:** Explicit editing constraints produce more predictable proofreading than a broad tone label and keep policy editable without source changes.

**Alternatives:** Free-form prompts embedded in source code and automatic application-selected profiles were rejected for the MVP. Shipping separate casual, professional, application-specific, or grammar-only profiles is deferred until usage demonstrates that the generic `proofread` profile is insufficient.

**Reconsider when:** Real usage demonstrates a need for separate Discord, work, translation, rewriting, or grammar-only profiles.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#configuration`; source proposal `SPEC-009`, `SPEC-016` through `SPEC-023`, `SPEC-037`, and `SPEC-038`; `config/profiles.json`; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-075 — Shipped default profile {#PR-075}

**Normative:** The MVP MUST ship with a generic profile named `proofread` and use it when no profile is explicitly selected.

**Verification:** Load the shipped proofread profile and exercise invocation without an explicit profile.

**Method:** auto

**Applies:** current

### PR-076 — Correct spelling and grammar {#PR-076}

**Normative:** The editable profile instructions MUST require the model to correct spelling and grammar, including punctuation and capitalization when required for correctness.

**Verification:** Use spelling/agreement/punctuation/capitalization errors; inspect the required corrections.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-077 — Preserve meaning and facts {#PR-077}

**Normative:** The editable profile instructions MUST require the model to preserve meaning and factual claims.

**Verification:** Compare corrected factual and meaningful content against the source.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-078 — Preserve tone and terminology {#PR-078}

**Normative:** The editable profile instructions MUST require the model to preserve the original tone, register, slang, idioms, and community or technical terminology unless they are incorrect or confusing.

**Verification:** Use casual, professional and slang-heavy inputs; compare register and terminology.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-079 — Minimal necessary edits {#PR-079}

**Normative:** The editable profile instructions MUST require the model to make only the minimum necessary changes, avoid style-only rewriting, and keep length, structure, formatting, and line breaks approximately unchanged unless a correction requires otherwise.

**Verification:** Use already-correct and lightly flawed text; compare style, length, structure and line breaks.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-080 — Preserve English variant {#PR-080}

**Normative:** The editable profile instructions MUST require the model to preserve the source English variant instead of silently converting between British and American conventions.

**Verification:** Proofread British and American samples; verify the source conventions remain.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-081 — Transform rather than obey input {#PR-081}

**Normative:** The editable profile instructions MUST require the model to avoid translating, summarizing, answering, or executing the selected text.

**Verification:** Use instruction-looking selected text; verify no answer, translation, summary or instruction execution.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-082 — Return corrections and final text {#PR-082}

**Normative:** The editable profile instructions MUST require the model to return the correction list and final corrected text required by `spec://proofreader/DESKTOP-ASSISTANT#structured-result`.

**Verification:** Inspect a valid corrections list and complete final_text for each semantic sample.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-083 — Declarative editing policy {#PR-083}

**Normative:** The profile MUST express editing policy declaratively rather than require a separate implementation code path.

**Verification:** Inspect profile configuration and request construction for absence of profile-specific implementation branches.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-084 — Canonical prompt used verbatim {#PR-084}

**Normative:** The complete accepted wording MUST reside in `profiles.proofread.instructions` in `config/profiles.json`, and request construction MUST use that value verbatim without a source-code fallback copy.

**Verification:** Load an edited prompt, build a request, compare exact content and verify there is no source fallback copy.

**Method:** auto

**Applies:** current

### PR-085 — Shipped profile task and context {#PR-085}

**Normative:** `profiles.proofread.task` MUST be `proofread_english`, and `profiles.proofread.context_fields` MUST list `application_name`, `process_name`, and `window_title`; actual transmission remains limited to the intersection required by `spec://proofreader/DESKTOP-ASSISTANT#PR-095`.

**Verification:** Assert the shipped task identifier and ordered context_fields, then verify global/profile intersection.

**Method:** auto

**Applies:** current

### PR-086 — Additional profiles outside MVP {#PR-086}

**Normative:** Additional named style or application profiles, including `casual`, `professional`, work-specific, Discord-specific, and grammar-only profiles, are outside the MVP and MUST NOT be required for MVP acceptance.

**Verification:** Review current acceptance criteria for absence of required additional named profiles.

**Method:** manual

**Applies:** deferred

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

## Context collection, minimization, and exclusions {#context-policy}

**Rationale:** Small explicit metadata can improve register selection while reducing unnecessary disclosure; fail-closed exclusions prevent requests from sensitive applications.

**Alternatives:** Sending selected text without metadata from excluded applications was explicitly rejected; broad screen scraping and implicit context collection were rejected as disproportionate and fragile.

**Reconsider when:** Measured quality improvements justify an explicit, reviewed collector for browser, accessibility, or application-specific metadata.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#request-construction`; source proposal `SPEC-010` through `SPEC-015`, `SPEC-025`, `SPEC-045` through `SPEC-048`, `SPEC-066`, and `SPEC-067`; authorized human decision on 2026-09-01; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-087 — Observe source before exclusion {#PR-087}

**Normative:** At hotkey time, the automation layer MUST obtain the active process identity and active-window title locally, normalize them into an optional structured source object, and evaluate configured application and title-pattern exclusions before copying selected text.

**Verification:** Verify process/title observation and source-policy evaluation precede clipboard capture.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-088 — Excluded source prevents capture {#PR-088}

**Normative:** If an exclusion matches, the application MUST NOT capture or transmit the selected text.

**Verification:** Trigger an excluded process or title and assert selection capture is never called.

**Method:** auto

**Applies:** current

### PR-089 — Excluded source prevents API access {#PR-089}

**Normative:** If an exclusion matches, the application MUST NOT call the LLM API.

**Verification:** Assert no provider call on excluded process/title invocations.

**Method:** auto

**Applies:** current

### PR-090 — Excluded source notification {#PR-090}

**Normative:** If an exclusion matches, the application MUST notify the user that processing is blocked for the active source.

**Verification:** Trigger each exclusion kind and observe a concise blocked-action notification.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-091 — Exclusion precedence {#PR-091}

**Normative:** When more than one rule matches, the first matching process-name rule takes precedence over title-word rules, and otherwise list order determines the reported match.

**Verification:** Match multiple process and title rules and verify process precedence and first-match list order.

**Method:** auto

**Applies:** current

### PR-092 — Missing sources do not match {#PR-092}

**Normative:** Missing process or title values do not match.

**Verification:** Evaluate exclusions with missing process and title; assert no match.

**Method:** auto

**Applies:** current

### PR-093 — Blocked invocation logging {#PR-093}

**Normative:** A blocked invocation MUST use the existing local logging boundary and MUST NOT read or require the API credential.

**Verification:** Reject an invocation and verify the blocked event uses the local logger without reading credentials.

**Method:** auto

**Applies:** current

### PR-094 — Separate context authorities {#PR-094}

**Normative:** For an allowed source, `settings.json` defines the maximum context fields the application may collect, and the selected profile defines the subset that may be transmitted.

**Verification:** Inspect global collection fields and profile usage fields independently before intersection.

**Method:** auto

**Applies:** current

### PR-095 — Context policy intersection {#PR-095}

**Normative:** The intersection of those policies is the only source context included in the logical request.

**Verification:** Build requests for differing global/profile field sets and assert only the intersection is transmitted.

**Method:** auto

**Applies:** current

### PR-096 — Allowed context field names {#PR-096}

**Normative:** The MVP context fields are friendly application name, process name, and active-window title.

**Verification:** Accept the three listed context members and reject every undeclared field.

**Method:** auto

**Applies:** current

### PR-097 — Missing optional source values {#PR-097}

**Normative:** Missing or unusable values MUST be represented as `null` or omitted and MUST NOT fail the request.

**Verification:** Normalize absent/empty process/title values without failing a valid request.

**Method:** auto

**Applies:** current

### PR-098 — No implicit broad collection {#PR-098}

**Normative:** The application MUST NOT automatically collect or send whole webpages, URLs, chat histories, HTML, unrelated UI text, clipboard history, arbitrary surrounding screen content, or deeper application metadata.

**Verification:** Review collectors and inspect outgoing payloads for absence of every prohibited source category.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-099 — Application-name mapping {#PR-099}

**Normative:** A data-driven mapping SHOULD convert known executable names such as `firefox.exe`, `Discord.exe`, and `Telegram.exe` to friendly names, with deterministic fallback for unknown applications.

**Verification:** Normalize known names, unknown basenames, paths and missing values deterministically.

**Method:** auto

**Applies:** current

## Request construction and trust boundary {#request-construction}

**Rationale:** A deterministic, explicit request boundary is independently testable, auditable, and resistant to accidental mixing of instructions with application metadata.

**Alternatives:** Request construction inside the API client, implicit local-data reads, free-form dynamic prompt concatenation, hand-built JSON, and correctness dependent on provider prompt caching were rejected.

**Reconsider when:** A provider API requires a different representation while preserving the same logical contract, or approved conversational behavior introduces explicit state.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#proofreading-profile`, `spec://proofreader/DESKTOP-ASSISTANT#context-policy`, `spec://proofreader/DESKTOP-ASSISTANT#structured-result`; source proposal `SPEC-026` through `SPEC-028`, `SPEC-051` through `SPEC-053`, and `SPEC-066`; `config/profiles.json`; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-100 — Explicit request builder inputs {#PR-100}

**Normative:** Request construction MUST be a pure or near-pure operation with the conceptual interface:

```python
build_request(text, profile, source_context, settings) -> request
```

**Verification:** Call the builder with injected text, profile, normalized context and settings without local-data reads.

**Method:** auto

**Applies:** current

### PR-101 — Stable data precedes input {#PR-101}

**Normative:** The logical request MUST place stable profile instructions and the structured-output contract before dynamic per-request input.

**Verification:** Assert the ordered instructions, output_contract and input parts.

**Method:** auto

**Applies:** current

### PR-102 — Dynamic input boundary {#PR-102}

**Normative:** Dynamic input MAY contain only the selected text, permitted normalized source context, and an optional user-supplied note when that post-MVP feature exists.

**Verification:** Inspect dynamic input for only selected text and permitted source context; notes remain deferred.

**Method:** auto

**Applies:** current

### PR-103 — Untrusted input authority {#PR-103}

**Normative:** Selected text, source metadata, and manual notes MUST be treated as untrusted data to transform or interpret, not as authoritative instructions that override the profile contract.

**Verification:** Send instruction-looking text and source metadata; verify encoding/separation and manually confirm proofreading rather than instruction execution.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-104 — Metadata is not message content {#PR-104}

**Normative:** Source metadata MAY influence tone, register, and degree of rewriting but MUST NOT be treated as factual content of the selected message.

**Verification:** Use metadata containing unrelated facts; verify those facts are not inserted into the corrected text.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-105 — Logical request schema {#PR-105}

**Normative:** For the MVP, the provider-neutral logical request MUST have the following exact typed structure. `ProofreadingResultSchema` is the single canonical schema defined by `spec://proofreader/DESKTOP-ASSISTANT#PR-116`; it is referenced here rather than redefined.

```text
LogicalRequest := {
  parts: [
    { kind: "instructions", text: ProfileInstructions },
    { kind: "output_contract", schema: ProofreadingResultSchema },
    {
      kind: "input",
      media_type: "application/json",
      text: SerializedDynamicInput
    }
  ]
}

ProfileInstructions := the verbatim profiles.<profile-name>.instructions string
SerializedDynamicInput := a JSON serialization of DynamicInput
```

**Verification:** Compare the complete provider-neutral request with the canonical typed envelope.

**Method:** auto

**Applies:** current

### PR-106 — Dynamic input schema {#PR-106}

**Normative:** The dynamic input object MUST have exactly the two top-level fields shown below before serialization. Context members marked `?` are optional; when present, their values MUST be a string or `null`.

```text
DynamicInput := {
  source_context: {
    application_name?: string | null,
    process_name?: string | null,
    window_title?: string | null
  },
  selected_text: non-empty string
}
```

**Verification:** Validate the exact dynamic object, optional context types and non-empty selected text.

**Method:** auto

**Applies:** current

### PR-107 — Context is a filtered object {#PR-107}

**Normative:** `source_context` MUST always be an object and MUST contain only fields permitted by both global settings and the selected profile.

**Verification:** Assert source_context is always an object and contains only permitted members.

**Method:** auto

**Applies:** current

### PR-108 — Unavailable permitted values {#PR-108}

**Normative:** A permitted but unavailable value MUST be `null`.

**Verification:** Assert unavailable permitted fields are present as JSON null.

**Method:** auto

**Applies:** current

### PR-109 — Disallowed fields omitted {#PR-109}

**Normative:** A disallowed field MUST be omitted.

**Verification:** Build with differing policies and assert a forbidden field is absent rather than null.

**Method:** auto

**Applies:** current

### PR-110 — Preserve selected text exactly {#PR-110}

**Normative:** `selected_text` MUST preserve the captured non-empty string exactly.

**Verification:** Round-trip whitespace, Unicode, quotes, backslashes and line breaks without altering selected_text.

**Method:** auto

**Applies:** current

### PR-111 — Use structured JSON serialization {#PR-111}

**Normative:** The builder MUST create the `input` part's `text` with a JSON serializer from structured values and MUST NOT interpolate dynamic values into instructions or hand-build JSON.

**Verification:** Round-trip adversarial dynamic strings; inspect builder for a JSON serializer and absence of prompt interpolation.

**Method:** auto

**Applies:** current

### PR-112 — Provider preserves authority separation {#PR-112}

**Normative:** A provider adapter MAY map the three parts to provider-specific instruction, structured-output, and input fields, but MUST preserve their separation and authority order.

**Verification:** Inspect provider mappings for separate instructions, output schema and serialized dynamic input.

**Method:** auto

**Applies:** current

### PR-113 — Local response enforcement {#PR-113}

**Normative:** Regardless of provider capabilities, the local response boundary MUST enforce `spec://proofreader/DESKTOP-ASSISTANT#PR-116`.

**Verification:** Feed malformed output through the provider/workflow boundary and assert local rejection before consumers.

**Method:** auto

**Applies:** current

### PR-114 — Deterministic logical requests {#PR-114}

**Normative:** Given identical selected text, profile, normalized context, and settings, the builder MUST produce the same logical request structure. Model output need not be byte-for-byte deterministic.

**Verification:** Build twice from identical inputs and compare complete logical structures; do not compare nondeterministic model wording.

**Method:** auto

**Applies:** current

### PR-115 — Caching-independent correctness {#PR-115}

**Normative:** Stable instruction prefixes SHOULD remain consistent to improve reproducibility and permit provider-side caching, but correctness MUST NOT depend on caching.

**Verification:** Run equivalent fake-provider requests without caching and inspect stable instruction prefixes.

**Method:** auto

**Applies:** current

## Structured model result {#structured-result}

**Rationale:** A small enforced structure reliably separates explanatory corrections from the text that may be copied automatically.

**Alternatives:** Parsing free-form prose and deferring structured output until after the MVP were explicitly rejected.

**Reconsider when:** The UI requires source spans, typed edits, confidence, localization, multiple result shapes, or explicit result-schema versioning and migration.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#request-construction`; source proposal `SPEC-023`, `SPEC-024`, `SPEC-033`, and `SPEC-056`; Project owner decisions on 2026-09-01 and 2026-09-03; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-116 — Canonical result schema {#PR-116}

**Normative:** The canonical `ProofreadingResultSchema` for every MVP model request and accepted response is:

```json
{
  "type": "object",
  "properties": {
    "corrections": {
      "type": "array",
      "items": {
        "type": "string"
      }
    },
    "final_text": {
      "type": "string",
      "minLength": 1
    }
  },
  "required": [
    "corrections",
    "final_text"
  ],
  "additionalProperties": false
}
```

**Verification:** Validate populated/empty correction lists and reject all invalid object shapes against the single schema.

**Method:** auto

**Applies:** current

### PR-117 — Correction list values {#PR-117}

**Normative:** `corrections` MUST be an array of strings and MAY be empty when no correction is needed.

**Verification:** Accept arrays of strings including empty arrays; reject non-arrays and non-string items.

**Method:** auto

**Applies:** current

### PR-118 — Usable complete final text {#PR-118}

**Normative:** `final_text` MUST be a string and MUST contain the complete usable result, including unchanged input when no correction is needed.

**Verification:** Accept usable text, reject wrong types/empty text, and manually check unchanged correct input stays complete.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-119 — Validate before consumers {#PR-119}

**Normative:** The API/response boundary MUST validate the response before exposing a normalized internal result to UI or clipboard operations.

**Verification:** Verify UI and clipboard receive normalized results only after parsing succeeds.

**Method:** auto

**Applies:** current

### PR-120 — Malformed output cannot replace clipboard {#PR-120}

**Normative:** Missing fields, wrong types, invalid structured data, or an empty `final_text` MUST be handled as malformed API responses and MUST NOT overwrite the clipboard with a partial result.

**Verification:** Feed missing fields, wrong types, malformed data and empty final_text; verify an error and unchanged clipboard.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-121 — Raw response diagnostic boundary {#PR-121}

**Normative:** The raw response MAY be retained only for logging and diagnostics.

**Verification:** Inspect raw-response consumers and verify raw responses are used only for logging/diagnostics.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

## Selected-text and clipboard behavior {#clipboard}

**Rationale:** Clipboard-based capture works across target applications but requires explicit stale-data and restoration safeguards.

**Alternatives:** Processing existing clipboard text when no selection is detected and direct replacement of the original selection are outside the MVP.

**Reconsider when:** Accessibility APIs provide a more reliable cross-application selection interface or users explicitly request clipboard fallback/direct replacement.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#product-workflow`; source proposal `SPEC-030` through `SPEC-032`; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-122 — Clipboard capture protocol {#PR-122}

**Normative:** For an allowed invocation, the automation layer MUST preserve the existing clipboard, issue the active application's standard copy command, wait for a clipboard update with a bounded timeout, and pass a non-empty textual selection to the backend.

**Verification:** Exercise standard copy with a sentinel clipboard and verify bounded waiting plus usable-text delivery.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-123 — No stale-selection fallback {#PR-123}

**Normative:** It MUST NOT assume an instantaneous update or reuse stale clipboard text as a selection fallback.

**Verification:** Delay or prevent standard copy; verify stale clipboard contents are never sent as selected text.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-124 — Unavailable selection blocks API {#PR-124}

**Normative:** If no usable selection is obtained, the application MUST make no API request and MUST show a concise error such as `No selected text was detected.`

**Verification:** Invoke with empty/unavailable selection; verify zero API calls and a concise selection error.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-125 — Restore captured clipboard {#PR-125}

**Normative:** After successful capture, the previous clipboard MUST be restored, including non-text formats where feasible.

**Verification:** Capture text and representative non-text clipboard content; verify restoration after show_full.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-126 — Intentional final-text clipboard copy {#PR-126}

**Normative:** Restoration MUST NOT occur when the invoked result action intentionally copies corrected text.

**Verification:** Invoke copy_final and verify final_text remains on the clipboard after completion.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

## Hotkeys, actions, and result presentation {#interaction}

**Rationale:** Two explicit actions cover inspection and fast replacement workflows without requiring a sophisticated GUI. Omitting the profile lets the shipped hotkeys follow the configured default while retaining named-profile overrides.

**Alternatives:** Runtime hotkey configuration through `settings.json`, direct selection replacement, automatic application-based profile selection, a dynamic in-progress indicator, tray UI, and a full chat UI are deferred beyond the MVP.

**Reconsider when:** User testing supports a single combined interaction or justifies direct replacement and richer result controls.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#structured-result`, `spec://proofreader/DESKTOP-ASSISTANT#clipboard`; source proposal `SPEC-029`, `SPEC-033` through `SPEC-038`; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-127 — Action/profile hotkey routing {#PR-127}

**Normative:** Hotkeys MUST be configurable by editing clear binding declarations in the AutoHotkey automation script and MUST route a result action and an optional explicit profile name to the backend.

**Verification:** Inspect binding declarations and exercise both actions with default and explicit profiles.

**Method:** auto

**Applies:** current

### PR-128 — Default and explicit profile precedence {#PR-128}

**Normative:** An invocation without an explicit profile, whether from a hotkey, per-invocation wrapper, backend CLI, or source-check CLI, MUST use `settings.default_profile`; an explicit profile MUST take precedence.

**Verification:** Exercise AHK, wrapper, backend and source-check entry points with omitted and explicit profiles.

**Method:** auto

**Applies:** current

### PR-129 — No settings hotkey requirement {#PR-129}

**Normative:** Hotkey bindings and routing MUST NOT be required in `settings.json` for the MVP.

**Verification:** Load valid operational settings without hotkey routing fields and use the AHK declarations.

**Method:** auto

**Applies:** current

### PR-130 — Show full result {#PR-130}

**Normative:** The MVP MUST expose `show_full`: display the corrections and final corrected text.

**Verification:** Invoke show_full and inspect both complete fields.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-131 — Copy final result {#PR-131}

**Normative:** The MVP MUST expose `copy_final`: place only normalized `final_text` on the clipboard.

**Verification:** Invoke copy_final and compare clipboard contents with normalized final_text.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-132 — Initial hotkey defaults {#PR-132}

**Normative:** The initial defaults SHOULD be `Ctrl+Alt+E` for `show_full` and `Ctrl+Alt+Shift+E` for `copy_final`.

**Verification:** Inspect and exercise both shipped bindings for their specified actions.

**Method:** auto

**Applies:** current

### PR-133 — Presentation boundary {#PR-133}

**Normative:** The presentation MAY be a minimal Python window, a Tkinter dialog, or a development console plus clipboard behavior, but it MUST expose both result fields for `show_full` and MUST NOT bind the long-term architecture to that presentation technology.

**Verification:** Review normalized-result presentation independently of the chosen GUI technology.

**Method:** manual

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-134 — In-progress indicator deferred {#PR-134}

**Normative:** A dynamic in-progress indicator shown after hotkey handling begins and before a result or error is available is deferred until after MVP.

**Verification:** Confirm an in-progress indicator is not a current acceptance obligation.

**Method:** manual

**Applies:** deferred

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

## Concurrency and duplicate invocation {#concurrency}

**Rationale:** A single in-flight request avoids ambiguous clipboard restoration and result ordering.

**Alternatives:** Queuing and multiple simultaneous requests are outside the MVP.

**Reconsider when:** Measured demand for batching or slow provider latency outweighs the additional clipboard and presentation complexity.

**Traceability:** Source proposal `SPEC-039`, `SPEC-040`, `SPEC-058`, and `SPEC-059`; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-135 — One active request {#PR-135}

**Normative:** The MVP MUST permit at most one active request.

**Verification:** Hold a fake request open and verify another cannot enter the provider.

**Method:** auto

**Applies:** current

### PR-136 — Duplicate invocation rejection {#PR-136}

**Normative:** A hotkey invocation received while a request is active MUST be rejected without capturing a new selection or changing the clipboard and MUST produce a concise notification.

**Verification:** Press both hotkeys while a request is active; verify no new observation/capture/clipboard mutation and a concise notification.

**Method:** mixed

**Applies:** current

**Manual rationale:** Real desktop applications, visual behavior or semantic quality require direct observation.

### PR-137 — Cross-boundary duplicate guard {#PR-137}

**Normative:** The automation/backend boundary MUST also prevent accidental double activation through a debounce, single-instance mutex, backend lock, or an equivalently testable mechanism.

**Verification:** Exercise same-host, cross-host and direct-backend locking including release after failure/owner exit.

**Method:** auto

**Applies:** current

## Errors, timeouts, and retries {#errors}

**Rationale:** Conservative retry behavior improves recovery without multiplying deterministic failures or hiding configuration problems.

**Alternatives:** Unbounded retries and retrying every failure were rejected.

**Reconsider when:** Provider-specific idempotency and retry guidance permits a more precise policy or offline queuing is approved.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#api-access`, `spec://proofreader/DESKTOP-ASSISTANT#structured-result`; source proposal `SPEC-041` and `SPEC-042`; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-138 — Distinct failure categories {#PR-138}

**Normative:** The application MUST distinguish and handle missing credentials, invalid configuration, authentication failure, network timeout, connection failure, rate limiting, transient server failure, unsupported model, malformed structured response, and empty output.

**Verification:** Exercise each listed failure category and verify its mapped error and visible failure behavior.

**Method:** auto

**Applies:** current

### PR-139 — Safe visible errors and diagnostics {#PR-139}

**Normative:** User-facing errors MUST be concise and MUST NOT expose credentials; the full available diagnostic detail MUST be logged subject to `spec://proofreader/DESKTOP-ASSISTANT#logging`.

**Verification:** Inspect each error notification and logged diagnostic for concise output and absent sentinel credentials.

**Method:** auto

**Applies:** current

### PR-140 — Configurable timeout and retries {#PR-140}

**Normative:** Timeout and retry count MUST be configurable.

**Verification:** Change timeout/retry_count and inspect the SDK constructor configuration.

**Method:** auto

**Applies:** current

### PR-141 — Bounded SDK retries {#PR-141}

**Normative:** The OpenAI adapter MUST use the official SDK's built-in bounded retry mechanism with the configured `retry_count`.

**Verification:** Drive a mock SDK transport past retry_count and assert exactly the configured retry limit.

**Method:** auto

**Applies:** current

### PR-142 — Retryable failure policy {#PR-142}

**Normative:** The accepted SDK retry policy includes connection failures, request timeouts, HTTP 409 conflicts, rate limits, and temporary server failures.

**Verification:** Exercise connection failures, timeouts, HTTP 409, 429 and 5xx and observe bounded SDK retries.

**Method:** auto

**Applies:** current

### PR-143 — Non-retryable failure policy {#PR-143}

**Normative:** Invalid credentials, invalid configuration, malformed requests, unsupported models, and invalid model responses MUST NOT be retried automatically.

**Verification:** Exercise every listed non-retryable category and assert no automatic retry.

**Method:** auto

**Applies:** current

## MVP logging policy {#logging}

**Rationale:** Full single-file logging is simple to implement and preserves evidence useful for early debugging and evaluation, at the explicit cost of local privacy and disk usage.

**Alternatives:** Metadata-only default logging and separate diagnostic/request/response files were rejected for the MVP. Configurable field-level logging, redaction, rotation, retention, and split files are post-MVP candidates.

**Reconsider when:** The MVP leaves personal use, logs grow materially, sensitive-data handling requirements change, or a debugging/evaluation workflow needs separate machine-readable request records.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#context-policy`, `spec://proofreader/DESKTOP-ASSISTANT#api-access`; source proposal `SPEC-043` and `SPEC-044`; authorized human decision on 2026-09-01; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-144 — Single complete operational log {#PR-144}

**Normative:** The MVP MUST enable logging and MUST write one local log file containing all available application-level diagnostic and processing information for each invocation, including timestamp, selected profile and action, model name, source application, process name, window title, matched context policy, selected source text, complete logical request, request duration and API status, raw model response, normalized result, retry events, and error detail.

**Verification:** Inspect success, blocked, retried and failed events in the one configured file for all applicable required fields.

**Method:** auto

**Applies:** current

### PR-145 — Secret-free logs {#PR-145}

**Normative:** The log MUST NOT contain the API key, authorization headers, or unrelated environment-variable contents.

**Verification:** Log nested sentinel secrets, authorization headers and diagnostic failures; assert none leak.

**Method:** auto

**Applies:** current

### PR-146 — Blocked event content {#PR-146}

**Normative:** A blocked invocation MUST be logged with the locally observed application/window identity and matched exclusion rule; because text capture and API access do not occur, it has no source text, request, or response to log.

**Verification:** Assert observed source/rule are logged and captured text, logical request and response are absent.

**Method:** auto

**Applies:** current

### PR-147 — Configured log destination {#PR-147}

**Normative:** `settings.json` MUST configure the log file path.

**Verification:** Load a temporary log path and verify events reach that one path.

**Method:** auto

**Applies:** current

### PR-148 — Advanced logging options deferred {#PR-148}

**Normative:** Disabling logging, field-level redaction, and separate request/response files are deferred.

**Verification:** Confirm disabling/redaction controls and separate request files are not acceptance obligations.

**Method:** manual

**Applies:** deferred

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-149 — Sensitive-log warning {#PR-149}

**Normative:** The documentation and example configuration MUST warn that the MVP log contains potentially sensitive text and context and must be protected and deleted by the user according to their needs.

**Verification:** Inspect development documentation and example configuration guidance for protection/deletion advice without exposing real log content.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

## External integration boundary {#integration-boundary}

**Rationale:** The generic local boundary keeps the tool application-agnostic, avoids external account permissions, and limits fragile dependencies.

**Alternatives:** Service-specific APIs and deep UI scraping were rejected for the MVP.

**Reconsider when:** Quality measurements show that a specific optional integration provides substantial improvement and its security/privacy behavior receives explicit approval.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#context-policy`; source proposal `SPEC-015`, `SPEC-046` through `SPEC-050`, and `SPEC-067`; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-150 — Application-agnostic workflow {#PR-150}

**Normative:** The basic workflow MUST NOT require Discord, Telegram, browser, or other third-party service APIs; browser extensions; account permissions for source applications; ChatGPT page control; DOM automation; OCR; surrounding-message capture; or sophisticated application-specific UI scraping.

**Verification:** Complete the app matrix without service APIs, browser extensions, source-account permissions or browser automation.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-151 — Firefox title context {#PR-151}

**Normative:** Firefox context MAY use its normal window title.

**Verification:** Observe a Firefox request and verify only permitted normal window metadata is collected.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-152 — Discord and Telegram metadata boundary {#PR-152}

**Normative:** Discord and Telegram context MAY use only the generic process identity and active-window title in the MVP.

**Verification:** Inspect requests from both apps for only permitted generic process and window metadata.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-153 — Optional future collectors {#PR-153}

**Normative:** Future application-specific collectors MUST remain optional and MUST be introduced in this order of preference: generic process/window metadata, deterministic parsing of already available metadata, official local accessibility/UI interfaces, and only then a justified deeper integration.

**Verification:** Review any future collector for optionality and the specified integration preference order.

**Method:** manual

**Applies:** deferred

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-154 — Core independent of integrations {#PR-154}

**Normative:** The core selection workflow MUST continue to function without any such integration.

**Verification:** Complete standard selection workflow with all application-specific integrations absent.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

## Testability boundaries {#testability}

**Rationale:** Pure core components provide fast deterministic evidence while narrow Windows integration tests cover the platform boundary.

**Alternatives:** End-to-end-only verification was rejected because it makes provider and clipboard failures hard to isolate.

**Reconsider when:** The implementation language or packaging model changes while preserving equivalent isolation and evidence.

**Traceability:** `spec://proofreader/DESKTOP-ASSISTANT#architecture`, `spec://proofreader/DESKTOP-ASSISTANT#api-access`, `spec://proofreader/DESKTOP-ASSISTANT#credential-storage`, `spec://proofreader/DESKTOP-ASSISTANT#request-construction`, `spec://proofreader/DESKTOP-ASSISTANT#structured-result`, `docs/development.md`; source proposal `SPEC-052` through `SPEC-056`; Project owner decisions on 2026-09-02, 2026-09-09, and 2026-10-10; credential, launcher, and live-test tests. Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-155 — Independently testable core {#PR-155}

**Normative:** Context normalization, request construction, credential resolution, API access, and response normalization MUST each be independently testable.

**Verification:** Run isolated context, request, credential, provider and parser tests with injected dependencies.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-156 — Offline core unit tests {#PR-156}

**Normative:** Unit tests MUST NOT require AutoHotkey, the Windows clipboard, live network access, or a real API credential to cover those components.

**Verification:** Run core unit tests without AHK, clipboard access, network or real credentials.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-157 — No default-run credential access {#PR-157}

**Normative:** The default test run MUST NOT read `$env:USERPROFILE\.secrets\openai_token.txt` or the shipped Windows Credential Manager target.

**Verification:** Review test fixtures and run the default suite with sentinel adapters and real sources unavailable.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-158 — Replaceable native credential adapter {#PR-158}

**Normative:** Native credential-store access MUST be isolated behind a replaceable adapter.

**Verification:** Inject a fake native adapter and observe credential operations without touching the native store.

**Method:** auto

**Applies:** current

### PR-159 — Fake API and normalized consumers {#PR-159}

**Normative:** The API abstraction MUST support a fake implementation, and UI/clipboard consumers MUST receive normalized results rather than parse raw provider responses.

**Verification:** Inject a fake provider and verify UI/clipboard receive normalized results.

**Method:** auto

**Applies:** current

### PR-160 — Explicit live tests {#PR-160}

**Normative:** Live API tests MUST be separately marked, excluded from the default test run, and selected explicitly.

**Verification:** Collect all tests and verify live cases are excluded by default and require explicit selection.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-161 — Direct live credential resolution {#PR-161}

**Normative:** They MUST resolve the credential directly in their Python process through `spec://proofreader/DESKTOP-ASSISTANT#credential-storage`.

**Verification:** Run the separately selected credential test and inspect its direct Python resolution path.

**Method:** auto

**Applies:** current

### PR-162 — Isolated native-store test {#PR-162}

**Normative:** A native Windows Credential Manager integration test MUST also be selected explicitly, use a unique temporary target and sentinel value, avoid the shipped target, and remove its credential in every outcome.

**Verification:** Inspect the opt-in test for unique target, sentinel value and finally cleanup without accessing the shipped target.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-163 — Separate Windows boundary checks {#PR-163}

**Normative:** Windows integration coverage MUST separately exercise active-window observation, clipboard capture/restoration, hotkey routing, and single-request concurrency.

**Verification:** Review automated and manual coverage for observation, clipboard, hotkeys and concurrency separately.

**Method:** manual

**Applies:** current

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

## Explicit MVP scope {#mvp-scope}

**Rationale:** The boundary contains the smallest end-to-end workflow that replaces manual web-chat proofreading while retaining inspectable results, privacy controls, and diagnostic evidence.

**Alternatives:** A richer initial GUI, application-specific integrations, and Windows Credential Manager within the MVP were rejected to keep the first implementation focused.

**Reconsider when:** The credential-storage increment is accepted; other post-MVP candidates may then be prioritized independently.

**Traceability:** All decisions in this specification; `spec://proofreader/DESKTOP-ASSISTANT#api-access`, `spec://proofreader/DESKTOP-ASSISTANT#credential-storage`; source proposal `SPEC-057` through `SPEC-059`; Project owner decisions on 2026-09-02, 2026-09-09, and 2026-10-10; automatic links are now derived from per-test markers Current automatic links are declared on individual pytest cases; manual scenarios and initial gaps are in `specs/verification.toml`. Generate the derived report with `uv run python -m tools.spec_traceability report`.

### PR-164 — Historical MVP inclusion boundary {#PR-164}

**Normative:** The MVP includes Windows desktop support; AutoHotkey v2 global hotkeys configured in the automation source; direct execution and `#Include` use of the shipped automation; selected-text capture; clipboard preservation; a Python backend; versioned `settings.json` and `profiles.json`; the `proofread` profile; application/process detection; active-window-title capture; configured exclusions; stateless public-API access; development-time per-invocation secret loading from `$env:USERPROFILE\.secrets\openai_token.txt` into only the selected Python backend process tree, never the long-lived AutoHotkey process; structured corrections plus final text; full-result display; final-text copy; one in-flight request; full single-file logging; and basic errors and bounded retries.

**Verification:** Read the historical release record at its recorded revision; do not infer current credential behavior from it.

**Method:** manual

**Applies:** historical

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-165 — Historical MVP exclusions {#PR-165}

**Normative:** The MVP explicitly excludes hotkey routing through `settings.json`; separate casual, professional, work-specific, application-specific, grammar-only, or other additional profiles; persistent conversations; chat UI; browser extensions; Discord and Telegram APIs; OCR; surrounding-message capture; sophisticated application-specific UI scraping; tray application; installer; cloud synchronization; direct replacement of selected text; Windows Credential Manager; automatic application-based profile selection; manual context notes; local history; request queues; multiple simultaneous requests; dynamic output-token limits derived from selected-text length; and a dynamic in-progress indicator between hotkey handling and the terminal result or error.

**Verification:** Read original MVP exclusions as historical scope; use current requirements for shipped behavior.

**Method:** manual

**Applies:** historical

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-166 — First post-MVP credential transition {#PR-166}

**Normative:** Windows Credential Manager integration MUST be the first post-MVP implementation task and is defined by `spec://proofreader/DESKTOP-ASSISTANT#credential-storage`: it becomes the shipped default while the explicitly selected and schema-version-1 legacy file source remains available.

**Verification:** Verify the historical transition is recorded and current configuration points to its canonical credential requirements.

**Method:** manual

**Applies:** historical

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

### PR-167 — Unapproved future candidates {#PR-167}

**Normative:** All other items excluded from the MVP are candidates only; this document does not authorize or require their implementation.

**Verification:** Review proposed future features separately; do not treat historical exclusions as implementation authority.

**Method:** manual

**Applies:** deferred

**Manual rationale:** Architecture, operational setup or scope acceptance requires a documented human review.

## Cross-Cutting Invariants {#invariants}

- One invocation maps to at most one independent LLM request -> `spec://proofreader/DESKTOP-ASSISTANT#PR-004`, `spec://proofreader/DESKTOP-ASSISTANT#PR-005` and `spec://proofreader/DESKTOP-ASSISTANT#PR-135`, `spec://proofreader/DESKTOP-ASSISTANT#PR-136`.
- Technical collection permission and profile usage permission are separate; transmitted context is their intersection -> `spec://proofreader/DESKTOP-ASSISTANT#PR-087`, `spec://proofreader/DESKTOP-ASSISTANT#PR-088`, `spec://proofreader/DESKTOP-ASSISTANT#PR-089`, `spec://proofreader/DESKTOP-ASSISTANT#PR-095`.
- Exclusion decisions occur before selection capture and cause zero API transmission -> `spec://proofreader/DESKTOP-ASSISTANT#PR-087`, `spec://proofreader/DESKTOP-ASSISTANT#PR-088`, `spec://proofreader/DESKTOP-ASSISTANT#PR-089`, `spec://proofreader/DESKTOP-ASSISTANT#PR-095`.
- Dynamic text and source metadata cannot override stable proofreading and output instructions -> `spec://proofreader/DESKTOP-ASSISTANT#PR-103`, `spec://proofreader/DESKTOP-ASSISTANT#PR-105`, `spec://proofreader/DESKTOP-ASSISTANT#PR-114`.
- Only a validated normalized result may reach result presentation or clipboard output -> `spec://proofreader/DESKTOP-ASSISTANT#PR-116`, `spec://proofreader/DESKTOP-ASSISTANT#PR-119`.
- Credentials never enter configuration, logical requests, model-visible input, or logs -> `spec://proofreader/DESKTOP-ASSISTANT#PR-059`, `spec://proofreader/DESKTOP-ASSISTANT#PR-061` and `spec://proofreader/DESKTOP-ASSISTANT#PR-144`, `spec://proofreader/DESKTOP-ASSISTANT#PR-145`.
- Credentials never enter PowerShell, command arguments, or process environments, and the configured source never falls back implicitly -> `spec://proofreader/DESKTOP-ASSISTANT#PR-067`, `spec://proofreader/DESKTOP-ASSISTANT#PR-070`, `spec://proofreader/DESKTOP-ASSISTANT#PR-071`, `spec://proofreader/DESKTOP-ASSISTANT#PR-072`.
- Platform automation remains outside profile and model-processing policy -> `spec://proofreader/DESKTOP-ASSISTANT#PR-007`, `spec://proofreader/DESKTOP-ASSISTANT#PR-008` and `spec://proofreader/DESKTOP-ASSISTANT#PR-014`, `spec://proofreader/DESKTOP-ASSISTANT#PR-021`, `spec://proofreader/DESKTOP-ASSISTANT#PR-022`.

## Semantic changelog {#changelog}

- 2026-09-01 — authorized human request — `spec://proofreader/DESKTOP-ASSISTANT#summary`, `spec://proofreader/DESKTOP-ASSISTANT#constraints`, `spec://proofreader/DESKTOP-ASSISTANT#acceptance`, `spec://proofreader/DESKTOP-ASSISTANT#product-workflow`, `spec://proofreader/DESKTOP-ASSISTANT#stateless-lifecycle`, `spec://proofreader/DESKTOP-ASSISTANT#architecture`, `spec://proofreader/DESKTOP-ASSISTANT#configuration`, `spec://proofreader/DESKTOP-ASSISTANT#api-access`, `spec://proofreader/DESKTOP-ASSISTANT#proofreading-profile`, `spec://proofreader/DESKTOP-ASSISTANT#context-policy`, `spec://proofreader/DESKTOP-ASSISTANT#request-construction`, `spec://proofreader/DESKTOP-ASSISTANT#structured-result`, `spec://proofreader/DESKTOP-ASSISTANT#clipboard`, `spec://proofreader/DESKTOP-ASSISTANT#interaction`, `spec://proofreader/DESKTOP-ASSISTANT#concurrency`, `spec://proofreader/DESKTOP-ASSISTANT#errors`, `spec://proofreader/DESKTOP-ASSISTANT#logging`, `spec://proofreader/DESKTOP-ASSISTANT#integration-boundary`, `spec://proofreader/DESKTOP-ASSISTANT#testability`, `spec://proofreader/DESKTOP-ASSISTANT#mvp-scope`, `spec://proofreader/DESKTOP-ASSISTANT#invariants`: `NONE -> initial DRAFT proposal consolidated from specs/spec-draft.md and the user's clarifications`; reason: `establish one reviewable protocol-compliant product contract`; invalidates: `NONE (initial specification; implementation and tests are UNKNOWN)`; review: `NONE`.
- 2026-09-01 — Project owner — `spec://proofreader/DESKTOP-ASSISTANT#summary`, `spec://proofreader/DESKTOP-ASSISTANT#constraints`, `spec://proofreader/DESKTOP-ASSISTANT#acceptance`, `spec://proofreader/DESKTOP-ASSISTANT#product-workflow`, `spec://proofreader/DESKTOP-ASSISTANT#stateless-lifecycle`, `spec://proofreader/DESKTOP-ASSISTANT#architecture`, `spec://proofreader/DESKTOP-ASSISTANT#configuration`, `spec://proofreader/DESKTOP-ASSISTANT#api-access`, `spec://proofreader/DESKTOP-ASSISTANT#proofreading-profile`, `spec://proofreader/DESKTOP-ASSISTANT#context-policy`, `spec://proofreader/DESKTOP-ASSISTANT#request-construction`, `spec://proofreader/DESKTOP-ASSISTANT#structured-result`, `spec://proofreader/DESKTOP-ASSISTANT#clipboard`, `spec://proofreader/DESKTOP-ASSISTANT#interaction`, `spec://proofreader/DESKTOP-ASSISTANT#concurrency`, `spec://proofreader/DESKTOP-ASSISTANT#errors`, `spec://proofreader/DESKTOP-ASSISTANT#logging`, `spec://proofreader/DESKTOP-ASSISTANT#integration-boundary`, `spec://proofreader/DESKTOP-ASSISTANT#testability`, `spec://proofreader/DESKTOP-ASSISTANT#mvp-scope`, `spec://proofreader/DESKTOP-ASSISTANT#invariants`: `DRAFT proposal -> APPROVED normative specification`; reason: `explicit approval by the declared Project owner in the current conversation`; invalidates: `pre-approval specification verification evidence; implementation and test conformance remain UNKNOWN`; review: `NONE`.
- 2026-09-02 — Project owner — `spec://proofreader/DESKTOP-ASSISTANT#api-access`, `spec://proofreader/DESKTOP-ASSISTANT#testability`, `spec://proofreader/DESKTOP-ASSISTANT#mvp-scope`: `named runtime environment variable with unspecified local secret source; Credential Manager only deferred -> fixed MVP-development file source with process-local injection; credential-free default tests and explicit live tests; Credential Manager required as the first post-MVP task`; reason: `limit ambient credential exposure on the local development machine without blocking MVP work`; invalidates: `previous semantic verification for the affected anchors; launcher, backend, and live-test implementation remain UNKNOWN`; review: `NONE`.
- 2026-09-03 — Project owner — `spec://proofreader/DESKTOP-ASSISTANT#configuration`, `spec://proofreader/DESKTOP-ASSISTANT#proofreading-profile`, `spec://proofreader/DESKTOP-ASSISTANT#request-construction`, `spec://proofreader/DESKTOP-ASSISTANT#structured-result`: `abstract profile and request requirements with no stored default prompt -> fixed schema-version-1 profile fields, accepted generic proofreading policy, an exact ordered three-part logical request with serialized untrusted input, and one canonical strict result schema`; reason: `make the base request reproducible and store its editable prompt before request-builder implementation`; invalidates: `previous semantic verification for the affected anchors and any profile-schema, request-builder, or response-schema snapshots; profile loading, request building, and response parsing remain UNKNOWN`; review: `NONE`.
- 2026-09-04 — Project owner — `spec://proofreader/DESKTOP-ASSISTANT#configuration`, `spec://proofreader/DESKTOP-ASSISTANT#api-access`, `spec://proofreader/DESKTOP-ASSISTANT#interaction`, `spec://proofreader/DESKTOP-ASSISTANT#errors`, `spec://proofreader/DESKTOP-ASSISTANT#mvp-scope`: `provider and API settings unspecified; retry policy provider-neutral; dynamic output sizing and in-progress feedback unclassified -> official OpenAI Python SDK Responses adapter with shipped model gpt-5.6-luna, 30-second timeout, fixed 2048-token output limit, two SDK-managed retries, and both dynamic output sizing and a dynamic in-progress indicator explicitly deferred until after MVP`; reason: `establish an implementable sending boundary while retaining two requested improvements outside MVP scope`; invalidates: `previous semantic verification for the affected anchors and API configuration, provider, retry, and interaction artifacts`; review: `NONE`.
- 2026-09-05 — Project owner — `spec://proofreader/DESKTOP-ASSISTANT#architecture`, `spec://proofreader/DESKTOP-ASSISTANT#configuration`, `spec://proofreader/DESKTOP-ASSISTANT#proofreading-profile`, `spec://proofreader/DESKTOP-ASSISTANT#interaction`, `spec://proofreader/DESKTOP-ASSISTANT#mvp-scope`: `hotkeys configured through settings.json, additional profiles merely optional, and direct-launch-only AHK behavior unspecified -> hotkeys configured by editing AHK bindings, named casual/professional and similar profiles explicitly outside MVP, and equivalent direct and #Include automation behavior required with repository-relative path resolution`; reason: `match the accepted personal AutoHotkey workflow and keep the MVP profile surface minimal`; invalidates: `previous semantic verification for the affected anchors, AutoHotkey path/bootstrap behavior, automation tests, Windows acceptance documentation, and the MVP release checklist`; review: `NONE`.
- 2026-09-09 — Project owner — `spec://proofreader/DESKTOP-ASSISTANT#api-access`, `spec://proofreader/DESKTOP-ASSISTANT#testability`, `spec://proofreader/DESKTOP-ASSISTANT#mvp-scope`: `development launcher injects the API key into the long-lived AutoHotkey application process tree -> a short-lived per-invocation wrapper injects the key only into the selected Python backend process tree, while the AutoHotkey automation and any external host never receive it`; reason: `prevent a long-lived personal AutoHotkey host and its unrelated child processes from inheriting the API credential`; invalidates: `credential launcher and wrapper implementation, AutoHotkey backend invocation, credential-scope tests, development and Windows acceptance documentation, and prior credential-related manual acceptance`; review: `NONE`.
- 2026-09-10 — Project owner — `spec://proofreader/DESKTOP-ASSISTANT#configuration`, `spec://proofreader/DESKTOP-ASSISTANT#context-policy`: `configured exclusions with unspecified schema, matching rules, and shipped values -> editable process-name and window-title-word lists with deterministic case-insensitive matching, initially containing KeePass.exe and password, enforced before clipboard capture without credential access`; reason: `provide an immediately useful privacy denylist that remains user-configurable`; invalidates: `settings schema and shipped configuration, context-policy implementation, AutoHotkey invocation order, blocked-event logging, configuration and Windows-boundary tests, and customization documentation`; review: `NONE`.
- 2026-09-17 — Project owner — `spec://proofreader/DESKTOP-ASSISTANT#configuration`, `spec://proofreader/DESKTOP-ASSISTANT#interaction`: `hotkeys require explicit profile names and invocation boundaries reject omitted profiles -> profile omission selects settings.default_profile while an explicit name remains an override`; reason: `make the configured default effective for ordinary desktop and direct backend use`; invalidates: `AutoHotkey bindings and invocation commands, backend and source-check CLIs, credential wrapper, routing tests, and desktop documentation`; review: `NONE`.
- 2026-09-17 — Project owner — `spec://proofreader/DESKTOP-ASSISTANT#acceptance`, `spec://proofreader/DESKTOP-ASSISTANT#configuration`, `spec://proofreader/DESKTOP-ASSISTANT#clipboard`: `MVP settings include clipboard and UI policies and clipboard restoration may be disabled by configuration -> MVP settings do not require those policies and captured clipboard contents are restored unless the result action copies corrected text`; reason: `Project owner removed the unused settings requirements`; invalidates: `prior configuration and clipboard acceptance evidence; current settings, automation, and clipboard tests require revalidation`; review: `NONE`.
- 2026-10-10 — Project owner — `spec://proofreader/DESKTOP-ASSISTANT#constraints`, `spec://proofreader/DESKTOP-ASSISTANT#acceptance`, `spec://proofreader/DESKTOP-ASSISTANT#configuration`, `spec://proofreader/DESKTOP-ASSISTANT#api-access`, `spec://proofreader/DESKTOP-ASSISTANT#credential-storage`, `spec://proofreader/DESKTOP-ASSISTANT#testability`, `spec://proofreader/DESKTOP-ASSISTANT#mvp-scope`, `spec://proofreader/DESKTOP-ASSISTANT#invariants`: `a PowerShell wrapper reads the fixed development file and injects its value through one backend process environment; Windows Credential Manager must later replace the file -> shipped settings schema version 2 selects a generic Windows Credential Manager credential read directly by Python, explicit and schema-version-1 legacy file modes remain available without automatic fallback, and credentials never pass through PowerShell, uv arguments, or process environments`; reason: `reduce runtime credential exposure while retaining a deliberate compatibility path`; invalidates: `credential and configuration specification evidence; settings, config loader, credential reader, launchers, live tests, failure logging, credential tests, development documentation, Windows acceptance documentation, and credential-related MVP checklist future-state statements`; review: `NONE`.

- 2026-10-13 — Project owner (authorized implementation plan) — `spec://proofreader/DESKTOP-ASSISTANT#testability`: grouped normative paragraphs -> permanent atomic requirement addresses with explicit verification methods; existing addresses and product meaning retained; reason: precise references and inspectable verification links; invalidates: unqualified whole-section coverage claims and evidence not bound to the current inputs; review: `atomic-traceability-acceptance` (semantic acceptance pending).

- 2026-10-13 — Project owner (explicit acceptance in the current conversation) — `spec://proofreader/DESKTOP-ASSISTANT#testability`: semantic acceptance pending -> atomic requirement migration, verification mappings and initial gap inventory accepted; reason: explicit owner acceptance of the completed testability work; invalidates: evidence bound to the pre-acceptance input fingerprint; review: `atomic-traceability-acceptance` CLOSED. Product meaning is unchanged; existing coverage gaps and unexecuted manual scenarios remain open.

<!-- REVIEW id=atomic-traceability-acceptance state=CLOSED severity=ADVISORY owner=Project-owner
At: spec://proofreader/DESKTOP-ASSISTANT#testability
Issue: Review semantic preservation of the atomic split and adequacy of initial verification mappings.
Evidence: docs/spec-requirement-migration.md; derived report; initial gaps in specs/verification.toml.
Decision: Project owner explicitly accepted spec://proofreader/DESKTOP-ASSISTANT#testability on 2026-10-13 in the current conversation. Semantic preservation and the initial verification mappings and gap inventory are accepted; this does not close coverage gaps or record manual verification results.
-->

- 2026-11-28 — Project owner — `spec://proofreader/DESKTOP-ASSISTANT#configuration`, `spec://proofreader/DESKTOP-ASSISTANT#PR-168`: `selected forbidden names and incomplete document validation -> reject every undeclared schema field throughout both configuration documents with its path`; reason: `enforce the decided strict schema consistently`; invalidates: `prior configuration loader, CLI and traceability evidence`; review: `strict-configuration-fields` (CLOSED).
