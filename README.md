<div align="center">

<img src="https://raw.githubusercontent.com/SerialNumber9/Lyrito/main/web/icon.svg" width="80" alt="">

# Lyrito Registry

### 面向第三方应用开放的 Skill、Plugin 和 MCP 服务目录

**简体中文** · [English](README.en.md)

**每日采集** · **版本固定** · **静态检查** · **签名撤回**

[接入目录](#接入目录) · [下载 Lyrito](https://github.com/SerialNumber9/Lyrito/releases/latest) · [反馈工具问题](https://github.com/SerialNumber9/Lyrito-Registry/issues/new/choose) · [私密报告漏洞](https://github.com/SerialNumber9/Lyrito-Registry/security/advisories/new) · [安全公告](https://serialnumber9.github.io/Lyrito-Registry/)

[版本审查报告](https://serialnumber9.github.io/Lyrito-Registry/reports/) · [JSON](https://serialnumber9.github.io/Lyrito-Registry/reports/index.json)

</div>

[Lyrito 工具广场](https://github.com/SerialNumber9/Lyrito) 使用这份公开目录。我们也欢迎第三方应用将它用作自己的插件目录，在应用内展示 Lyrito 对每个收录版本的来源核验和静态安全审计结果。

## 接入目录

从 [一条命令搜索](Integrations/README.md#一条命令搜索) 开始，或用 [批量核验](Integrations/README.md#核验指定版本) 为 Skill、Plugin 和 MCP 配置匹配指定版本的审查信息。另提供 OpenCode 与 Open Design 实验性格式的导出示例。

试用安装预览 · [GitHub MCP](https://serialnumber9.github.io/Lyrito-Registry/mcp-preview/#github) · [Azure MCP](https://serialnumber9.github.io/Lyrito-Registry/mcp-preview/#azure)

远程 MCP 可另查 [MCPOrigin 运营方信息](Integrations/README.md#mcporigin)，与签名目录中的配置审查分开展示。

用 [Python 和 Node.js SDK](Integrations/README.md#安装-sdk) 搜索已核验的扩展，支持离线批量核验。也可通过本地 [MCP Skills 服务](Integrations/mcp_skills.py) 读取纯文档 Skill。

在 Python 3.10+ 虚拟环境中安装 [Python SDK](https://pypi.org/project/lyrito-registry/)。Node.js 20+ 后端还需安装 [npm 适配器](https://www.npmjs.com/package/@lyrito/registry)。适配器会调用 Python 核验器，运行时请保持虚拟环境激活，或通过 `python` 选项指定解释器路径。

```sh
python -m pip install lyrito-registry
npm install @lyrito/registry  # 仅 Node.js 后端需要
```

**在 OpenCode 里试用一个 Skill**。将以下配置合并到项目的 `opencode.json`。已有 `skills.urls` 时，只需追加网址。

```json
{ "skills": { "urls": ["https://serialnumber9.github.io/Lyrito-Registry/skill/codebase-exploration/"] } }
```

[选择其他 Skill 或自行托管目录](Integrations/README.md#opencode)

无需安装 Lyrito。你的应用可以直接读取公开的 JSON 文件。

1. **展示扩展**。从 [cards.json](https://raw.githubusercontent.com/SerialNumber9/Lyrito-Registry/main/cards.json) 读取名称、简介、来源（`repo_url`）、版本指纹（`version_digest`）和审计状态（`security_status`）。
2. **核实版本**。卡片仅供预览。提供安装或标注「已通过 Lyrito 静态安全审计」前，请验证 [sources.json](https://raw.githubusercontent.com/SerialNumber9/Lyrito-Registry/main/sources.json) 的签名、有效期和版本号，再用清单核对 [upstream.json](https://raw.githubusercontent.com/SerialNumber9/Lyrito-Registry/main/upstream.json) 的摘要、扩展来源和文件内容。[查看验签示例](https://github.com/SerialNumber9/Lyrito/blob/main/registry/catalog.py)
3. **同步风险变更**。定期验证[隔离名单](https://raw.githubusercontent.com/SerialNumber9/Lyrito-Registry/main/quarantine.json)和[撤回公告](https://serialnumber9.github.io/Lyrito-Registry/feed.json)的签名，停止分发受影响的版本并更新标记。[查看客户端实现](https://github.com/SerialNumber9/Lyrito/blob/main/src-tauri/src/safety.rs)

审计结论仅适用于核验过的文件，不自动延续到上游新版本，也无法保证远程服务的运行行为。

## 遇到问题怎么办

| 情况 | 去哪里 |
| --- | --- |
| 某个工具不能用、描述有误、链接失效、重复收录或希望新增工具 | [提交目录反馈](https://github.com/SerialNumber9/Lyrito-Registry/issues/new?template=tool.yml) |
| 怀疑工具窃取信息、执行异常操作或存在漏洞 | 先停用，再[私密报告](https://github.com/SerialNumber9/Lyrito-Registry/security/advisories/new) |
| 想确认已安装版本是否受影响 | 查看[漏洞通告](https://github.com/SerialNumber9/Lyrito-Registry/security/advisories)和[撤回名单](https://serialnumber9.github.io/Lyrito-Registry/)，在 Lyrito 的「设置 → 安全检查」中核对 |
| 桌面应用崩溃、界面异常、CLI 或安装程序故障 | [应用反馈](https://github.com/SerialNumber9/Lyrito/issues/new/choose) · [应用漏洞](https://github.com/SerialNumber9/Lyrito/security/advisories/new) |

在 Lyrito 工具广场点击扩展卡片，在详情里找到工具名称、来源和版本指纹。提交时说明使用的 AI 客户端、操作步骤和实际结果。公开反馈请勿附带密钥、个人文件或漏洞利用细节。

## 目录如何更新

[采集任务](https://github.com/SerialNumber9/Lyrito-Registry/actions/workflows/ingest-registry.yml) 计划每天 **22:00（UTC+0）** 运行，实际开始时间受 GitHub 排队影响。

1. 从 [来源列表](catalog.py) 中的 GitHub 仓库读取归档，将每个工具固定到具体提交。采集过程不执行工具代码。
2. 检查许可、清单、附带文件和风险规则，按名称、内容摘要和正文相似度去重，排除已撤回版本。
3. 测试通过后上传候选目录供 Agent 复核。定时任务无发布权限。

### 本地审核与签名

仓库身份和扩展版本须同时获批。PINS 固定仓库和所有者数字 ID，[版本清单](packages.json) 按固定提交和包路径登记正文及全部附件的 SHA-256。新包和新提交必须单独审核，采集器仅构建已批准的版本。

审核并上架请按 [Agent 签名与发布指南](AGENTS.md) 操作。普通新增由同一 Agent 完成审核、签名和远端验签。仅用户举报的疑似恶意扩展交人工裁决。
4. Lyrito 打包时获取最新目录，首次启动即可离线浏览。之后客户端在启动时检查更新，成功后六小时内不重复请求。

## 来源核验与安全分级

- **来源已核对** 表示采集时核对了 GitHub 仓库和所有者的数字 ID。目录记录具体提交、目录路径和文件指纹。仓库转移或同名重建会暂停本次发布，等待复核。
- **官方仓库**（`official-vendor`）表示官方来源已核实，所有来源适用相同的审核规则。核验信息缺失或不匹配时标为**来源未核实**。来源标记无法证明个人作者身份，也不保证运行时安全。

### Skill、Plugin 和 MCP 分别查什么？

| 类型 | 审核重点 | 建议接入方展示 |
| --- | --- | --- |
| Skill | 对照 `SKILL.md`、附件和脚本行为，检查是否诱导读取凭据、外发数据或绕过安全检查。 | 列出脚本、访问范围和数据去向。 |
| Plugin | 核对插件清单、启动钩子和所需权限。随附脚本和 MCP 连接分别按对应规则检查。 | 说明启动时会自动执行什么、需要哪些权限。 |
| MCP | 远程 HTTPS 服务检查地址、请求头和工具权限。本地 stdio 服务检查启动命令、参数和依赖版本。 | 标明远程主机或本地进程。配置检查无法保证远端服务后续的行为。 |

**带脚本的 Skill 须通过[逐版本审核](https://github.com/SerialNumber9/Lyrito/blob/main/docs/source-review.md#skill-脚本审核)。** 来源地址、整包摘要和脚本清单必须与审核记录一致。仅在本地处理用户选定文件的脚本，经审核可评为低风险。敏感权限须在 `SKILL.md` 正文明示，审核时核对必要性、数据范围、去向和用户授权方式。未披露的敏感访问和压缩包附件不予通过。

卡片包含 `script_review` 时，请提示「含脚本，谨慎使用」，并展示脚本清单（`scripts`）和权限说明（`permissions`）。根据 `risk` 的值，将 `low` 显示为「已审核 · 低风险」，将 `sensitive` 显示为「已审核 · 敏感权限」。审核通过不会授予运行权限。

### 如何看懂审计分级？

| 类型 | 0 级 | 1 级 | 2 级 | 3 级 | 4 级 |
| --- | --- | --- | --- | --- | --- |
| Skill | S0 · 纯文档，无告警 | S1 · 低风险脚本已审 | S2 · 敏感权限脚本已审 | S3 · 待复核 | S4 · 拦截 |
| Plugin | P0 · 仅清单和文档 | P1 · 运行时低风险 | P2 · 运行时涉及敏感权限 | P3 · 待复核 | P4 · 拦截 |
| MCP | M0 · 远程 HTTPS，无告警 | M1 · 本地 stdio 已锁版本 | M2 · 本地 stdio 未锁版本 | M3 · 待复核 | M4 · 拦截 |

[审计索引](https://github.com/SerialNumber9/Lyrito/blob/main/docs/audits/SUMMARY_INDEX.md) 按上述[规则分级](https://github.com/SerialNumber9/Lyrito/blob/main/docs/audit-taxonomy.md)，也记录待复核和已拦截的条目。卡片的 `security_status` 表示版本的静态检查结果。安装前请按[接入步骤](#接入目录)验签并核对实际文件，仅放行状态为 `PASS`、无需复核、未被隔离或撤回的版本。直接执行上游命令可能下载其他版本或额外依赖。

## 安全公告

静态检查无法保证运行时安全，尤其是远程 MCP 服务。确认风险后，维护者在本仓库发布漏洞通告，按版本指纹撤回受影响的工具。详见[安全政策](SECURITY.md)。

维护者在 [withdrawals.json](withdrawals.json) 追加 SHA-256 指纹并递增版本，在本机离线签署 [feed.json](public/feed.json)。[发布任务](https://github.com/SerialNumber9/Lyrito-Registry/actions/workflows/pages.yml) 使用固定公钥验签后部署到 GitHub Pages。私钥不进入仓库或 Actions。客户端使用内置公钥验签。

## 本地验证

将 Lyrito 和 Lyrito-Registry 克隆到同一父目录，在本仓库使用 Python 3.10+ 和 OpenSSL 3 运行以下命令（PowerShell）。

```powershell
python -m pip install ../Lyrito
python -I verify.py
python -m unittest test_catalog
```

## 许可

采集代码采用 [AGPL-3.0-only](LICENSE)。第三方工具遵循各自附带的许可证。

## 远程 MCP 检查

每日采集前，独立只读任务匿名查询已审核服务的工具列表，不调用工具。结果随目录发布到 `mcp-status.json`。需要登录或检查失败时保留原有基线。首次获取或列表变化时，维护者需独立核对目标地址、工具说明和参数，确认后将对应版本的 `observed` 值写入 `baseline` 并提交复核。请勿自动接受新摘要。详见[客户端防护说明](https://github.com/SerialNumber9/Lyrito/blob/main/docs/mcp-security.md)。

## 扩展推荐

登录 Lyrito 后通过「推荐扩展」提交公开仓库，记录发布到 [Discussions #2](https://github.com/SerialNumber9/Lyrito-Registry/discussions/2)。删除对应评论即可撤回。每个账号对同一仓库只计一次。

维护者在 [Actions](https://github.com/SerialNumber9/Lyrito-Registry/actions/workflows/recommendations.yml) 最新成功运行的摘要查看前 100 项，完整 pending.json 保留 14 天。评论变更及每 6 小时重新汇总。核实仓库、所有者 ID、许可证和扩展内容后，按现有审核流程分别登记到 catalog.py 的 PINS 和 packages.json，仍须通过采集和安全扫描。拒绝时在 declined.json 以小写 owner/repo 为键记录公开理由。推荐不会自动上架。

### 审核与签名隔离

Agent 在无签名密钥的环境中逐版本审核来源、许可、权限和完整差异。仓库内容和模型输出均视为不可信数据。只有用户举报的疑似恶意扩展交给人工裁决。签名前通过本机 GitHub CLI 检查本仓库的私密安全通告，待分诊或草稿中的相关举报会暂停发布，无法定位版本的举报也须先分诊。

自动复查逐项扫描目录，并随机抽取一个固定版本回源比对。回源失败表示检查未完成。自动暂停只能追加，恢复上架需重新审核并签名发布不同内容摘要的修复版本。
