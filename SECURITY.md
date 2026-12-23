# 安全问题与反馈 · Security policy

| 范围 / Scope | 一般问题 / Public feedback | 私密漏洞报告 / Private reports |
| --- | --- | --- |
| Skill、Plugin、MCP、目录 / Catalog | [Lyrito-Registry](https://github.com/SerialNumber9/Lyrito-Registry/issues/new/choose) | [插件漏洞 / Tool vulnerability](https://github.com/SerialNumber9/Lyrito-Registry/security/advisories/new) |
| Lyrito 桌面端、CLI、安装器 / App | [Lyrito](https://github.com/SerialNumber9/Lyrito/issues/new/choose) | [应用漏洞 / App vulnerability](https://github.com/SerialNumber9/Lyrito/security/advisories/new) |

请提供受影响版本、公开来源及影响范围。删除敏感信息，未修复漏洞请勿公开。第三方工具的代码修复由上游维护者负责，Lyrito 可撤回受影响的版本。

Include the affected version, public source and impact. Remove secrets and report privately before disclosure. Upstream maintainers fix third-party tools. Lyrito can withdraw affected versions.

[插件漏洞通告 / Advisories](https://github.com/SerialNumber9/Lyrito-Registry/security/advisories) · [签名撤回名单 / Withdrawals](https://serialnumber9.github.io/Lyrito-Registry/)

## 已发布版本复查与临时停用

主分支每小时第 23 分钟计划复查已收录的文件、仓库身份、GitHub 公开安全公告及可匿名查询的 MCP 功能列表。只有高危或严重公告正文明确提及该仓库已收录的完整 SHA-256 才自动暂停。每个仓库只读取最近一页 100 条，满页标记检查不完整。网络失败不触发停用或解封。

在 Actions 的 rescan 附件中查看 report.json。flags 是本次发现，gaps 是检查不完整的版本，observations 包含公告编号和远程检查结果。Agent 核对远程功能后，才能把版本 SHA-256 对应的功能摘要写入 mcp-baselines.json。未建立基线时只记录观察结果。

部署时将 quarantine.pub 对应的独立 Ed25519 种子（64 位十六进制文本）设置为 Actions secret QUARANTINE_SEED。禁止放入正式撤回或来源签名私钥。保护 main 和工作流修改权限，允许发布任务推送 quarantine.json。首次手动运行留空 release，核对签名及客户端同步。扫描任务只读，发布任务对累计暂停名单签名，内容不变不发新版。

误报经复核后，在 Recheck published extensions 手动运行时填写 release 为单个版本 SHA-256。该版本必须仍在目录且所有检查通过。解除后用户自行重新启用。确认有害的版本仍须使用原有离线签名流程正式撤回，临时名单不能解除正式撤回。旧客户端不会读取临时名单。
