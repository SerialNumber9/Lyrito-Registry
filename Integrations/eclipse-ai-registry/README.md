# 为 Eclipse AI Registry 准备 Skill 审批草稿

[English](README.en.md) · [返回接入指南](../README.md)

这个工具供 Lyrito 维护者使用。它只把人工选定的 Skill 版本导出到本地，不会创建组织、提交审批或自动追踪新版本。暂不支持 Plugin、MCP、仓库根目录的 Skill 和撤销记录。

## 生成草稿

在 Lyrito-Registry 根目录运行。需要 Python 3.10+、相邻目录中可信的 Lyrito 客户端源码、本机 GitHub CLI 的 `SerialNumber9` 账号。先在 `../selection.json` 中逐项列出已复核的版本，替换所有占位符。`repo_url` 和 `sha256` 来自签名目录中对应的 `repo_url` 和 `provenance.sha256`。`date` 填实际审批日，不能是未来日期。

```json
[
  {
    "repo_url": "https://github.com/owner/repo/tree/<40-hex-commit>/skills/demo",
    "sha256": "<64-hex-Lyrito-provenance-sha256>",
    "date": "YYYY-MM-DD"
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

1. 工具沿用 [签名校验](../export.py)，再检查仓库和所有者 ID、固定提交的完整文件清单与每个文件的 Git 对象。隐藏路径、符号链接、子模块及不完整的目录树都会导致整批停止。仅由 Lyrito 附加的目录外许可证不计入上游目录。
2. `organization/` 内是供组织仓库使用的 `organization.json` 和 `skills/*.json`。`evidence.json` 仅供本地复核，保留 Lyrito 摘要及按相对路径排序、依次拼接路径和原始文件内容算出的 Eclipse 摘要预期值（SHA-256 前 12 位）。[审批格式](https://github.com/eclipsefdn-ai-registry/ai-registry-core/blob/75ddba11fbab5c147d3fd5ff4070457a7639e57f/schemas/skill-approval.schema.json) 不接收额外的摘要或报告字段。
3. 组织获批后，先核对同名 Skill 的来源和已有审批。把 `organization/` 的内容合入组织仓库的工作分支，运行 Eclipse 的 `npm run validate:local`，人工检查差异后再单独提交。发布后还要比对组织数据中的来源、提交和 `contentHash`。本工具不会撤回已发布的旧记录。

离线测试可运行 `python -B -m unittest discover -s Integrations/eclipse-ai-registry`。
