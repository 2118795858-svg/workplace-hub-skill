"""Ephemeral local dashboard. No background installation or automatic maintenance."""
from contextlib import closing
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import importlib.util
import json
import os
import re
import secrets
import sqlite3
import stat
import subprocess
import sys
import threading
import time

VERSION = "1.8.0"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
IA = "projects/industrial-automation"
INDEX = "system/indexes/workplaceSearch"
DEVICE = "system/indexes/deviceSearch"
REPORT = "system/maintenance/workspaceCare/.reports/latest"
TOOLS = {
    "manager": "system/projectManager/desktop.py",
    "care": "system/maintenance/workspaceCare/desktop.py",
    "search": INDEX + "/desktop.py",
    "devices": "shared/deviceSearch.html",
    "tia": "tiaManager.html",
    "report": REPORT + ".html",
}
DOCS = {
    "knowledgeGuide":"system/workplaceHub/knowledgeGuide.md",
    "aiRules":"operations/aiRules/README.md","historicalChecks":"knowledgeBase/checklists/README.md",
    "changes":"system/workplaceHub/CHANGELOG.md",
    "devices":"shared/devices/README.md",
    "intro":"README.md", "help":"system/workplaceHub/README.md",
    "rules":"AGENTS.md", "kb":"knowledgeBase/README.md",
    "lessons":"knowledgeBase/lessonsLearned/README.md",
    "selection":IA+"/shared/electrical-selection/README.md",
    "library":"shared/programLibrary/README.md", "template":"shared/programLibrary/moduleTemplate.md",
    "skill":"system/skillRegistry/README.md",
    "vm":"system/tiaManager/README.md",
    "version":"system/projectManager/README.md", "checks":"system/maintenance/workspaceCare/README.md",
    "manual":INDEX+"/README.md", "layout":IA+"/README.md",
}
FOLDERS = {"root":"", "ia":IA, "kb":"knowledgeBase", "library":"shared/programLibrary",
           "skill":"system/skillRegistry", "devices":"shared/devices",
           "parts":"shared/electrical-design/eplan/parts", "intake":"projects/intake",
           "templates":"shared/templates", "software":"shared/software", "meetings":"operations/meeting-notes"}
SUBDIRS = ("","automation/plc","automation/hmi","automation/robot","automation/ioAndNetwork",
           "electrical/eplan","electrical/bom","design","commissioning","deliverables")
STATIC = {"/":("index.html","text/html"), "/ui.css":("ui.css","text/css"),
          "/projectBrief.js":("projectBrief.js","text/javascript"), "/projectBrief.css":("projectBrief.css","text/css"),
          "/knowledgeCenter.js":("knowledgeCenter.js","text/javascript"),
          "/knowledgeCenter.css":("knowledgeCenter.css","text/css"),
          "/inbox.js":("inbox.js","text/javascript"), "/inbox.css":("inbox.css","text/css"),
          "/filing.js":("filing.js","text/javascript"), "/filing.css":("filing.css","text/css"),
          "/personal.js":("personal.js","text/javascript"), "/personal.css":("personal.css","text/css"),
          "/review.js":("review.js","text/javascript"), "/review.css":("review.css","text/css"),
          "/devices.js":("../indexes/deviceSearch/devices.js","text/javascript"),
          "/devices.css":("../indexes/deviceSearch/devices.css","text/css"),
          "/ui.js":("ui.js","text/javascript"), "/arm.svg":("arm.svg","image/svg+xml")}
LOCK = threading.RLock()


def local(rel):
    """Allow only existing ordinary entries below the workspace. Never traverse links."""
    path = ROOT
    if not rel:
        return path
    for part in rel.split("/"):
        if not part or part.startswith("..") or part == "." or "\\" in part or ":" in part or os.path.isreserved(part):
            raise ValueError("无效的工作区路径")
        path /= part
        if path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("跳过目录联接，请从原始项目进入")
    return path


def doc(rel):
    p = local(rel)
    if p.suffix.lower() != ".md" or p.stat().st_size > 1_048_576:
        raise ValueError("仅支持预览 1 MB 内的 Markdown 文档")
    return {"path":rel, "text":p.read_text(encoding="utf-8-sig")}


def module(rel=INDEX+"/search.py",name="wpSearch"):
    spec = importlib.util.spec_from_file_location(name, local(rel))
    search = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(search)
    return search


def protocol_map(records):
    rules=module(DEVICE+"/protocols.py","wpProtocols")
    try:
        with closing(sqlite3.connect(local(DEVICE+"/devices.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
            known={"shared/"+p:tag for p,tag in db.execute("SELECT path,protocol FROM facets WHERE protocol!=''")}
    except (OSError,sqlite3.Error):
        known={}
    result={}
    for r in records:
        label=known.get(r.path,"")
        if r.ext=="eds" and r.path.startswith("projects/"):
            try:
                label=rules.device_labels(local(r.path),"通信文件",r.path,r.title or "")
            except (OSError,ValueError):
                pass
        result[r.path]=rules.labels(r.path,r.title or "",label,r.kind)
    return result


def read_index():
    search = module()
    with closing(sqlite3.connect(local(INDEX+"/workplace.sqlite").as_uri()+"?mode=ro", uri=True)) as db:
        info = json.loads(db.execute("SELECT report FROM info").fetchone()[0])
        if info["schema"] != search.SCHEMA:
            raise ValueError("索引版本不匹配")
        # Keep common files only. Never keep the database open between requests.
        records = []
        for row in db.execute("SELECT "+search.FIELDS+" FROM files WHERE aux=0 ORDER BY path"):
            name = row[0].rsplit("/",1)[-1]
            records.append(search.Record(*row,name,search.norm(name),search.norm(row[5])))
    return search, info, records


def device_catalog(include=False):
    """Use a short-lived read-only connection. Keep support files off the initial page."""
    try:
        with closing(sqlite3.connect(local(DEVICE+"/devices.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
            updated=db.execute("SELECT updated FROM metadata").fetchone()[0]
            total=db.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            rows=db.execute(
                "SELECT path,category,brand,model,kind,title,aliases,bytes,mtime,"
                "family,usage,protocol,language FROM files LEFT JOIN facets USING(path) "
                "WHERE (? OR kind!='配套文件') ORDER BY kind='配套文件',length(path),path",
                (int(include),)).fetchall()
        return dict(updated=updated,total=total,rows=rows)
    except (sqlite3.Error,OSError,TypeError,IndexError) as exc:
        raise ValueError("设备索引缺失或版本不匹配，请运行 shared 下的 refreshDeviceIndex.cmd 再刷新。") from exc


def device_action(op, rel):
    if not isinstance(rel,str) or not rel.startswith(("devices/","electrical-design/eplan/parts/")):
        raise ValueError("请从设备检索结果选择文件")
    with closing(sqlite3.connect(local(DEVICE+"/devices.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
        if not db.execute("SELECT 1 FROM files WHERE path=?",(rel,)).fetchone():
            raise ValueError("设备记录已变化，请刷新后重试")
    p=local("shared/"+rel)
    if not p.is_file():
        raise ValueError("文件不可用，请核对索引")
    if op=="devicePdf":
        if p.suffix.casefold()!=".pdf":
            raise ValueError("仅允许直接打开 PDF")
        os.startfile(str(p))
    else:
        subprocess.Popen([str(Path(os.environ["SystemRoot"])/"explorer.exe"),"/select,",str(p)],cwd=ROOT)
    return {}


def load_json(rel, required, warnings, label):
    try:
        data = json.loads(local(rel).read_text("utf-8-sig"))
        if all(isinstance(data.get(k), t) for k,t in required.items()):
            return data
    except (OSError, ValueError, AttributeError):
        pass
    warnings.append(label+"暂不可用，请核对原工具")
    return {}


def snapshots(key):
    try:
        base="system/projectVersions/"+key
        versions=[]
        for p in local(base).iterdir():
            if re.fullmatch(r"v\d+_\d+",p.name):
                try:
                    item=json.loads(local(base+"/"+p.name+"/manifest.json").read_text("utf-8-sig"))
                    if item["key"] == key and item["version"] == p.name:
                        versions.append(dict(version=p.name,created=str(item.get("created",""))[:19],
                                             note=str(item.get("note",""))[:512]))
                except (KeyError, OSError, ValueError, TypeError):
                    continue
        return sorted(versions,key=lambda v:tuple(map(int,v["version"][1:].split("_"))),reverse=True)
    except (OSError,ValueError):
        return []


def project_category(r):
    parts=r.path.casefold().split("/")
    if parts[:2]==["projects","intake"]:
        return "收件箱",r.kind
    area,topic,sub=(parts[3:-1]+[""]*3)[:3]
    if area=="automation":
        if topic=="plc":
            return "PLC",{"backups":"工程备份","source":"源程序","documentation":"程序文档",
                         "exports":"导出文件","audits":"程序审查"}.get(sub,r.kind)
        return {"hmi":"HMI","robot":"机器人","ioandnetwork":"I/O 与网络",
                "integration":"系统集成","tools":"调试工具"}.get(topic,"自动化"),r.kind
    if area=="electrical":
        return {"eplan":"EPLAN","bom":"BOM 与采购"}.get(topic,"电气图纸"),r.kind
    return {"requirements":"需求与协议","design":"设计方案","mechanical":"机械图纸",
            "references":"参考资料","archive":"历史归档","deliverables":"项目交付",
            "commissioning":"调试验证","":"项目说明"}.get(area,"其他项目资料"),r.kind


class Catalog:
    def __init__(self,personal_dir=None):
        self.data = None
        self.records = []
        self.paths = set()
        self.inspector=module("system/workplaceHub/duplicates.py","wpDuplicates").Inspector(local)
        self.people=module("system/workplaceHub/personal.py","wpPersonal")
        self.personal=self.people.Personal(personal_dir or HERE/".personal")
        self.inbox=self.ai=self.knowledge=None

    def intake(self,args):
        if not self.data:
            self.refresh()
        if self.inbox is None:
            self.inbox=module("system/workplaceHub/inbox.py","wpInbox").Inbox(
                local,module("system/workplaceHub/intakeRules.py","wpIntakeRules"),
                module("system/workplaceHub/duplicates.py","wpIntakeHash"),
                module(DEVICE+"/buildDeviceIndex.py","wpIntakeDevices"),device_catalog,module(),
                "system/tiaManager/projectMap.json",owner=self.personal.path.stem)
        op=args["op"]
        if op.startswith("inboxAi"):
            if self.ai is None:
                self.ai=module("system/workplaceHub/aiReview.py","wpAiReview").Session(self.inbox)
            if op=="inboxAiChat":
                return self.ai.dialogue(self,args)
            return self.ai.handle(args)
        if op=="inboxStamp":
            return str(local("projects/intake").stat().st_mtime_ns)
        if op=="inboxScan":
            if any("博图清单" in x for x in self.data["warnings"]):
                raise ValueError("博图清单不可用，暂时无法确认工程引用。请修复清单后刷新。")
            return self.inbox.start(self.projects,self.data["tia"],self.records)
        if op=="inboxStatus":
            return self.inbox.status()
        if op in ("inboxCopyPlan","inboxCopyConfirm"):
            return self.inbox.transfer_action(args)
        if op=="inboxHistory":
            return self.inbox.history()
        if op in ("inboxRules","inboxRulePreview","inboxRuleConfirm"):
            return self.inbox.manage_rules(args)
        if op=="inboxAdjustPlan":
            return self.inbox.prepare(args,adjust=True)
        if op in ("inboxPlan","inboxUndoPlan"):
            return self.inbox.prepare(args,undo=op=="inboxUndoPlan")
        if op=="inboxConfirm":
            return self.inbox.commit(args)
        raise ValueError("未知收件操作")

    def validate_entry(self,kind,key):
        if kind=="project":
            if key in self.projects and local(IA+"/"+key).is_dir():
                return
        elif kind=="vm":
            if any(r["vm"] and r["path"]==key for r in self.data["tia"]):
                return
        elif kind=="file":
            allowed=key in self.paths or key in DOCS.values()
            if not allowed and key.startswith(("shared/devices/","shared/electrical-design/eplan/parts/")):
                with closing(sqlite3.connect(local(DEVICE+"/devices.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
                    allowed=db.execute("SELECT 1 FROM files WHERE path=?",(key[7:],)).fetchone()
            if not allowed:
                allowed=any(key==IA+"/"+k+"/README.md" for k in self.projects)
            if allowed and local(key).is_file():
                return
        raise ValueError("条目不在当前清单中，请刷新索引或核对路径。")

    def refresh(self):
        self.knowledge=None
        warnings=[]
        report=load_json(REPORT+".json",{"time":str,"counts":dict,"findings":list,"steps":list},warnings,"检查报告")
        tia=load_json("system/tiaManager/projectMap.json",{"time":str,"rows":list,"vm":list,"projects":dict},warnings,"博图清单")
        try:
            self.engine,info,self.records=read_index()
        except (sqlite3.Error,OSError,ImportError,ValueError,KeyError,TypeError,AttributeError, SyntaxError):
            warnings.append("统一索引不可用，请打开搜索中心按 F5 后刷新")
            info, self.records = {}, []
        self._ordered_source=self._ordered=None
        self.paths={r.path for r in self.records}
        self.categories={r.path:project_category(r) for r in self.records if r.section=="项目资料"}
        self.protocols=protocol_map(self.records)
        counts={}
        for labels in self.protocols.values():
            for label in labels:
                counts[label]=counts.get(label,0)+1
        projects={}
        for p in local(IA).iterdir():
            if p.name=="shared" or p.name.startswith(".") or not stat.S_ISDIR(p.lstat().st_mode):
                continue
            if p.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                continue
            key=p.name
            try:
                title=doc(IA+"/"+key+"/README.md")["text"].splitlines()[0].lstrip("# ").strip() or key
            except (OSError,IndexError,ValueError):
                title=key
            versions=snapshots(key)
            projects[key]={"key":key,"name":title,"count":0,"latest":0,"versions":versions,
                           "snapshot":versions[0]["version"] if versions else "","archives":[]}
        for record in self.records:
            if record.path.startswith(IA+"/"):
                key=record.path.split("/")[2]
                if key in projects and record.name.lower()!="readme.md":
                    project=projects[key]
                    project["count"]+=1
                    project["latest"]=max(project["latest"],record.mtime)
                    if re.fullmatch(r"zap\d+(?:_\d+)?|zw1",record.ext.lower()):
                        project["archives"].append(dict(path=record.path,mtime=record.mtime))
        self.projects=projects
        try:
            personal=self.personal.read()
        except (OSError,sqlite3.Error,ValueError,TypeError):
            warnings.append("个人资料暂不可读。请核对目录权限和数据库，原文件已保留。")
            personal=self.people.empty()
            personal["unavailable"]=True
        rows=[]
        for kind in ("rows","vm"):
            for r in tia.get(kind,[]):
                if not isinstance(r,dict) or not isinstance(r.get("path"),str):
                    continue
                key=r.get("key" if kind=="rows" else "project")
                rows.append(dict(vm=kind=="vm",key=key,project=tia["projects"].get(key,"待确认归属"),
                    path=r["path"],name=r.get("name"),note=r.get("note",""),status=r.get("status",""),
                    candidates=[v for v in (r.get("candidates") or []) if isinstance(v,str)],
                    version=r.get("tia",""),modified=r.get("modified",""),
                    reason=r.get("reason","")))
        self.data=dict(version=VERSION,projects=sorted(projects.values(),key=lambda p:(-p["latest"],p["key"])),
            index={k:info.get(k) for k in ("total","main","updated")},
            report={k:report.get(k) for k in ("time","deep","steps","findings","counts","metrics")} if report else None,
            tia=rows,tiaTime=tia.get("time"),warnings=warnings,root=str(ROOT),protocols=counts,personal=personal,
            updated=datetime.now().strftime("%H:%M"), tools={k:(ROOT/v).is_file() for k,v in TOOLS.items()})
        return self.data

    def query(self,args):
        q=args.get("q","")[:160]
        group=args.get("group","")
        project=args.get("key","")
        ext=args.get("ext","")[:18].lower().strip(". ")
        if not self.data["index"]["updated"]:
            raise ValueError("请先更新统一索引")
        protocol=args.get("protocol","")
        scoped=group=="项目资料" or (project and not group)
        area=args.get("area","") if scoped else ""
        topic=args.get("topic","") if area else ""
        # Count alternatives before pagination. A menu ignores its own selection,
        # retaining the keyword and every other compatible constraint.
        choices={k:{} for k in ("group","key","protocol","ext")}
        def add(k,v):
            counts=choices[k]
            counts[v]=counts.get(v,0)+1
        facets={}
        hits=[]
        if not q and getattr(self,"_ordered_source",None) is self.records:
            candidates=self._ordered
        else:
            candidates=self.engine.search(self.records,q)
            if not q:
                self._ordered_source,self._ordered=self.records,candidates
        for r,src in candidates:
            labels=self.protocols[r.path]
            key=r.path.split("/",3)[2] if r.path.startswith(IA+"/") else ""
            g=not group or r.section==group
            p=not project or key==project
            t=not protocol or protocol in labels
            e=not ext or r.ext==ext
            if scoped and g and p and t and e:
                a,b=self.categories.get(r.path,("其他项目资料",r.kind))
                counts=facets.setdefault(a,{})
                counts[b]=counts.get(b,0)+1
            if area:
                a,b=self.categories.get(r.path,("",""))
                if a!=area or (topic and b!=topic):
                    continue
            if p and t and e:
                add("group",r.section)
            if g and t and e and key in self.projects:
                add("key",key)
            if g and p and e:
                for label in labels:
                    add("protocol",label)
            if g and p and t:
                add("ext",r.ext)
                if e:
                    hits.append((r,src))
        start=max(0,int(args.get("start",0)))
        return dict(total=len(hits),facets=facets,choices=choices,protocolCounts=choices["protocol"],
                    items=[dict(category=self.categories.get(r.path),name=r.name,path=r.path,kind=r.kind,section=r.section,
                    project=r.project,mtime=r.mtime,detail=r.detail,match=src,protocols=self.protocols[r.path])
                    for r,src in hits[start:start+40]])

    def brief(self,key,task="",focus="",paths=None):
        if not self.data:self.refresh()
        if not isinstance(key,str) or key not in self.projects:
            raise ValueError("请先选择一个现有项目")
        if not hasattr(self,"_brief"):
            self._brief=module("system/workplaceHub/projectBrief.py","wpBrief")
        if paths is not None:
            return self._brief.compare(ROOT,key,paths)
        plan=self.data["personal"].get("projects",{}).get(key,{})
        return self._brief.build(ROOT,key,task,focus,plan)

    def dispatch(self,args):
        op=args["op"]
        if op=="projectBrief":
            return self.brief(args.get("key"),args.get("task",""),args.get("focus",""))
        if op=="compareSheets":
            return self.brief(args.get("key"),paths=args.get("paths") or [])
        if op=="knowledgeExpand":
            if self.ai is None:
                raise ValueError("请先启用在线辅助")
            return self.ai.handle(args)
        if op.startswith("inbox"):
            return self.intake(args)
        if op=="duplicateStart":
            self.inspector.start(args.get("scope","common"),args.get("include") is True)
            return self.inspector.status()
        if op=="duplicateCancel":
            self.inspector.cancel()
            return self.inspector.status()
        if op=="duplicateStatus":
            return self.inspector.status()
        if op=="duplicateLocate":
            rel=args.get("path","")
            report=self.inspector.status().get("report") or {}
            if not any(f["path"]==rel for g in report.get("groups",[]) for f in g["files"]):
                raise ValueError("请从检测结果中选择文件")
            with closing(sqlite3.connect(local(INDEX+"/workplace.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
                if not db.execute("SELECT 1 FROM files WHERE path=?",(rel,)).fetchone():
                    raise ValueError("索引已变化，请重新检测")
            target=local(rel)
            if not target.is_file():
                raise ValueError("路径已变化，请重新检测")
            subprocess.Popen([str(Path(os.environ["SystemRoot"])/"explorer.exe"),"/select,",str(target)],cwd=ROOT)
            return {}
        if op=="deviceRows":
            return device_catalog(args.get("include") is True)
        if op in ("deviceLocate","devicePdf"):
            return device_action(op,args.get("path"))
        if op=="state":
            return self.refresh()
        if not self.data:
            self.refresh()
        if op=="personal":
            if self.data["personal"].get("unavailable"):
                raise ValueError("个人资料不可用，请检查后刷新")
            state=self.personal.apply(args,self.validate_entry)
            self.data["personal"]=state
            return state
        if op in ("knowledge","obsidian"):
            if self.knowledge is None or op=="obsidian":
                center=module("system/workplaceHub/knowledgeCenter.py","wpKnowledge")
                registry=module(INDEX+"/knowledge.py","wpRegistry")
                self.knowledge=(center,center.snapshot(self,registry,doc))
            center,content=self.knowledge
            if op=="obsidian":
                return center.open_notes(content,local,args.get("key","home"),args.get("action","open"))
            return center.query(content,center,args.get("q",""),args.get("smart") is True,args.get("terms"),args.get("scope","engineering"))
        if op=="query":
            return self.query(args)
        key=args.get("key","")
        if op=="document":
            return doc(DOCS[key])
        if op=="tool":
            p=local(TOOLS[key])
            if p.suffix==".py":
                subprocess.Popen([str(Path(sys.executable).with_name("pythonw.exe")),"-I","-B","-X","utf8",str(p)],cwd=ROOT)
            else:
                os.startfile(str(p))
            return {}
        if op=="folder":
            p=local(FOLDERS[key])
        elif op in ("project","readme"):
            rel=IA+"/"+self.projects[key]["key"]
            if op=="readme":
                return doc(rel+"/README.md")
            sub=args.get("sub","")
            if sub not in SUBDIRS:
                raise ValueError("目录未登记")
            p=local(rel+("/"+sub if sub else ""))
        elif op in ("locate","preview"):
            rel=args.get("path","")
            self.validate_entry("file",rel)
            if op=="preview":
                return doc(rel)
            target=local(rel)
            if not target.is_file():
                raise ValueError("文件已变动，请刷新索引")
            subprocess.Popen([str(Path(os.environ["SystemRoot"])/"explorer.exe"),"/select,",str(target)],cwd=ROOT)
            return {}
        else:
            raise ValueError("未登记的操作")
        if not p.is_dir():
            raise ValueError("未找到目录")
        os.startfile(str(p))
        return {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,status,body=b"",mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host")!=self.server.host or self.path not in STATIC:
            return self.send(404)
        file,mime=STATIC[self.path]
        self.send(200,(HERE/file).read_bytes(),mime)

    def do_POST(self):
        s=self.server
        if (self.path not in ("/api","/intake-file") or self.headers.get("Host")!=s.host or self.headers.get("Origin")!="http://"+s.host
                or not secrets.compare_digest(self.headers.get("X-Workplace","").encode(),s.token.encode())):
            # Avoid resetting a short local POST before Windows sends the rejection.
            try:
                length=int(self.headers.get("Content-Length","0"))
                if 0<length<=8192:
                    self.connection.settimeout(2)
                    self.rfile.read(length)
            except (OSError,ValueError):
                pass
            return self.send(403)
        try:
            size=int(self.headers.get("Content-Length","0"))
            if self.path=="/intake-file":
                if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length",[]))!=1:
                    raise ValueError("文件传输格式无效")
                # Windows may reset a socket with unread data before the browser sees the rejection.
                stream=self.rfile
                if 0<size<=65536:
                    import io
                    self.connection.settimeout(5)
                    stream=io.BytesIO(self.rfile.read(size))
                if self.headers.get("Content-Type")!="application/octet-stream":
                    raise ValueError("文件传输格式无效")
                self.connection.settimeout(60)
                with LOCK:
                    box=s.catalog.inbox
                    if box is None or box.busy:
                        raise ValueError("请等待收件箱就绪后重试")
                    s.deadline=time.monotonic()+900
                result=box.receive(stream,self.headers.get("X-File-Name",""),size)
                return self.send(200,json.dumps(result).encode())
            if not 0<size<=32768:
                return self.send(400)
            args=json.loads(self.rfile.read(size))
            with LOCK:
                op=args["op"]
                s.deadline=time.monotonic()+(15 if op=="leave" else 900)
                if op=="leave" and s.catalog.ai is not None:
                    s.catalog.ai.handle(dict(op="inboxAiMode",enabled=False))
                if op in ("inboxAiAsk","knowledgeExpand","inboxAiProbe"):
                    assistant=s.catalog.ai
                    if assistant is None:
                        raise ValueError("请先开启在线辅助")
                else:
                    result={} if op in ("ping","leave") else s.catalog.dispatch(args)
            # Keep search and local review responsive while the provider is answering.
            if op in ("inboxAiAsk","knowledgeExpand","inboxAiProbe"):
                result=assistant.handle(args)
            payload=json.dumps(result,ensure_ascii=False).encode()
        except (OSError,KeyError,TypeError,ValueError,AttributeError,sqlite3.Error) as e:
            message=str(e) if isinstance(e,ValueError) else "入口或文件暂不可用，请核对原路径并刷新工作台"
            return self.send(400,json.dumps({"error":message}).encode())
        self.send(200,payload)


def create(personal_dir=None):
    s=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    s.timeout=1
    s.host="127.0.0.1:"+str(s.server_port)
    s.token=secrets.token_urlsafe(32)
    s.deadline=time.monotonic()+90
    s.catalog=Catalog(personal_dir)
    return s


def main():
    with create() as s:
        os.startfile("http://"+s.host+"/#"+s.token)
        while time.monotonic()<s.deadline:
            s.handle_request()
        s.catalog.inspector.cancel()


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0,"工作台启动失败\n"+str(exc),"Workplace",16)
