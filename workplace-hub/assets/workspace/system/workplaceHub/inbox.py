"""Review loose intake files. Only an explicit, single-use confirmation can move a file."""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import os
import json
import importlib.util
import re
import secrets
import sqlite3
import stat
import subprocess
import sys
import threading
import time

ROOT="projects/intake"
BASE="projects/industrial-automation/"
INDEX="system/indexes/workplaceSearch/workplace.sqlite"
_spec=importlib.util.spec_from_file_location("wpArchiveRules",Path(__file__).with_name("archiveRules.py"))
archive_rules=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(archive_rules)
_transfer_spec=importlib.util.spec_from_file_location("wpTransfer",Path(__file__).with_name("inboxTransfer.py"))
transfer=importlib.util.module_from_spec(_transfer_spec)
_transfer_spec.loader.exec_module(transfer)


def blocked(st):
    return getattr(st,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT or stat.S_ISLNK(st.st_mode)


def safe_name(name):
    return (isinstance(name,str) and name not in ("",".","..") and not name.startswith((".", "~$"))
            and not any(x in name for x in ("/","\\",":","\x00")) and not os.path.isreserved(name))



LIMIT=50
NATIVE=re.compile(r"\.(ap\d+(?:_\d+)?|elk|edb|s7p|al\d+|isp\d+)$",re.I)


class History:
    """Workspace-local receipts. Create the database only after confirmation."""
    def __init__(self,local):
        self.local=local

    def path(self):
        folder=self.local("system/workplaceHub")/".history"
        file=folder/"intake.sqlite"
        for path in [folder,file,*[Path(str(file)+s) for s in ("-journal","-wal","-shm")]]:
            try:
                st=path.lstat()
            except FileNotFoundError:
                continue
            if (blocked(st) or (path==folder and not stat.S_ISDIR(st.st_mode)) or
                (path!=folder and (not stat.S_ISREG(st.st_mode) or st.st_nlink!=1))):
                raise ValueError("归档历史路径异常，已停止操作")
        return file

    def read(self):
        p=self.path()
        if not p.exists():
            return []
        with closing(sqlite3.connect(p.as_uri()+"?mode=ro",uri=True)) as db:
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA trusted_schema=OFF")
            return [dict(row) for row in db.execute("""SELECT a.*,
              EXISTS(SELECT 1 FROM moves b WHERE b.parent=a.id AND b.state='done') AS reversed,
              EXISTS(SELECT 1 FROM moves b WHERE b.parent=a.id AND b.state='pending') AS undo_pending
              FROM moves a ORDER BY a.rowid DESC""")]

    def open(self):
        p=self.path()
        p.parent.mkdir(exist_ok=True)
        db=sqlite3.connect(self.path(),timeout=4)
        try:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("""CREATE TABLE IF NOT EXISTS moves(
              id TEXT PRIMARY KEY,batch TEXT NOT NULL,stamp TEXT NOT NULL,parent TEXT,
              source TEXT NOT NULL,target TEXT NOT NULL,size INTEGER,sig TEXT,digest TEXT,
              state TEXT NOT NULL,reason TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS prior ON moves(parent,state)")
            archive_rules.schema(db)
            return db
        except Exception:
            db.close()
            raise

    @staticmethod
    def start(db,entries):
        with db:
            db.execute("BEGIN IMMEDIATE")
            for e in entries:
                if e["parent"] and not db.execute("""SELECT 1 FROM moves WHERE id=? AND state='done'
                  AND (parent IS NULL OR batch LIKE 'fix-%' OR batch LIKE 'restore-%') AND source=? AND target=? AND sig=? AND digest=? AND
                  NOT EXISTS(SELECT 1 FROM moves WHERE parent=? AND state IN ('pending','done'))""",
                  (e["parent"],e.get("prior_source",e["target"]),e["source"],json.dumps(e["sig"]),e["digest"],e["parent"])).fetchone():
                    raise ValueError("该归档记录已变化，请刷新历史")
                db.execute("""INSERT INTO moves VALUES(?,?,?,?,?,?,?,?,?,'pending','')""",
                    (e["id"],e["batch"],time.strftime("%Y-%m-%d %H:%M:%S"),e["parent"],e["source"],
                     e["target"],e["size"],json.dumps(e["sig"]),e["digest"]))
                if e.get("sample"):
                    owner,key,spec=e["sample"]
                    db.execute("INSERT INTO filingSamples VALUES(?,?,?,?)",(owner,e["id"],key,spec))

    @staticmethod
    def finish(db,e,state,reason=""):
        with db:
            db.execute("UPDATE moves SET state=?,reason=?,stamp=? WHERE id=?",
                       (state,reason,time.strftime("%Y-%m-%d %H:%M:%S"),e["id"]))


class Inbox:
    def __init__(self,local,rules,duplicates,device,device_rows,search,map_file=None,owner="local"):
        self.local,self.rules,self.duplicates=local,rules,duplicates
        self.device,self.device_rows,self.search=device,device_rows,search
        self.map_file=map_file
        self.journal=History(local)
        self.advisor=archive_rules.Advisor(self,owner)
        self.lock=threading.RLock()
        self.files={}
        self.plans={}
        self.pack_cache={}
        self.copy_plan=None
        self.result=None
        self.busy=""
        self.message=""
        self.generation=0

    def status(self):
        with self.lock:
            return dict(busy=self.busy,message=self.message,result=self.result,generation=self.generation)

    def start(self,projects,tia,records=()):
        with self.lock:
            if not self.busy:
                self.projects={k:v["name"] for k,v in projects.items() if safe_name(k) and k!="shared"}
                self.programs=self.rules.project_series(self.projects,tia,records)
                self.registered={r["path"].casefold() for r in tia if not r["vm"]}
                self.message=""
                self._begin("正在识别资料并比对文件内容",self._scan)
            return self.status()

    def _begin(self,text,job):
        self.plans.clear()
        self.copy_plan=None
        self.advisor.pending.clear()
        self.busy=text
        self.result=None
        self.generation+=1
        def worker():
            try:
                output=job()
                with self.lock:
                    self.result=output
            except Exception as exc:
                with self.lock:
                    self.message+=" "+(str(exc) if isinstance(exc,ValueError) else "收件箱读取失败，请核对权限和索引后重试。")
            finally:
                with self.lock:
                    self.busy=""
        threading.Thread(target=worker,daemon=False).start()

    def _hash(self,path,sig):
        return self.duplicates.digest(path,sig,lambda:None)

    def _source(self,name):
        if not safe_name(name):
            raise ValueError("文件名无效")
        p=self.local(ROOT+"/"+name)
        st=p.lstat()
        if blocked(st) or not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or not st.st_size:
            raise ValueError("仅处理非空的独立普通文件")
        return p,self.duplicates.signature(st)

    def _compare(self,items):
        bysize=defaultdict(list)
        byname=defaultdict(list)
        for item in items:
            if item.get("_sig"):
                bysize[item["size"]].append(item)
                byname[item["name"].casefold()].append(item)
        if not bysize:
            return
        byhash=defaultdict(list)
        for group in bysize.values():
            for item in group:
                byhash[item["_hash"]].append(ROOT+"/"+item["name"])
        with closing(sqlite3.connect(self.local(INDEX).as_uri()+"?mode=ro",uri=True)) as db:
            for rel,size in db.execute("SELECT path,bytes FROM files WHERE path LIKE 'shared/%' OR path LIKE 'projects/%' OR path LIKE 'operations/%'"):
                if rel.startswith(ROOT+"/") and rel.count("/")==2:
                    continue
                same=byname.get(rel.rsplit("/",1)[-1].casefold(),[])
                if size not in bysize and not same:
                    continue
                try:
                    path=self.local(rel)
                    sig=self.duplicates.signature(path.lstat())
                    if sig[2] in bysize:
                        byhash[self._hash(path,sig)].append(rel)
                    for i in same:
                        i["names"].append(rel)
                except (ValueError,OSError):
                    for item in bysize.get(size,[]):
                        item["missed"]+=1
        for item in items:
            if not item.get("_sig"):
                continue
            item["duplicates"]=[p for p in byhash[item["_hash"]] if p!=ROOT+"/"+item["name"]]
            item["names"]=[p for p in item["names"] if p not in item["duplicates"]]

    def _references(self):
        if not self.map_file:
            return self.registered
        try:
            mapping=json.loads(self.local(self.map_file).read_text("utf-8-sig"))
            if not isinstance(mapping["rows"],list):
                raise ValueError()
            return {r["path"].replace("\\","/").casefold() for r in mapping["rows"]}
        except (OSError,KeyError,TypeError,AttributeError,ValueError) as exc:
            raise ValueError("博图清单不可用，暂停归档。请核对清单后重试。") from exc

    def _scan(self):
        self.files={}
        self.registered=self._references()
        notices=[]
        try:
            rows=self.device_rows()["rows"]
        except (OSError,ValueError,sqlite3.Error):
            rows=[]
            notices.append("设备索引不可用，仅使用内置型号规则。")
        rules=self.rules.Rules(self.device,rows)
        self.alternatives=rules.alternatives()
        try:
            habits=self.advisor.read()
        except (OSError,sqlite3.Error,ValueError,TypeError,KeyError):
            habits=[]
            notices.append("规则库暂不可读，仅显示基础识别结果。请核对归档历史文件。")
        files=[]
        folder=self.local(ROOT)
        stamp=str(folder.stat().st_mtime_ns)
        entries=sorted(folder.iterdir(),key=lambda p:p.name.casefold())
        old_packs,self.pack_cache=self.pack_cache,{}
        native=any(NATIVE.search(p.name) for p in entries)
        for p in entries:
            if p.name.casefold() in ("desktop.ini","thumbs.db",".ds_store") or p.name.startswith("~$"):
                continue
            item=dict(id=secrets.token_hex(12),name=p.name,size=0,reasons=[],duplicates=[],names=[],missed=0,checked=False,
                      kind="待识别",brand="",model="",project="",candidates=[],target="",shared="",group="",hold="")
            files.append(item)
            try:
                st=p.lstat()
                if blocked(st) or not safe_name(p.name):
                    item["hold"]="跳过联接、隐藏项或特殊路径"
                    continue
                if stat.S_ISDIR(st.st_mode):
                    item.update(kind="成套目录",hold="整套目录保留原位，可复制全套资料")
                    with os.scandir(p) as children:
                        direct=next((c.name for c in children if NATIVE.search(c.name)),None)
                    if direct:
                        item.update(kind="原生工程目录",hold="包含 "+direct+"，请用原工程软件归档")
                    elif not native and not NATIVE.search(p.name) and transfer.clean(p.name):
                        item["copyMode"]="folder"
                        self.files[item["id"]]=item
                    else:
                        item["hold"]="请用原工程软件核对并归档"
                    b,m,_=rules.detect(p.name,"","",item["kind"],item["reasons"])
                    item.update(brand=b,model=m)
                    continue
                item["size"]=st.st_size
                p,sig=self._source(p.name)
                ext=p.suffix[1:].lower()
                body=self.rules.hint(p,self.search)
                if body is None:
                    item["reasons"].append("未取得可用正文，按文件名与本地索引识别")
                    body=""
                kind=self.rules.file_type(ext,p.name,body)
                item["_hash"]=self._hash(p,sig)
                if kind=="博图归档":
                    item["platform"]="TIA Portal V"+ext[3:].replace("_",".")
                elif kind=="PLC 单文件工程":
                    item["platform"]="Logix"
                if ext in self.rules.PACKS:
                    cache_key=(p.name,item["_hash"])
                    pack=old_packs.get(cache_key) or self.rules.inspect_pack(p)
                    fallback=kind
                    kind,entry,platform,reason,allow_rule=pack
                    if allow_rule and kind=="压缩归档":
                        kind=fallback
                    item["_review_pack"]=not allow_rule
                    if allow_rule:
                        self.pack_cache[cache_key]=pack
                    item.update(_entry=entry,platform=platform)
                    item["reasons"].append(reason)
                if kind=="待识别" and ext=="pdf" and p.name in self.device.TITLES:
                    kind="设备手册"
                b,m,dest=rules.detect(p.name,body,ext,kind,item["reasons"])
                if item.get("platform","").startswith(("TIA Portal","STEP 7")):
                    b=self.device.BRANDS.get("siemens","Siemens")
                if ext=="xml" and kind=="PLC 导出":
                    item["group"]=""
                elif ext in ("pdf","doc","docx","ppt","pptx","txt","md"):
                    item["group"]="manual"
                elif ext in ("xml","eds","gsd","gsdml","esi"):
                    item["group"]="fieldbus"
                elif ext=="edz":
                    item["group"]="parts"
                item.update(kind=kind,brand=b,model=m,shared=dest,_body=body)
                if body:
                    item["reasons"].append("已采样 PDF 前两页文字" if ext=="pdf" else "已采样可读正文，未执行文档内容")
                if (ROOT+"/"+p.name).casefold() in self.registered:
                    item["hold"]="博图对照已引用此路径，保留原位"
                elif native:
                    item["hold"]="同层存在原生工程入口，请将完整工程放入独立目录"
                elif ext not in self.rules.SUPPORTED and kind!="博图归档":
                    item["hold"]="工程入口或非独立资料，仅供核对"
                elif p.name.lower() in ("readme.md","agents.md","skill.md"):
                    item["hold"]="目录规则或导航文件，保留原位"
                item["_sig"]=sig
                item["checked"]=True
                self.files[item["id"]]=item
            except (OSError,ValueError) as exc:
                item["hold"]=str(exc) if isinstance(exc,ValueError) else "文件不可读或正在变更"
        try:
            self._compare(files)
        except (OSError,sqlite3.Error,ValueError):
            notices.append("统一索引不可用，重复检测未完成。请更新索引后重试。")
            for item in files:
                item["hold"]=item["hold"] or "未完成重复检测"
                item["checked"]=False
        for i in files:
            same=[p.split("/")[2] for p in i["names"]+i["duplicates"] if p.startswith(BASE) and p.split("/")[2] in self.projects]
            if i.get("_sig"):
                is_plc=i["kind"]=="博图归档" or i["kind"].startswith("PLC ")
                k,options=self.rules.identify(i["name"],i.pop("_body",""),self.projects,same,
                    i["reasons"],self.programs if is_plc else None,i.get("_entry",""))
                i.update(project=k,candidates=options,_detected=k)
                if k and i["kind"] in self.rules.ROUTES:
                    i["target"]=BASE+k+"/"+self.rules.ROUTES[i["kind"]]
                elif i["shared"] and not options and i["group"]:
                    i["target"]=i["shared"]
                elif k and i["kind"] in ("设备手册","设备说明文件"):
                    i["target"]=BASE+k+"/"+self.rules.ROUTES["I/O 点表" if i["kind"]=="设备说明文件" else "项目参考"]
                if i["duplicates"]:
                    i["hold"]=i["hold"] or "已有相同内容，保留原件供核对"
                if i["missed"]:
                    i["hold"]=i["hold"] or "部分同大小文件无法核对，请刷新索引"
                if i["names"]:
                    i["reasons"].append("同名文件内容不同，请核对版本")
                if (i["checked"] and not native and not i["missed"] and
                        re.fullmatch(r".+\.zap\d+(?:_\d+)?",i["name"],re.I) and
                        (ROOT+"/"+i["name"]).casefold() in self.registered):
                    i["copyMode"]="archive"
                if not i.get("_review_pack",False):
                    self.advisor.recommend(i,habits)
                if i["target"] and not i["hold"]:
                    try:
                        self._destination(i["target"],i["name"])
                    except (OSError,ValueError):
                        i["reasons"].append("建议位置已占用或不可用，请另选归档位置")
                        i["target"]=""
                        if i.get("recommendation"):
                            i["recommendation"]="位置需核对"
            i["state"]="重复" if i["duplicates"] else "保护" if i["hold"] else "建议" if i["target"] and not i["names"] else "核对"
        files.sort(key=lambda i:("建议","核对","重复","保护").index(i["state"]))
        return dict(items=[{k:v for k,v in f.items() if not k.startswith("_")} for f in files],
                    stamp=stamp,routes=self.rules.ROUTES,alternatives=self.alternatives,notices=notices,limit=LIMIT,time=time.strftime("%Y-%m-%d %H:%M"))

    def receive(self,stream,name,size):
        return transfer.receive(self.local,self.rules,stream,name,size)

    def transfer_action(self,args):
        with self.lock:
            if self.busy or not self.result:
                raise ValueError("请等待识别完成")
            if args["op"]=="inboxCopyPlan":
                return transfer.prepare(self,args)
            return transfer.confirm(self,args)

    def _destination(self,folder,name,create=False):
        parts=folder.split("/")
        if folder.startswith(BASE):
            if len(parts)<4 or parts[2] not in self.projects or "/".join(parts[3:]) not in self.rules.ROUTES.values():
                raise ValueError("请从项目清单选择目标")
            base=3
        elif folder.startswith(self.rules.DEV) or folder.startswith(self.rules.PARTS):
            base=2 if folder.startswith(self.rules.DEV) else 4
        else:
            raise ValueError("目标不属于登记范围")
        if not all(safe_name(x) for x in parts+[name]):
            raise ValueError("路径不可用")
        parent=self.local("/".join(parts[:base]))
        if not parent.is_dir():
            raise ValueError("项目或资料库不可用")
        for n in range(base,len(parts)):
            rel="/".join(parts[:n+1])
            try:
                parent=self.local(rel)
            except FileNotFoundError:
                if not create:
                    return parent.joinpath(*parts[n:],name)
                (parent/parts[n]).mkdir()
                parent=self.local(rel)
            if not parent.is_dir():
                raise ValueError("目标目录被占用")
        target=parent/name
        if os.path.lexists(target):
            raise ValueError("目标已有同名文件，禁止覆盖。请核对版本或另选位置。")
        return target

    def history(self):
        rows=self.journal.read()
        for r in rows:
            r.pop("sig")
            r["action"]=self._action(r)
            r["undoable"]=self._active(r)
        return dict(items=rows,limit=LIMIT)

    def manage_rules(self,args):
        with self.lock:
            if self.busy or not self.result:
                raise ValueError("请等待收件箱识别完成")
            if args["op"]=="inboxRules":
                return self.advisor.listing()
            if args["op"]=="inboxRulePreview":
                return self.advisor.preview(args)
            if args["op"]!="inboxRuleConfirm":
                raise ValueError("未知的规则操作")
            self.message=self.advisor.confirm(args)
            self._begin("正在重新匹配规则",self._scan)
            return self.status()

    def _route(self,args):
        i=self.files.get(args.get("id"))
        if not i or i["hold"]:
            raise ValueError("条目已失效或受保护，请重新识别")
        project=args.get("project")
        if project=="@shared" and i["group"]:
            folder=args.get("route")
            if not folder or (folder!=i["shared"] and folder not in self.alternatives[i["group"]]):
                raise ValueError("请选择登记的设备目录")
        elif project in self.projects and args.get("route") in self.rules.ROUTES:
            folder=BASE+project+"/"+self.rules.ROUTES[args["route"]]
        else:
            raise ValueError("请选择项目与归档类别")
        self._destination(folder,i["name"])
        return dict(source=ROOT+"/"+i["name"],target=folder+"/"+i["name"],parent=None,
                    sig=i["_sig"],digest=i["_hash"],size=i["size"],sample=self.advisor.evidence(i,folder))

    def _check_folder(self,folder):
        parts=folder.split("/")
        if folder.startswith(BASE):
            if len(parts)<4 or parts[2] not in self.projects or "/".join(parts[3:]) not in self.rules.ROUTES.values():
                raise ValueError("项目归档目录已变化")
        elif folder.startswith(self.rules.DEV):
            if len(parts)!=6 or parts[5] not in ("manuals","fieldbus"):
                raise ValueError("设备资料目录已变化")
        elif not (folder.startswith(self.rules.PARTS) and len(parts)==5):
            raise ValueError("超出收件箱归档范围")
        if not all(safe_name(x) for x in parts):
            raise ValueError("归档目录无效")

    @staticmethod
    def _action(r):
        if r["batch"].startswith("fix-"):return "adjust"
        if r["batch"].startswith("restore-"):return "restore"
        if r["batch"].startswith("ai-"):return "assisted"
        return "undo" if r["parent"] else "archive"

    def _active(self,r):
        return bool(r and self._action(r)!="undo" and r["state"]=="done"
                    and not r["reversed"] and not r["undo_pending"])

    def historical(self,r):
        if not self._active(r):
            raise ValueError("请选择尚未撤回或调整的成功归档")
        folder,_,name=r["target"].rpartition("/")
        self._check_folder(folder)
        ext=Path(name).suffix[1:].lower()
        if (not safe_name(name) or name.lower() in ("agents.md","readme.md","skill.md")
                or (ext not in self.rules.SUPPORTED and not re.fullmatch("zap[0-9]+(?:_[0-9]+)?",ext))):
            raise ValueError("历史路径与归档规则不符")
        if self._action(r) in ("adjust","restore"):
            self._check_folder(r["source"].rpartition("/")[0])
            if not r["source"].endswith("/"+name):
                raise ValueError("调整记录文件名异常")
        elif r["source"]!=ROOT+"/"+name:
            raise ValueError("历史来源与收件箱不符")
        return dict(source=r["target"],target=ROOT+"/"+name,sig=tuple(json.loads(r["sig"])),
                    size=r["size"],digest=r["digest"],parent=r["id"],prior_source=r["source"])

    def _undo(self,r):
        e=self.historical(r)
        if self._action(r)=="adjust":
            e.update(target=r["source"],relocate=True)
        return e

    def _adjust(self,r,a):
        e=self.historical(r)
        project,route=a.get("project"),a.get("route")
        if project=="@shared":
            ext=Path(e["source"]).suffix[1:].lower()
            group=("parts" if ext=="edz" else "fieldbus" if ext in ("xml","eds","gsd","gsdml","esi")
                   else "manual" if ext in ("pdf","doc","docx","ppt","pptx","txt","md") else "")
            if not isinstance(route,str) or route not in self.alternatives.get(group,{}):
                raise ValueError("请选择已登记的共享设备目录")
            folder=route
        elif project in self.projects and route in self.rules.ROUTES:
            folder=BASE+project+"/"+self.rules.ROUTES[route]
        else:
            raise ValueError("请选择已有项目与资料类别")
        self._check_folder(folder)
        e.update(target=folder+"/"+e["source"].rsplit("/",1)[1],relocate=True)
        if e["source"].casefold()==e["target"].casefold():
            raise ValueError("位置未变，请移除无需调整的条目")
        return e

    def _check(self,e,full=False,create=False):
        source,target=e["source"],e["target"]
        name=source.rsplit("/",1)[-1]
        if e["parent"] and not e.get("relocate"):
            src=self.local(source)
            dest=self.local(ROOT)/name
            if os.path.lexists(dest):
                raise ValueError("收件箱已有同名文件，禁止覆盖")
        else:
            src=self.local(source)
            dest=self._destination(target.rsplit("/",1)[0],name,False)
        st=src.lstat()
        if blocked(st) or st.st_nlink!=1 or self.duplicates.signature(st)!=e["sig"]:
            raise ValueError("文件已经变化，请核对原件")
        if full and self._hash(src,e["sig"])!=e["digest"]:
            raise ValueError("文件内容已变化，请核对原件")
        refs=self._references()
        if source.casefold() in refs or target.casefold() in refs:
            raise ValueError("博图对照已引用相关路径，已阻止移动")
        for parent in (src.parent,dest.parent):
            if parent.is_dir() and any(NATIVE.search(p.name) for p in parent.iterdir()):
                raise ValueError("同层存在原生工程入口，请先核对工程配套")
        if create and (not e["parent"] or e.get("relocate")):
            dest=self._destination(target.rsplit("/",1)[0],name,True)
        return src,dest

    @staticmethod
    def _error(e,exc):
        msg=str(exc) if isinstance(exc,ValueError) else "文件缺失、占用或无法访问"
        return e["source"].rsplit("/",1)[-1]+" · "+msg

    def prepare(self,args,undo=False,adjust=False):
        with self.lock:
            if self.busy or not self.result:
                raise ValueError("请等待收件箱识别完成")
            self.plans.clear()
            self.copy_plan=None
            inputs=args.get("items",[] if undo else [args])
            if not isinstance(inputs,list) or not 1<=len(inputs)<=LIMIT:
                raise ValueError(f"每次请选择 1 至 {LIMIT} 个文件")
            if any(not isinstance(a,dict) or not isinstance(a.get("id"),str) for a in inputs):
                raise ValueError("选择无效")
            if len({a["id"] for a in inputs})!=len(inputs):
                raise ValueError("不能重复选择同一条记录")
            receipts={r["id"]:r for r in self.journal.read()} if undo or adjust else {}
            batch=("fix-" if adjust else "ai-" if not undo and args.get("assisted") is True else "")+secrets.token_hex(10)
            entries=[]
            for a in inputs:
                try:
                    prior=receipts.get(a["id"])
                    e=self._adjust(prior,a) if adjust else self._undo(prior) if undo else self._route(a)
                    tag="restore-" if undo and e.get("relocate") else ""
                    e.update(id=secrets.token_hex(12),batch=tag+batch)
                    self._check(e)
                except (OSError,ValueError) as exc:
                    row=receipts.get(a["id"],{}) if undo or adjust else self.files.get(a["id"],{})
                    raise ValueError(self._error({"source":row.get("target" if undo or adjust else "name","所选记录")},exc)) from exc
                entries.append(e)
            if len({e["target"].casefold() for e in entries})!=len(entries):
                raise ValueError("批次内的目标路径重名，请分别核对")
            token=secrets.token_urlsafe(28)
            single="items" not in args and not undo and not adjust
            self.plans={token:(entries,undo,single,time.monotonic()+300)}
            rows=[dict({k:e[k] for k in ("id","source","target","size","digest")},learnable=bool(e.get("sample"))) for e in entries]
            return dict(token=token,undo=undo,adjust=adjust,items=rows,**(rows[0] if single else {}))

    def commit(self,args):
        with self.lock:
            if self.busy or args.get("confirm") is not True:
                raise ValueError("请先确认本次操作")
            plan=self.plans.pop(args.get("token"),None)
            if not plan or time.monotonic()>plan[3]:
                raise ValueError("确认已失效，请重新预览")
            entries,undo,single,_=plan
            if single:
                if args.get("target")!=entries[0]["target"] or args.get("source")!=entries[0]["source"]:
                    raise ValueError("确认路径与预览不一致")
            elif args.get("ids")!=[e["id"] for e in entries] or args.get("undo") is not undo:
                raise ValueError("确认清单与预览不一致")
            if args.get("remember") is not True:
                for e in entries:
                    e.pop("sample",None)
            self.message=""
            self._begin("正在核对全部文件",lambda:self._execute(entries,undo))
            return self.status()

    def _execute(self,entries,undo):
        if os.name!="nt":
            raise ValueError("仅支持 Windows 同卷移动")
        # Preflight every source before creating any destination directory.
        for n,e in enumerate(entries,1):
            self.busy=f"正在复核文件内容 {n} / {len(entries)}"
            try:
                self._check(e,full=True)
            except (ValueError,OSError) as exc:
                raise ValueError("本批未移动任何文件。"+self._error(e,exc)) from exc
        verb="撤销" if undo else "调整" if entries[0].get("relocate") else "归档"
        moved=[]
        problem=""
        try:
            with closing(self.journal.open()) as db:
                self.journal.start(db,entries)
                for n,e in enumerate(entries,1):
                    if problem:
                        self.journal.finish(db,e,"skipped","同批前一项失败，未执行")
                        continue
                    self.busy=f"正在{verb} {n} / {len(entries)}"
                    try:
                        src,dest=self._check(e,full=len(entries)>1,create=True)
                        if self.duplicates.signature(src.lstat())!=e["sig"]:
                            raise ValueError("文件已变化")
                        # Windows same-volume rename fails on an occupied destination.
                        os.rename(src,dest)
                    except (OSError,ValueError) as exc:
                        problem=self._error(e,exc)
                        self.journal.finish(db,e,"failed",problem)
                    else:
                        moved.append(e)
                        self.journal.finish(db,e,"done")
        except (OSError,sqlite3.Error,ValueError) as exc:
            problem=str(exc) if isinstance(exc,ValueError) else "历史记录写入异常，请核对两端文件及待核验记录"
        self.message=(f"已{verb} {len(moved)} / {len(entries)} 项。")
        if len(moved)==1:
            self.message+="已移入 "+moved[0]["target"]+"。"
        if problem:
            self.message+="已停止。"+problem+"。"
        if moved:
            self.busy="正在更新本机索引"
            try:
                self._refresh_indexes(any(e["source" if undo else "target"].startswith("shared/") for e in moved))
                self.message+="索引已更新，请点工作台顶部刷新。"
            except Exception:
                self.message+="索引更新未完成，请按使用说明刷新设备和统一索引。"
        return self._scan()

    def _refresh_indexes(self,device):
        jobs=[]
        if device:
            jobs.append(("system/indexes/deviceSearch/buildDeviceIndex.py",[]))
        jobs.append(("system/indexes/workplaceSearch/search.py",["--build"]))
        for path,flags in jobs:
            subprocess.run([sys.executable,"-I","-B","-X","utf8",str(self.local(path)),*flags],
                cwd=self.local(""),check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,timeout=900)
