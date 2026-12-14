# 发布源码

当前版本：`0.9.0-rc.1`，许可证：Apache-2.0。此文档不自动创建 GitHub 仓库或上传内容。

## 本地检查

```bash
python3 -m unittest discover -s tests -v
node tests/test_agent_activity.cjs
node tests/test_demo.cjs
python3 scripts/build-all.py
node --check plugins/workbench/lib/client.js
python3 scripts/release.py check
python3 scripts/release.py build
```

`dist/` 包含 zip、tar.gz、`SOURCE_MANIFEST.json` 和 `SHA256SUMS`。源码清单逐文件记录 SHA-256；在同一 Python / zlib 打包环境中，同样的源文件产生同样的制品字节。前端生成的 `lib/` 不在发布包中，解压后可从原始 JS/CSS/SVG/PNG 重新构建。

打包仅使用白名单目录和根文件。不会复制 Git 历史、venv、依赖安装目录、本机 JSON、模型、训练运行、会话、token、日志或产品照片。不要直接把线上整个工作目录压缩上传。

## GitHub 仓库

先检查 `.gitignore` 与暂存区。建议从这个干净源码树初始化首次提交，不迁移服务器上未审计的历史。创建自己的 GitHub 仓库后，按 GitHub 提供的命令配置远端；推送前检查：

```bash
git status --short
git diff --cached --stat
git diff --cached --check
```

GitHub Actions 对 Ubuntu 的 Python 3.10 / 3.12 / 3.14 进行测试，构建两个客户端插件，并运行发布审计。CI 不包含模型下载、NPU 实训或外部论文网络请求。只有本地和 CI 均通过，才创建 `v0.9.0-rc.1` tag 和 prerelease；将 `dist/` 中的制品作为附件，并使用 CHANGELOG 的对应段落作为发布说明。

## 发布边界

- 该版本是 RC，不把历史 smoke run 包装成新硬件验证。
- 真实引擎保留 SFT/GRPO/OPD/融合/编辑能力；流程体验只展示单学生 SFT → GRPO → OPD。
- 旧的来源许可证不明的 SFT shell 主体和未记录再分发许可的产品照片不随包发布。
- 保留第三方许可证与 NOTICE；项目代码许可证不提供机构商标授权。
