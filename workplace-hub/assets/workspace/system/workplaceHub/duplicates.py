"""On-demand duplicate reports. Source files are opened only for reading."""
from collections import defaultdict
from contextlib import closing
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import threading
import time

INDEX="system/indexes/workplaceSearch/workplace.sqlite"
REPORT="system/workplaceHub/.reports"
SCOPES={"common":("设备资料","项目资料","软件与模板","其他资料"),
        "devices":("设备资料",),"projects":("项目资料",),"software":("软件与模板",)}
BASES=("shared/","projects/","operations/")


class Stopped(Exception):
    pass


def signature(s):
    if not stat.S_ISREG(s.st_mode) or getattr(s,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("不是普通文件")
    return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns


def digest(path, expected, check):
    result=hashlib.sha256()
    with path.open("rb") as f:
        if signature(os.fstat(f.fileno()))!=expected:
            raise ValueError("读取前文件已变化")
        while True:
            check()
            block=f.read(1024*1024)
            if not block:
                break
            result.update(block)
        if signature(os.fstat(f.fileno()))!=expected:
            raise ValueError("读取期间文件已变化")
    return result.hexdigest()


def inventory(local,scope,include):
    with closing(sqlite3.connect(local(INDEX).as_uri()+"?mode=ro",uri=True)) as db:
        stamp=json.loads(db.execute("SELECT report FROM info").fetchone()[0])["updated"]
        rows=[(key,area,project,bool(aux)) for key,area,project,aux in db.execute(
              "SELECT path,section,project,aux FROM files WHERE (? OR aux=0) ORDER BY path",(int(include),))
              if area in SCOPES[scope] and key.startswith(BASES)]
    return stamp,rows


def scan(rows,local,check,progress):
    sizes=defaultdict(list)
    seen=set()
    skipped=[]
    empty=links=0
    def skip(key,exc):
        skipped.append({"path":key,"reason":str(exc) if isinstance(exc,ValueError) else "无法访问或已移动"})
    for i,(key,area,project,aux) in enumerate(rows):
        check()
        if i%100==0:
            progress("核对文件",i,len(rows))
        try:
            sig=signature(local(key).stat(follow_symlinks=False))
            if not sig[2]:
                empty+=1
                continue
            if sig[1] and sig[:2] in seen:
                links+=1
                continue
            seen.add(sig[:2])
            item=dict(path=key,area=area,project=project,aux=aux,mtime=sig[3]//10**9)
            sizes[sig[2]].append((item,sig))
        except (ValueError,OSError) as exc:
            skip(key,exc)
    candidates=[items for items in sizes.values() if len(items)>1]
    total=sum(len(v) for v in candidates)
    done=0
    hits=[]
    for items in candidates:
        hashes=defaultdict(list)
        for item,sig in items:
            check()
            progress("比对内容",done,total)
            try:
                value=digest(local(item["path"]),sig,check)
                hashes[value].append((item,sig))
            except (OSError,ValueError) as exc:
                skip(item["path"],exc)
            done+=1
        hits.extend((value,group) for value,group in hashes.items() if len(group)>1)
    groups=[]
    for value,group in hits:
        check()
        valid=[]
        for item,sig in group:
            try:
                if signature(local(item["path"]).stat(follow_symlinks=False))!=sig:
                    raise ValueError("复核时文件已变化")
                valid.append(item)
            except (OSError,ValueError) as exc:
                skip(item["path"],exc)
        if len(valid)<2:
            continue
        n=group[0][1][2]
        overlapping=len({(v["area"],v["project"]) for v in valid})>1
        packaged=any(v["aux"] or any(s in v["path"].lower() for s in
            ("/software/","/extracted/","/runtime/","/options/","/fieldbus/","/esipackage/","/backups/")) for v in valid)
        groups.append(dict(sha256=value,size=n,extra=n*(len(valid)-1),files=valid,cross=overlapping,
                           packaged=packaged,renamed=len({Path(v["path"]).name.casefold() for v in valid})>1))
    groups.sort(key=lambda g:(-g["extra"],g["sha256"]))
    return dict(groups=groups,files=len(rows),candidates=total,empty=empty,links=links,
                skipped=skipped,extra=sum(g["extra"] for g in groups),
                copies=sum(len(g["files"])-1 for g in groups))


class Inspector:
    def __init__(self,local):
        self.local=local
        self.guard=threading.RLock()
        self.stop=threading.Event()
        self.busy=False
        self.progress={}
        self.error=""
        self.report=None
        self.loaded=False

    def load(self):
        if self.loaded:
            return
        self.loaded=True
        try:
            data=json.loads(self.local(REPORT+"/duplicates.json").read_text(encoding="utf8"))
            if data["schema"]!=1 or data["scope"] not in SCOPES or not isinstance(data["groups"],list):
                raise ValueError("无效的报告")
            self.report=data
        except FileNotFoundError:
            pass
        except (OSError,ValueError,KeyError,TypeError):
            self.error="上次报告不可用，请重新检测。"

    def save(self,data):
        directory=self.local("system/workplaceHub")/".reports"
        directory.mkdir(exist_ok=True)
        directory=self.local(REPORT)
        dst=directory/"duplicates.json"
        if dst.is_symlink() or (dst.exists() and not self.local(REPORT+"/duplicates.json").is_file()):
            raise ValueError("报告目标异常")
        with tempfile.NamedTemporaryFile(dir=directory,delete=False,mode="w",encoding="utf8") as f:
            json.dump(data,f,ensure_ascii=False,separators=(",",":"))
        Path(f.name).replace(dst)

    def status(self):
        with self.guard:
            self.load()
            return dict(running=self.busy,progress=self.progress,message=self.error,
                        report=None if self.busy else self.report)

    def start(self,scope,include):
        if scope not in SCOPES:
            raise ValueError("无效的检测范围")
        with self.guard:
            if self.busy:
                raise ValueError("已有检测正在进行")
            self.load()
            self.progress=dict(stage="读取索引",done=0,total=0)
            self.stop.clear()
            self.busy=True
            self.error=""
            threading.Thread(target=self.worker,args=(scope,include),daemon=True).start()

    def cancel(self):
        self.stop.set()

    def worker(self,scope,include):
        start=time.monotonic()
        def check():
            if self.stop.is_set():
                raise Stopped()
        def progress(stage,done,total):
            with self.guard:
                self.progress=dict(stage=stage,done=done,total=total)
        try:
            stamp,rows=inventory(self.local,scope,include)
            if not rows:
                raise ValueError("当前范围没有收录资料")
            data=scan(rows,self.local,check,progress)
            data.update(time=datetime.now().astimezone().isoformat(timespec="seconds"),schema=1,
                        elapsed=round(time.monotonic()-start,1),scope=scope,include=include,index=stamp)
            check()
            self.save(data)
            with self.guard:
                self.report=data
        except Stopped:
            self.error="已取消，保留上一次完整报告。"
        except Exception as e:
            self.error="检测未完成，保留上一次完整报告。"+(str(e) if isinstance(e,ValueError) else "请核对索引和报告目录权限。")
        finally:
            with self.guard:
                self.busy=False
