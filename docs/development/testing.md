# Testing and CI

Run from the repository root using an existing development environment. On local
Windows, `check-fast.py` requires this checkout's `.venv`; it refuses the system
Python instead of running an incomplete suite. GitHub Actions uses its separately
installed locked runner environment. Full checks
need installed pytest, Ruff, PyYAML, application dependencies and Node.
`scripts/check-actions.py` may fetch pinned actionlint if its verified cache is
missing; it does not install model components. Never use live recordings as test output.

```powershell
.\.venv\Scripts\python.exe scripts/check-fast.py --config-only
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_speech_npu.py tests/test_whisper_resume.py
.\.venv\Scripts\python.exe scripts/check-fast.py
.\.venv\Scripts\python.exe scripts/check-fast.py --workers 4
```

`--config-only` checks workflow syntax/contracts and `test_ci_policy.py`, not
Markdown links. Full checks also run Ruff, shared UI/CSS auditing, `node --check`
for both JS directories and the remaining pytest suite. `--unit-only` omits repeated
static checks for OS-specific CI; `--skip-config` assumes configuration was checked.
Missing tools are an error, not permission to silently skip checks or install models.

The default remains serial. `--workers N` opts into pytest-xdist (installed from
the development or CI requirements); N must be positive. Configuration tests remain
serial. The main suite runs in parallel except `test_desktop.py` and
`test_container_runtime.py`, which run once in a separate serial phase because they
select a port before starting a listener. This isolation cannot prevent interference
from other processes. The script removes inherited `PYTEST_ADDOPTS` from its child
processes so it cannot alter phase selection or parallelism. Other pytest invocations
are unaffected. Platform-dependent skips remain in effect.

## Find regression coverage

| Change | Starting tests under [tests/](../../tests/) |
| --- | --- |
| Timestamps, chunks and resume | `test_speech_npu.py`, `test_whisper_http.py`, `test_whisper_resume.py`, `test_chunks.py` |
| Looping model text and recovery paths | `test_speech_loops.py`, `test_speech_recovery.py` |
| Device/setup | `test_device_policy.py`, `test_diarization_setup.py`, `test_component_manager.py` |
| Editors and variants | `test_speech.py`, `test_speech_undo.py`, `test_speech_replace.py`, `test_find_replace.py`, `test_editor.py`, `test_recording.py`, `test_versions.py` |
| Projects and whole-lecture playback | `test_projects.py`, `test_lecture.py`, `scripts/project_lecture_checks.py` (Windows Edge) |
| Material export | `test_docx_export.py`, `test_notes_export_ui.py` (Headless Edge on Windows), `test_desktop_shell.py` (host contract) |
| Queue and locks | `test_jobs_live.py`, `test_job_stop.py`, `test_progress_locking.py` |
| Recovery/model responses | `test_construction_recovery.py`, `test_gemini_retry.py`, `test_translation_settings.py`, `test_lmstudio.py`, `test_model_behavior.py` |
| Audit | `test_action_journal.py`, `test_request_journal.py` |
| Windows and source preview | `test_windows_runtime.py`, `test_run_dev.py`, `test_desktop.py` |
| Packaging/public gates | `test_windows_release.py`, `test_release_packaging.py`, `test_public_release_policy.py`, `test_local_build.py` |

Inspect fixtures and platform skips before selecting tests. Cover observable
failures/data preservation rather than copying implementation strings. Use synthetic
data and temporary storage; never embed private transcripts or credentials.

Run `python scripts/project_lecture_checks.py` with the development environment
on Windows. The scenario plays temporary WAV files across two project parts,
jumps by reply, saves a reply with `end=-1` and verifies revision conflicts.
It also checks an unavailable file, later local timestamps, search across 5,000
replies and 1000/1440 px layouts. Screenshots go to `windows-app/runtime/issue39-ui`.

## Workspace preferences and compatibility

[WORKSPACE-TABS](../../design-system/WORKSPACE-TABS.md#тестовая-матрица-task-7)
contains the authoritative compatibility matrix and the distinction between current
characterization and future production browser gates. Run the offline v1 harness:

```powershell
node tests/workspace_view.cjs
.\.venv\Scripts\python.exe -m pytest -q tests/test_workspace_view.py
```

It covers 256 panel/layout combinations, read-without-write, URL-neutral preference
loading, invalid/partial values, separate storage read/write failures, reset/reload,
storage events and embedded mode.
The legacy `technical` flag is also checked with both values: reading preserves
the original bytes, and an unrelated explicit change retains it and other preferences.
It does not execute studio/recording routing, workspace tabs, DOM geometry,
editor guards or Back/Forward. Task 7 changed the
contract and characterization only; Task 8a adds the first production slice.

The isolated Edge fixture for the unified Task 9 tabs and existing workspace controls is:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --workspace-tabs-only
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --workspace-geometry-only
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --aux-prompts-retired
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --aux-prompts-web
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --file-details-only
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --processing-tab-only
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --speech-settings-retired
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --speech-settings-web
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --workspace-tabs-empty
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --translation-retired
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --frame-preview-only
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --workspace-storage-read
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --workspace-storage-write
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --workspace-route-writers
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --workspace-deep-link
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --workspace-missing-report
.\.venv\Scripts\python.exe -X utf8 scripts/verify-recording-ui.py --workspace-storage-event
```

`--workspace-tabs-only` also checks the real shared editor's dirty guard, hide/show,
Undo/Redo, independent versions, timestamp dispatch to the existing player, no extra
history entries or processing requests, five viewport sizes and forced colors.
`--workspace-tabs-empty` repeats this with no article result. Media readyState/time
are shimmed in this fixture: it proves timestamp wiring, not media decoding/playback.

`--word-highlight-only` checks the highlight of the spoken word with synthetic word times:
edited, rewritten and ambiguous replies, a version that reads the words of its source
recognition, search and the inline editor, reply timing (off), a missing Highlight API, and
prints the cost on 5000 replies. Time is stubbed: it proves lookup and matching, not media sync.

`--workspace-geometry-only` compares page, player, tab strip and panel widths/positions
while switching all five tabs at 375–1440 px in side/stacked layouts. Short Details
and Processing panels must retain the same layout width as transcripts/reports when
the document scrollbar disappears. It also checks no horizontal overflow, unchanged
DOM/history length and no processing requests. This is an Edge fixture, not installed
WebView2 or Windows scaling acceptance.

`--speech-settings-retired` checks the removed Windows speech form with technical
details both enabled and disabled, the creation entry in the version dropdown, transcript dirty guard,
request payload, visible failure, unchanged preferences and 1200/760 px layouts.
It intercepts the speech request before any processing. `--speech-settings-web`
checks that shared web retains the engine picker and new-transcript form.
Both speech scenarios and the workspace/auxiliary-editor fixtures also require
the obsolete technical checkbox to be absent, while internal `setPanel('technical', true)`
continues to reveal the shared-web speech form.

`--aux-prompts-retired` / `--aux-prompts-web` check the inert auxiliary editor and
removed request link with `technical` on/off and an old hash URL. Page fetch traps
reject `/api/prompts`; legacy session drafts and a synthetic saved override file
must remain intact. Both builder prompts are edited and saved through the existing
form into temporary settings, with independent values and no generation. The preserved
backend API is read separately by the test driver. Screens cover 375/760/1200 px.

`--file-details-only` uses a partial-transcript fixture to check the fourth tab,
file information, title draft/save, delete confirmation/cancel, coverage warning,
keyboard, transcript-only version controls, direct deletion confirmation/cancel,
preserved DOM/history/preferences and widths 375–1440 px. The title save
writes only temporary fixture metadata; no deletion or recognition is performed.
It also checks the neutral completed-transcript status and absence of idle advice.
`--workspace-tabs-only` и `--workspace-tabs-empty` также проверяют одинаковые
полужирные подписи/размеры полей, соседнюю кнопку удаления, подтверждение и отмену
для каждого вида результата; у пустой статьи удаление скрыто. Удаление не выполняется.
Все три списка проверяются на пункт создания и отсутствие отдельных Open/Create
controls. Выбор готовой версии показывает прежний editor; создание конспекта/статьи
раскрывает правильную форму, сохраняет текущую версию и не запускает генерацию.
`--article-only`, `--spacing-only` и `--notes-menu-only` используют текущую
single-tab геометрию: создание статьи через список с перехваченным запросом,
отступы версии/удаления и отдельная кнопка оригинального ответа без меню.

`--processing-tab-only` checks recorded fixture request/response/reasoning/log data,
error-to-log navigation (including empty-state focus for a job without a snapshot),
absence of the duplicate processing overview, hidden empty sections,
stop/progress outside the tab, absence of the retired prompt link, five-tab keyboard navigation,
preserved queued/running/error messages without idle advice,
and widths 375–1440 px. Request artifacts are compared by hash; no model is called.
The ResizeObserver warning remains a failing UI error; it is not filtered. Production
transcript sizing defers/coalesces writes outside observer delivery. Readiness waits
for the recording shell as well as report content, avoiding an early iframe-load race.
Reload checks also require a marker from the old document to disappear before accepting
the new shell. `-X utf8` matches the Windows launcher and prevents the fixture backend
from reading Cyrillic UTF-8 files with the host's legacy code page.
The route/material/workspace scenarios cover selected guarded-history cases, not all
legacy stacks. These checks do not establish installed WebView2 or hardware acceptance.

`--view-pack-only` (`scripts/view_pack_checks.py`) covers the reply timestamp play button
(#26), the «Абзацы» / «Размер текста» view options (#28) and the return-to-current-reply button (#32)
with a stubbed player; no real media or inference.

`--fragment-notes-only` (`scripts/fragment_notes_checks.py`) covers the user's notes to fragments (#25):
selection in a reply field and across replies, F9, dirty guard, conflicts, stale quotes, another
version and the unchanged click-to-edit, Ctrl+click and Ctrl+F. `tests/test_fragment_notes.py` covers storage.

`--view-menu-only` checks the compact View menu through real controls: video,
participants, layout and reset. Legacy flags cannot hide materials or select the
initial tab; reads preserve bytes. Preferences/reset/storage retain the active tab,
URL/history, selected versions, dirty iframe, Undo and player position. It covers
all five tabs and menu placement at 375–1440 px with no processing request.
`--workspace-view-only` is a compatibility alias for this scenario, not simultaneous
multi-panel acceptance. The release harness selects workspace tabs, not retired
checkboxes; its settings round trip returns through browser history, while Records
continues to open the library. Installed WebView2/scaling remain separate checks.

Run `scripts/verify-recording-ui.py --release-harness-only` with the development
Python to exercise the current release workspace driver in isolated Edge fixtures:
notes creation controls, reply save/dirty guard, settings/history round trip,
downloads and editor layouts. This does not run installed inference.
`tests/test_installed_acceptance.py` also executes the installed workflow with
simulated browser/process boundaries: notes must follow the speech job through the
Notes tab, without retired translation controls; unexpected `translate_after=true`
must remain a failure. Backend translation compatibility is checked separately.

Shared application commands have a separate isolated Edge check:
`.\.venv\Scripts\python.exe -X utf8 scripts/verify-updates-ui.py`.
It covers update text safety and focus, canonical Windows/web links, one health read,
repeated initialization/retry, dirty-guard focus and a mocked stop refusal. It never
stops the running application. Legacy embedded HTML preservation and relocation-evidence
negative cases are in `test_report_presentation.py` and `test_ui_audit_relocations.py`.
`scripts/verify-support-ui.py` checks the problem-report dialog the same way: no send
button without upload settings, the stated report contents before sending, the
empty-description guard, a failed send with «Показать файл» and retry of the same
archive, success, 375–1440 px and Escape (`--screenshots DIR` saves two states).
`tests/test_report_hub.py` runs the upload client and endpoint against a local
fake Report Hub (201, 200 duplicate, 401/403, 413, 422, 429, 5xx, redirect, invalid
JSON, dropped connection, timeouts) and checks that the token stays out of logs,
events and the archive.

`--translation-retired` checks hidden translation controls with the persisted v1
flag enabled, unavailable prompt selection, `translate_after:false` despite an old
checkbox value, real reply editing without translation loss, and four viewport
widths. Backend compatibility remains covered by subtitle/translation/editor tests.

## Workspace tabs prototype

Task 6 is a standalone [layout prototype](../../design-system/prototype/workspace-tabs.html),
not production workspace integration. Open the HTML directly for manual exploration.
With existing Edge and development dependencies on Windows:

```powershell
.\.venv\Scripts\python.exe scripts/verify-workspace-prototype.py
```

The driver starts a temporary loopback static server and isolated headless Edge,
then closes both. It uses no application backend, models or recordings. It checks
five viewport sizes, ready/empty/busy/error, three workspace areas, nested material
tabs, keyboard/focus, persistent DOM/draft and mock stop/recovery. Runtime traps
reject API, storage and history calls. Full-page screenshots and `result.json` go
to ignored `windows-app/runtime/zero-config/workspace-prototype/`; `--output` sets
an alternate evidence directory. Review captures as well as assertions. Forced
colors and a zoom-equivalent viewport are fixtures, not Windows scaling or
installed WebView2 acceptance. The media element has no source; actual playback,
iframe editing, independent versions and dirty/revision/Undo guards are outside
this prototype. Existing production material/workspace scenarios remain in
`scripts/verify-recording-ui.py`.

## CI and evidence

The native desktop smoke (`windows-app/verify_desktop.py`, optionally `--zip`)
checks WebView2, close-to-tray, instance/queue guards and backend reconnect in an
isolated installation. Its setup predicate waits up to 100 checks at 100 ms intervals
for shared-shell routing and checks the same-origin `/#settings` link plus actual
probe/form/finish handlers, not an inline click handler on the navigation link.
Failures list the missing IDs, handlers or route. `test_desktop_smoke_contract.py`
executes that predicate in Node with positive and negative DOM fixtures; this is
not a substitute for the real WebView2 smoke or packaged-Python acceptance.

[ci.yml](../../.github/workflows/ci.yml) runs on PR/main push and routes changed paths
through [ci_changes.py](../../scripts/ci_changes.py). Markdown-only changes use
configuration/policy checks; `opencode.json` selects Fast because it is not Markdown.
Conditional Windows/container smoke is not evidence of NPU/GPU inference.

[Full Acceptance](../../.github/workflows/full-acceptance.yml) is explicit integration/
release validation. Windows release calls it with `windows_only=true`. Installed
checks include real CPU recognition, installer lifecycle and reproducibility. A
disposable LLM HTTP fixture checks integration, not inference or output quality.
Real model evaluation is separate: [model-behavior.yml](../../.github/workflows/model-behavior.yml)
and [model behavior](../model-behavior.md).

Use [Sandbox](../windows-sandbox.md) for clean-environment checks and
[device verification](../verification-devices.md) for hardware evidence. State the
version/machine/backend actually tested. Never dispatch release workflows to debug
local lint. The [CI policy](../ci-policy.md) contains dated audits; current YAML
defines actual triggers.
