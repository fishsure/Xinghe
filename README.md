# Xinghe (AI4AI)

**用自然语言组织 LLM 后训练，并在一个工作区里观察计划、设备、曲线和评测。**

AI4AI 在 DeepSeek Harness 上提供对话式训练工具和 Web 工作台。当前发布候选版为 **v0.9.0-rc.1**，支持文献辅助决策、SFT、GRPO、OPD、模型融合、显式权重编辑和受预算约束的多轮改进。训练主要面向已配置的 Linux / Ascend 环境；控制服务和源码测试不需要加载模型。

## 能做什么

| 模块 | 当前实现 |
| --- | --- |
| 对话与训练工作台 | 会话关联任务、阶段状态、日志、设备选择、历史曲线和推理采样 |
| SFT | 通过外部 veRL 训练；本地 JSONL 转换、预算控制、检查点导出 |
| RL / GRPO | 单 NPU、整数答案奖励、组内采样、冻结参考策略 |
| OPD | 学生在线采样、本地冻结教师逐 token 评分；要求 token 词表兼容 |
| 模型融合 | 同结构 Qwen3 检查点的 linear / tensor-wise SLERP、独立导出 |
| 权重编辑 | 受限 Qwen3 MLP 显式操作、源权重保护、差异审计与配对检查 |
| 文献辅助 | 论文检索、Methods / Experiments 阅读、读取范围验证和有引文的训练建议 |
| 多轮改进 | 最多三轮；开发集驱动策略、回归门槛和最终封存测试 |
| 流程体验 | 隔离的浏览器脚本：GSM8K 场景、SFT → GRPO → OPD；默认 2×，先显示文字再更新曲线 |

**流程体验中的曲线、轨迹和分数是模拟数据。** 它不下载 GSM8K、不调用模型 API、不提交训练，也不写入真实实验记录。真实自动实验目前使用项目内的可验证算术配方，不能把小样本训练指标当成通用数学能力提升。

## 快速开始

需要 **Node.js >=24.9 / npm**、**Python >=3.10**；真实训练与进程监管需要 Linux。Node 和 Python 环境由使用者安装，模型和数据通过本机配置注册。

```bash
# 在仓库根目录安装固定版本的 Harness（harness-runtime/ 被 Git 忽略）
bash scripts/install-harness.sh

# 独立的设置环境，只安装 PyYAML；不安装 ML 训练栈
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-setup.txt
.venv/bin/python scripts/init-workspace.py

# 构建前端插件；不启动服务、不训练
python3 scripts/build-all.py
```

接下来按 [安装与首次启动](docs/INSTALL.md) 初始化 Harness、注册插件并启动控制服务。训练环境中的 PyTorch / torch-npu / CANN / veRL 需要匹配，不能直接用一个通用依赖文件替代设备安装文档。

模型路径示例为 `assets/models/Qwen3-0.6B` 和 `assets/models/Qwen3-4B`。复制自己的模型到相应位置或修改被忽略的 `configs/local.json`；这些目录不会进入源码包。公开配置只使用相对路径，机器上的凭据和绝对模块路径只生成到被忽略的运行目录。

## 上手命令

先用只读请求检查环境：

> 查询当前支持的训练方法、模型、数据集和 NPU 资源。本次只查询，不创建任务，不启动训练。

真实训练先规划，再通过工具提交：

> 规划 qwen3-0.6b 在 math-demo 上的 1 步 SFT，使用 NPU 0。先预检，不启动。

左侧 **流程体验** 可快速查看完整交互：输入框自动填入 GSM8K 指令，点击发送后开始。其余资源检查、RL、OPD、融合、权重编辑、文献辅助与多轮任务见 [上手案例](docs/CASES.md)。

## 仓库结构

```text
ai4ai/                 标准库控制服务、队列、评测和任务监管
engines/               SFT 启动入口、单 NPU GRPO/OPD、融合与编辑
plugins/               Harness 训练工具、品牌与工作台插件
.dsh/skills/           论文阅读技能及其许可证
configs/               可发布的配置示例（local.json 不提交）
data/examples/         极小的自有测试数据
docs/                  安装、功能边界、来源与发布说明
scripts/               构建、初始化、服务管理与源码打包
tests/                 后端、前端和发布边界测试
```

运行时都在当前工作区的 `harness-runtime/`、`harness-home/`、`state/`、`runs/` 和 `runtime/`。这些目录、API 凭据、模型权重和历史记录不进入 Git，也不进入发布包。其他训练项目不作为源码目录或可写依赖。

## 开发和验证

```bash
python3 -m unittest discover -s tests -v
node tests/test_agent_activity.cjs
node tests/test_demo.cjs
python3 scripts/build-all.py
node --check plugins/workbench/lib/client.js
python3 scripts/release.py check
```

已安装 Harness 时还可以运行 `node tests/test_training_plugin.mjs`。CPU Torch 检查与 Linux 进程取消测试见 [验证说明](docs/VALIDATION.md)。普通单元测试使用临时数据和 stub，不启动 NPU 训练。

```bash
# 生成带源码清单、哈希和固定元数据的 zip / tar.gz
python3 scripts/release.py build
```

制品生成到被忽略的 `dist/`。打包前会检查来源白名单、敏感文件名、典型密钥和本机用户路径；拒绝模型、运行记录及符号链接。检查器是基础防线，发布前仍需检查 Git 暂存内容。详见 [发布流程](docs/RELEASING.md)。

## 进一步阅读

[工作台](docs/WORKBENCH.md) · [多轮改进](docs/IMPROVEMENT.md) · [RL / OPD](docs/RL_OPD.md) · [融合](docs/MERGING.md) · [权重编辑](docs/WEIGHT_EDITING.md) · [文献辅助](docs/LITERATURE.md) · [流程体验](docs/DEMO.md)

## 许可证

项目自有代码采用 [Apache-2.0](LICENSE)。第三方素材和技能保留各自许可证，见 [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md)；品牌与机构标识说明见 [ASSET_NOTICE](ASSET_NOTICE.md)。模型权重及数据集的许可证由使用者另行遵守。

本版本为发布候选版。发布版 SFT 启动入口经过命令契约测试，尚未重新完成 NPU 实训；此前部署的硬件验证不能当作本候选版在任意新环境上的保证。
