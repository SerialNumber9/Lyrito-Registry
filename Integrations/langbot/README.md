# LangBot Skill 安装预览与文件核验

[English](README.en.md) · [接入指南](../README.md)

这是为 [LangBot 安装预览](https://github.com/langbot-app/LangBot/pull/3775) 准备的可选后端适配器，仅处理市场中的 Skill。LangBot 上游尚未接入。

使用 Python 3.10+，从 [Lyrito v0.1.18 源码](https://github.com/SerialNumber9/Lyrito/tree/v0.1.18) 安装 SDK，执行 `python -m pip install /path/to/Lyrito`。在 Registry 根目录运行示例。适配器依赖 SDK 的策略、分级和脚本审查模块，部署时建议固定版本。

```python
import asyncio
from pathlib import Path
from Integrations.langbot import LangBotSkills, ReviewCache

cache = ReviewCache(Path("/var/lib/langbot/lyrito/checkpoint.json"))
adapter = LangBotSkills(cache)

async def refresh_reviews():
    return await asyncio.to_thread(cache.refresh)

def open_preview(plugin_v4, releases):
    selected = adapter.bind(plugin_v4, releases)
    return selected, adapter.preview(selected)

async def check_download(selected, fresh_plugin_v4, releases, skill_package):
    current = adapter.bind(fresh_plugin_v4, releases)
    return await asyncio.to_thread(adapter.verify_install, selected, current, skill_package)
```

1. 服务启动时刷新，之后每 30 分钟后台刷新。默认通过已登录的 GitHub CLI 下载，也可用 `cache.refresh(path)` 指定只读 SDK 快照。将防回滚检查点放在快照外的受保护持久目录，每个检查点只设一个写入者。SDK 验证签名、回滚、隔离和撤回记录。刷新失败会清空缓存并抛出异常，调用方需记录并重试。缓存最长一小时，签名策略提前到期时立即失效。新增撤回在刷新后生效。
2. 使用服务端 PluginV4 数据。映射表以 `(author, name, latest_version, repository)` 为键，值为 `(固定到提交和 Skill 路径的 GitHub tree 完整地址, Lyrito version_digest)`。根据可信发布证据填写。禁止通过名称、压缩包哈希或最新审查结果猜测。Space 缺少凭据时传空字典。只提供仓库根地址不会匹配，仅有固定来源时可在下载后核验文件。
3. 服务端保存本次确认对应的 selected 快照，前端只接收预览结果。`record_match` 表示找到该版本的静态审查记录。详情可展示来源、摘要、分级、有效期和可选的脚本风险与权限，字段按纯文本渲染。浏览卡片无需逐条联网。
4. 确认时重新读取市场元数据，在 [下载 skill_package 后、调用安装函数前](https://github.com/langbot-app/LangBot/blob/c1fd1cb0fd39018640bca4a5a6e20481486d794f/src/langbot/pkg/plugin/connector.py#L2707-L2729) 核验。`changed` 或 `mismatch` 应暂停并重新预览。只有 `files_match` 表示文件集合及每个文件的 SHA-256 均一致，后续安装必须复用同一份字节。`no_match`、`unsupported`、`unavailable` 均应清除旧标记，按本地策略处理。任何结果都不应自动授予权限。

ZIP 只接受根目录或单层外包装中的唯一 SKILL.md，文件须与已审查的 UTF-8 字节一致。限制路径字符，仅接受存储或 Deflate 压缩，最多 512 项，压缩包和文件总大小各不超过 10 MiB。仍须保留 LangBot 的解压与运行时防护。

执行 `python -m unittest discover -s Integrations/langbot/tests -v`。设置 `LYRITO_TEST_SNAPSHOT` 指向签名 SDK 快照后，还会按索引重建 ZIP 测试包并测试篡改策略的情况。尚未用 Space 实际安装包联调。
