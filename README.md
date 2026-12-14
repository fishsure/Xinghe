<p align="center"><img src="docs/logo.png" width="400" alt="科言星河 Xinghe"></p>

<h1 align="center">科言星河 · Xinghe</h1>
<p align="center"><strong>情境认知驱动的大模型自主学习与能力增强</strong></p>
<p align="center">
  <a href="https://xinghe-science.github.io/">项目主页</a> ·
  <a href="https://xinghe-science.github.io/platform.html">平台介绍</a> ·
  <a href="docs/INSTALL.md">安装上手</a> ·
  <a href="docs/README.md">文档导航</a> ·
  <a href="https://huggingface.co/USTC-AGI/Xinghe-X1-4B">星河模型</a>
</p>

从自然语言目标出发，把**学术检索、资源规划、模型后训练、过程观测与独立验证**组织为可追踪的实验。平台不仅发起训练，也记录为什么选择方法、实际执行了什么，以及候选模型是否值得继承。

**本仓库发布科言星河实验平台（内部模块名 AI4AI），当前版本为 `v0.9.0-rc.1`。** Xinghe-X1-4B 的正式科学后训练属于独立模型项目；其成果与实验见 [模型成果](docs/MODEL_RESULTS.md)，不等同于本仓库执行器已经复现了这些成绩。

![平台研究框架：任务、能力、资源和经验共同驱动学习与验证](docs/assets/learning-loop.svg)

## 先看平台

![当前仓库流程体验组件：对话、训练动态、阶段与曲线](docs/assets/platform-demo.png)

*界面预览来自当前源码的隔离流程体验。图中的对话、设备、曲线和分数均为模拟数据，不调用训练服务、不占用 NPU，也不是模型能力提升证据。真实工作台读取实际任务记录。*

| 环节 | 你可以做什么 | 留下的证据 |
| --- | --- | --- |
| 文献与规划 | 检索论文，阅读方法和实验，提出本地可检验假设 | 来源、读取范围、引文、适配与限制 |
| 实验执行 | 组织 SFT、RL / GRPO、OPD、融合或显式权重编辑 | 计划、资源、实际步骤、独立模型产物 |
| 过程观测 | 在对话和工作台查看阶段、曲线、轨迹与设备 | 同一任务的日志、指标与事件 |
| 验证与继承 | 比较开发集、分类回归项和最终独立测试 | 晋升或保留基线的决定、模型谱系 |

[平台架构与工作流程](docs/OVERVIEW.md) · [工作台详解](docs/WORKBENCH.md) · [流程体验](docs/DEMO.md)

## 基于什么搭建

| 能力 | 复用的基础 | 平台增加的工作 |
| --- | --- | --- |
| Agent 交互 | DeepSeek Harness | 训练工具、工作台、会话与任务关联 |
| SFT | 外部 veRL 原生训练器、FSDP | 自建 CLI 适配、预算、运行目录与导出 |
| RL / GRPO | Torch、Transformers、torch-npu；目标参考 veRL | 单 NPU 在线采样、奖励、更新与轨迹记录 |
| OPD | 同上；sampled reverse-KL K1 策略梯度 | 冻结本地教师、同 token 评分和兼容检查 |
| 融合 / 编辑 | Torch、safetensors | linear / SLERP、受限显式操作、来源保护与审计 |

当前真实 RL / OPD 主要面向单 NPU、≤2B 未量化 Qwen3 和可验证整数奖励；多轮改进最多三轮，采用错误驱动的规则策略。权重编辑是独立显式操作，尚不由多轮策略自动选择。完整范围见 [架构](docs/OVERVIEW.md)、[来源说明](docs/PROVENANCE.md) 与各方法文档。

## 快速开始

克隆后，在仓库根目录执行一条命令（需要 **Python >=3.10**）：

```bash
python3 scripts/quickstart.py
```

入口自动检测并补齐工作区私有 Node / npm、安装锁定的 Harness、创建设置环境、初始化配置、构建并注册插件，最后统一启动控制服务和 Web 界面。无需先手动启动 Harness，也无需分别开两个终端；按 Ctrl+C 统一停止。重复运行会复用依赖并保留已有配置。

```bash
python3 scripts/quickstart.py --check       # 只读检查，不安装、不启动
python3 scripts/quickstart.py --setup-only  # 只准备环境，稍后再启动
```

初次打开终端提示的认证地址，进入左侧 **流程体验** 即可查看交互，无需模型和 NPU。需要真实对话时，在 Harness 设置中配置模型 API。真实训练还需匹配设备的 Torch / torch-npu / CANN / veRL 和本地权重；入口可复用已有训练环境并通过参数注册模型，见 [安装指南](docs/INSTALL.md)。当前公开版 SFT 启动器尚未重新完成 NPU 实训。

**第一次使用，先只读检查：**

> 查询当前支持的训练方法、模型、数据集和 NPU 资源。本次只查询，不创建任务，不启动训练。

**准备真实训练，先规划与预检：**

> 规划 qwen3-0.6b 在 math-demo 上的 1 步 SFT，使用 NPU 0。先预检，不启动。

只想了解交互，可打开左侧 **流程体验**。更多命令见 [上手案例](docs/CASES.md)。本地模型、教师和 JSONL 通过被忽略的 `configs/local.json` 注册，参考路径为 `assets/models/Qwen3-0.6B` 与 `assets/models/Qwen3-4B`。

## 文档与模型成果

| 想了解什么 | 从这里开始 |
| --- | --- |
| 整体架构、研究框架与界面 | [平台概览](docs/OVERVIEW.md) |
| 安装、依赖与首次启动 | [安装指南](docs/INSTALL.md) |
| 工具调用与操作示例 | [上手案例](docs/CASES.md) |
| 文献如何进入训练决策 | [文献辅助](docs/LITERATURE.md) |
| 多轮方法、回归门槛与继承 | [多轮改进](docs/IMPROVEMENT.md) |
| RL / OPD、融合、权重编辑 | [RL / OPD](docs/RL_OPD.md) · [融合](docs/MERGING.md) · [编辑](docs/WEIGHT_EDITING.md) |
| 失败经验和证据边界 | [工程经验](docs/ENGINEERING.md) · [验证记录](docs/VALIDATION.md) |
| Xinghe-X1-4B 与融合实验 | [模型成果与可视化实验](docs/MODEL_RESULTS.md) |
| 许可证、来源与发布 | [来源](docs/PROVENANCE.md) · [发布](docs/RELEASING.md) |

## 开发与验证

```bash
python3 -m unittest discover -s tests -v
node tests/test_agent_activity.cjs
node tests/test_demo.cjs
python3 scripts/build-all.py
node --check plugins/workbench/lib/client.js
python3 scripts/release.py check
```

已安装 Harness 时另运行 `node tests/test_training_plugin.mjs`。文档示意图可用标准库重建：`python3 scripts/build-docs-assets.py`。测试和构建不启动 NPU 训练；CPU Torch 与 Linux 进程测试条件见 [验证说明](docs/VALIDATION.md)。

```text
ai4ai/            控制服务、队列、评测与任务监管
engines/          SFT、单 NPU RL/OPD、融合与编辑执行器
plugins/          Harness 工具、品牌和工作台
.dsh/skills/      论文阅读 Skill 与其许可证
docs/            安装、架构、图文展示、来源与验证
scripts/         初始化、构建、服务管理与发布打包
tests/           后端、前端及发布边界测试
```

运行状态保存在被忽略的 `runs/`、`state/`、`runtime/` 与 Harness 本地目录。模型、凭据、会话和历史运行记录不随源码分发。源码制品使用 `python3 scripts/release.py build` 生成；详见 [发布流程](docs/RELEASING.md)。

## 许可与致谢

项目自有代码采用 [Apache-2.0](LICENSE)。第三方组件、技能和素材保留各自许可证，见 [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md)；品牌与机构标识见 [ASSET_NOTICE](ASSET_NOTICE.md)。模型和数据集许可由使用者另行遵守。

中国科学技术大学认知智能全国重点实验室 · AGI 组。感谢华为昇腾算力提供支撑。
