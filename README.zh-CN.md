# PatchVista

**对比两个 Git 版本，用测试结果和页面截图检查代码修改。**

[English](README.md) · [配置文档](docs/configuration.md) · [示例报告](docs/demo.html)

![PatchVista 实际生成的报告](docs/report-desktop.png)

工具会在两个临时 worktree 中运行相同命令，并生成一份可离线分享的 HTML 报告：

- 旧版本、新版本的退出码、耗时和日志。
- 测试改善、回归、超时和执行错误。
- 页面前后截图、可拖动对比和像素差异高亮。
- Git 改动、JSON 证据和可复制的 PR 摘要。

无需 AI API Key，不上传代码到托管服务。它记录已配置检查的结果，不自动判定整份
代码正确，也不自动合并 PR。

## 先运行演示

需要 Python 3.10+ 和 Git 2.30+。从源码安装，尚未发布到 PyPI。

```bash
git clone https://github.com/KAYSON-source/patchvista.git
cd patchvista
python3 -m venv .venv
source .venv/bin/activate
pip install ".[visual]"
python -m playwright install chromium
patchvista demo --open
```

Windows 使用 `py -m venv .venv` 创建环境，PowerShell 执行
`.venv\Scripts\Activate.ps1` 后继续。本机验证环境为 macOS / Python 3.12；仓库
附有 Linux、Windows CI 配置，线上结果以实际运行状态为准。

演示创建有两次提交的小商店：旧版本错误地增加折扣金额，新版本改为扣除折扣。
同一组测试在两个版本分别运行，并截图概览页和结算页。报告位于
`demo-output/report/index.html`。预期结果为 `review`：测试已改善，页面变化需人工查看。

再次运行请使用新目录，例如 `patchvista demo --output demo-2 --open`。
仅体验命令检查可执行 `pip install .` 和 `patchvista demo --no-visual`。

## 用于自己的项目

在你信任的 Git 仓库中执行：

```bash
patchvista init
# 编辑 patchvista.json，填入实际使用的测试命令。
patchvista run --base main --head HEAD --open
```

先提交需要对比的代码。工具只检查已提交快照，不包含尚未提交或未跟踪的文件；
不会切换或覆盖原来的工作目录。需要截图时，用 `patchvista init --visual` 生成
静态页面配置，再按项目修改。完整配置和 Vite 示例见 [configuration.md](docs/configuration.md)。

命令使用数组，`{python}` 是运行工具的 Python，`{port}` 是本地预览端口。
可用 `setup` 配置每个版本的依赖安装或构建，例如
`{"name": "安装依赖", "command": ["npm", "ci"], "timeout": 180}`。
准备失败时，报告会保留失败日志，标记该版本余下的准备步骤、检查和截图为跳过，
并继续收集另一个版本的结果。

| 状态 | 含义 | 退出码 |
| --- | --- | --- |
| `passed` | 新版本命令通过，视觉差异在阈值内 | 0 |
| `review` | 页面或浏览器错误需要人工查看 | 0 |
| `failed` | 新版本至少一条命令失败 | 1 |
| `incomplete` | 环境准备失败、超时、缺少命令、预览失败或没有检查证据 | 2 |

`--fail-on-visual` 可让 `review` 返回 1。并行运行时请为每次运行指定独立的输出目录。
目录已被占用或包含文件时，命令返回 2。

worktree 隔离文件，不隔离操作系统权限；项目代码使用当前用户权限和继承的环境。
不信任的项目应放在一次性运行环境中。测试从失败到成功只是一次观测，测试本身也可能
随版本改变。报告包含源码差异、截图和日志，分享前请检查。工具尚未实现自动脱敏。

## 开发

```bash
pip install -e ".[visual,dev]"
python -m playwright install chromium
ruff check .
ruff format --check .
pytest -m "not visual"
PATCHVISTA_BROWSER_TESTS=1 pytest --cov=patchvista --cov-fail-under=85
```

MIT 协议。使用 AI 辅助开发，附有可执行测试和演示，便于审查实现与边界。
