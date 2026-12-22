<div align="center">

<img src="https://raw.githubusercontent.com/SerialNumber9/Lyrito/main/web/icon.svg" width="80" alt="">

# Lyrito Registry

### Lyrito 的 Skill、Plugin 和 MCP 目录与安全公告

**简体中文** · [English](README.en.md)

**每日采集** · **版本固定** · **静态检查** · **签名撤回**

[浏览商店](https://github.com/SerialNumber9/Lyrito/releases/latest) · [反馈工具问题](https://github.com/SerialNumber9/Lyrito-Registry/issues/new/choose) · [私密报告漏洞](https://github.com/SerialNumber9/Lyrito-Registry/security/advisories/new) · [安全公告](https://serialnumber9.github.io/Lyrito-Registry/)

</div>

[Lyrito](https://github.com/SerialNumber9/Lyrito) 从这里同步商店目录。想反馈某个工具的使用问题、纠正作者或来源、建议收录新工具，都可以在这里提交。

## 遇到问题怎么办

| 情况 | 去哪里 |
| --- | --- |
| 某个工具不能用、描述有误、链接失效、重复收录或希望新增工具 | [提交目录反馈](https://github.com/SerialNumber9/Lyrito-Registry/issues/new?template=tool.yml) |
| 怀疑工具窃取信息、执行异常操作或存在漏洞 | 先停用，再[私密报告](https://github.com/SerialNumber9/Lyrito-Registry/security/advisories/new) |
| 想确认已安装版本是否受影响 | 查看[漏洞通告](https://github.com/SerialNumber9/Lyrito-Registry/security/advisories)和[撤回名单](https://serialnumber9.github.io/Lyrito-Registry/)，在 Lyrito 的「设置 → 安全检查」中核对 |
| 桌面应用崩溃、界面异常、CLI 或安装程序故障 | [应用反馈](https://github.com/SerialNumber9/Lyrito/issues/new/choose) · [应用漏洞](https://github.com/SerialNumber9/Lyrito/security/advisories/new) |

点击商店卡片，在详情里找到工具名称、来源和版本指纹。提交时说明使用的 AI 客户端、操作步骤和实际结果。公开反馈请勿附带密钥、个人文件或漏洞利用细节。

## 目录如何更新

[采集任务](https://github.com/SerialNumber9/Lyrito-Registry/actions/workflows/ingest-registry.yml) 计划每天 **22:00（UTC+0）** 运行，实际开始时间受 GitHub 排队影响。

1. 从 [来源列表](catalog.py) 中的 GitHub 仓库读取归档，将每个工具固定到具体提交。采集过程不执行工具代码。
2. 检查许可、清单、附带文件和风险规则，按名称、内容摘要和正文相似度去重，排除已撤回版本。
3. 测试通过后一起发布 [安装目录](upstream.json) 和 [卡片预览](cards.json)。失败时保留上一版。
4. Lyrito 打包时获取最新目录，首次启动即可离线浏览。之后客户端在启动时检查更新，成功后六小时内不重复请求。

## 安全公告

静态检查无法保证运行时安全，尤其是远程 MCP 服务。确认风险后，维护者在本仓库发布漏洞通告，按版本指纹撤回受影响的工具。详见[安全政策](SECURITY.md)。

维护者在 [withdrawals.json](withdrawals.json) 追加 SHA-256 指纹并递增版本，在本机离线签署 [feed.json](public/feed.json)。[发布任务](https://github.com/SerialNumber9/Lyrito-Registry/actions/workflows/pages.yml) 使用固定公钥验签后部署到 GitHub Pages。私钥不进入仓库或 Actions。客户端使用内置公钥验签。

## 本地验证

将 Lyrito 和 Lyrito-Registry 克隆到同一父目录，在本仓库使用 Python 3.10+ 和 OpenSSL 3 运行以下命令（PowerShell）。

```powershell
$env:PYTHONPATH = (Resolve-Path ../Lyrito).Path
python -I verify.py
python -m unittest test_catalog
```

## 许可

采集代码采用 [AGPL-3.0-only](LICENSE)。第三方工具遵循各自附带的许可证。
