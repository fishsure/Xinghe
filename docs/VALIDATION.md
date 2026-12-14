# Release validation

## One-command onboarding — 2026-12-14

- A local macOS arm64 setup downloaded and checksum-verified private Node, installed private npm 12 and the locked Harness dependencies, prepared PyYAML, initialized the Web profile without starting a service, and built/registered all three plugins.
- Repeating setup with `--no-download --setup-only` reused installed dependencies and preserved the existing local configuration.
- The foreground entry started both services; unauthenticated requests to ports 3090 and 3080 returned HTTP 401. Sending SIGINT to the entry stopped its children and released both ports. This checks service lifecycle, not browser interaction or training.
- 85 Python tests passed with 3 platform/Torch skips, including 12 onboarding tests for configuration preservation/backups, rejected paths, archive traversal, read-only diagnostics, profile initialization, locked-install reuse, occupied ports and owned-child cleanup. Frontend activity/demo and native training tool schema tests passed; release audit and source packaging passed.
- No model download, driver installation or NPU training was performed. Linux automatic setup remains unverified on real hardware.

## Public release candidate — 0.9.0-rc.1 (2026-12-14)

The public source was extracted from the deployed workspace without runtime
state. New release-only changes cover dependency locking, packaging, original
server illustration, and the environment-to-veRL SFT command adapter. Local
macOS validation: 73 Python tests, 3 platform/Torch skips, activity projection
and demo tests, both client builds and Node syntax checks. See RELEASING.md for
the repeatable commands. Linux validation: 73 Python tests, 1 Torch-only skip, including real process
ownership/cancellation tests in isolated temporary directories. A separate
clean npm ci --offline installed 654 platform-applicable packages from the
committed 724-package dependency graph; Harness reported 0.2.2-rc.1. Npm 12
install scripts are approved by exact dependency version in package.json. No NPU optimizer work is launched as part of release checks.

Earlier hardware smoke runs below describe the original deployment, not an
independent validation of the public release launcher or a fresh install.

---

## Historical integration validation — 2026-11-18

- Harness 0.2.2-rc.1 loaded the training plugin without startup errors.
- An actual Web UI user message invoked catalog → plan → start in order and created `run-6ceb603ad754`.
- The independent control service prepared the eight-row example dataset and ran Qwen3-0.6B SFT for one optimizer step on one Ascend NPU.
- A second real one-step run, `run-9e55f86243b8`, passed after adding the dedicated descendant supervisor and per-run Hydra output directory. It also exited with code 0 and saved its checkpoint.
- Exit code: 0. Observed train/loss: 2.812999963760376. A model checkpoint, optimizer state, tokenizer/config and data-loader state were saved under the run's `checkpoints/global_step_1/` directory.
- The training rank process exited. No PID-limit event was observed.
- Ten tests covered parameter injection, resource pressure, idempotency conflicts, queued cancellation, interrupted-state recovery, environment credential isolation, path traversal, metric parsing and owned-process cancellation/reaping, including a grandchild in a separate process group while an unrelated sibling remains alive.
- A second Web UI instruction successfully queried real status/log tools and reported succeeded, exit code 0, the observed loss and checkpoint path. Browser script errors: none. An unauthenticated control API request returned HTTP 401.
- This is pipeline validation. It is not evidence of improved model capability; the tiny smoke dataset is reused for validation.

## Tested training environment

Python 3.12.14; torch 2.10.0+cpu with torch-npu 2.10.0.post4; Transformers 5.10.4; locally installed veRL 0.9.0; PyArrow 24.0.0; pandas 3.0.5; NumPy 2.5.2; OmegaConf 2.3.1; hydra-core 1.3.6. Ascend backend, CANN 9.1.0.

These describe the pre-existing environment that passed this smoke run, not a newly installed or universally compatible dependency lock. The local veRL installation may include host adaptations. Revalidate on a clean environment before claiming portable training support.

## Workbench and automatic arithmetic experiment — v0.2

- Fifteen backend tests passed on the Linux server, including the existing process ownership/cancellation tests and new experiment budget, scope, idempotency, event persistence, observed-metric and disjoint-data checks.
- A browser user action in the new native workbench created `run-1cdc7c9ea796` with eight SFT steps on one NPU. No direct shell training command was used.
- The workflow generated 64 verified arithmetic training rows and eight disjoint held-out prompts, ran actual baseline inference, completed eight optimizer steps, loaded the saved checkpoint and ran actual candidate inference.
- After correcting answer extraction and regrading the saved completions, baseline and candidate accuracy were both 8/8. The initial parser incorrectly took the first operand in outputs such as `Answer: 56 * 57 = 3192`; its apparent 4/8 → 8/8 gain was a scoring bug, not evidence of improved arithmetic. The corrected decision retains the baseline. Original scores are preserved in the run's `scoring-audit/`, and a persisted correction event explains the change. No inference or training was repeated for regrading.
- Eight real loss/gradient/learning-rate points, nine phase events and sixteen actual baseline/candidate completions were persisted. No wider capability improvement or statistical-significance claim is made from this result.
- The workbench tabs were exercised in a desktop browser and at 390px mobile width without browser script errors or document-level horizontal overflow.

## Chat training side panel

- Added a native right-sidebar tab and a conversation header entry without modifying Harness dependencies or training code. Desktop blank and existing conversations both open the panel; its native divider remains resizable.
- An actual read-only chat turn invoked resource and training-status tools. The side panel visibly transitioned through running, planning, active tool invocation, reply generation and idle. The persisted run count stayed at three; no additional training was started.
- Current-session run association, manual run selection, returning to automatic selection, all eight phase details, and opening the same selected run in the full workbench passed browser checks.
- Desktop and 390px mobile views rendered without script errors or document-level horizontal overflow. Mobile uses the native sidebar fullscreen presentation.
- `node tests/test_agent_activity.cjs` checks real-event projection, tool settlement and interruption, failed creation, explicit run queries and protection against associating globally listed tasks.

## Dynamic training visuals

- A real read-only conversation showed the idle → planning → tool execution → reply generation → idle transitions. Activity animation was present while working and stopped at idle. The job count stayed at four before and after verification.
- Progress rings, native event-driven Agent graphics, stage nodes, real device gauges, a selected-device overview, sampled utilization traces and paired evaluation bars were added entirely in the workspace frontend plugin.
- A browser-only fixture verified that an SFT stage after four completed stages displays 4/8 stage progress and highlights the SFT node. The fixture was never sent to the control service and is not a real training result.
- Desktop, a resized 404px panel and 390px mobile viewport had no horizontal overflow or browser script errors. The device trace appeared only after multiple actual samples. Reduced-motion mode disabled all animation, including the active-stage fixture.

## Multi-round improvement — v0.3

- Twenty-six Python tests passed on the Linux server. They include promotion and per-family regression gates, accepted-model parent inheritance, rejected/failed-round fallback, patience, total timeout, queue and in-flight cancellation, resource pressure, development ceiling, restart recovery, disjoint data and incompatible-evaluation rejection. Native activity projection tests also passed.
- Initial acceptance task `run-d7756ce6cccd` was explicitly cancelled before model comparison after inspecting its raw outputs: scorer v2 missed Markdown-wrapped answers and the old generation protocol caused truncation. Its scores were not used as improvement evidence. Its owned stage was stopped and no later rounds launched; an audit event explains why.
- After adding scorer v3 regression cases, concise matching training/evaluation instructions, a 256-token campaign limit, extraction/truncation diagnostics and question/settings fingerprints, a browser form created real task `run-29b59f2f0a4f`. It completed three rounds of eight actual optimizer steps, fresh 192-row datasets and standalone HF candidate exports. Candidate inference loaded those exports.
- Baseline development score: 15/48; guard score: 15/24, including 1/8 on composition. Round development/guard totals were 11/48 and 13/24, 15/48 and 15/24, then 16/48 and 15/24. All three candidates failed the per-family guard: composition fell from 1/8 to 0/8; round 1 also reduced multiplication from 8/8 to 7/8. No candidate was promoted. This trial does not demonstrate a capability improvement.
- Actual logged learning rates reflected the planned 1e-5 → 5e-6 → 2.5e-6 policy. Each round had eight real loss points; actual datasets were disjoint from all evaluation prompts and preceding training rounds. All three model exports contained configuration and safetensors weights.
- The final independent test scored the retained baseline 7/24. Since the search best was still the baseline, its identical test output was reused rather than performing duplicate inference. Final decision: `baseline_retained`; task status `succeeded`, exit 0, meaning the controller completed its workflow. The accepted-candidate inheritance branch is covered by controlled workflow tests; this real trial exercised baseline retention between rounds.
- Workbench and chat views displayed round histories and per-family regression details. Selecting round 1 returned exactly eight corresponding loss points and 96 paired development completions, with no sealed-test trajectories mixed in. Desktop and 390px mobile checks had no script errors or horizontal overflow. Unauthenticated/foreign-origin requests returned 401/403; invalid start parameters and invalid round selection returned 400.
- The five previously fingerprinted source files in the original training project remained unchanged. No API-key file was read for validation.

## RL / GRPO and OPD — v0.4 (2026-11-19)

- Thirty-three Python control/workflow tests passed on Linux, including all earlier SFT regressions. New checks cover tokenizer token-ID incompatibility, quantized/oversized-model and memory rejection, integer-answer data, on-policy queue/cancellation, phase isolation, rollout update folding, bounded resource rechecks, and mixed-method rotation/retention with inherited promoted exports. A separate Torch CPU check passed response-only causal alignment, GRPO/OPD gradient direction, teacher gradient isolation, symmetric K1 clamp, clipped surrogate and zero-reference k3 checks. Native activity projection tests passed.
- Actual one-step GRPO `run-f637d51b7152` and one-step OPD `run-a0093318a83a` were queued together and both succeeded in sequence on NPU 0. GRPO ran 03:22:00–03:22:18 UTC; OPD began 03:22:26 and finished 03:22:47. Both exported HF safetensors and four actual student samples with token IDs, per-token scores/advantages and completion records written only after an actual optimizer update. GRPO reward was 0.25, pre-clip gradient norm 171.723, checked norm-vector delta 1.531e-5. OPD used local Qwen3-4B, raw sampled K1 2.17028, pre-clip gradient norm 910.586 and checked norm-vector delta 1.526e-5. Reference/teacher freezing checks passed. These deltas cover a trainable norm vector, not the full model.
- A separate two-step OPD test, `run-ef5110f8eed1`, was launched from the actual workbench form and succeeded with frozen teacher and reusable export. Its second-step finite-sample K1 estimate was negative (-0.001881); this is supported rather than hidden or mislabeled as nonnegative KL.
- Negative cases remain visible: `run-15c2a7d3deca` completed one genuine GRPO update but could not complete step 2 after eight zero-variance reward groups. It correctly failed without claiming a complete exported run. `run-ecde9440a0f8` was rejected at prelaunch because device accounting still appeared busy immediately after the preceding run; it performed no OPD updates. The subsequent serial-queue tests passed after adding a settling interval and bounded normal readiness rechecks; busy devices are never ignored.
- Mixed arithmetic campaign `run-1c0eb651c51b` completed two real rounds, GRPO then OPD, one update each, fresh 192-row datasets, standalone model exports and candidate inference loaded from both exports. Baseline development/guard totals were 15/48 and 15/24. GRPO scored 14/48 and 15/24; OPD scored 13/48 and 15/24. Neither candidate was promoted. The method changed after non-promotion; the second round used the retained baseline and reduced LR from 5e-7 to 2.5e-7. GRPO skipped two zero-variance groups before an informative group; OPD's task reward was 0 and remained diagnostic only.
- Final search best remained the original baseline. Its sealed test scored 7/24, and its same output was reused for the retained best, so this is not a sealed-test measurement of either rejected candidate. Final decision `baseline_retained`, no capability improvement demonstrated. The accepted-method retention and inherited-export branches are covered with controlled workflow tests; this real mixed trial exercised rejection/fallback.
- The five original source fingerprints remained unchanged; no API-key file was read. Final resources showed no remaining owned trainer/supervisor PIDs, no device training process, and PID-limit events stayed `max 0`. Both services remained running. Runtime/model artifacts stay ignored under the workspace; the source package contains no credentials, machine configuration or model weights.
- Final browser checks passed with no script errors: desktop mode/teacher selectors, current OPD summary and token signals, historical RL round loss and exactly 96 paired development outputs, and chat-side OPD/teacher/reward labels. At 390px viewport width, workbench/document widths were 390/390; the native chat rail was 389/389 and the new-task modal 356/356, with no horizontal overflow. Retained-baseline evaluation labels explicitly identify the baseline rather than implying a rejected candidate was tested. Screenshots and runtime validation summaries are separate from the source package.


## Model merging — v0.5 (2026-11-19)

- Forty-one Python tests passed on Linux, including the earlier SFT/RL/OPD regressions. New coverage includes CPU preflight with busy NPUs, parameter bounds, architecture/tokenizer/tensor compatibility, tied aliases and RoPE migration, layer-type incompatibility, memory, queue cancellation, phase isolation, tensor metrics, rejected-round alpha reduction without fake losses, recursive provenance and known-prompt exclusion. Native activity projection tests passed.
- Separate Torch/safetensors CPU checks passed linear interpolation, orthogonal SLERP, zero/near-collinear fallback, shard/index export, full weight delta, immutable inputs, no-effect and non-finite rejection. Original/RL/OPD tokenizers matched IDs and decoded output on seven probes. ByteLevel normalization is limited to proven inert fields; tokenization options and BPE rules remain checked.
- Actual CPU linear job `run-cfd37cf5082f` combined RL `run-f637d51b7152` with OPD `run-a0093318a83a` at alpha 0.5. It completed 310 canonical tensors, changed 198,209,451 elements, recorded full stored-weight L2 delta 0.003650364459, and exported eight FP32 shards (2,384,199,680 tensor bytes). Input SHA-256 values matched before/after. Optimizer updates: zero. This standalone job does not claim independent capability improvement.
- The actual workbench form created fusion/evaluation task `run-c7a2155b7ee1`: raw Qwen3-0.6B plus OPD export, SLERP t=0.5, one round, evaluation seed 1391127399. The worker verified one stored tied alias, exported all 310 canonical tensors, and real NPU inference loaded the sharded output. All 310 near-collinear pairs triggered recorded linear fallback; non-fallback spherical interpolation is covered by the orthogonal-vector CPU check. This real trial does not demonstrate a non-fallback spherical merge. Full delta: 0.005156553491; changed elements: 442,158,650.
- Baseline/candidate development: 11/48 and 11/48; guard: 19/24 and 19/24. No strict development gain, no promotion. Retained baseline sealed score: 5/24; its same output was reused for retained best. This is not a sealed test of the rejected fusion candidate. Final decision baseline_retained; no capability improvement demonstrated.
- The suite excluded 48 known source training prompts and checked no overlap. Owned parent lineage is followed under bounded traversal; external pretraining data may be unknown. This is not global decontamination or a broad capability benchmark. Fusion generated zero training rows and performed zero optimizer updates.
- Browser checks passed without script errors: standalone and evaluated fusion, source/algorithm selection, tensor progress, actual deltas, fallback count, 96 paired development outputs, all tabs and native chat panel. At 390px viewport, workbench/modal/rail widths and scroll widths were 390/390, 356/356, 389/389. Fusion curves use tensor-count axes and do not manufacture training loss.
- Five original training-source fingerprints remained unchanged; no API-key file was read. Source stays inside AI4AI; models/logs/local configuration remain ignored. No owned merge worker/supervisor remained; PID-limit events stayed max 0. Both services remained running.


## Task history and device interaction — v0.6 (2026-11-19)

- All 48 Python tests passed on the deployment host, including Linux process ownership checks. Added cases cover lifetime-filtered sample means/peaks, per-device separation, missing historical data, archival on completion, restart/global-ring eviction, exact conversation association, isolated metrics and legacy campaign summaries. Native Agent event projection tests and built bundle syntax checks passed.
- Replayed the four existing completed tasks through the authenticated UI without submitting or cancelling training: SFT `run-3f103d5f5785` (1 metric point, 7 device samples), RL `run-eb3cbac3c1d9` (1 point, 3 samples), OPD `run-5cc2611371d4` (2 points, 4 samples), CPU fusion `run-604c2f55c31c` (40 tensor-progress points, 5 samples). All four appear under their exact persisted native conversation and switch independently. A single SFT/RL update remains a single point, not an invented trend.
- Browser checks verified task mean values against the API, live NPU 3 HBM against the resource snapshot, all eight devices, keyboard selection, task/device persistence across polling and reopening, CPU-task hardware visibility, earlier campaign round selection, metric selection, individual online trace selection, log expansion and return to automatic following. No training action POSTs were issued, and no browser errors were observed. The device card had no internal horizontal overflow at a 390px viewport; the surrounding Harness mobile shell was not redesigned.
- A separate read-only browser response fixture verified that a running task defaults to live monitoring and automatically switches to sampled historical averages after terminal status. This fixture did not execute training and is not evidence of a new training run.
- Device means/peaks use actual whole-device samples during the recorded run lifetime, including initialization/export. Sampling may miss brief activity; historical data outside the retained pre-upgrade ring cannot be recovered. Persisted per-run samples now survive global live-cache eviction. Control was restarted only after confirming no queued/running/cancelling task; the Harness UI was hot-rebuilt without restarting its Agent runtime.


## Direct weight programming — v0.7 (2026-11-19)

- The standard-library suite runs 57 tests on the deployment host; its one Torch-dependent operator test passes in the existing training environment (all nine editing tests pass there). Cases cover exact stored-value inspection, protected targets, coordinate/type/finite bounds, direction normalization, overlap and edit budgets, preflight, queued cancellation/idempotency, lineage, real CPU operators, paired sample/settings matching and per-family regression rejection. Native Agent event projection and the actual installed Harness tool-schema compiler pass, including the four new weight tools.
- Real supervised API task `run-20803ba2e586` scaled one selected column of Qwen3-0.6B layer 0 MLP down projection by 0.99. It changed 1,024 stored BF16 values, with full canonical delta L2 0.005843009162338012, zero optimizer steps, verified original source SHA-256 and unchanged unselected weights, a sparse exact before/after patch, a 310-tensor HF export, and actual baseline/candidate NPU inference. It completed 08:35:42–08:36:34 UTC. Baseline and candidate both scored 9/12 (development 5/6, regression 4/6); the system retained the source model. This is an integration test, not evidence of capability improvement or of causal localization.
- Browser verification loaded the completed edit, then actually exercised the new form's read-only tensor inspection, preflight and creation of projection task `run-9c0bb0523c35`. The request specified the first coordinate axis and one selected column as a mechanical projection test, not a diagnosed reasoning-loop direction. It succeeded with exactly one stored value changed, delta L2 0.02099609375 and zero optimizer updates; baseline was 9/12 and candidate 8/12, so the source model was retained. Original SHA checks and unselected-weight equality checks passed. No external repository was modified.
- Native inspection and result-report tools were executed through their registered implementation without starting an Agent conversation or sending messages. The report returned the completed audit, baseline-retained decision and all 12 paired examples. The local web forward was restored; service activation occurred after checking there were no queued/running/cancelling training tasks.
- This structured executor does not provide the original paper's arbitrary Python weight kernel, activation analysis, Qwen3.5 support, autonomous causal diagnosis or the paper's benchmark gains. Editing is a standalone task, not a new automatically rotated RSI campaign method. All comparisons here use bounded greedy arithmetic inference with thinking disabled and must not be presented as reproducing the MIT result.


## Starter cases — v0.7.1 (2026-11-19)

- Ten prompt-only examples cover resources, plan-only, SFT, RL, OPD, CPU merge export, explicit weight editing, four-method short flow, two-round improvement and historical review. Cases use the runtime model/teacher catalog and a valid selected task ID when present; there are no machine paths, deployment addresses or historical run IDs in the presets.
- Browser checks passed for both entry points, all ten cards, category/search filtering, registered teacher substitution, editable preview, preservation of existing draft text, explicit append/replace and restored empty test drafts. No training action POSTs or Session prompt submissions occurred. Mobile dialog width 368px equalled scroll width at a 390px viewport; the primary controls remain within the constrained dialog layout.
- This change prepares commands only. It does not test or re-run every example workload; the actual training/editing methods retain their earlier validation. The client bundle syntax and existing native Agent activity projection checks pass. No backend/engine changes or service restart are needed.


## Conversation experiment scope — v0.7.2 (2026-11-19)

- Fixed the right-rail fallback that rendered the workbench API default (latest workspace run) in an unrelated resource-query conversation. The client accepts a selected experiment only when its exact ID matches an explicit manual choice or a conversation-derived reference. Global list results and resource/catalog calls do not create references. Newly created tasks take priority over later comparison queries of older tasks.
- Event-projection regression checks cover unrelated defaults, mismatched snapshots, creation-vs-query precedence, deliberate manual viewing and query-only references. Browser checks against the existing resource-query conversation confirmed no old experiment, no unrelated history/average controls, eight live devices and stability through polling/reload. Deliberate historical selection showed the history label and task average; clearing it returned to the unlinked view. The original four-method conversation still followed its own merge and displayed four associated tasks. Zero training action POSTs and zero browser errors.
- Only client presentation and its regression checks changed; no training engine or running Agent/service was restarted. The complete workbench retains its workspace-wide latest-task view.
