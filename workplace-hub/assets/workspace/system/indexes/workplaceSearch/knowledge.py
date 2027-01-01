"""Read-only Markdown registry shared by the local index builder and care checks."""
from collections import namedtuple
from datetime import date
import posixpath
import re
from urllib.parse import unquote

MAIN = "knowledgeBase/README.md"
LESSONS = "knowledgeBase/lessonsLearned/README.md"
RULES = "operations/aiRules/README.md"
TRACKING = "knowledgeBase/checklists/README.md"
INDEXES = (MAIN, LESSONS, RULES, TRACKING)
OPTIONAL = (RULES, TRACKING)
HEADER = ["编号","记录","类型","状态","关键词","下次检查","依据摘要"]
ID = re.compile(r"(KB|AI|PLC|ELE|HMI|ROB|WF|COM|VIS|MOT|WLD|SEL)-\d{3,}")
LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\n]+)\)")
Entry = namedtuple("Entry","index line code title path kind state tags check evidence")
METHOD = {"有效","待审核","已废弃","已复测"}
ISSUE = {"待核对","待复测","已修正","已复测","持续检查","已废弃"}
KINDS = {"已确认错误","预防检查","资料冲突","待查现象"}


def target(key,url):
    # Only classify relative paths. Callers read files already present in the
    # inventory, never an arbitrary URL or an external path from Markdown.
    url=unquote(url.split("#")[0].split("?")[0]).replace("\\","/")
    path=posixpath.normpath(posixpath.join(posixpath.dirname(key),url))
    if not url or ":" in path or path.startswith(("/", "../")) or path in (".",".."):
        return ""
    return path


def parse(key,text,issue):
    seen=False
    active=False
    for n,line in enumerate(text.splitlines(),1):
        line=line.strip()
        if not line.startswith("|"):
            active=False
            continue
        cols=[x.strip() for x in line.strip("|").split("|")]
        if cols==HEADER:
            seen=active=True
            continue
        if not active or all(re.fullmatch(r":?-{3,}:?",v) for v in cols):
            continue
        where=f"{key} 第 {n} 行"
        if len(cols)!=7 or not all(cols):
            issue("登记字段不全",where,"按七列格式补齐，单元格内不要使用竖线。")
            continue
        code,link,kind,state,tags,check,evidence=cols
        m=LINK.fullmatch(link)
        path=target(key,m[2]) if m else ""
        if not path or not path.endswith(".md"):
            issue("登记链接异常",where,"使用本地 Markdown 正文链接。")
            continue
        if (not ID.fullmatch(code) or not code.split("-")[1].strip("0") or
                (key==RULES and not code.startswith("AI-")) or
                (key==MAIN and (code.startswith("AI-") or kind!="方法")) or
                (key==LESSONS and code.startswith("KB-"))):
            issue("编号格式错误",where,"检查类别、序号和登记位置。")
            continue
        group = section(key,code)
        if ((group=="method" and state not in METHOD) or
                (group!="method" and (state not in ISSUE or kind not in KINDS))):
            issue("类型或状态异常",where,"核对登记类型和状态。")
            continue
        if not allowed(group,path):
            issue("登记范围异常",where,"核对分类与本地原文所在目录。")
            continue
        yield Entry(key,n,code,m[1],path,kind,state,tags,check,evidence)


def section(key,code):
    if key==TRACKING:
        return "tracking"
    if key==RULES or code.startswith("AI-"):
        return "rules"
    return "method" if key==MAIN else "lesson"


def allowed(group,path):
    if group=="rules":
        return path.startswith(("operations/aiRules/","knowledgeBase/"))
    return path.startswith(("knowledgeBase/","projects/industrial-automation/","shared/programLibrary/"))
