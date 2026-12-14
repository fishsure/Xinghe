# 文档配图与来源

## 平台示意图

`learning-loop.svg`、`system-architecture.svg`、`validation-gates.svg` 为本项目文档示意图，由标准库脚本 `scripts/build-docs-assets.py` 确定性生成。它们表示设计与执行范围，不包含实测性能数据。

```bash
python3 scripts/build-docs-assets.py
```

## 当前源码的界面预览

`platform-demo.png`、`literature-demo.png` 于 2026-12-14 从当前工作台 `RecordingDemo` 组件的隔离页面截图。页面复用仓库现有组件与样式，使用本地 React 文档预览，不启动 Harness 或训练控制服务，也不提交任何训练请求。顶部持续显示“流程体验 · 模拟数据 / Simulation · 不执行真实训练”。

截图的曲线、设备、对话和分数均来自固定流程脚本；不是实际训练、论文检索或能力提升证据。截图不包含认证 URL、真实会话或本机配置。界面源码基线为仓库提交 `a8ada18186dccc35122828c6514256cc45a4cd8c`，相关文件指纹：

- `plugins/workbench/demo.js`：`f2607d99b4af3f996cccb981f622ce18d6c54dc08145e9e62f3bc8cba4de4360`
- `plugins/workbench/client.template.js`：`e0634e8152e11cef3a275ba347aa5cb3eec8ec90411f34f75b103b4ea84c748f`

## 独立模型项目的图表

| 图片 | 来源与用途 |
| --- | --- |
| `model-evaluation.png` | 项目提供的九模型二维评测展示图；同 [模型主页](https://xinghe-science.github.io/model-zh.html) 收录的数据 |
| `expert-fusion-tradeoff.png` | 基于模型主页开发数据制作的专项训练与线性融合对照 |
| `opd-initialization.png` | 基于模型主页数据制作的基座/融合初始化、零步/50步 OPD 对照 |

这些图描述 Xinghe-X1-4B 模型项目，不是本仓库发布版的训练结果。数据及限制见 [模型成果](../MODEL_RESULTS.md) 和 [快照索引](../data/README.md)。不分发原始日志、模型权重或采样轨迹。

品牌与机构标识另遵循 [ASSET_NOTICE](../../ASSET_NOTICE.md)；第三方组件仍保留原许可证。
