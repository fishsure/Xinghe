# 安装与首次启动

## 推荐：一条命令准备并启动

克隆仓库后，在仓库根目录执行：

```bash
python3 scripts/quickstart.py
```

只需先准备 Python >=3.10（包含 venv / pip）和依赖下载网络。Linux / macOS 的 x64 / arm64 支持自动准备界面环境；真实昇腾训练及 Linux 进程监管需要对应设备和系统。

| 步骤 | 入口自动完成的工作 |
| --- | --- |
| 运行时 | 优先复用合适的 Node；否则下载官方 Node 24 并核验 SHA-256，存入工作区；必要时安装私有 npm 12 |
| 依赖 | 按提交的锁文件安装 Harness，遵守按版本批准的安装脚本策略；复用已完成的安装 |
| 设置环境 | 创建 `.venv` 并安装设置依赖 PyYAML，训练环境单独使用 |
| 本地配置 | 首次生成 `configs/local.json`；优先发现当前 Conda / venv 的训练解释器，已有配置保持原样 |
| 界面与插件 | 无服务启动地初始化 Web profile，构建并注册训练工具、品牌和工作台 |
| 服务 | 统一启动控制服务与 Web，按 Ctrl+C 停止本入口启动的服务 |

打开终端显示的 Web 认证地址，进入左侧 **流程体验**。体验使用模拟数据，无需模型权重、不占用 NPU；模型 API 在 Harness 设置中配置后才能进行真实对话。

下载和生成的内容保存在被忽略的 `.venv/`、`runtime/`、`harness-runtime/`、`harness-home/` 等目录中。不会全局替换 Node、安装驱动、覆盖 Torch 或自动下载模型。源码依赖锁定；私有 Node 从 [Node 官方发行目录](https://nodejs.org/dist/index.json) 选择最新 24 系列，私有 npm 固定为 12.2.3。

## 复用环境与模型，减少手动配置

可以一次传入已有解释器、学生和教师目录：

```bash
python3 scripts/quickstart.py \
  --training-python .venv-training/bin/python \
  --model-path assets/models/Qwen3-0.6B \
  --teacher-path assets/models/Qwen3-4B
```

这些参数只需首次注册或改路径时提供。路径应指向已存在的解释器或 Hugging Face 模型目录；模型目录必须包含 `config.json`，真实权重由预检进一步确认。仓库内模型自动写为相对路径。修改已有配置前，原文件自动备份至 `runtime/config-backups/`；本地配置和备份权限为 0600，不进入 Git。

真实训练仍需独立 ML 环境：`requirements-training.example.txt` 是原部署参考版本，Torch / torch-npu / CANN 应按设备官方安装矩阵匹配。当前公开版 SFT 启动器通过了命令契约测试，尚未在全新 NPU 环境重新安装和实训。自动环境检查只检测包和路径存在，不代表训练兼容性验证通过。

首次通过对话只读查询资源，再规划 1 步预算并做方法预检。OPD 教师必须是本地权重，token ID / 词表与学生兼容；API 对话教师不能替代逐 token 概率。流程体验中的 GSM8K 方案没有接入真实引擎。

## 其他入口

```bash
python3 scripts/quickstart.py --check          # 只读检查，不安装、不启动
python3 scripts/quickstart.py --check --json   # 机器可读检查
python3 scripts/quickstart.py --setup-only     # 只初始化，不启动
python3 scripts/quickstart.py --no-download    # 已准备好依赖时使用；缺失则提示退出
python3 scripts/quickstart.py --port 3081      # 调整 Web 端口；控制端口固定 3090
```

默认两项服务仅绑定本机 `127.0.0.1:3090` / `127.0.0.1:3080`。端口已占用时会退出，不自动停止已有进程。服务停止会影响它监管的活动任务，请在任务结束后维护。

远程使用时，在本地建立 SSH 转发（替换 `user@host`）：

```bash
ssh -L 13080:127.0.0.1:3080 user@host
```

浏览器使用本地 13080 端口及 Harness 提供的认证信息。凭据由 Harness 的本地设置管理；不要将带 token 的地址放入公开截图或 Issue。

## 已有部署与开发者

原有分步脚本继续可用。已初始化的工作区可分别运行：

```bash
python3 scripts/control.py serve
bash scripts/start-harness.sh
```

Linux 上安装 tmux 后，也可用 `python3 scripts/services.py start`，以及 `status` / `stop` 管理。首次配置推荐使用新入口，不再需要“启动一次 → 停止 → 手动注册插件”。工作区移动后，重新运行入口会更新插件本地路径。

## 常见问题

- 依赖下载失败：修正网络或镜像设置后重跑；已完成的步骤会复用。不要删除锁文件掩盖不兼容。
- Python 无法创建 venv：先安装操作系统对应的 Python venv / pip 组件，再重跑。
- 找不到插件或素材：重跑 `python3 scripts/quickstart.py --setup-only`，再启动服务。
- 端口占用：确认当前工作区是否已启动；不要误停其他任务。
- NPU 预检拒绝：检查设备空闲状态、解释器、权重、磁盘和进程预算，不绕过预检抢占设备。
