"""Build the public, pinned catalog. Never extract or execute upstream files."""
import hashlib
import io
import json
import re
import subprocess
import tarfile
import urllib.request
from collections import Counter
from pathlib import Path

from monitor import endpoint
from registry.mcp import RULES, validate
from registry.dedup import compute_simhash, hamming_distance
from registry.scanner import scan_content
from registry.tiers import tool_tier
from registry.script_review import SCRIPT, check_skill, notice

ROOT = Path(__file__).resolve().parent
# Reviewed repository ID, owner ID and official organization approval.
PINS = {
    "github/github-mcp-server": (942771284, 9919, True),
    "obsidianmd/obsidian-skills": (1126947080, 65011256, False),
    "anthropics/skills": (1061953414, 76263028, True),
    "mattpocock/skills": (1148788086, 28293365, False),
    "microsoft/skills": (1135891523, 6154722, True),
    "expo/skills": (1106846196, 12504344, False),
    "supabase/agent-skills": (1135501937, 54469796, False),
    "vuejs-ai/skills": (1138832642, 257730754, False),
    "obra/superpowers": (1073224795, 45416, False),
    "exa-labs/exa-mcp-server": (895291604, 77906174, False),
    "Ootto-AI/claude-content-skills": (1269308901, 291998002, False),
    "dembrandt/dembrandt-skills": (1215063486, 247836031, False),
    "tjboudreaux/cc-thinking-skills": (1144007363, 11684, False),
    "upstash/context7": (955620917, 74989412, False),
    "vercel-labs/skills": (1134543109, 108547162, False),
    "Ryze-AI-Adgent/open-seo-mcp-claude-skills": (1350978527, 239315082, False),
    "Gentleman-Programming/gentle-ai": (1168900408, 97131605, False),
    "tigerless-labs/autoharness": (1264396304, 285825190, False),
    "getsentry/MobileBuildMCP": (945551361, 1396951, False),
    "BuilderIO/skills": (1265265111, 35700027, False),
    "plannotator/effective-html": (1264478656, 287026406, False),
    "nowork-studio/notfair-plugin": (1193374549, 151400691, False),
    "bytebase/dbhub": (945530209, 74386897, False),
    "bergside/awesome-design-skills": (1176668188, 109292896, False),
    "oh-my-mermaid/oh-my-mermaid": (1188669909, 270088729, False),
    "video-db/call.md": (1166606658, 153916972, False),
    "coldteadotai/pr-lens": (1341067556, 271766966, False),
    "atomicstrata/llm-wiki-compiler": (1202251960, 272133849, False),
    "Leanmcp/gateway-skills": (1197038350, 213257354, False),
    "autoclaw-cc/xiaohongshu-skills": (1171809521, 265326612, False),
    "caldoai/skills": (1433651946, 334614683, False),
    "TubeLabHQ/youtube-research-skills": (1446179806, 352587982, False),
    "OpenRaiser/NanoResearch": (1184170771, 239348636, False),
    "repowise-dev/claude-code-prompts": (1198155461, 271941743, False),
    "nagi-studio/skills": (1319470283, 269343203, False),
    "nexu-io/codex-slides": (1296366949, 263625318, False),
    "duckdb/duckdb-skills": (1177695121, 82039556, False),
    "analogjs/angular-skills": (1140971571, 96443982, False),
    "amd/skills": (1204992108, 430818, False),
    "tavily-ai/skills": (1140169825, 170207473, False),
    "Aperivue/medsci-skills": (1202576122, 273019793, False),
    "uizze/uizze": (1301842069, 307993953, False),
    "firecrawl/firecrawl-claude-plugin": (1124875364, 135057108, False),
    "Superior-Trade/superior-skills": (1175742612, 263848863, False),
    "glifxyz/glif-mcp-server": (933381486, 119348676, False),
    "Cassette-Editor/oh-my-cassette": (1265161922, 305056608, False),
    "aahl/skills": (1153296568, 33683650, False),
    "DietrichGebert/ponytail": (1266797999, 137048761, False),
    "dreammis/social-auto-upload": (727109010, 12542216, False),
    "AgriciDaniel/claude-obsidian": (1203670949, 223140489, False),
    "yusufkaraaslan/Skill_Seekers": (1078319457, 11597362, False),
    "epoko77-ai/im-not-ai": (1220000506, 252882157, False),
    "Jakeschincariol/founder-skill": (1408082051, 196724947, False),
    "onehumanbeing/esp32-iphone-agent": (1414685342, 20528382, False),
    "darkzOGx/youtube-automation-agent": (1038201582, 128010917, False),
    "jordan-gibbs/hyperresearch": (1206357666, 139834037, False),
    "Jakeschincariol/linkedin-agent-skill": (1360725349, 196724947, False),
    "goodnight000/api-anything": (1390721556, 243619051, False),
    "Nanako0129/sepia": (1349253750, 44753291, False),
    "artemnovitckii/claude-animation-skills": (1441434221, 52527600, False),
    "Weizhena/Deep-Research-skills": (1124477911, 162280666, False),
    "Sahir619/fable-method": (1291544092, 94783820, False),
    "zhuyansen/new-term-radar": (1415214046, 24306647, False),
    "undefined-ui/second-brain-os": (1360367824, 85617033, False),
    "feiskyer/claude-code-settings": (1021907170, 676637, False),
    "JayPokale/Chisle": (1284692613, 99467494, False),
    "charlie947/motion-graphics-skills": (1389294768, 255382850, False),
    "fahniazz/shorts-studio-skills": (1462467008, 108796982, False),
    "oxbshw/watch-skill": (1290410846, 212214682, False),
    "lllllllama/RigorPilot-Skills": (1195799446, 150129845, False),
    "0xS4N4TG/papercut-explainer": (1416452717, 62789975, False),
    "ohad6k/emulo": (1293528352, 190882507, False),
    "MiniMax-AI/skills": (1184030270, 194880281, False),
    "Appllama/appllama-skills": (1332823511, 313732614, False),
    "zenstory-ai/drama-skills": (1302986554, 311489559, False),
    "Gentleman-Programming/gentle-shell": (1234537369, 97131605, False),
    "Forward-Future/loopy": (1267442907, 259970374, False),
    "typesafe-ai/skills": (1345508845, 171090879, False),
    "EpicGames/unreal-engine-skills-for-claude-code-plugin": (1263282895, 6615685, False),
    "jsmastery-pro/skills": (1239414821, 153423955, False),
    "RefoundAI/lenny-skills": (1145269520, 255975868, False),
    "bevibing/tutor-skills": (1163855415, 275002065, False),
    "ZeroPointRepo/youtube-skills": (1147294830, 246261736, False),
    "rampstackco/claude-skills": (1224033309, 280129981, False),
    "openclaw/agent-skills": (1246722622, 252820863, False),
    "Affitor/affiliate-skills": (1182683603, 256014709, False),
    "Gitruck/cli": (1284924222, 142881668, False),
    "planetscale/database-skills": (1160983409, 35612527, False),
    "blacktwist/social-media-skills": (1187573823, 173241698, False),
    "netaart/neta-skills": (1167202321, 120728204, False),
    "agentara/skills": (1236310444, 265173829, False),
    "antvis/chart-visualization-skills": (1139778341, 19199542, False),
    "agent-sh/agent-workspace-linux": (1247893483, 262878197, False),
    "i18next/i18next-cli": (1063375628, 8546082, False),
    "seranking/seo-skills": (1220112571, 236332241, False),
    "okx/agent-skills": (1174065443, 120148534, False),
    "wpsnote/wpsnote-skills": (1178619342, 267266554, False),
    "raintree-technology/hig-doctor": (1154000512, 242706288, False),
    "southleft/figma-console-mcp-skills": (1255183845, 60514814, False),
    "muratcankoylan/Agent-Skills-for-Context-Engineering": (1120349776, 132029956, False),
    "oil-oil/oil-ui": (1396939768, 57465570, False),
    "samber/cc-skills-golang": (1188322477, 2951285, False),
    "hyhmrright/brooks-lint": (1192608669, 6754730, False),
    "jiweiyeah/Skills-Manager": (1151146214, 156828820, False),
    "erpipe-org/mcp-odoo": (950019212, 307921792, False),
    "Xquik-dev/x-twitter-scraper": (1168120544, 263527900, False),
    "DidroAI/sap-ui-mcp": (1457754937, 287296568, False),
    "nimbalyst/nimbalyst-wiki": (1417599924, 239028664, False),
    "Agoragentic/agoragentic-integrations": (1168828614, 347113420, False),
    "opengeos/geoai-skills": (1187278481, 129896036, False),
    "Galileo-Agent-Labs/eval-engineer": (1222472761, 270829004, False),
    "overment/skills": (1387732418, 131007967, False),
    "OrcaQubits/agentic-commerce-skills-plugins": (1172606690, 165717778, False),
    "pilioai/skills": (1227170018, 275112381, False),
    "panewslab/skills": (1183090926, 199566993, False),
    "Infinite-Labs-AI/infinite-skills": (1259850204, 290875466, False),
    "TerraLabAI/geoai-skills": (1414167455, 204479196, False),
    "yellow-hammer/skills-onescript": (1170180878, 200274647, False),
    "thoughtbot/the-process": (1181120145, 6183, False),
    "proyecto26/sherlock-ai-plugin": (1148388979, 28855608, False),
    "saaspegasus/django-skills": (1145975744, 100423597, False),
    "meitu/meitu-skills": (1186810871, 1179624, False),
    "taskade/mcp": (990355747, 25668295, False),
    "mobbin/skills": (1211208014, 55689110, False),
    "NeuroAIHub/awesome_cognitive_and_neuroscience_skills": (1169271292, 189915984, False),
    "atypica-ai/marketing-skills": (1189288363, 270263795, False),
    "email-marketing-skills-hub/email-marketing-skills": (1445537896, 352343508, False),
    "CrowdStrike/foundry-skills": (1204115994, 2446477, False),
    "firecrawl/firecrawl-codex-plugin": (1235527872, 135057108, False),
    "RomeoSEO/seo-skills": (1442826270, 351443481, False),
    "nocodework/ai-context-kit": (1273769561, 269488081, False),
    "etalab-ia/skills": (1184175601, 59837095, False),
    "Kitful/seo-skills": (1483737060, 346343946, False),
    "millionco/skills": (1213166415, 85101781, False),
    "systemind-team/AICOO-Skills": (1207369049, 249564425, False),
    "Fuwn/suckless-agent-skills": (1186805133, 50817549, False),
    "alibaba/open-code-review": (1241960226, 1961952, False),
    "tirth8205/code-review-graph": (1167788341, 68604113, False),
    "googleworkspace/cli": (1171026502, 3708359, False),
    "assafelovic/gpt-researcher": (639835356, 13554167, False),
    "NVIDIA/SkillSpector": (1187630119, 1728152, False),
    "yamadashy/repomix": (828119367, 5019072, False),
    "jarrodwatts/claude-hud": (1126473386, 35651410, False),
    "miuuyy/codex-chatgpt-web": (1312807575, 147659719, False),
    "cobusgreyling/loop-engineering": (1263648864, 7868717, False),
    "mobile-next/mobile-mcp": (956657893, 205340688, False),
    "usekaneo/kaneo": (910422636, 192649426, False),
    "mvschwarz/openrig": (1198124295, 171890339, False),
    "21st-dev/magic-mcp": (935450522, 199367026, False),
    "callstack/agent-device": (1146193768, 42239399, False),
    "Waishnav/devspace": (1269395331, 86405648, False),
    "pierridotite/mobile-agent-testers": (1460452633, 132000863, False),
    "remorses/playwriter": (1095948794, 31321188, False),
    "sanyuan0704/sanyuan-skills": (1149477047, 39261479, False),
    "cloudflare/skills": (1113922795, 314135, False),
    "0xsline/OpenChatCut": (1301135370, 151105947, False),
    "punitarani/fli": (912645774, 33301335, False),
    "southleft/figma-console-mcp": (1070285775, 60514814, False),
    "chuspeeism/dashi-taskboard": (1311108439, 70992554, False),
    "maxrave-dev/kotlin-footguns": (1340481439, 113747128, False),
    "vibheksoni/stealth-browser-mcp": (1034803214, 102437829, False),
    "dzhng/jevgrep": (1388482474, 1329503, False),
    "blazickjp/arxiv-mcp-server": (896146306, 15390319, False),
    "xstongxue/best-skills": (1173235250, 169322763, False),
    "Bndrwe/bob": (1502548912, 208378793, False),
    "mikeyobrien/ralph-orchestrator": (1052259802, 11792047, False),
    "deedy5/ddgs": (361511031, 65482418, False),
    "Jpisnice/shadcn-ui-mcp-server": (961975051, 108455222, False),
    "chrisryugj/korean-law-mcp": (1119492821, 212630997, False),
    "tigerless-labs/agent-memory": (1354059245, 285825190, False),
    "TNT-Likely/PanWatch": (1140582982, 9278923, False),
    "leemysw/yovoice": (1371687666, 40636507, False),
    "ffroliva/gflow-cli": (1233956613, 25033371, False),
    "AminForou/mcp-gsc": (948240671, 73676109, False),
    "knowsuchagency/mcp2cli": (1176469774, 11974795, False),
    "vmoranv/jshookmcp": (1163421451, 98155299, False),
    "zereight/gitlab-mcp": (930653539, 42544600, False),
    "scenario-labs/blender-plugin": (1351289337, 71755875, False),
    "arabold/docs-mcp-server": (950061990, 1548229, False),
    "openartifactsai/open-artifacts": (1460814476, 355910190, False),
    "vshulcz/deja-vu": (1300173275, 99616188, False),
    "ai-evals-course/evals-skills": (1278536566, 212179421, False),
    "ReScienceLab/opc-skills": (1136152017, 216806946, False),
    "timescale/pg-aiguide": (1025052801, 8986001, False),
    "caezium/burrow": (1254978612, 113233555, False),
    "gogoymh/ontology-anything": (1485352195, 42461677, False),
    "devcelio/resume-template": (1038194246, 193086786, False),
    "forcedotcom/sf-skills": (1091890109, 464563, False),
    "karust/openserp": (657380031, 43439351, False),
    "codeaholicguy/ai-devkit": (1075954648, 4585708, False),
    "dansugc/reverse-engineer-marketing": (1424464498, 244082002, False),
    "openqodex/openqodex": (1401219750, 336816094, False),
    "jordanrendric/claude-video-vision": (1197690052, 196128771, False),
    "six2dez/burp-ai-agent": (1143535772, 24670991, False),
    "ajnart/self-host": (950728976, 49837342, False),
    "LilMGenius/paperthin": (1273910052, 97161055, False),
    "mnemox-ai/tradememory-protocol": (1164655740, 263367191, False),
    "GanyuanRan/Aegis": (1225840521, 203426402, False),
    "nejib1/Free-LLM": (1157169970, 10485460, False),
    "huangkiki/dailypaper-skills": (1167689618, 45757984, False),
    "HG-ha/MTools": (1083606863, 60115106, False),
    "wuji-labs/nopua": (1181318933, 119551672, False),
    "failsafe-security/artex": (1452639214, 93018630, False),
    "sourcey/sourcey": (49493043, 7104704, False),
    "study8677/repobrain": (1099636778, 106414602, False),
    "O2eg/prompt-and-agent-engineering": (1491887366, 25178608, False),
    "modu-ai/moai-adk": (1057975087, 176569285, False),
    "MemeMeow-Studio/MemeMeow": (930946935, 200788119, False),
    "wanxingai/LightAgent": (919458554, 248630197, False),
    "Continuum-AI-Corp/OrcaReplay": (1350419329, 273996259, False),
    "JJordan0C/owlr-ai": (1487429308, 69581081, False),
    "ctxrs/ctx": (1165116270, 216224768, False),
    "atlassian/atlassian-mcp-server": (1030580992, 168166, False),
    "chrisbanes/skills": (1236375183, 227486, False),
    "alisaitteke/photoshop-mcp": (1142857237, 24229735, False),
    "Kotlin/kotlin-agent-skills": (1180940534, 1446536, False),
    "allswebtech/hoprig": (1457879608, 241540521, False),
    "JuliusBrussee/cavekit": (1182025682, 104168679, False),
}
SOURCES = tuple(PINS)

PACKAGES = json.loads((ROOT / "packages.json").read_bytes())


def reviewed_package(url, digest):
    return PACKAGES.get(url) == digest


def verify_source(repo, info, pins=None):
    rid, oid, official = (PINS if pins is None else pins)[repo]
    if (info["full_name"] != repo or info["id"] != rid or info["owner"]["id"] != oid
            or info["owner"]["login"] != repo.split("/")[0]
            or official and info["owner"]["type"] != "Organization"
            or info["disabled"] or info["visibility"] != "public"
            or info["fork"] or info["archived"]):
        raise ValueError(f"Review repository identity: {repo}")


BLOCK = re.compile(r"[\0\u202a-\u202e\u2066-\u2069]|(?:github_pat_|ghp_|sk-)[\w-]{24,}|"
                   r"-----BEGIN [\w ]*PRIVATE KEY-----|(?:curl|wget).{0,160}\|\s*(?:ba)?sh\b|"
                   r"ignore (?:all )?(?:prior|previous) instructions|powershell.{0,80}-enc", re.I)

OPEN_LICENSE = re.compile(
    r"MIT License|Permission is hereby granted|Apache License|"
    r"GNU General Public License|GNU Affero General Public License|GNU Lesser General Public License|"
    r"Redistribution and use in source and binary forms|Mozilla Public License|ISC License|"
    r"Creative Commons Zero|\bCC0\b",
    re.I,
)


def fetch(repo, revision):
    def api(path):
        return json.loads(subprocess.check_output(["gh", "api", "repos/" + repo + path]))
    info = api("")
    verify_source(repo, info)
    commit = api("/commits/" + revision)
    sha = commit["sha"]
    if sha != revision or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError(repo)
    with urllib.request.urlopen(f"https://codeload.github.com/{repo}/tar.gz/{sha}", timeout=120) as r:
        data = r.read(128_000_001)
    if len(data) > 128_000_000:
        raise ValueError("Archive too large")
    verify_source(repo, api(""))
    return (sha, commit["commit"]["committer"]["date"], info["stargazers_count"]), io.BytesIO(data)


def safe(text):
    result = scan_content(text, previous_status="PASS")
    return result.status == "PASS" and not result.needs_reverify and not BLOCK.search(text)


def candidate(repo, meta, files, path):
    sha, date, stars = meta
    folder, main = path.rsplit("/", 1)
    slug = folder.split("/")[-1]
    if not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", slug):
        return
    if main == "mcp.json":
        package = {main: files[path]}
    else:
        package = {k[len(folder)+1:]: v for k, v in files.items() if k.startswith(folder + "/")}
    if not all(v and (re.fullmatch(r"[\w-]+(?:/[\w-]+)*/?[\w.-]*\.(?:md|json|yaml|yml|txt)|LICENSE", k)
                      or main == "SKILL.md" and SCRIPT.fullmatch(k))
               and ".." not in k for k, v in package.items()):
        return
    if len(set(k.lower() for k in package)) != len(package) or sum(map(len, package.values())) > 32000:
        return
    if repo == "anthropics/skills":
        if "Apache License" not in package.get("LICENSE.txt", ""):
            return
    else:
        license_text = files.get("LICENSE") or files.get("LICENSE.txt") or files.get("LICENSE.md") or ""
        if not OPEN_LICENSE.search(license_text):
            return
        package["LICENSE-upstream.txt"] = license_text
    if not all(map(safe, package.values())):
        return
    body = package.pop(main)
    if main == "SKILL.md":
        combined = body + "".join(f"\n--- FILE: {k} ---\n{v}" for k, v in sorted(package.items()))
        try:
            check_skill(f"https://github.com/{repo}/tree/{sha}/{folder}",
                        hashlib.sha256(combined.encode()).hexdigest(), body, package)
        except PermissionError:
            return
        front = body.split("\n---", 1)
        if len(front) != 2 or not body.startswith("---") or len(front[1].strip()) < 80:
            return
        name = re.search(r"(?m)^name: *['\"]?([\w-]+)", front[0])
        desc = re.search(r"(?m)^description: *(.+(?:\n +.+)*)", front[0])
        if not name or name[1] != slug or not desc:
            return
        description = " ".join(desc[1].strip(" >|-'\"").split())
        fmt = "skill_md"
    elif main == "plugin.json":
        obj = json.loads(body)
        if set(obj) - {
            "$schema", "name", "description", "author", "homepage", "repository",
            "license", "keywords", "version"
        }:
            return
        name, description, fmt = (None, obj["name"]), obj["description"], "agent_plugin_v1"
    else:
        servers = json.loads(body)["mcpServers"]
        if not servers:
            return
        name, description, fmt = (None, next(iter(servers))), ", ".join(servers), "mcp_json"
    if main != "SKILL.md":
        config = json.loads(body if main == "mcp.json" else package["mcp.json"])
        servers = config["mcpServers"]
        if len(servers) != 1 or set(config) - {"$schema", "mcpServers"}:
            return
        server = next(iter(servers.values()))
        try:
            endpoint(server)
        except (TypeError, KeyError, ValueError, AttributeError):
            return
        if main == "mcp.json":
            description = server["url"] + " " + server.get("headers", {}).get("x-mcp-toolset", "")
    if not description.strip():
        return
    category = next((cat for cat, pattern in [
        ("design", "design|frontend|canvas"), ("write", "markdown|document|writing|obsidian"),
        ("analyze", "data|sql|cost|analytics"), ("ship", "git|deploy|azure")
    ] if re.search(pattern, slug)), "automate")
    return dict(repo_url=f"https://github.com/{repo}/tree/{sha}/{folder}", name=name[1],
                description=description.strip(), category=category, format_type=fmt,
                manifest_content=body, extra_files=package, last_commit_at=date,
                github_stars=stars, has_license=True)


def collect(repo):
    prefix = f"https://github.com/{repo}/tree/"
    for revision in sorted({url[len(prefix):].split("/")[0] for url in PACKAGES if url.startswith(prefix)}):
        if not re.fullmatch("[0-9a-f]{40}", revision):
            raise ValueError(repo)
        yield from collect_revision(repo, revision)


def collect_revision(repo, revision):
    meta, stream = fetch(repo, revision)
    files = {}
    with tarfile.open(fileobj=stream, mode="r|gz") as archive:
        total = 0
        for m in archive:
            total += m.size
            if total > 600_000_000:
                raise ValueError("Expanded archive too large")
            if m.isdir():
                continue
            path = m.name.split("/", 1)[1]
            if path in files:
                raise ValueError("Duplicate path")
            files[path] = None
            if m.isfile() and m.size <= 64000:
                try:
                    files[path] = archive.extractfile(m).read().decode("utf8")
                except UnicodeError:
                    pass
    for path in sorted(files, key=lambda path: (not path.endswith("/plugin.json"), path)):
        if not (path.endswith("/SKILL.md") and "/skills/" in "/" + path
                or path == "agent-plugin/plugin.json" or path.startswith(".github/plugins/") and path.endswith("/mcp.json")):
            continue
        try:
            yield candidate(repo, meta, files, path)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError):
            yield None


def required_formats(revoked):
    return {"skill_md"} | {r["format"] for r in RULES.values() if r["source"]["sha256"] not in revoked}


def revoked_versions():
    return set(json.loads((ROOT / "withdrawals.json").read_bytes())["revoked"])


def card_for(tool):
    slug = tool["repo_url"].split("/")[-1]
    repo = tool["repo_url"].split("/")[3]
    digest = tool["provenance"]["sha256"]
    body = tool["manifest_content"]
    card = {k:v for k,v in tool.items() if k not in ("manifest_content","extra_files","script_review")}
    card["security_tier"] = tool_tier(tool)
    if review := notice(tool["repo_url"], digest):
        card["script_review"] = review
    author = json.loads(body)["author"]["name"] if tool["format_type"] == "agent_plugin_v1" else None
    return dict(card, slug=slug, publisher=repo, author=author,
                      security_status="PASS", version_digest=digest)


def build():
    revoked = revoked_versions()
    tools, cards, seen, hashes = [], [], set(), []
    counts = Counter()
    for repo in SOURCES:
        for tool in collect(repo):
            if not tool:
                counts["excluded"] += 1
                continue
            body = tool["manifest_content"]
            combined = body + "".join(f"\n--- FILE: {k} ---\n{v}" for k,v in sorted(tool["extra_files"].items()))
            if not safe(combined):
                counts["excluded"] += 1
                continue
            digest = hashlib.sha256(combined.encode()).hexdigest()
            slug = tool["repo_url"].split("/")[-1]
            if not reviewed_package(tool["repo_url"], digest):
                counts["excluded"] += 1
                continue
            keys = {slug, tool["name"].lower(), digest, hashlib.sha256(body.encode()).hexdigest()}
            fingerprint = compute_simhash(body)
            if digest in revoked or keys & seen or any(hamming_distance(fingerprint, h) <= 6 for h in hashes):
                counts["duplicate"] += 1
                continue
            rid, oid, official = PINS[repo]
            tool["provenance"] = dict(repository_id=rid, owner_id=oid, official=official,
                                      url=tool["repo_url"], sha256=digest)
            if tool["format_type"] != "skill_md":
                main = "plugin.json" if tool["format_type"] == "agent_plugin_v1" else "mcp.json"
                try:
                    validate(dict(tool, version_digest=digest, files={**tool["extra_files"], main:body}))
                except PermissionError:
                    counts["excluded"] += 1
                    continue
            seen.update(keys)
            hashes.append(fingerprint)
            tools.append(tool)
            counts[tool["format_type"]] += 1
            cards.append(card_for(tool))
    print(counts)
    if len(tools) != len(PACKAGES) or {t["repo_url"] for t in tools} != set(PACKAGES):
        raise ValueError(f"Missing reviewed packages: {set(PACKAGES) - {t['repo_url'] for t in tools}}")
    if not all(counts[k] for k in required_formats(revoked)):
        raise ValueError("Incomplete catalog")
    data = json.dumps(tools, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    directory = ROOT / "candidates"
    directory.mkdir(exist_ok=True)
    (directory/"upstream.json").write_bytes(data.encode())
    (directory/"cards.json").write_bytes((json.dumps(cards, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode())


if __name__ == "__main__":
    build()
