# 模型融合

AI4AI 现在可以将两个兼容的模型权重融合成一个独立 Hugging Face 模型，再交给既有多轮评测与晋升流程。执行器是本工作区新写的 CPU 适配器，使用现有 Torch / safetensors；没有改动或启动原训练项目的脚本，没有安装或调用 MergeKit。

## 使用

工作台 → 新建实验 → **模型融合实验**，选择模型家族、主来源、第二来源、算法和第二来源比例（SLERP 时为插值位置 t）。来源可选已注册模型或本平台已完成的 SFT / RL / OPD / 融合 HF 导出。不同路径但内容相同的输入会被识别为没有实际融合效果。

网页的此模式自动运行一次完整的算术实验：主来源基线推理 → CPU 融合 → 导出模型 → 同题开发集/回归推理 → 晋升判断 → 最终独立测试。NPU 用于推理，融合本身使用 CPU，优化器更新数为零。主来源是本次实验的保留基线，不一定是原始预训练模型。

在对话中可以说：

> 查询可用融合来源，选择同结构的 RL 和 OPD 导出，规划一次数学模型融合实验，使用 SLERP，插值位置 0.5，只运行一轮并进行对照评测。通过预检后启动，最终没有改善就保留主来源。

工具沿用 `ai4ai_training_catalog`、`ai4ai_plan_training` / `ai4ai_start_training`、状态和日志工具。`catalog.merge_sources` 提供精确来源 ID，格式为 `model:注册ID`、`run-xxxxxxxxxxxx` 或 `run-xxxxxxxxxxxx:rN`。来源不接受任意磁盘路径。

单独 `method=merge` 的任务仅导出权重，不自动评测；参数只使用 model、merge_primary（可选）、merge_source、merge_algorithm、merge_alpha，不能传训练步数、数据集、教师或设备。它的状态显示 CPU、0 个优化器步骤。需要评测时使用 `ai4ai_plan_improvement` / `ai4ai_start_improvement`，设 `methods=["merge"]`、max_rounds=1、patience=1、一个新 seed，并选择评测 NPU。

## 算法和兼容性

- **linear**：逐张量执行 `(1-alpha) * 主来源 + alpha * 第二来源`，默认 alpha=0.5。
- **SLERP**：每个完整张量作为一个向量，以两向量范数归一化后的夹角计算球面插值系数，再作用于原始向量。参数 t 处于 (0,1)，不是线性贡献系数。零范数或夹角余弦绝对值大于 0.9995 时回退到 linear，并记录回退张量数。

两种方法目前均限定两个不同、未量化、≤2B 的 Qwen3 模型。要求模型结构字段、全部张量名称/形状、词表和 token ID、分词行为兼容。0.6B 与 4B 不可直接融合。兼容检查会统一等价的旧/新 RoPE 配置表示，并处理 Hugging Face 导出省略的共享 embedding / LM head：只有配置声明共享且实际存储的重复权重完全相等时才折叠，输出保存一个规范张量。参数变化统计不重复计算该共享别名。仅 LoRA adapter 也不是完整模型输入，应先在独立流程中导出全量模型。相同结构只能证明可执行，不能证明来自同一预训练初始化或融合有益，应优先选择共同基座的微调导出。

兼容性包括 BPE 合并规则、normalizer、预分词器、post-processor、decoder 和 added-token 行为。只有 ByteLevel 的不改变 token 的偏移元数据，以及其 decoder 不使用的预分词器字段被规范化；add_prefix_space/use_regex 在预分词器中的含义依然严格检查。部署验证另外检查过原始、RL、OPD 分词器在中英文、空白、Unicode、特殊 token 等编码探针上的 token ID 和解码一致性。

方法参考：[MergeKit 官方方法说明](https://github.com/arcee-ai/mergekit/blob/main/docs/merge_methods.md)、[Model Soups 原论文](https://proceedings.mlr.press/v162/wortsman22a.html)。兼容性细节依据 [Hugging Face ByteLevel 偏移说明](https://huggingface.co/docs/tokenizers/v0.23.3/en/api/post-processors)和[Tokenizers ByteLevel 实现](https://docs.rs/tokenizers/latest/src/tokenizers/pre_tokenizers/byte_level.rs.html)。这里只实现上述两个算法，没有实现 TIES、DARE、任务向量融合、层拼接或跨架构融合。

## 执行与观察

预检会估计主机 RAM 和 FP32 导出所需磁盘，并检查进程预算。融合按张量处理，累积至约 256 MiB 写出一个 safetensors 分片，单个大张量单独分片；没有同时加载两个完整语言模型或优化器。前端显示两个来源、比例/插值位置、实际已处理张量数、全量存储张量的参数变化 L2、变化参数数量及来源校验状态，不伪造 loss。

输入权重在融合前后分别计算 SHA-256，源文件从不写入。输出以 FP32 保存，避免把微小的微调差异在再次量化为 BF16 时抹去。每个输出分片也记录 SHA-256。L2 使用 FP64 分块累加，范围是全部已保存张量，非抽样向量；同内容输入、NaN/Inf 和没有实际参数变化的输出都不能标为成功。

运行文件为 merge-plan.json、merge-progress.json、merge-result.json、training.log 和 model/；中间输出在 model.tmp，只有完整验证后才发布为 model/。所有任务仍使用已有持久化队列、超时、取消、后代进程回收和重启中断语义。相关文件均在被忽略的 runs/ 内。失败时可能保留未发布的中间文件供排查，不覆盖源模型。

## 多轮流程

`methods` 新增 merge，可使用如 `["sft","rl","merge"]` 的有序子集。merge_primary 可指定整个任务的起始模型；每轮融合实际使用当前开发集最佳版本作为主来源，固定已选择的第二来源。未晋升的融合尝试会将第二来源参数减半，避免在相同父模型上重复相同比例；比例与理由写入轮次策略。晋升后继续当前方法，否则按列表轮换。

融合轮次不生成训练样本，也没有训练 loss 或优化器步骤，采用相同的开发集严格改善、每类回归不退化、最终独立测试严格改善的门槛。候选导出只有通过门槛才继承；无改善时保留已有最佳版本。

新的评测题排除所选自有来源及其可追踪父来源记录中已知的训练与历史评测提示（最多追溯 100 个来源、20 万条唯一提示），另做重叠检查；不会把历史测试分数用于决策。注册外部模型的训练数据可能未知，检查不等于全局去污染证明。程序化小规模算术结果也不代表广泛数学能力、统计显著性或任何融合必然有效。
