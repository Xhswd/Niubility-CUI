# Niubility-CUI

> 面向 AI 编码助手（Claude Code、Cursor、Codex CLI、Continue 等）的 ComfyUI 工作流 Skill —— 不是给人直接用的 CLI 工具。

**这是一个 Skill 仓库**——一组脚本加 `SKILL.md`，AI 助手在用户提到 ComfyUI 时加载，读 `SKILL.md` 决定调哪个脚本、问哪个问题、走哪个 checkpoint，确认后再跑工作流 / 下模型 / 改文件。

English: [README.md](README.md)

---

## 这个 Skill 能做什么

- **路由**：把自然语言 ComfyUI 请求（"生成白底商品图"、"修一下这个 workflow"）分到对应的工作模式。
- **扫描**：本地 ComfyUI 的模型、自定义节点、API 状态、保存的工作流。
- **分析**：workflow JSON 的缺失节点、缺失模型、未填占位符、断链。
- **准备**：把工作流模板里的提示词、模型、seed、采样器、尺寸等占位符填进去。
- **运行**：把准备好的工作流提交到本地 ComfyUI API，下载输出。
- **修复**：给出保守的修复方案，默认不覆盖原文件。
- **批量**：从 JSON plan 跑批量图像任务，支持烟测和 dry-run。
- **API 导出**：生成 Python / JavaScript 客户端代码，方便集成。

完整模式参考和交互模型见 [`SKILL.md`](SKILL.md)。

---

## 安装

把仓库克隆到你的 AI 编码助手存放 skill 的目录：

### Claude Code

```bash
mkdir -p ~/.claude/skills
git clone https://github.com/Xhswd/Niubility-CUI ~/.claude/skills/niubility-cui
```

之后 Claude Code 重启就能识别；用户提到 ComfyUI（"帮我用 ComfyUI 生成 X"、"这个 workflow 有啥问题"）就会触发。

### Codex CLI / Continue / 其他 agent

仓库目录自包含。把 agent 的 skill / instruction loader 指向这个目录即可，AI 只需要读 `SKILL.md`。

### 独立使用

也可以直接调脚本，所有脚本都支持 `--help` 和 `--json`：

```bash
git clone https://github.com/Xhswd/Niubility-CUI
cd Niubility-CUI
python3 scripts/scan_capabilities.py --json
```

---

## 5 分钟上手

```bash
# 1. 看看 skill 能不能找到你本地的 ComfyUI：
python3 scripts/scan_capabilities.py

# 2. 问哪些模型/工作流适合某个任务：
python3 scripts/compat_recommender.py "白底商品图，一只红色运动鞋"

# 3. 在任何破坏性操作前生成可运行的 preflight 报告：
python3 scripts/preflight_report.py \
    "白底商品图，红色运动鞋" \
    --template references/comfyui-assistant-v1/workflows/txt2img.json \
    --model sd_xl_base_1.0.safetensors \
    --positive "red sneaker, white background, studio lighting" \
    --compact --json

# 4. 确认无误后提交准备好的工作流：
python3 scripts/workflow_runner.py prepared_workflow.json --download-dir ./outputs
```

通过 AI agent 调用时，1-4 步会自动衔接，并在 `SKILL.md` 声明的 checkpoint 处停下来问你。

---

## 配置

支持下面两个环境变量作为默认值；命令行参数永远优先：

| 变量 | 用途 | 默认 |
|---|---|---|
| `COMFYUI_BASE_URL` | ComfyUI API 地址 | `http://127.0.0.1:8188` |
| `COMFYUI_PATH` | ComfyUI 安装根目录 | 自动检测（`~/ComfyUI`、`/workspace/ComfyUI`、`/opt/ComfyUI`、当前目录） |

---

## 安全模型

这个 skill **默认不做破坏性操作**。约定：

- **默认不接远程 API。** `--base-url` 必须解析到 `127.0.0.1` / `::1` / `localhost`，除非显式传 `--allow-remote-api`。这阻断了"跑别人 batch plan 时被打云元数据/内网"的 SSRF 风险。
- **默认不覆盖文件。** 工作流补丁写到新文件；`workflow_patch.py` 和 `workflow_prepare.py` 都需要 `--output`，永远不动原文件。
- **没有路径穿越。** 输出文件名含 `..`、`/`、`\`、绝对路径的都拒绝。
- **下载有上限。** `workflow_runner.py` 单文件默认上限 `--max-download-bytes`（1 GiB），先流式写 `.part` 再原子重命名。
- **交互 checkpoint。** 运行工作流、起批量、下载模型、装自定义节点之前，agent 会展示计划好的动作并等用户确认。详见 `SKILL.md` 里的 `## Interaction Model` 和 `## AI Calling Guide`。

---

## 仓库结构

```
SKILL.md                            # AI agent 读的入口
README.md / README.zh-CN.md         # 本文件
LICENSE                             # MIT
scripts/                            # 所有可运行脚本
  task_router.py
  interaction_plan.py
  scan_capabilities.py
  compat_recommender.py
  preflight_report.py
  workflow_analyzer.py
  workflow_prepare.py
  workflow_patch.py
  workflow_runner.py
  workflow_repair_plan.py
  workflow_catalog.py
  image_job.py
  batch_runner.py
  api_exporter.py
  model_inventory.py
  node_inventory.py
  manager_helper.py
  safe_base_url.py                  # 共用 SSRF 守护
  workflow_io.py / report_style.py  # 内部 helper
tests/                              # 关键风险路径 unittest
references/
  modes/                            # 按需加载的模式说明
  comfyui-assistant-v1/             # 老版 v1 图像助手
                                    # (txt2img/img2img/电商流程保留兼容)
```

---

## 开发检查

```bash
python3 -m py_compile scripts/*.py
python3 -m unittest discover -s tests
```

15 个测试覆盖最高风险路径：路径穿越拒绝、family 推断、JSON 校验、compact preflight 输出、interaction_plan 自动跳过、坏 JSON 优雅失败。

---

## License

[MIT](LICENSE)。
