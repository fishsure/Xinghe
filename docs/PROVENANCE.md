# Source and asset provenance

## SFT launcher in the public release

The deployed pre-release workspace used a shell launcher adapted from a local
training repository without an accompanying LICENSE. That copied shell body is
not distributed in this release. `engines/verl_sft.sh` is now a small AI4AI entry
point to the newly authored `engines/sft_launch.py`, which translates the owned
controller environment contract into the installed veRL CLI arguments. It keeps
the configured training defaults, validates device counts, uses argv rather than
shell evaluation, and replaces its process with `torchrun` for cancellation.

The original training repository and live deployment were not modified. veRL is
an external dependency; its source is not vendored. The release launcher was
checked with command-contract tests, not a new NPU training run. Earlier SFT
hardware results in VALIDATION.md apply to the deployed legacy launcher.

## Single-device GRPO / OPD adapter (2026-11-19)

`engines/onpolicy_train.py`, `ai4ai/onpolicy_math.py` and the controller integration are newly authored in AI4AI. No ScienceWorld task code, external training script, environment implementation or datasets were copied for these methods. Installed Torch / Transformers / torch-npu remain external dependencies. Source formulas and defaults were checked against the local veRL 0.9 checkout (Apache-2.0); the adapter does not import that checkout's trainer or launch Ray/vLLM.

Read-only references (SHA-256):

| Reference | Fingerprint | Use |
| --- | --- | --- |
| science-posttrain/scripts/run_grpo.sh | 7fd1feca880d46524defe25da38d1c3676e88acc86bcb85a14b06f641191adfb | Inspected multi-card launch requirements; not launched or copied |
| science-posttrain/configs/opd_fusion.yaml | 9b684d1468ad4813226ac2d0b1a8c47d3eed7476cd592e5babec05a8c28507df | Pure K1 policy gradient, loss clamp 10, seq-mean-token-mean, LR 5e-7 |
| veRL trainer/ppo/core_algos.py | d0fd036cff639b6d741efed3fcc6f27fe20a5e66a9efde780e25b439ee7bf3f1 | Sample-standard-deviation GRPO, clipped surrogate and k3 reference KL |
| veRL trainer/distillation/losses.py | 8fc5835f410228c110f492a10dddfe6ce3274efd22f439dfaf8c88c5d5a6d843 | Symmetric [-10,10] loss clamp, negative detached K1 as policy advantage |

The student and teacher tokenizer token-map fingerprints matched during the deployment check. Machine paths and model weights remain in ignored local configuration/runtime; none are vendored into source.


## Model merging adapter (v0.5)

`engines/merge_models.py`, `ai4ai/merging.py`, `ai4ai/merge_inspection.py` and `ai4ai/merge_math.py` are newly authored. No original training code or MergeKit code is vendored or invoked. Linear weight averaging and tensor-wise SLERP are implemented from their mathematical definitions, following the method descriptions linked in [MERGING](MERGING.md). Torch and safetensors remain installed external dependencies. Tokenizer compatibility normalization is limited to proven inert ByteLevel fields, with references and encoding probes documented there. Inputs remain read-only and are SHA-256 checked before and after each merge.


## Direct weight programming

The v0.7 structured weight reader, operation validator, supervised editor, sparse difference audit and paired pilot adapter are independently authored in this workspace. Conceptual reference: Rikiya Takehi, Jayden Teoh, Alex Zhang and Omar Khattab, [Sparks of Weight-Space Programming](https://rikiyat.github.io/blog/weight-space-programming/) (MIT CSAIL, November 2026). No source code, experimental logs, weights or benchmarks were copied from that project. The current Qwen3 executor is not a reproduction of the original Qwen3.5 experiment and does not implement its unrestricted Python kernel or causal analysis.

## Frontend assets

- Lucide SVG artwork: pinned `lucide-static@1.78.0`, full ISC/Feather MIT notices at `plugins/workbench/LUCIDE-LICENSE`.
- Paper-reading guidance: adapted from Hugging Face Skills, Apache-2.0 text and NOTICE retained beside the skill.
- `compute-server.svg`: authored for this public release, replaces a product photograph whose redistribution permission was not recorded.
- `docs/logo.png`: supplied project branding. The code license does not grant trademark rights or imply institutional endorsement; see ASSET_NOTICE.md. Original unused logo drafts are omitted.

## Documentation visuals (2026-12-14)

The overview, architecture and validation-gate diagrams are project-authored and generated with Python's standard library. UI screenshots render the current `RecordingDemo` component in isolation, with a persistent simulation banner and no training API calls. Model evaluation and fusion/OPD figures are presentation materials from the separate Xinghe-X1-4B model project; they are not public-platform release validation. See [asset provenance](assets/README.md) and [model data snapshots](data/README.md).
