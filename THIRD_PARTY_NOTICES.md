# Third-party notices

| Component | Use | License / notice |
| --- | --- | --- |
| Lucide / Feather artwork (`lucide-static@1.78.0`) | Vendored SVG path data | ISC and Feather MIT; full text: [LUCIDE-LICENSE](plugins/workbench/LUCIDE-LICENSE) |
| Hugging Face Skills / huggingface-papers | Adapted paper-reading guidance | Apache-2.0; [LICENSE](.dsh/skills/paper-reading/LICENSE) and [NOTICE](.dsh/skills/paper-reading/NOTICE) |
| GSM8K illustrated problem | One translated sample question in the isolated flow experience; scripted completions | MIT; [upstream](https://github.com/openai/grade-school-math), full text: [GSM8K-MIT](docs/licenses/GSM8K-MIT.txt) |
| DeepSeek Harness (`@deepseek-ai/dsh@0.2.2-rc.1`) | Installed npm dependency | MIT according to its package metadata; dependency license files remain in its installation |
| veRL | External SFT framework and algorithm references | Apache-2.0; no framework source is vendored |
| Torch, torch-npu, Transformers, safetensors, PyArrow, PyYAML | External setup/training dependencies | Retain each package's own license; these packages are not included in source archives |

The old shell body adapted from a local training repository without a LICENSE
is omitted from the public release. Its replacement and all algorithm / source
references are recorded in [PROVENANCE](docs/PROVENANCE.md).

No model weights, GSM8K corpus files, downloaded paper full text, or historical run
artifacts are distributed. The tiny JSONL examples were authored for this
project. GSM8K appears in the isolated flow experience scenario; this release
does not implement production GSM8K import. Project branding is described in
[ASSET_NOTICE](ASSET_NOTICE.md). No upstream endorsement is implied.
