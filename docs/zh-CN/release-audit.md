# 发行包与来源审计

[English](../release-audit.md) | 简体中文

发布构建会从同一工作区构建运行时 wheel 和源码分发包。wheel 包含 `cdxml_om` 运行时包和常规 wheel 元数据。
sdist 包含运行时源码，以及 `README.md`、`LICENSE`、`pyproject.toml`、构建生成的 `PKG-INFO` 和 Hatchling 的小型
`.gitignore` 标记。两个归档均不得包含测试、样例、notebook、开发工具、规范 schema 输入或规范来源字节。
`tools/check_package.py` 会强制执行这些白名单。发布时，每个支持的 Python 版本都在两个隔离环境中分别安装并测试同一份 wheel 和 sdist。

![从版本标签开始，校验并构建，向 PyPI 发布，再用相同文件生成 GitHub Release。](../assets/guide/zh/release.svg)

构建验证通过后，两个发布步骤取用同一份 wheel 和 sdist。GitHub 自动生成的源码归档是另一份下载文件。

## 核对发行包

2026-12-28 从当前开发版构建得到下表。增删模块会改变文件数。
判断发行包是否合格，应以[检查脚本](../../tools/check_package.py)的文件清单规则为准。

| 产物 | 文件总数 | 运行时包文件数 | 其余文件 |
| --- | ---: | ---: | --- |
| Wheel | 501 | 497 | 4 个元数据和许可文件 |
| Sdist | 502 | 497 | 5 个根目录文件，包括 README 和项目配置 |

两个归档分别在隔离环境中与 `lxml` 一起安装，通过了运行时检查。
两者都不包含供应商 DTD、Schema 输入、测试、样例、notebook 或开发工具。
可在仓库根目录复测，每次构建使用**新的输出目录**。

```bash
uv sync --locked --extra dev
uv build --out-dir build/package-audit
uv run --no-sync python -m tools.check_package --dist-dir build/package-audit
```

## Vendor DTD 状态

仓库在[`schema/sources/README.md`](../../schema/sources/README.md)中将此 vendored 文件标记为来自 Revvity CDXML
endpoint 的快照。其文件头指出较早的 ChemDraw DTD 版本，但没有给出许可。仓库 MIT 许可证适用于项目作者创作的内容，
不代表拥有 DTD 的再分发权。因此，现有仓库证据无法确立再分发该 DTD 的许可。

Wheel 和 sdist 白名单现已排除 DTD 字节。Git 仓库仍保留该快照，因此 GitHub 源码归档和公开源码检出仍未被包内容措施覆盖。
权利审查或获授权的来源获取安排仍是发布前置事项。这是对仓库证据的记录，不构成法律结论。

开发者需要恢复缺失的本地快照时，来源说明中包含显式下载到 `/tmp`、SHA-256 校验并复制到完整工作区的步骤。包运行时
不会下载或打开该文件。

## 仓库保护

本次审计没有更改 GitHub 仓库设置。默认分支应要求通过 pull request 合并，并通过所有支持的 Python 版本的自动检查，
同时禁止强制推送和删除分支。打标签前手动运行[所有版本的完整测试组](developer-guide.md#选择测试范围)。
发布 tag 应单独配置 `v*` 规则，只允许发布维护者创建或修改，详见[发布流程](releasing.md)。
审阅后请在 GitHub 中应用这些设置；检入的工作流本身无法启用仓库保护。
