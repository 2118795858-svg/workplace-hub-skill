"""Local read-only checks. Output is limited to this tool's private report directory."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import importlib.util
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from urllib.parse import unquote
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / ".reports"
IA = "projects/industrial-automation"
TEMPLATE = "shared/templates/industrialAutomation/layout.txt"
INDEX = "system/indexes/workplaceSearch"
DEVICE = "system/indexes/deviceSearch"
TIA = "system/tiaManager"
VAULT = "system/projectVersions"
QUIET = ()
SKIP = {".git",".svn",".vs",".venv","node_modules","__pycache__",".pytest_cache",
        ".cache",".ssh",".aws",".codex",".idea","$recycle.bin","system volume information"}
COMMANDS = {
    "设备索引":(DEVICE+"/buildDeviceIndex.py",),
    "博图对照":(TIA+"/catalog.py",),
    "统一索引":(INDEX+"/search.py","--build")
}
AP = re.compile(r"\.ap\d+(?:_\d+)?$",re.I)
ZAP = re.compile(r"\.zap\d+(?:_\d+)?$",re.I)
KEY = re.compile(r"[a-z][a-zA-Z0-9]*$")
LEVELS = ["风险","待核对","提示"]
GB = 1024**3


def linked(st):
    return bool(getattr(st,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT) or stat.S_ISLNK(st.st_mode)


def rel_ok(key):
    return isinstance(key,str) and "\\" not in key and all(x not in {"",".",".."} and not os.path.isreserved(x)
                                                             for x in key.split("/"))


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def search_entry(key):
    lower=key.casefold()
    name=lower.rsplit("/",1)[-1]
    if lower.startswith(QUIET) or name.startswith(("~$",".env",".~")):
        return False
    if name in {"desktop.ini","thumbs.db",".ds_store"} or name.endswith((".tmp",".lck",".pyc",".key",".pfx",".pem")):
        return False
    if lower.startswith(DEVICE.lower()+"/") and name in {"catalog.js","devices.sqlite"}:
        return False
    if lower.startswith(INDEX.lower()+"/") and (name.startswith("workplace.sqlite") or ".stage" in name):
        return False
    return True


def device_entry(key):
    return not key.split("/")[-1].startswith("~$") and (
        key.startswith("shared/devices/") and key!="shared/devices/README.md" or
        key.startswith("shared/electrical-design/eplan/parts/") and key.lower().endswith(".edz"))


def label(item):
    return item["area"]+"|"+item["title"]+"|"+item["path"]


class Audit:
    def __init__(self,root=ROOT,deep=False,notify=lambda msg:None):
        self.root=Path(root).absolute()
        self.deep=deep
        self.notify=notify
        self.files={}
        self.dirs=set()
        self.links=set()
        self.denied=set()
        self.findings=[]
        self.metrics={}
        self.steps=[]
        self.fix=set()
        self.hashes={}
        self.seen=set()

    def flag(self,level,title,path,action,detail=""):
        item=dict(level=level,area=self.area,title=title,path=path,action=action,detail=str(detail))
        if label(item) not in self.seen:
            self.seen.add(label(item))
            self.findings.append(item)

    def read(self,key):
        if not rel_ok(key) or key not in self.files:
            raise ValueError("文件缺失或不在检查范围 "+str(key))
        return (self.root/key).read_text("utf-8-sig")

    def json(self,key):
        return json.loads(self.read(key))

    def digest(self,key):
        if not rel_ok(key) or key not in self.files:
            raise ValueError("校验文件不可用 "+str(key))
        if key not in self.hashes:
            p=self.root/key
            digest=sha(p)
            st=p.stat()
            if (st.st_size,st.st_mtime_ns)!=self.files[key]:
                raise OSError("校验期间有写入，请稍后复查 "+key)
            self.hashes[key]=digest
        return self.hashes[key]

    def restricted(self,path):
        return any(path==d or path.startswith(d+"/") for d in self.denied)

    def inventory(self):
        free=shutil.disk_usage(self.root).free
        self.metrics["可用空间"]=f"{free/GB:.1f} GiB"
        if free<10*GB:
            self.flag("风险" if free<2*GB else "待核对","工作盘余量偏低","",
                      "先核对磁盘空间和项目快照大小，再安排完整归档。",self.metrics["可用空间"])
        pending=[("",self.root)]
        while pending:
            prefix,folder=pending.pop()
            try:
                with os.scandir(folder) as scan:
                    for e in scan:
                        key=prefix+e.name
                        name=e.name.casefold()
                        if name in SKIP or key.lower().startswith(QUIET) or (key.lower()+"/") in QUIET:
                            continue
                        try:
                            st=e.stat(follow_symlinks=False)
                            if linked(st):
                                self.links.add(key)
                                if os.path.isjunction(e.path):
                                    try:
                                        target=os.readlink(e.path).removeprefix("\\\\?\\")
                                        if os.path.isabs(target) and Path(target).is_relative_to(self.root) and not Path(target).exists():
                                            self.flag("待核对","旧路径联接目标不可用",key,"核实当前目标及访问权限，保留联接。",target)
                                    except OSError:
                                        self.flag("提示","联接未能读取",key,"按实际工程目录定位，勿重复迁移。")
                            elif stat.S_ISDIR(st.st_mode):
                                if name.startswith(".") and name!=".agents":
                                    continue
                                self.dirs.add(key)
                                pending.append((key+"/",Path(e.path)))
                            elif stat.S_ISREG(st.st_mode):
                                self.files[key]=(st.st_size,st.st_mtime_ns)
                        except OSError as exc:
                            self.denied.add(key)
                            self.flag("待核对","条目读取失败",key,"检查权限或文件是否正在移动。",exc)
            except OSError as exc:
                self.denied.add(prefix.rstrip("/"))
                self.flag("待核对","目录无法完整读取",prefix.rstrip("/"),
                          "归档前核实权限。此处未核验，不能据此判断内部文件缺失。",exc)
        self.metrics["文件盘点"]=len(self.files)
        self.metrics["跳过联接"]=len(self.links)
        self.metrics["受限路径"]=len(self.denied)
        return f"{len(self.files):,} 个文件，跳过 {len(self.links)} 个联接，不读取实时中转消息"

    def projects(self):
        layout=self.read(TEMPLATE).splitlines()
        if len(set(layout))!=len(layout) or len(layout)<28 or not all(rel_ok(x) for x in layout):
            raise ValueError("目录模板不完整或重复")
        projects=sorted(d for d in self.dirs if d.startswith(IA+"/") and d.count("/")==2 and d!=IA+"/shared")
        if IA not in self.dirs:
            self.flag("风险","工控项目未发现",IA,"核对工作盘及工控目录，请勿在异常状态下重建索引。")
        self.metrics["工控项目"]=len(projects)
        good=0
        for project in projects:
            if not KEY.fullmatch(project.rsplit("/",1)[1]):
                self.flag("提示","项目名不符合小驼峰约定",project,"先确认项目归属及外部路径依赖，勿直接改名。")
            missing=[x for x in layout if project+"/"+x not in self.dirs and not self.restricted(project+"/"+x)]
            if missing:
                self.flag("待核对","缺少模板目录",project,"与项目负责人核对预留目录，不自动创建。","、".join(missing))
            else:
                good+=1
            if project+"/README.md" not in self.files:
                self.flag("待核对","项目入口缺失",project,"检查项目 README 是否已移动。")
        for key in self.files:
            parts=key.split("/")
            if not key.startswith(IA+"/") or len(parts)<4 or parts[2]=="shared":
                continue
            if (len(parts)==4 or len(parts)==6 and parts[3:5]==["automation","plc"]) and parts[-1] not in {
                    "README.md","AGENTS.md","desktop.ini","Thumbs.db",".gitignore"} and not parts[-1].startswith("~$"):
                self.flag("提示","根目录资料待确认",key,"先查项目说明，软件要求固定位置的文件留在原处。")
        self.metrics["目录符合模板"]=good
        return f"{good}/{len(projects)} 个项目符合 {len(layout)} 个模板目录要求"

    def knowledge(self):
        source=INDEX+"/knowledge.py"
        if source not in self.files:
            raise ValueError("缺少登记检查工具")
        spec=importlib.util.spec_from_file_location("knowledgeRegistry",HERE.parents[1]/"indexes/workplaceSearch/knowledge.py")
        reg=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reg)
        def warn(title,key,tip):
            self.flag("待核对",title,key,tip)
        ids=set()
        groups=Counter()
        pending=0
        for key in reg.INDEXES:
            if key not in self.files:
                if key not in reg.OPTIONAL:
                    warn("缺少索引",key,"请核对文件位置。")
                continue
            for row in reg.parse(key,self.read(key),warn):
                if row.code in ids:
                    warn("编号重复",key+" "+row.code,"跨索引使用唯一编号。")
                ids.add(row.code)
                if row.path not in self.files:
                    warn("登记原文缺失",row.path,"核对登记表相对链接和文件位置。")
                groups[reg.section(key,row.code)]+=1
                pending+=row.state in ("待核对","待复测","待审核")
        return ("技术方法 %d，问题与检查 %d，AI 规范 %d，历史入口 %d，待核实 %d。仅统计已登记条目。" %
                (groups["method"],groups["lesson"],groups["rules"],groups["tracking"],pending))

    def documentation(self):
        count=0
        index=defaultdict(list)
        for k in self.files:
            index[k.rsplit("/",1)[-1].lower()].append(k)
        for key in sorted(self.files):
            if not key.lower().endswith(".md"):
                continue
            if key not in {"README.md","AGENTS.md"} and not key.startswith((
                    "knowledgeBase/","operations/aiRules/",IA+"/","shared/programLibrary/","shared/devices/README.md",
                    "system/skillRegistry/","system/indexes/","system/tiaManager/","system/projectManager/",
                    "system/maintenance/workspaceCare/")):
                continue
            if "/.agents/" in key or self.files[key][0]>2_000_000:
                continue
            try:
                text=self.read(key)
            except (OSError,UnicodeError) as exc:
                self.flag("提示","文档未读取",key,"核实文件编码或占用状态。",exc)
                continue
            text=re.sub(r"(?ms)^ *(\x60{3}|~{3}).*?^ *\1[^\n]*","",text)
            text=re.sub(r"\x60[^\n\x60]*\x60","",text)
            for m in re.finditer(r"\[([^\[\]\n]*)\]\((<[^>\n]+>|(?:[^()\n]|\([^()\n]*\))+)\)",text):
                ref=m[2].strip().strip("<>").split("#")[0].split("?")[0]
                # PLC array references are often followed by a parenthesized signal description.
                if re.fullmatch(r"[\d.]*",m[1]) and not re.search(r"(\.\w+$|/$|^\.\.?/)",ref):
                    continue
                ref=unquote(ref).replace("\\","/")
                if not ref or ref.startswith("/") or re.match(r"^[\w+.-]+:",ref):
                    continue
                path=Path(os.path.abspath((self.root/key).parent/ref))
                if not path.is_relative_to(self.root) or path==self.root:
                    continue
                rel=path.relative_to(self.root).as_posix()
                if not rel_ok(rel) or self.restricted(rel):
                    continue
                count+=1
                if rel in self.files or rel in self.dirs or rel in self.links:
                    continue
                try:
                    if path.exists():
                        continue
                except OSError:
                    continue
                options=index[path.name.lower()]
                tip="核对原链接与实际位置。"
                if key.startswith(("knowledgeBase/","operations/aiRules/")):
                    tip="知识库仅报告，不修改。"
                if options:
                    tip+=" 可核对 "+ "、".join(options[:2])
                self.flag("待核对","本地链接失效",key+" → "+rel,tip)
        self.metrics["文档链接"]=count
        return f"{count:,} 条工作区本地链接，仅验证文件或目录"

    def index(self,name,dbpath,device=False):
        if dbpath not in self.files:
            self.flag("风险","缺少索引",dbpath,"使用索引维护重建。")
            self.fix.add(name)
            return "未发现数据库"
        db=sqlite3.connect((self.root/dbpath).as_uri()+"?mode=ro&immutable=1",uri=True)
        try:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            result=db.execute("PRAGMA quick_check").fetchone()
            if not result or result[0]!="ok":
                raise ValueError("SQLite 自检异常")
            prefix="shared/" if device else ""
            saved={prefix+p:(b,t) for p,b,t in db.execute("SELECT path,bytes,mtime FROM files")
                   if not p.lower().startswith(QUIET)}
            if not saved and not device:
                raise ValueError("索引为空")
        finally:
            db.close()
        filter_key=device_entry if device else search_entry
        actual={k:(v[0],v[1]//10**9) for k,v in self.files.items() if filter_key(k)}
        missing=sorted(actual.keys()-saved.keys())
        obsolete=sorted(k for k in saved.keys()-actual.keys() if not self.restricted(k))
        changed=sorted(k for k in actual.keys()&saved.keys() if actual[k]!=saved[k])
        if missing or obsolete or changed:
            self.fix.add(name)
            diff=[]
            for title,items in [("未收录",missing),("旧路径",obsolete),("有变化",changed)]:
                if items:
                    diff.append(f"{title} {len(items)} 项\n"+"\n".join(items[:10]))
            self.flag("待核对","索引与磁盘有差异",dbpath,"检查变更后点“更新索引”。各类显示前 10 项。","\n".join(diff))
        if device and DEVICE+"/catalog.js" not in self.files:
            self.fix.add(name)
            self.flag("待核对","设备网页数据缺失",DEVICE+"/catalog.js","可手动更新索引。")
        self.metrics[name]=len(saved)
        return f"SQLite 自检通过，比较 {len(saved):,} 项，差异 {len(missing)+len(obsolete)+len(changed)} 项"

    def pairs(self):
        pairs=0
        dirs={d.casefold() for d in self.dirs}
        files={p.casefold() for p in self.files}
        for key in self.files:
            if not key.startswith("projects/"):
                continue
            if key.lower().endswith(".elk"):
                pairs+=1
                if key[:-4].casefold()+".edb" not in dirs:
                    self.flag("风险","未找到同名 EDB 目录",key,"先确认 EPLAN 工程配套关系，再做归档或迁移。")
            elif AP.search(key):
                pairs+=1
                if key.rsplit("/",1)[0].lower()+"/system/pedata.plf" not in files:
                    self.flag("待核对","未发现同目录工程数据",key,"核对版本和 System/PEData.plf，勿单独移动 AP。")
        self.metrics["原生工程入口"]=pairs
        return f"核对 {pairs} 个 EPLAN 和博图原生入口的配套路径"

    def tia(self):
        key=TIA+"/projectMap.json"
        doc=self.json(key)
        source={row["source"] for row in doc["inputs"]}
        latest={}
        for p in sorted(self.files):
            if p.startswith(TIA+"/incoming/vm_") and p.endswith(".json"):
                record=self.json(p)
                latest[record["computer"].casefold()]=p.split("/")[-1]
        stale=set(latest.values())!=source
        if any(t[1]>self.files[key][1] for k,t in self.files.items() if k.startswith(TIA+"/assignments/")):
            stale=True
        known=set()
        for row in doc["rows"]:
            path=row["path"]
            known.add(path)
            if self.restricted(path):
                continue
            if path not in self.files:
                stale=True
                self.flag("待核对","对照页文件已移动或缺失",path,"核实原件位置后更新博图对照。")
                continue
            if self.files[path][1]>self.files[key][1]:
                stale=True
        if any(k not in known and (AP.search(k) or ZAP.search(k)) for k in self.files if k.startswith("projects/")):
            stale=True
        if stale:
            self.flag("待核对","博图对照可能过期",key,"核对新盘点或变更后，手动运行 tiaManager.cmd。")
        pending=[v["path"] for v in doc["vm"] if not v["project"] or "冲突" in v["status"]]
        pending.extend(r["path"] for r in doc["rows"] if r["key"]=="intake" and not r.get("assigned"))
        if pending:
            self.flag("提示","工程归属待确认",key,"在博图对照页查看待确认记录，不依据同名自动认领。","\n".join(pending[:15]))
        for x in doc["inputs"]:
            if x.get("errors"):
                self.flag("提示","虚拟机盘点范围受限",x["source"],"沿用原清单的读取限制，未主动连接虚拟机。",f"盘点时有 {x['errors']} 个目录未完整读取")
        self.metrics["虚拟机记录"]=len(doc["vm"])
        self.metrics["本机博图记录"]=len(doc["rows"])
        return f"本机 {len(doc['rows'])} 条，虚拟机 {len(doc['vm'])} 条，仅对照已有清单"

    def archives(self):
        doc=self.json(TIA+"/projectMap.json")
        known={r["path"]:r for r in doc["rows"]}
        count=0
        duplicates=defaultdict(list)
        for key in sorted(self.files):
            if not (key.startswith("projects/") and ZAP.search(key)):
                continue
            count+=1
            row=known.get(key)
            if not self.deep:
                continue
            self.notify("校验归档  "+key.rsplit("/",1)[-1])
            try:
                value=self.digest(key)
                duplicates[value].append(key)
                if row and value!=row["package"]:
                    self.flag("风险","ZAP 校验值与对照记录不同",key,"先核实来源和变更，不要覆盖原件或重新生成基准。")
                if row and row["report"]:
                    data=self.json(row["report"])
                    expected=data.get("sha256") or data.get("archive",{}).get("sha256")
                    if value!=expected:
                        self.flag("风险","与原编译报告校验值不一致",key,"单独核对归档与报告，禁止直接替代工作工程。",row["report"])
                with zipfile.ZipFile(self.root/key) as z:
                    if sum(i.file_size for i in z.infolist())>4*GB:
                        self.flag("提示","大包仅校验哈希",key,"解压后超过 4 GiB，未执行逐项 CRC 检查。")
                    elif z.testzip() is not None or not any(AP.search(n) for n in z.namelist()):
                        self.flag("风险","ZAP 内容检查异常",key,"核实 AP 入口和压缩包完整性。")
            except Exception as e:
                self.flag("风险","归档无法完成校验",key,"先检查文件是否正在写入，再独立验证。",e)
        for names in duplicates.values():
            if len(names)>1:
                self.flag("提示","多个归档内容相同",names[0],"可能是有意保留的备份，不自动删除。","\n".join(names[1:]))
        self.metrics["ZAP 归档"]=count
        return f"{count} 份 ZAP，"+("执行 SHA-256 和包内 CRC 检查" if self.deep else "日常模式仅计数，内容校验请选深度检查")

    def versions(self):
        count=enabled=0
        for d in sorted(self.dirs):
            if not d.startswith(VAULT+"/"):
                continue
            bits=d.split("/")
            if len(bits)==3 and d+"/auto.json" in self.files:
                enabled+=int(self.json(d+"/auto.json").get("enabled") is True)
            if len(bits)!=4 or not re.fullmatch(r"v\d+_\d+",bits[-1]):
                continue
            count+=1
            try:
                if self.digest(d+"/manifest.json")!=self.read(d+"/manifest.sha256").strip():
                    raise ValueError("清单校验值不一致")
                m=self.json(d+"/manifest.json")
                if m["key"]!=bits[-2] or m["version"]!=bits[-1] or m["schema"]!=1:
                    raise ValueError("清单归属或版本异常")
                name=m["package"]
                if not rel_ok(name) or "/" in name or not name.endswith(".zip"):
                    raise ValueError("清单中的文件名无效")
                package=d+"/"+name
                if package not in self.files or m.get("packageBytes")!=self.files[package][0]:
                    raise ValueError("快照缺失或长度不符")
                if self.deep and self.digest(package)!=m["packageSha256"]:
                    raise ValueError("快照 SHA-256 不一致")
                if not self.deep and m.get("packageTime")!=self.files[package][1]:
                    self.flag("待核对","快照时间已变化",package,"请执行深度检查以核对哈希。")
                if m["parent"] and f"{VAULT}/{bits[-2]}/{m['parent']}" not in self.dirs:
                    self.flag("待核对","找不到上一版快照",d,"确认是否已移到外部存储。")
            except Exception as e:
                self.flag("风险","快照记录异常",d,"暂停使用此快照，核查原件和独立备份。",e)
        self.metrics["项目快照"]=count
        return f"{count} 个项目快照，{enabled} 个项目配置了自动归档。未触发归档或恢复。"

    def tools(self):
        required=["README.md","AGENTS.md","workplaceSearch.cmd","projectManager.cmd","tiaManager.cmd",
                  "scanVm.cmd","shared/deviceSearch.html","shared/refreshDeviceIndex.cmd",
                  INDEX+"/desktop.py",INDEX+"/search.py",DEVICE+"/buildDeviceIndex.py",
                  "system/projectManager/desktop.py","system/projectManager/manager.py",
                  TIA+"/catalog.py",TIA+"/scanVm.cs",TIA+"/view.html","tiaManager.html",
                  "system/skillRegistry/README.md","shared/programLibrary/README.md",
                  TEMPLATE,"shared/templates/industrialAutomation/projectReadme.md"]
        for p in required:
            if p not in self.files or self.files[p][0]==0:
                self.flag("风险","工作区入口缺失或为空",p,"核查工具原件或部署路径，请勿用空文件替代。")
        return f"检查 {len(required)} 个入口的存在性及文件长度，未启动工程软件"

    def run(self):
        start=time.monotonic()
        checks=[("盘点与磁盘",self.inventory),("工具入口",self.tools),("项目规范",self.projects),
                ("文档链接",self.documentation),("知识库健康",self.knowledge),("工程配套",self.pairs),
                ("博图对照",self.tia),("原生归档",self.archives),("项目快照",self.versions),
                ("设备索引",lambda:self.index("设备索引",DEVICE+"/devices.sqlite",True)),
                ("统一索引",lambda:self.index("统一索引",INDEX+"/workplace.sqlite"))]
        for area,check in checks:
            self.area=area
            self.notify("正在检查  "+area)
            before=len(self.findings)
            try:
                info=check()
            except Exception as exc:
                info="本项未能完成"
                self.flag("风险","检查未完成",area,"核对原件、权限或数据库状态。",exc)
                if area in ("设备索引","统一索引"):
                    self.fix.add(area)
            problems=self.findings[before:]
            self.steps.append(dict(area=area,summary=info,issues=len(problems)))
        self.findings.sort(key=lambda r:(LEVELS.index(r["level"]),label(r)))
        return dict(time=datetime.now().astimezone().isoformat(timespec="seconds"),deep=self.deep,
                    seconds=round(time.monotonic()-start,1),metrics=self.metrics,steps=self.steps,
                    findings=self.findings,counts=dict(Counter(r["level"] for r in self.findings)),
                    fixes=sorted(self.fix),schema=1)


def atomic(path,text):
    if path.is_symlink() or (path.exists() and (not path.is_file() or linked(path.lstat()))):
        raise ValueError("报告目标不是普通文件")
    with tempfile.NamedTemporaryFile(dir=path.parent,mode="w",encoding="utf-8",delete=False) as f:
        f.write(text)
    Path(f.name).replace(path)


def publish(result,out=OUT):
    out.mkdir(exist_ok=True)
    if linked(out.lstat()):
        raise ValueError("报告目录不能是联接")
    path=out/"latest.json"
    prev={}
    if path.exists():
        if linked(path.lstat()):
            raise ValueError("报告文件不能是联接")
        try:
            prev=json.loads(path.read_text(encoding="utf8"))
            if not isinstance(prev,dict) or prev.get("schema")!=1:
                raise ValueError("无效的历史报告")
        except (ValueError,UnicodeError):
            atomic(out/("badReport"+str(time.time_ns())+".txt"),path.read_text(encoding="utf8",errors="replace"))
            prev={}
    mode="deep" if result["deep"] else "daily"
    baselines=prev.get("baselines",{})
    prior=baselines.get(mode)
    current=sorted(label(x) for x in result["findings"])
    result["new"]=sorted(set(current)-set(prior)) if prior is not None else []
    result["gone"]=sorted(set(prior)-set(current)) if prior is not None else []
    result["first"]=prior is None
    baselines[mode]=current
    result["baselines"]=baselines
    result["history"]=([dict(time=result["time"],mode=mode,counts=result["counts"],
                            seconds=result["seconds"])]+prev.get("history",[]))[:30]
    if result["deep"]:
        result["lastDeep"]=dict(time=result["time"],findings=[r for r in result["findings"] if r["area"] in ("原生归档","项目快照")])
    else:
        result["lastDeep"]=prev.get("lastDeep")
    template=(HERE/"report.html").read_text(encoding="utf8")
    payload=json.dumps(result,ensure_ascii=False,indent=2)
    safe=payload.replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    atomic(out/"latest.html",template.replace("/*REPORT*/null",safe))
    atomic(path,payload)
    return result


def maintain(result,notify,root=ROOT):
    # Explicit action only. Keep independent of live TIA, project archives and engineering software.
    if not result["fixes"]:
        return
    if any(r["level"]=="风险" and r["area"] not in ("设备索引","统一索引") for r in result["findings"]):
        raise ValueError("请先核对报告中的风险项，未启动索引更新。")
    if result["metrics"].get("受限路径",0) or any(r["area"]=="盘点与磁盘" for r in result["findings"]):
        raise ValueError("盘点有新的访问限制或磁盘提醒，请先核实工作区范围。")
    jobs=(["设备索引"] if "设备索引" in result["fixes"] else [])+["统一索引"]
    for name in jobs:
        script,*args=COMMANDS[name]
        path=root
        for part in script.split("/"):
            path=path/part
            if linked(path.lstat()):
                raise ValueError("索引程序路径有联接")
        notify("手动维护  "+name)
        proc=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(path),*args],
                            capture_output=True,encoding="utf8",errors="replace",cwd=root,
                            stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode:
            raise RuntimeError(name+"更新失败\n"+(proc.stderr or proc.stdout)[-900:])


def execute(deep=False,notify=lambda s:None):
    return publish(Audit(deep=deep,notify=notify).run())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Workplace 本地巡检")
    parser.add_argument("--deep",action="store_true")
    args=parser.parse_args()
    result=execute(args.deep,print)
    print(result["metrics"],result["counts"])
    print(OUT/"latest.html")
    if result["counts"].get("风险"):
        sys.exit(1)
