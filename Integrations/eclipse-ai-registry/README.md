# 为 Eclipse AI Registry 准备 Skill、Plugin 和 MCP 审批草稿

[版本审查报告](https://serialnumber9.github.io/Lyrito-Registry/reports/) · [JSON](https://serialnumber9.github.io/Lyrito-Registry/reports/index.json)

以固定来源地址和完整包摘要匹配每个版本。生成的本地 `evidence.json` 包含 `reportUrl`，不向 Eclipse 审批文件写入未支持的字段。请核对页面状态与时间，历史报告不授予安装权限。

[English](README.en.md) · [返回接入指南](../README.md)

[首批 3 个 Skill 的静态审核报告](REVIEWS.md)由 Lyrito 出具，仅针对所列版本，不代表 Eclipse 官方批准。

Lyrito 维护者可以在同一批次中选择已复核的 Skill、Plugin 和 MCP 配置，生成本地草稿。工具不会创建组织、发布审批、跟踪更新或撤销已有审批。

## 生成草稿

在 Lyrito-Registry 根目录运行。需要 Python 3.10+、相邻目录中可信的 Lyrito 客户端源码、本机 GitHub CLI 的 `SerialNumber9` 账号。先在 `../selection.json` 中逐项列出已复核的版本，替换所有占位符。`repo_url` 和 `sha256` 来自签名目录中对应的 `repo_url` 和 `provenance.sha256`。`date` 填实际审批日，不能是未来日期。

只保留需要的条目。MCP 还需在 MCP Registry 中人工核对 `serverId`，替换示例值 `io.example/demo`。适配器只检查 ID 格式，`mcpServers` 中的本地名称会写入 `config.serverKey`。

```json
[
  {
    "repo_url": "https://github.com/owner/repo/tree/<40-hex-commit>/skills/demo",
    "sha256": "<64-hex-Lyrito-provenance-sha256>",
    "date": "YYYY-MM-DD"
  },
  {
    "repo_url": "https://github.com/owner/repo/tree/<40-hex-commit>/plugins/demo",
    "sha256": "<64-hex-Lyrito-provenance-sha256>",
    "date": "YYYY-MM-DD"
  },
  {
    "repo_url": "https://github.com/owner/repo/tree/<40-hex-commit>/servers/demo",
    "sha256": "<64-hex-Lyrito-provenance-sha256>",
    "date": "YYYY-MM-DD",
    "serverId": "io.example/demo"
  }
]
```

```powershell
python -m pip install cryptography
$env:PYTHONPATH = (Resolve-Path ../Lyrito).Path
python Integrations/snapshot.py ../lyrito-snapshot --signed-catalog
python Integrations/eclipse-ai-registry/adapter.py ../lyrito-snapshot ../selection.json ../lyrito-draft --state ../lyrito-state.json
```

快照与草稿目录每次都要新建。保留并复用 `--state` 文件以检测回滚。签名校验会更新该文件，即使后续 GitHub 核对失败。遇到签名、撤销、隔离或上游内容问题，请重新核查来源，保留已有状态。

## 发布前核对

适配器复用[签名和撤销校验](../export.py)，并核对上游仓库及所有者 ID。任意一项校验失败或输出路径重复，整批停止。

| `organization/` 下的文件 | 审批范围 |
| --- | --- |
| `skills/*.json` | 固定提交中的完整 Skill 目录，包含 `SKILL.md`。 |
| `plugins/*.json` | 固定提交中的完整 Plugin 目录，`plugin.json` 中的名称必须与已审查名称一致。 |
| `mcp/*.json` | 指定提交的 `mcp.json` 中唯一的服务器配置。相邻文件和运行行为均不在审批范围内。 |

Skill 和 Plugin 需位于仓库子目录。适配器检查完整文件清单和每个 Git blob，拒绝隐藏路径、符号链接、子模块和截断的目录树。Lyrito 从目录外补入的许可证不参与计算。

远程 MCP 支持 HTTPS 的 `streamable-http` 和 `sse`。网址不能含登录凭据、查询参数或片段。请求头的值用 `${TOKEN}` 或 `Bearer ${TOKEN}`，仅 `x-mcp-toolset` 允许受限的固定值。适配器不会连接远端服务，请另行核对目标地址和授权范围。

本地 MCP 支持 `stdio`。如果省略 `type`，适配器会给包含 `command` 的有效配置补上 `stdio`。下面是上游 `mcp.json` 的示例，包名仅用于演示。

```json
{
  "mcpServers": {
    "demo": {
      "type": "stdio",
      "command": "npx",
      "args": ["-y", "@example/demo@1.2.3", "--dir", "<folder>"],
      "env": {"API_KEY": "${DEMO_KEY}"},
      "cwd": "${PLUGIN_DATA}/cache"
    }
  }
}
```

- `command` 填可执行文件名，不带路径。`npx` 可带 `-y` 或 `--yes`，包名须固定到 `包名@1.2.3`。`uvx` 使用 `包名==1.2.3` 或 `包名@1.2.3`。
- `args` 按原顺序保留简单参数和 `<folder>` 等占位符。请勿直接填写凭据。`env` 的值只接受 `${NAME}` 形式的引用。`cwd` 可用工作区相对路径，或以 `${PLUGIN_ROOT}`、`${PLUGIN_DATA}` 为根的路径。
- 适配器不会展开变量、下载包或启动进程。审批只覆盖配置。请另行核对本地可执行文件、包来源、参数和权限。

`evidence.json` 仅供本地留存，记录来源和 Lyrito 摘要。Skill 和 Plugin 还记录预期的 Eclipse `contentHash`，按相对路径排序，依次拼接路径及文件原始字节后取 SHA-256 的前 12 个十六进制字符。MCP 直接导出配置。

组织获批后，对照 [Eclipse 格式规范](https://github.com/eclipsefdn-ai-registry/ai-registry-core/tree/75ddba11fbab5c147d3fd5ff4070457a7639e57f/schemas) 核对 ID、来源和已有审批。仅将 `organization/` 的内容合入组织仓库的工作分支，运行 `npm run validate:local`，检查差异后另行提交。发布后核对订阅源中的提交和哈希，或逐项核对 MCP 配置。

离线测试可运行 `python -B -m unittest discover -s Integrations/eclipse-ai-registry`。

## 首批 Skill 的定时复核

在此目录运行 `./refresh.ps1 -Client E:/Lyrito -OutputRoot E:/ecl24-sync`，使用可信客户端和本机 GitHub CLI 的 SerialNumber9 账号。审批通过后，可在同一命令后加 `-Schedule` 注册每天本地时间 09:00 运行的 Windows 任务。注册仅设置计划，默认不启用。请保留输出目录中的 state.json，避免丢失撤销记录。

reviews.json 按 skillId 排序，锁定版本、两种摘要和审核说明。新版本必须重新审核。同步仅更新本地草稿，失败时停止，检查任务退出状态及撤销、隔离信息。若有已发布的撤销项，需立即向组织仓库提交移除请求。仅使用最近成功运行的 ready.json 指向的批次，按上文流程将 organization 中的审批和 REVIEWS.md、reports 一并提交审核。不要把报告字段写入审批 JSON。
