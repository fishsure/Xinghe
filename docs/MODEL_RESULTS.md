# 星河模型成果与可视化实验

[文档导航](README.md) · [模型主页](https://xinghe-science.github.io/model-zh.html) · [英文主页](https://xinghe-science.github.io/model.html) · [Hugging Face](https://huggingface.co/USTC-AGI/Xinghe-X1-4B)

本页记录**独立模型项目**的主页成果，不是本平台 RC 版本的训练验收成绩。Xinghe-X1-4B 基于 Qwen3.5-4B，项目后训练使用华为昇腾；最终整合为单一 BF16 检查点。端侧是部署方向，当前数据不构成目标终端时延、内存或能耗验证。

## 一图看两类能力

![九模型的科学 Reasoning 与 Agentic 二维评测概览](assets/model-evaluation.png)

横轴为 SciKnowEval 答案准确率，纵轴为 ScienceWorld 成功率。星河在这组记录中同时取得较高推理与交互结果，不代表所有模型在严格统一条件下的通用排名。

| 模型 | ScienceWorld 成功率 | SciKnowEval 准确率 |
| --- | ---: | ---: |
| DeepSeek-V4.1-Flash | 45.63% | 69.05% |
| GPT-6.1-Sol | 56.62% | 77.28% |
| Claude-Opus-5-5 | 62.12% | 81.98% |
| Qwen3.5-4B | 21.33% | 55.83% |
| Spark-X2.6-4B | 19.90% | 51.60% |
| MiniCPM3-4B | 3.63% | 25.19% |
| Gemma-3-4B-it | 2.53% | 31.60% |
| Phi-4-mini-instruct | 1.74% | 35.06% |
| Xinghe-X1-4B | 71.80% | 75.31% |

星河归档口径为 ScienceWorld easy 全量 test 1,819 个任务、SciKnowEval L3 保留集 405 题。额外 API、Qwen、Gemma 与 Phi 行由团队报告；模板与来源设置并非完全相同。DeepSeek 为开源模型，本对照通过 API 访问。完整字段见 [数据快照](data/model-evaluation.json)。

## 两条训练路线

```mermaid
flowchart TD
    B[共同基座 Qwen3.5-4B] --> R["科学 Reasoning 专家<br/>正确性 RL 与 CGE-GRPO"]
    B --> A["科学 Agentic 专家<br/>SFT 与交互式 RL"]
    R --> F[专家融合]
    A --> F
    B --> M["科学问答与环境任务<br/>混合任务 RL"]
    F --> X["最终二次融合<br/>Xinghe-X1-4B"]
    M --> X
```

CGE-GRPO 在组相对正确性优势上，为正确回答增加有界效率偏好；Agentic 轨迹采用环境反馈与终局奖励。当前是结果级优势，不将其称为逐动作精细信用分配。OPD 是另行比较的整合方法，**不属于最终发布模型的训练谱系**。

## 实验一：专项能力互补，线性融合仍有取舍

![相对基座的变化，以及不同 Reasoning 权重的线性融合结果](assets/expert-fusion-tradeoff.png)

- 单独强化一种能力，并未同时提高另一领域的结果。
- Reasoning 权重从 50% 增至 75% 时，SciKnowEval 增加约 3.20 个百分点，ScienceWorld 下降约 25.06 个百分点。三个受测中间比例均未同时保留两位专家的专项成绩。

图中是实测检查点之间的连接，不是训练时间曲线。

## 实验二：初始化影响多教师 OPD 的效果

![两种初始化在零步与50步多教师OPD后的成绩](assets/opd-initialization.png)

在同一教师组、相同训练查询顺序和 50 次更新预算下：

| 学生起点与预算 | SciKnowEval | ScienceWorld |
| --- | ---: | ---: |
| 基座 → 50 步 OPD | 54.73% | 58.18% |
| 融合起点，0 步 OPD | 69.23% | 74.22% |
| 融合 → 50 步 OPD | 70.06% | 77.51% |

**无需 OPD 更新的融合起点已高于基座蒸馏 50 步的结果；短程 OPD 在融合起点上进一步整合能力。** 每种初始化仅有单次运行，相同更新数不等于相同算力或耗时，也未隔离能力起点与接近教师等机制。

以上两组实验均用 SciKnowEval dev 404 题 × 16 次采样、ScienceWorld easy dev 1,796 个任务，与上方最终评测分开报告。更多融合方式和指标见 [开发实验快照](data/model-studies.json) 与 [模型主页](https://xinghe-science.github.io/model-zh.html#two-route-study-title)。

## 数据与图的来源

本页是截至 2026-12-14 从项目主页整理的资料快照，不自动跟踪后续实验。数据、配图来源和文件指纹见 [配图说明](assets/README.md) 与 [快照索引](data/README.md)。本仓库没有分发模型权重、原始采样或训练日志；复核结果需访问模型项目的相应公开材料。
