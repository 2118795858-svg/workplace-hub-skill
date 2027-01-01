"""Local Workplace catalog. Run with Python 3.13, -I -B. Never writes to indexed files."""
import argparse
import collections
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DB = HERE / "workplace.sqlite"
DEVICE = HERE.parent / "deviceSearch"
SCHEMA = 1
GROUPS = ("项目资料", "设备资料", "工程知识", "程序库", "Skill 与工具", "软件与模板", "其他资料", "AI 工作规范")
IGNORE = {".git", ".svn", ".vs", ".venv", "node_modules", "__pycache__", ".pytest_cache",
          ".cache", ".ssh", ".aws", ".codex", ".idea", "$recycle.bin", "system volume information"}
NOISE = {"desktop.ini", "thumbs.db", ".ds_store", "catalog.js", "devices.sqlite"}
TOPICS = {
    "bom": "BOM 物料清单 采购 设备清单", "ioandnetwork": "IO 点表 信号 网络",
    "plc": "PLC 博图 博途 TIA 控制器", "hmi": "HMI 触摸屏 人机界面 WinCC",
    "robot": "机器人 机械手", "robots": "机器人 机械手", "eplan": "电气图 电路图 原理图 图纸",
    "electrical": "电气", "drawings": "图纸", "backups": "备份 归档", "archive": "历史 归档",
    "commissioning": "调试", "requirements": "需求", "mechanical": "机械", "operationsop": "操作手册",
    "lessonslearned": "历史错误 纠错 经验", "troubleshooting": "故障排查 调试",
    "electrical-selection": "电气选型 知识库",
    "programlibrary": "复用 模块 程序库", "templates": "模板", "operations": "会议记录",
    "skillregistry": "Skill 技能 工具",
    "drawio": "流程图", "circuits": "原理图 电路图",
}
CODE = {"scl", "awl", "s7dcl", "s7res", "ls", "src", "dat", "tp", "db", "krl", "lad", "udt"}
SIMPLE = {"md", "scl", "awl", "s7dcl", "ls", "src", "udt", "lad", "csv", "txt", "py"}
DOCS = {"pdf", "docx", "doc", "xls", "xlsx", "xlsm", "ppt", "pptx", "chm", "md", "csv", "txt"}
PACKS = {"zip", "rar", "7z", "iso", "tar", "gz", "wim"}
DESIGN = {"dwg", "dxf", "elk", "zw1", "ema", "ems", "edz", "step", "stp", "prt", "sldprt", "sldasm"}
PROGRAM = re.compile(r"(?:zap|ap|al|zal|zav)\d+[a-z_0-9]*$")
FIELDS = "path,section,project,kind,ext,title,detail,aux,bytes,mtime,terms,body"
IS_LINK = stat.FILE_ATTRIBUTE_REPARSE_POINT


def norm(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s).casefold())


def linked(st):
    return bool(getattr(st, "st_file_attributes", 0) & IS_LINK) or stat.S_ISLNK(st.st_mode)


def walk(folder, report):
    try:
        with os.scandir(folder) as entries:
            items = sorted(entries, key=lambda x: x.name.casefold())
    except OSError as e:
        report["errors"].append([str(folder.relative_to(ROOT)), str(e)])
        return
    for e in items:
        p = Path(e.path)
        n = e.name.casefold()
        try:
            st = e.stat(follow_symlinks=False)
            if linked(st):
                report["links"] += 1
                continue
            if stat.S_ISDIR(st.st_mode):
                if n in IGNORE or n.startswith(".") and n != ".agents":
                    continue
                yield from walk(p, report)
            elif stat.S_ISREG(st.st_mode):
                if n.startswith(("~$", ".env", ".~")) or n.endswith((".tmp", ".lck", ".pyc", ".key", ".pfx", ".pem")):
                    continue
                if n in {"desktop.ini", "thumbs.db", ".ds_store"} or (p.parent == DEVICE and n in NOISE):
                    continue
                if p.parent == HERE and (n.startswith("workplace.sqlite") or ".stage" in n):
                    continue
                yield p, st
        except OSError as exc:
            report["errors"].append([str(p.relative_to(ROOT)), str(exc)])


def projects():
    names = {}
    for p in (ROOT / "projects/industrial-automation").iterdir():
        if linked(p.lstat()) or not p.is_dir() or p.name == "shared":
            continue
        title = p.name
        try:
            f = p / "README.md"
            if not linked(f.lstat()):
                with f.open(encoding="utf-8-sig") as h:
                    line = h.readline(256).strip()
                    if line.startswith("# "):
                        title = line[2:].strip()
        except (OSError, UnicodeError):
            pass
        names[p.name] = title
    return names


def device_metadata(report):
    # Read the existing taxonomy without invoking its writer. Re-scan identities on each refresh.
    spec = importlib.util.spec_from_file_location("device_rules", DEVICE / "buildDeviceIndex.py")
    rules = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rules)
    import subprocess
    def models(p):
        try:
            proc = subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32/tar.exe"), "-tf", str(p)],
                                  capture_output=True, timeout=8, check=True,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
            ids = []
            for member in proc.stdout.decode("utf8", errors="replace").splitlines():
                if member.endswith(".part.xml"):
                    ids.append(Path(member).name[:-9].split(".", 1)[-1])
                elif member.endswith(".ema"):
                    ids.append(Path(member).stem.removesuffix("_3D").removesuffix("_2D"))
            return " / ".join(dict.fromkeys(ids))[:8192] or p.stem
        except (OSError, subprocess.SubprocessError):
            report["edzFallback"].append(p.relative_to(ROOT).as_posix())
            return p.stem
    rules.part_models = models
    rules.walk = lambda folder: walk(folder, dict(errors=[], links=0))
    meta = {"shared/" + r[0]: r[2:8] for r in rules.catalog()}
    return meta, models


def sheet_words(path):
    # Plain cell text only, never evaluate formulas or load external relationships.
    words = []
    with zipfile.ZipFile(path) as z:
        amount = 0
        for item in z.infolist():
            if not re.fullmatch(r"xl/(sharedStrings|worksheets/sheet\d+)\.xml", item.filename):
                continue
            amount += item.file_size
            if amount > 12_000_000:
                raise ValueError("工作表 XML 超过 12 MB")
            data = z.read(item)
            if b"<!DOCTYPE" in data.upper():
                raise ValueError("DTD")
            for el in ET.fromstring(data).iter():
                if el.tag.endswith("}t") and el.text:
                    words.append(el.text)
                if el.tag.endswith("}c") and el.get("t", "n") == "n":
                    v = el.find("{*}v")
                    if v is not None and v.text and len(v.text) >= 4:
                        words.append(v.text)
    return " ".join(dict.fromkeys(words))


def content(p, parts, ext, st, report):
    if parts[0] not in ("projects", "knowledgebase", "operations") and parts[:2] not in (
            ("shared", "programlibrary"), ("system", "skillregistry"), ("shared", "templates")):
        return "", ""
    if ".agents" in parts or p.name.lower() == "skill.md" or ext not in SIMPLE | {"xlsx"}:
        return "", ""
    if ext == "py" and parts[:2] != ("shared", "programlibrary"):
        return "", ""
    if st.st_size > 2_000_000:
        report["limited"].append(p.relative_to(ROOT).as_posix())
        return "", ""
    try:
        if ext == "xlsx":
            txt = sheet_words(p)
        else:
            data = p.read_bytes()
            if b"\x00" in data:
                return "", ""
            try:
                txt = data.decode("utf-8-sig")
            except UnicodeError:
                txt = data.decode("gb18030")
        if len(txt) > 300000:
            report["limited"].append(p.relative_to(ROOT).as_posix())
        heading = next((s[2:120].strip() for s in txt.splitlines()[:6] if s.startswith("# ")), "") if ext == "md" else ""
        return heading, norm(txt[:300000])
    except (OSError, UnicodeError, ValueError, ET.ParseError, zipfile.BadZipFile, RuntimeError, EOFError) as exc:
        report["textErrors"].append([p.relative_to(ROOT).as_posix(), str(exc)])
        return "", ""


def classify(parts, ext, name):
    top = parts[0]
    if parts[:2] == ("operations","airules"):
        group = GROUPS[7]
    elif parts[:2] == ("shared", "programlibrary"):
        group = GROUPS[3]
    elif ".agents" in parts or name == "skill.md" or top == "system" or name.endswith((".cmd", ".py", ".ps1")) and top != "projects":
        group = GROUPS[4]
    elif top == "knowledgebase" or "electrical-selection" in parts:
        group = GROUPS[2]
    elif top == "projects":
        group = GROUPS[0]
    elif parts[:2] == ("shared", "devices") or ext == "edz":
        group = GROUPS[1]
    elif parts[:2] in (("shared", "software"), ("shared", "templates")):
        group = GROUPS[5]
    else:
        group = GROUPS[6]
    aux = (any(x.endswith(".edb") for x in parts) or
           ext in {"dll", "pdb", "cache", "log", "obj", "lib", "ico", "css", "woff", "ttf", "eox", "eod",
                   "wcfg", "foid", "fsvg", "bootinfo", "rdf", "acx", "svghmi"} or
           (any(x in parts for x in ("assets", "thumbnails", "graphics", "onlineversion", "runtimes", "bin", "obj")) and ext not in DOCS | PACKS) or
           "maintenance" in parts and top == "system" or
           ("audits" in parts and ext not in {"md", "pdf", "xlsx", "csv"}) or
           (parts[:2] == ("shared", "software") and ext not in DOCS | PACKS | {"exe", "msi"}))
    if name == "skill.md": kind = "Skill"
    elif name == "readme.md": kind = "目录说明"
    elif ext == "edz": kind = "EPLAN 部件"
    elif PROGRAM.fullmatch(ext): kind = "博图工程"
    elif ext in DESIGN: kind = "图纸与工程"
    elif "bom" in parts or "bom" in name: kind = "BOM 清单"
    elif "ioandnetwork" in parts or "信号" in name: kind = "I/O 资料"
    elif ext in CODE: kind = "程序源文件"
    elif ext in {"csv", "xlsx", "xls", "xlsm"}: kind = "表格"
    elif ext in DOCS: kind = "文档"
    elif ext in PACKS: kind = "压缩归档"
    elif ext in {"exe", "msi", "py", "cmd", "ps1", "bat"}: kind = "软件与脚本"
    elif ext in {"jpg", "jpeg", "bmp", "png", "mp4", "mov", "avi"}: kind = "图片与视频"
    else: kind = "其他文件"
    return group, kind, aux


def rows(report, progress):
    names = projects()
    report["projects"] = names
    progress("正在核对设备品牌、型号和 EDZ 部件")
    meta, models = device_metadata(report)
    progress("正在扫描项目、设备、程序和文档")
    for i, (p, st) in enumerate(walk(ROOT, report)):
        rel = p.relative_to(ROOT)
        path = rel.as_posix()
        parts = tuple(x.casefold() for x in rel.parts)
        project = names.get(rel.parts[2], "") if len(parts) >= 4 and parts[:2] == ("projects", "industrial-automation") else ""
        name, ext = parts[-1], p.suffix[1:].lower()
        title = detail = alias = body = ""
        if path in meta:
            category, brand, model, kind, title, alias = meta[path]
            group, aux = GROUPS[1], kind == "配套文件"
            detail = " · ".join(x for x in [category, brand, model] if x)
        else:
            group, kind, aux = classify(parts, ext, name)
            title, body = content(p, parts, ext, st, report)
            if ext == "edz":
                detail = models(p)
        if PROGRAM.fullmatch(ext):
            alias += " 西门子 博图 博途 TIA Portal PLC 工程"
            if ext.startswith("z"):
                alias += " 归档 备份"
        if name == "skill.md" and len(parts)>1:
            title = (rel.parts[-3] if parts[-2] == "skill" and len(parts)>2 else rel.parts[-2]) + " · Skill"
        if ext == "elk" or ext == "pdf" and "drawings" in parts:
            alias += " EPLAN 电气图纸"
        if kind == "I/O 资料":
            alias += " IO 点表 输入输出"
        if "bom" in parts or "采购清单" in name:
            alias += " BOM 物料表 设备清单"
        if "fanuc" in name:
            alias += " 发那科 FANUC 机器人"
        if path == "system/indexes/workplaceSearch/README.md":
            title = "工作区搜索中心 · 使用说明"
        topics = " ".join(TOPICS.get(x, "") for x in parts[:-1])
        terms = norm(" ".join([path, section_text(group), project, kind, title, detail, alias, topics]))
        if i and i % 10000 == 0:
            progress(f"已读取 {i:,} 个文件")
        yield path, group, project, kind, ext or "无扩展名", title, detail, int(aux), st.st_size, int(st.st_mtime), terms, body


def section_text(group):
    return group + (" 知识库" if group == GROUPS[2] else "")


def build(progress=lambda msg: None):
    report = dict(errors=[], links=0, edzFallback=[], textErrors=[], limited=[], schema=SCHEMA)
    fd, tmp = tempfile.mkstemp(dir=HERE, suffix=".stage")
    os.close(fd)
    try:
        db = sqlite3.connect(tmp)
        try:
            with db:
                db.execute("""CREATE TABLE files(path TEXT PRIMARY KEY,section TEXT,project TEXT,
                    kind TEXT,ext TEXT,title TEXT,detail TEXT,aux INTEGER,bytes INTEGER,
                    mtime INTEGER,terms TEXT,body TEXT)""")
                db.executemany("INSERT INTO files VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows(report, progress))
                db.execute("CREATE INDEX scope ON files(aux,section,project,ext)")
                report["total"], report["main"], report["contents"] = db.execute(
                    "SELECT count(*),sum(aux=0),sum(body!='') FROM files").fetchone()
                report["updated"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
                db.execute("CREATE TABLE info(report TEXT)")
                db.execute("INSERT INTO info VALUES (?)", (json.dumps(report, ensure_ascii=False),))
                if not report["main"] or db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise RuntimeError("索引自检失败")
        finally:
            db.close()
        os.replace(tmp, DB)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return report


Record = collections.namedtuple("Record", FIELDS + ",name,key,heading")


def load():
    db = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    try:
        report = json.loads(db.execute("SELECT report FROM info").fetchone()[0])
        if report["schema"] != SCHEMA:
            raise ValueError("请更新索引")
        records = []
        for row in db.execute("SELECT " + FIELDS + " FROM files ORDER BY aux,path"):
            name = row[0].rsplit("/", 1)[-1]
            records.append(Record(*row, name, norm(name), norm(row[5])))
        return report, records
    finally:
        db.close()


def search(records, q="", section="", project="", ext="", include=False, order="相关度"):
    q = re.sub(r"^" + re.escape(ROOT.as_posix()) + r"/?", "", q.strip().replace(chr(92),"/"), flags=re.I)
    words = list(dict.fromkeys(w for w in map(norm, re.split(r"[\s*，,]+", q)) if w))
    found = []
    for r in records:
        if r.aux and not include:
            break
        if (section and r.section != section) or (project and project != r.project) or (ext and ext != r.ext):
            continue
        score, source = 0, ""
        for word in words:
            if word == "io" and r.kind == "I/O 资料":
                score += 15
            elif word == "io" and word in r.key and "tion" in r.key:
                score += 1
            elif word in r.key:
                score += 12 if word == r.key else 8
            elif word in r.heading:
                score += 7
            elif word in r.terms:
                score += 4
            elif word in r.body:
                source = "表内" if r.ext == "xlsx" else "正文"
                score += 1
            else:
                break
        else:
            if words and r.name == "README.md" and r.path.count("/") == 3 and r.project:
                score += 2
            if r.kind in ("博图工程", "EPLAN 部件", "Skill") and words:
                score += 1
            if words and (r.kind == "Skill" or r.path == "system/skillRegistry/README.md"):
                score += 4
            if words and r.section == "工程知识" and not source:
                score += 1
            if "bom" in words and r.ext in {"xls", "xlsx", "xlsm"} and ("bom" in r.key or "/bom/" in r.path or "采购清单" in r.name):
                score += 7
            if "bom" in words and "/references/" in r.path and "bom" in r.key:
                score += 3
            if r.ext in {"pdf","elk","dwg","dxf"} and any(word in {"图纸","电气图","原理图","电路图","eplan"} for word in words):
                score += 7
            key = {"最近修改": -r.mtime, "文件名称": r.name.casefold(), "文件大小": -r.bytes}.get(order)
            if key is None:
                key = (r.aux, -score, -r.mtime)
            found.append((key, r, source))
    found.sort(key=lambda t: t[0])
    return [(r, source) for _, r, source in found]


def summary(info):
    return (f"{info['updated']}  |  文件 {info['total']:,}  常用 {info['main']:,}  "
            f"正文或表格 {info['contents']:,}  跳过联接 {info['links']}  "
            f"访问异常 {len(info['errors'])}  正文异常 {len(info['textErrors'])}  "
            f"长度限制 {len(info['limited'])}  EDZ 回退 {len(info['edzFallback'])}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Workplace 本地检索")
    cli.add_argument("keywords", nargs="*")
    cli.add_argument("--build", action="store_true")
    cli.add_argument("--report", action="store_true")
    cli.add_argument("--all", action="store_true", help="包含配套文件")
    cli.add_argument("--project", default="")
    cli.add_argument("--section", choices=GROUPS, default="")
    cli.add_argument("--ext", default="")
    cli.add_argument("--limit", type=int, default=20)
    args = cli.parse_args()
    if args.build:
        print(summary(build(print)))
    else:
        info, data = load()
        if args.report:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            name = info["projects"].get(args.project, args.project)
            hits = search(data, " ".join(args.keywords), args.section, name,
                          args.ext.lstrip(".").lower(), args.all)
            print(len(hits), "条结果")
            for rec, field in hits[:max(args.limit, 0)]:
                print(rec.section, field, ROOT / rec.path)
