# 安装与首次启动

## 支持范围

- 推荐 Linux，Python >=3.10，Node.js >=24.9 和 npm；可选 tmux。
- macOS 可做源码构建、浏览器流程体验和大部分单元测试；Linux `/proc` 进程监管和 Ascend 训练不在 macOS 验证。
- 默认控制服务与 Harness 分别绑定 `127.0.0.1:3090` / `127.0.0.1:3080`。远程访问通过 SSH 转发，使用 Harness 首次启动生成的认证链接。
- 控制服务仅依赖 Python 标准库。`configure-harness.py` 另需 PyYAML。真实训练需要独立 ML 环境。

## 1. 安装、构建

在仓库根目录执行：

```bash
bash scripts/install-harness.sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-setup.txt
python3 scripts/build-all.py
.venv/bin/python scripts/init-workspace.py
```

锁文件采用原部署的已验证 npm 依赖图，固定 Harness 及其传递依赖。项目为 npm 12 明确列出按版本批准的必要安装脚本，不全局放开脚本权限，见 [npm 安装脚本策略](https://docs.npmjs.com/cli/commands/npm-install-scripts/)。

`init-workspace.py` 生成权限为 0600 的 `configs/local.json`，已存在时拒绝覆盖。初次只看流程体验时不必拥有模型权重；真实训练预检会拒绝缺少模型的请求。

## 2. 初始化 Harness 并注册插件

```bash
bash scripts/start-harness.sh
```

等首次启动生成 `harness-home/profiles/web/cordis.patch.yml` 后，按 Ctrl+C 停止，再执行：

```bash
.venv/bin/python scripts/configure-harness.py
```

该脚本只修改当前工作区内的插件配置，不写 API 密钥或模型路由。Harness 要求的绝对模块路径由脚本在运行目录本地生成；仓库可以整体移动，移动后重新运行配置脚本。

## 3. 启动

两个终端分别运行：

```bash
python3 scripts/control.py serve
```

```bash
bash scripts/start-harness.sh
```

Linux 上若安装 tmux，可改用 `python3 scripts/services.py start`；`status` 查看状态，`stop` 停止本工作区服务。停止控制服务会影响它监管的活动任务，请在任务结束后维护。

远程示例（替换 `user@host`）：

```bash
ssh -L 13080:127.0.0.1:3080 user@host
```

浏览器打开本地 13080 端口并使用 Harness 提供的认证信息。不要把带登录 token 的 URL 放入公开 Issue、截图或 README。模型 API 由 Harness 自己的设置和凭据存储配置，不嵌入源码。

## 4. 真实训练环境

把独立环境的解释器写入 `configs/local.json` 的 `training_python`，并注册本地学生、教师和 JSONL。推荐在仓库内用相对路径引用；也可引用既有外部环境，但不修改外部训练仓库。

`requirements-training.example.txt` 只是原部署参考版本：Torch / torch-npu / CANN 需按设备的官方安装矩阵安装，veRL 的配置接口也需匹配。本发布版没有在一个全新 NPU 环境重新安装和实训，不能保证把这些行直接 pip install 就能运行。

首次先使用只读资源工具和 1 步预算的规划请求。SFT、RL / GRPO、OPD 的参数和数据格式见对应文档；OPD 的教师必须是本地权重且 token ID / 词表与学生兼容。API 对话教师不能替代逐 token 概率。演示中的 GSM8K 方案没有接入真实引擎，不能直接把合成算术任务改名当作 GSM8K。

## 常见问题

- 找不到插件：先完成 Harness 首次启动，再运行配置脚本，最后重启 Harness。
- 缺少 logo 或服务器图：运行 `python3 scripts/build-all.py`；构建源素材都在仓库内。
- 依赖缺失：`npm ci` 失败时检查 Node 版本、registry 访问和平台；不要删除锁文件来掩盖不兼容。
- NPU 预检拒绝：检查设备是否空闲、解释器和权重路径、磁盘与进程预算。不要绕过工具直接抢占设备。
