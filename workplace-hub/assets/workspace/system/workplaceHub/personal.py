"""Account-specific metadata. Never write into an indexed file or project."""
from contextlib import closing
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat

STATUSES=("未登记","计划中","进行中","调试中","已完成","已暂停")
LIMIT=60


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def empty():
    return dict(stars=[],recent=[],tracking=True,projects={},statuses=STATUSES,limit=LIMIT)


def text(value, maximum):
    if not isinstance(value,str) or len(value)>maximum or "\x00" in value:
        raise ValueError("内容过长或格式不正确")
    return value.strip()


class Personal:
    def __init__(self,folder):
        self.folder=Path(folder)
        account="|".join((os.environ.get("USERDOMAIN",""),os.environ.get("USERNAME",""),str(Path.home())))
        self.path=self.folder/(hashlib.sha256(account.casefold().encode()).hexdigest()[:24]+".sqlite")

    def safe(self):
        for p in [self.folder,self.path,*[Path(str(self.path)+suffix) for suffix in ("-journal","-shm","-wal")]]:
            try:
                st=p.lstat()
            except FileNotFoundError:
                continue
            if (getattr(st,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT or
                stat.S_ISLNK(st.st_mode) or (p==self.folder and not stat.S_ISDIR(st.st_mode)) or
                (p!=self.folder and (not stat.S_ISREG(st.st_mode) or st.st_nlink>1))):
                raise ValueError("个人资料路径异常，已停止读写")

    def read(self):
        self.safe()
        if not self.path.exists():
            return empty()
        with closing(sqlite3.connect(self.path.as_uri()+"?mode=ro",uri=True)) as db:
            return self.snapshot(db)

    @staticmethod
    def snapshot(db):
        state=empty()
        for name in ("stars","recent"):
            state[name]=[dict(kind=k,key=v,time=t) for k,v,t in db.execute(
                "SELECT kind,target,stamp FROM "+name+" ORDER BY rowid DESC")]
        pref=db.execute("SELECT recording FROM settings WHERE id=1").fetchone()
        state["tracking"]=bool(pref[0]) if pref else True
        state["projects"]={k:dict(status=s,version=v,tasks=json.loads(t),rev=n,updated=d)
            for k,s,v,t,n,d in db.execute("SELECT * FROM plans")}
        return state

    def apply(self,args,validate):
        action=args.get("action")
        if action not in ("star","unstar","visit","forget","clear","tracking","save"):
            raise ValueError("未知的个人设置操作")
        kind,key=args.get("kind"),args.get("key")
        if action in ("star","unstar","visit","forget","save"):
            if kind not in ("file","project","vm") or not isinstance(key,str) or not 0<len(key)<=1500:
                raise ValueError("无效的条目")
            if action in ("star","visit","save"):
                validate(kind,key)
        if action=="tracking" and type(args.get("enabled")) is not bool:
            raise ValueError("记录设置无效")
        if action=="clear" and args.get("confirm") is not True:
            raise ValueError("请确认清空访问记录")
        if action=="save":
            status=args.get("status")
            if status not in STATUSES or kind!="project" or type(args.get("rev")) is not int:
                raise ValueError("项目状态无效")
            version=text(args.get("version"),64)
            items=args.get("tasks")
            if not isinstance(items,list) or len(items)>30:
                raise ValueError("每个项目最多 30 个待办")
            tasks=[]
            for item in items:
                if not isinstance(item,dict) or type(item.get("done")) is not bool:
                    raise ValueError("请核对待办格式")
                title=text(item.get("text"),160)
                if not title:
                    raise ValueError("待办内容不能为空")
                tasks.append(dict(text=title,done=item["done"]))
        self.safe()
        self.folder.mkdir(exist_ok=True)
        self.safe()
        with closing(sqlite3.connect(self.path,timeout=3)) as db,db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN IMMEDIATE")
            for t in ("stars","recent"):
                db.execute("CREATE TABLE IF NOT EXISTS "+t+"(kind TEXT,target TEXT,stamp TEXT,UNIQUE(kind,target))")
            db.execute("CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY,recording INTEGER)")
            db.execute("CREATE TABLE IF NOT EXISTS plans(project TEXT PRIMARY KEY,status TEXT,version TEXT,tasks TEXT,rev INTEGER,updated TEXT)")
            if action=="tracking":
                db.execute("INSERT OR REPLACE INTO settings VALUES(1,?)",(int(args["enabled"]),))
            elif action=="clear":
                db.execute("DELETE FROM recent")
            elif action=="save":
                prev=db.execute("SELECT rev FROM plans WHERE project=?",(key,)).fetchone()
                if args["rev"]!=(prev[0] if prev else 0):
                    raise ValueError("项目记录已在另一窗口更新。请刷新工作台后重新编辑。")
                db.execute("INSERT OR REPLACE INTO plans VALUES(?,?,?,?,?,?)",
                           (key,status,version,json.dumps(tasks,ensure_ascii=False),args["rev"]+1,now()))
            elif action in ("forget","unstar"):
                table="recent" if action=="forget" else "stars"
                db.execute("DELETE FROM "+table+" WHERE kind=? AND target=?",(kind,key))
            elif action=="star":
                db.execute("INSERT OR IGNORE INTO stars VALUES(?,?,?)",(kind,key,now()))
            elif not db.execute("SELECT 1 FROM settings WHERE id=1 AND recording=0").fetchone():
                db.execute("INSERT OR REPLACE INTO recent VALUES(?,?,?)",(kind,key,now()))
                db.execute("DELETE FROM recent WHERE rowid NOT IN (SELECT rowid FROM recent ORDER BY rowid DESC LIMIT ?)",(LIMIT,))
            return self.snapshot(db)
