# 接入 Lyrito Registry

[English](README.en.md) · [返回 Registry](../README.md)

Lyrito 维护者可用 [Eclipse AI Registry 适配器](eclipse-ai-registry/README.md) 在本地生成指定版本的 Skill、Plugin 和 MCP 配置审批草稿。

要在应用里加一个扩展搜索框，可以直接复制 [preview.ts](preview.ts) 或 [preview.py](preview.py)。要给 Agent 提供可下载的 Skill，先用 [export.py](export.py) 校验签名和撤回记录，再发布生成的目录。

以下命令均在 Lyrito-Registry 仓库根目录执行。使用 Python 3.10+、已登录的 GitHub CLI，运行 TypeScript 示例还需要 Node.js 24.2+。

## MCP Skills（SEP-2640）

[服务端](mcp_skills.py) · [客户端验证](check_mcp.py) · [测试](test_mcp_skills.py)

在 Registry 根目录运行，需 Python 3.11+ 和已登录的 GitHub CLI。另行获取可信的 [Lyrito 客户端源码](https://github.com/SerialNumber9/Lyrito)，在 PowerShell 执行 `$env:PYTHONPATH = (Resolve-Path ../Lyrito).Path`，或在 Bash 执行 `export PYTHONPATH="$(cd ../Lyrito && pwd)"`。下载的快照不要放入模块搜索路径。

```sh
python -m pip install "mcp[skills]==2.4.1" cryptography PyYAML
python Integrations/mcp_skills.py --http --state ../lyrito-mcp-state.json
# 在相同环境的另一个终端运行
python Integrations/check_mcp.py
```

测试地址为 `http://127.0.0.1:8000/mcp`，仅限本机，无鉴权，请勿公开。去掉 `--http` 即为 stdio。客户端配置请使用绝对路径。可重复指定 `--skill 名称` 限定范围，缺失或撤回的条目会消失。用 `--root ../lyrito-snapshot` 可改读本地签名快照。设置环境变量 `LYRITO_TEST_SNAPSHOT` 指向该目录可启用 stdio 测试。

基于 SDK 实验性扩展，提供发现、详情、目录与文件读取，不安装、不执行。仅展示兼容协议的纯文档 Skill，带脚本的包整体排除。URI 包含整包摘要，旧链接不会指向新版本。客户端应通过 SDK 核验单个文件摘要。`_meta` 中的来源和整包摘要由服务端提供，远程客户端仍需信任服务端。

首次请求及缓存到期后按需重建目录，`--refresh-seconds` 默认 3600 秒。刷新时其他请求等待，重新核验签名、撤回与隔离记录。失败时停止提供过期数据，下次请求重试。刷新前无法感知新变更，客户端需重新拉取列表。每个实例独占并持久保存受保护的检查点。服务端不清除客户端缓存，也不做多用户权限隔离。

## 预览和搜索

已有 `cards.json` 时可直接执行后两条命令。下载脚本通过本机 `gh api` 获取数据，目标目录必须尚不存在。

```sh
python Integrations/snapshot.py ../lyrito-snapshot --signed-catalog
python Integrations/preview.py ../lyrito-snapshot/cards.json --query github --format agent_plugin_v1
node Integrations/preview.ts ../lyrito-snapshot/cards.json --query github --format agent_plugin_v1
```

在自己的项目里传入解析后的 JSON 数组即可。格式可选 `skill_md`、`agent_plugin_v1` 和 `mcp_json`。省略格式即可跨类型搜索。

```ts
import { readFile } from "node:fs/promises";
import { parseCards } from "./Integrations/preview.ts";

const data = JSON.parse(await readFile("../lyrito-snapshot/cards.json", "utf8"));
const matches = parseCards(data, undefined, "github");
console.log(matches.slice(0, 3));
```

```python
import json
from pathlib import Path
from Integrations.preview import parse_cards

data = json.loads(Path("../lyrito-snapshot/cards.json").read_bytes())
matches = parse_cards(data, query="github")
print(matches[:3])
```

**预览数据没有签名。** 两个示例校验字段、固定提交的来源链接和摘要格式，返回名称、描述、来源、格式、版本摘要与 `reported_status`。界面请按纯文本显示。即使状态为 `PASS`，也不能用它批准安装。预览数量可能多于签名目录中的条目。

## 导出已核验的 Skill

导出器复用 [Lyrito 客户端](https://github.com/SerialNumber9/Lyrito) 的 `registry.catalog.verify`。准备一份可信的客户端源码，生产环境请固定到审阅过的提交。如已有相邻的 `../Lyrito`，跳过克隆。

```sh
gh repo clone SerialNumber9/Lyrito ../Lyrito
python -m pip install cryptography
```

在 PowerShell 中执行 `$env:PYTHONPATH = (Resolve-Path ../Lyrito).Path`，在 Bash 中执行 `export PYTHONPATH="$(cd ../Lyrito && pwd)"`。不要将下载的数据目录加入模块搜索路径。

```sh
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

- 默认快照固定在同一个 `main` 提交。`--signed-catalog` 仅将 `upstream.json` 取自最近一次更新 `sources.json` 的提交，并核对摘要。策略、撤回、隔离和预览仍取自当前提交。下载步骤只准备数据，导出步骤才验证签名。
- 导出器验证来源策略的签名、有效期、仓库身份和包摘要，另验撤回与隔离列表的签名，排除命中的版本。旧客户端缺少脚本人工审核校验时，遇到非文档附件会停止。签名不保证运行时安全，宿主仍需限制权限。
- `--state` 保存已见策略版本、摘要和撤回记录。首次运行需使用可信的新快照。后续保留同一份受保护的状态文件，放在发布目录外，单进程写入。版本倒退、同版本内容变更或隔离记录消失都会中止。
- 每次刷新使用新目录。检查成功后整体切换，及时下线被撤回的文件并处理缓存。静态导出不会自动同步，导出失败时应检查旧目录是否仍适合提供下载。生成的索引没有 Lyrito 签名，使用方需信任托管方。

## 测试

```sh
python -m unittest discover -s Integrations -v
node --test Integrations/test_preview.ts
```

设置环境变量 `LYRITO_TEST_SNAPSHOT` 指向上面下载的快照，并配置好 `PYTHONPATH`，即可额外测试逐文件一致性、篡改、脚本门槛与撤回。
