# 接入 Lyrito Registry

[English](README.en.md) · [返回 Registry](../README.md)

[LangBot 技能安装预览与 ZIP 核验](langbot/README.md)

## 一条命令搜索

在 Registry 根目录任选一条执行。本地预览无需登录、联网或安装 SDK。

```sh
python Integrations/preview.py cards.json --query github --format agent_plugin_v1
node Integrations/preview.ts cards.json --query github --format agent_plugin_v1
```

使用 Python 3.10+ 或 Node.js 24.2+。把 `cards.json` 换成 `--live`，即可通过已登录的 GitHub CLI 只下载最新预览。要给应用加搜索框，复制 [preview.ts](preview.ts) 或 [preview.py](preview.py)，每次刷新读取一次数据，在本地筛选。省略格式即可跨类型搜索，也可指定 `skill_md`、`agent_plugin_v1` 或 `mcp_json`。

```ts
import { fetchCards, parseCards } from "./Integrations/preview.ts";
const cards = await fetchCards(); // Node + gh
console.log(parseCards(cards, undefined, "github").slice(0, 3));
```

```python
from Integrations.preview import fetch_cards, parse_cards
cards = fetch_cards()  # gh
print(parse_cards(cards, query="github")[:3])
```

已有 JSON 数组时，直接传给解析函数即可。**卡片未签名**，名称和描述应按纯文本显示。即使 `reported_status` 为 `PASS`，也不能据此批准安装。

## 安装 SDK

在 Python 3.10+ 虚拟环境中安装 [Python SDK](https://pypi.org/project/lyrito-registry/)。Node.js 20+ 后端还需安装 [npm 适配器](https://www.npmjs.com/package/@lyrito/registry)。适配器会调用 Python 核验器，运行时请保持虚拟环境激活，或通过 `python` 选项指定解释器路径。

```sh
python -m pip install lyrito-registry
npm install @lyrito/registry  # 仅 Node.js 后端需要
```

从源码安装时，在本仓库根目录运行 `python -m pip install ../Lyrito`，Node 项目再运行 `npm install ./Integrations`。同级目录需有可信的 [Lyrito](https://github.com/SerialNumber9/Lyrito) 源码。在线查询需要已登录的 `gh`。

```python
from pathlib import Path
from registry.sdk import search, lookup

state = Path("./private/lyrito.json")
rows = search("github", state=state)
print(rows[:3])
```

```js
import { search, lookup } from "@lyrito/registry";
const options = { state: "./private/lyrito.json" };
const rows = await search("github", options);
console.log(rows.slice(0, 3));
```

离线使用前先联网执行 `lyrito-snapshot ../snapshot --signed-catalog`。Python 增加 `snapshot=Path("../snapshot")`，Node 在选项中加入 `snapshot: "../snapshot"`。刷新时用 `lookup(rows, state=state)` 或 `await lookup(rows, options)` 重新核验已保存的版本。安装后的 `lyrito-lookup` 与下方仓库脚本接受相同参数。

## 核验指定版本

从标准输入读取 JSON 数组，按原顺序为每项返回一条结果。

使用已登录的 `gh`，任选下面一条命令。核验器每批只下载一次签名数据。已有本地快照时，在命令末尾加 `--snapshot ../lyrito-snapshot` 即可离线核验。

```sh
node Integrations/preview.ts cards.json --query github --format agent_plugin_v1 | python Integrations/lookup.py --state ../lookup-state.json
python Integrations/preview.py cards.json --query github --format agent_plugin_v1 | python Integrations/lookup.py --state ../lookup-state.json
```

| 返回值 | 应用如何处理 |
| --- | --- |
| 对象 | 固定到提交的 `repo_url`、`version_digest` 和 `format_type` 完全匹配。采用返回的名称、描述、版本信息和客户端推导的 `security_tier`。如有 `script_review`，请展示脚本权限和风险。 |
| `null` | 暂无可用记录，可能已变更、撤回或隔离。清除旧标记，不按同名扩展补配。 |
| 退出码非零 | 请求格式错误、下载失败或核验异常。丢弃输出，提示暂时无法核验。 |

输入只需上述三个匹配字段，其他字段不参与核验。安装前仍要核对实际文件，命中记录不代表远程服务行为已验证，也不授予运行权限。每个写入进程独占一份受保护的持久检查点，保存在快照目录外。定期重新拉取数据才能感知撤回。

Python 后端也可直接调用。传入本地快照路径，或传入 None 通过 gh 下载。

```python
import json
from pathlib import Path
from registry.sdk import lookup
from Integrations.preview import parse_cards

cards = parse_cards(json.loads(Path("cards.json").read_bytes()), query="github")
results = lookup(cards, state=Path("../lookup-state.json"))
print(results[:3])
```

## MCP Skills（SEP-2640）

[服务端](mcp_skills.py) · [客户端验证](check_mcp.py) · [测试](test_mcp_skills.py)

在 Registry 根目录运行，使用已安装 SDK 的 Python 3.11+ 环境。在线查询需要已登录的 gh。

```sh
python -m pip install "mcp[skills]==2.4.1" cryptography PyYAML
python Integrations/mcp_skills.py --http --state ../lyrito-mcp-state.json
# 在相同环境的另一个终端运行
python Integrations/check_mcp.py
```

测试地址为 `http://127.0.0.1:8000/mcp`，仅限本机，无鉴权，请勿公开。去掉 `--http` 即为 stdio。客户端配置请使用绝对路径。可重复指定 `--skill 名称` 限定范围，缺失或撤回的条目会消失。用 `--root ../lyrito-snapshot` 可改读本地签名快照。设置环境变量 `LYRITO_TEST_SNAPSHOT` 指向该目录可启用 stdio 测试。

基于 SDK 实验性扩展，提供发现、详情、目录与文件读取，不安装、不执行。仅展示兼容协议的纯文档 Skill，带脚本的包整体排除。URI 包含整包摘要，旧链接不会指向新版本。客户端应通过 SDK 核验单个文件摘要。`_meta` 中的来源和整包摘要由服务端提供，远程客户端仍需信任服务端。

首次请求及缓存到期后按需重建目录，`--refresh-seconds` 默认 3600 秒。刷新时其他请求等待，重新核验签名、撤回与隔离记录。失败时停止提供过期数据，下次请求重试。刷新前无法感知新变更，客户端需重新拉取列表。每个实例独占并持久保存受保护的检查点。服务端不清除客户端缓存，也不做多用户权限隔离。

## 导出已核验的 Skill

先下载快照到新目录。独立导出任务应分别保存检查点。

```sh
python Integrations/snapshot.py ../lyrito-snapshot --signed-catalog
python Integrations/export.py opencode ../opencode-skills --snapshot ../lyrito-snapshot --state ../lyrito-state.json --skill codebase-exploration
python Integrations/export.py open-design ../open-design-skills --snapshot ../lyrito-snapshot --state ../lyrito-state.json
```

可重复指定 `--skill`，省略时导出全部符合条件的 Skill。指定的名称不可用、重名或目标已存在时会停止。两个转换器都保留 Skill 的语义，跳过 Plugin 和 MCP 服务。

### OpenCode

**在 OpenCode 里试用一个 Skill**。将以下配置合并到项目的 `opencode.json`。已有 `skills.urls` 时，只需追加网址。

```json
{ "skills": { "urls": ["https://serialnumber9.github.io/Lyrito-Registry/skill/codebase-exploration/"] } }
```

使用托管目录无需 Python、GitHub CLI 或本地导出。保存配置后重启 OpenCode。上例已在 OpenCode 2.6.7 实测，参考文档和许可证也会随 Skill 下载。

想换一个 Skill，在[索引](https://serialnumber9.github.io/Lyrito-Registry/opencode/index.json)中找到对应的 `name`，替换网址里的 `codebase-exploration` 即可。全量目录地址 `https://serialnumber9.github.io/Lyrito-Registry/opencode/` 可能触发上千个 Skill 的下载，建议先试单个。

Pages 每天及相关变更推送后重新构建。托管目录仅收录通过导出验证的纯文档 Skill，不包含带脚本的 Skill、Plugin 或 MCP 服务。使用此地址意味着信任托管站点。OpenCode 将包摘要用作缓存版本，不会自行验证 Lyrito 签名。条目撤回后仍需检查本地缓存。

如需自行托管，将导出的 `../opencode-skills` 部署到 HTTPS 站点，保持文件字节和相对路径不变，在 [OpenCode 配置](https://opencode.ai/docs/skills/) 中填写目录地址。

### OpenCode + RFC 0.2.0

按上文准备好签名快照和验证环境后，一次生成两种目录。

```sh
python Integrations/export.py opencode-dual ../site --snapshot ../lyrito-snapshot --state ../lyrito-state.json --skill codebase-exploration
```

将输出目录部署到 HTTPS 站点根目录，保留隐藏目录 `.well-known`。将 OpenCode 的 `skills.urls` 设为 `["https://example.org/opencode/"]`，域名换成自己的。

- `/opencode/index.json` 逐个列出文件，以包摘要作为缓存版本。单独修改参考文件也会更新版本。
- `/.well-known/agent-skills/index.json` 使用 [RFC 0.2.0 索引格式](https://github.com/cloudflare/agent-skills-discovery-rfc)。单文件直接复用原生目录的 SKILL.md 地址，含附件时生成根目录带 SKILL.md 的 ZIP。摘要按实际下载字节计算。索引描述最多取 1,024 个字符，源文件保持原样。

迁移时保留已有 OpenCode 地址，同时发布两套目录并保持文件字节不变。缓存版本本身无法验证下载内容。

### Open Design（实验性）

`../open-design-skills/catalog.json` 采用 [PR #9745](https://github.com/nexu-io/open-design/pull/9745) 提议的 `schemaVersion: 1` 格式，最多 500 条、1 MiB。请先确认目标版本支持该格式。文件只含 `github:owner/repo/path@commit` 等元数据。下游重新下载的文件可能超出审核范围，安装前要重新核验文件清单和内容。

## 更新与信任边界

- 默认快照固定在同一个 `main` 提交。`--signed-catalog` 仅将 `upstream.json` 取自最近一次更新 `sources.json` 的提交，并核对摘要。策略、撤回、隔离和预览仍取自当前提交。下载步骤只准备数据，核验或导出时才验证签名。
- 导出器验证来源策略的签名、有效期、仓库身份和包摘要，另验撤回与隔离列表的签名，排除命中的版本。旧客户端缺少脚本审核校验时，遇到非文档附件会停止。签名不保证运行时安全，宿主仍需限制权限。
- `--state` 保存已见策略版本、摘要和撤回记录。首次运行需使用可信的新快照。后续保留同一份受保护的状态文件，放在发布目录外，单进程写入。版本倒退、同版本内容变更或隔离记录消失都会中止。
- 每次刷新使用新目录。检查成功后整体切换，及时下线被撤回的文件并处理缓存。静态导出不会自动同步，导出失败时应检查旧目录是否仍适合提供下载。生成的索引没有 Lyrito 签名，使用方需信任托管方。

Lyrito 维护者可用 [Eclipse AI Registry 适配器](eclipse-ai-registry/README.md) 在本地生成指定版本的 Skill、Plugin 和 MCP 配置审批草稿。

## 测试

```sh
python -m unittest discover -s Integrations -v
node --test Integrations/test_preview.ts Integrations/test_sdk.mjs
```

设置环境变量 `LYRITO_TEST_SNAPSHOT` 指向上面下载的快照，并安装 SDK，即可额外测试逐文件一致性、篡改、脚本门槛与撤回。

## MCPOrigin

试用安装预览 · [GitHub MCP](https://serialnumber9.github.io/Lyrito-Registry/mcp-preview/#github) · [Azure MCP](https://serialnumber9.github.io/Lyrito-Registry/mcp-preview/#azure)

页面读取同站的版本报告和最近一次运营方快照。GitHub 案例使用插件附带的 MCP 配置，Azure 案例使用独立配置。点击 **Simulate URL change** 可观察两组证据如何失效。观测时间取自 `readAt`，数据生成时间取自 `generatedAt`。404 只表示暂无数据。示例不会安装或连接服务。

Pages 构建在签名数据旁生成可选的 **未签名** 文件 `mcp-origin.json`。构建器从通过验签和撤回检查的独立 MCP 配置及插件内的 `mcp.json` 提取地址，仅向 [MCPOrigin](https://mcporigin.dev/docs/)（CC0-1.0）查询 `PUBLIC_ENDPOINTS` 中明确列出的公开 URL，每个地址查询一次。不会转发配置中的请求头、凭据或本地设置。新地址需要单独加入白名单。

按当前已验证包的 `sha256`、服务名 `server` 和完整 `url` 关联 `entries`，编辑地址后清除旧标签。仅在 `evidence.status == "matched"` 时展示原始分级，保留警告。`relativeTo` 是对照组织，不能一律当作运营方。缺失、多义、失败或文件超过 72 小时均不显示归属。构建时拒绝超过 72 小时的数据源和超过 7 天的第一方、第三方观测。相同地址可以复用查询结果，但不同请求头的配置须分别审查。此信息不参与审批、凭据发送或运行时信任决策。

在 Registry 根目录使用与 Pages 工作流相同的 Python 环境运行以下命令。

```sh
python Integrations/mcporigin.py .pages-state.json mcp-origin.json
```
