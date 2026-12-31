"""Per-account intake recommendations. No filesystem operations on catalogued materials."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import secrets
import sqlite3
import time

BASE="projects/industrial-automation/"
ACTIONS={"save":"保存规则","disable":"停用规则","enable":"启用规则","delete":"删除规则","forget":"忘记习惯"}


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS filingRules(
        owner TEXT, id TEXT, spec TEXT, enabled INTEGER, PRIMARY KEY(owner,id))""")
    db.execute("""CREATE TABLE IF NOT EXISTS filingSamples(
        owner TEXT, receipt TEXT PRIMARY KEY, rule TEXT, spec TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS filingRuleSamples ON filingSamples(owner,rule)")


def encode(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"))


def digest(obj):
    return hashlib.sha256(encode(obj).encode()).hexdigest()


def series(name,norm):
    # Only discard trailing revisions, dates and copy marks. Do not drop machine IDs.
    stem=Path(name).stem
    stem=re.sub(r"(?i)(?:[\s_-]*(?:v(?:er)?|rev)[._ -]?\d+(?:[._-]\d+)*|[\s_-]*20\d{2}[-_.]?\d{2}[-_.]?\d{2}|[\s_-]*\(\d+\))+$","",stem)
    stem=re.sub(r"(?i)(?:bom|物料清单|设备清单|采购清单|清单|用户手册|说明书|手册|manual|接线图|电气图纸|电路图|图纸)$","",stem.strip(" _-"))
    value=norm(stem)
    if value in ("文件","供应商","客户","项目","资料","新版","未命名","设备","扫描","复印件","新建文件","调试","测试","方案","报告","文档"):
        return ""
    return value if len(value)>=2 and not value.isdecimal() else ""


class Advisor:
    def __init__(self,box,owner):
        self.box=box
        self.owner=owner
        self.norm=box.rules.norm
        self.pending={}
        self.kinds=list(dict.fromkeys([*box.rules.ROUTES,"设备手册","设备说明文件","EPLAN 部件","工程图纸","压缩归档","待识别"]))

    def fingerprint(self,i):
        detected=i.get("_detected",i["project"])
        # A common customer name or contradictory project hints are too weak.
        if i["candidates"] and not detected:
            return None
        device=i["group"] and i["brand"] and i["model"] and " / " not in i["brand"] and (
            "候选" not in i["model"] and " / " not in i["model"]) and i["kind"] in ("设备手册","设备说明文件","EPLAN 部件")
        key=dict(kind=i["kind"],scope=detected,group=i["group"])
        if device:
            key.update(brand=i["brand"],model=i["model"])
        else:
            stem=series(i["name"],self.norm)
            if stem:
                key["series"]=stem
            elif not detected or i["kind"]=="待识别":
                return None
            if i["kind"] in ("待识别","压缩归档","项目参考"):
                key["ext"]=Path(i["name"]).suffix.lower()
        return key

    def evidence(self,i,folder):
        cond=self.fingerprint(i)
        if not cond:
            return None
        if folder.startswith(BASE) and cond["scope"] and folder.split("/")[2]!=cond["scope"]:
            return None
        spec=dict(condition=cond,target=folder)
        return (self.owner,"auto-"+digest(spec),encode(spec))

    def _state(self,db):
        manual={}
        enabled={}
        for key,spec,on in db.execute("SELECT id,spec,enabled FROM filingRules WHERE owner=? ORDER BY id",(self.owner,)):
            enabled[key]=bool(on)
            if spec:
                manual[key]=dict(json.loads(spec),id=key,manual=True,enabled=bool(on),count=0)
        grouped={}
        for key,spec,receipt,name,stamp in db.execute("""SELECT s.rule,s.spec,m.id,m.source,m.stamp
            FROM filingSamples s JOIN moves m ON m.id=s.receipt
            WHERE s.owner=? AND m.state='done' AND m.parent IS NULL
            AND NOT EXISTS(SELECT 1 FROM moves u WHERE u.parent=m.id AND u.state IN ('pending','done'))
            ORDER BY m.rowid DESC""",(self.owner,)):
            if key not in grouped:
                grouped[key]=dict(json.loads(spec),id=key,manual=False,enabled=enabled.get(key,True),
                                  count=0,example=name.rsplit("/",1)[-1],last=stamp,latestId=receipt)
            grouped[key]["count"]+=1
        return [*manual.values(),*grouped.values()]

    def read(self):
        p=self.box.journal.path()
        if not p.exists():
            return []
        with closing(sqlite3.connect(p.as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='filingRules'").fetchone():
                return []
            return self._state(db)

    def title(self,c):
        parts=[c.get("kind") or "全部类型"]
        if c.get("keyword"):
            parts.append("文件名含「"+c["keyword"]+"」")
        if c.get("series"):
            parts.append("同系列「"+c["series"]+"」")
        if c.get("brand"):
            parts.append(c["brand"]+" "+c["model"])
        if c.get("scope"):
            parts.append(self.box.projects.get(c["scope"],c["scope"]))
        if c.get("ext"):
            parts.append(c["ext"])
        return " · ".join(parts)

    def allowed(self,folder,i=None):
        if folder.startswith(BASE):
            fields=folder.split("/")
            return (len(fields)>3 and fields[2] in self.box.projects
                    and "/".join(fields[3:]) in self.box.rules.ROUTES.values())
        if i is not None:
            return bool(i["group"] and (i["shared"]==folder or folder in self.box.alternatives[i["group"]]))
        return (any(folder in choices for choices in self.box.alternatives.values())
                or any(folder==e["shared"] and e["group"] for e in self.box.files.values()))

    def applies(self,r,i):
        c=r["condition"]
        if not r["manual"]:
            return c==self.fingerprint(i)
        return ((not c["kind"] or i["kind"]==c["kind"])
                and self.norm(c["keyword"]) in self.norm(Path(i["name"]).stem))

    def recommend(self,i,rows):
        if i["hold"]:
            return
        hits=[r for r in rows if r["enabled"] and self.applies(r,i) and self.allowed(r["target"],i)]
        chosen=[r for r in hits if r["manual"]] or hits
        if not chosen:
            return
        targets={r["target"] for r in chosen}
        folder=chosen[0]["target"]
        detected=i["_detected"]
        conflict=(len(targets)>1 or (i["candidates"] and not detected)
                  or (folder.startswith(BASE) and detected and folder.split("/")[2]!=detected))
        if conflict:
            i["target"]=""
            i["recommendation"]="需核对规则"
            i["reasons"].append("项目线索或规则存在冲突，未预选位置。")
            for r in chosen:
                i["reasons"].append(self.title(r["condition"])+" → "+r["target"])
            return
        i["target"]=folder
        if folder.startswith(BASE):
            i["project"]=folder.split("/")[2]
        r=chosen[0]
        tag="自定义规则" if r["manual"] else "确认习惯 · "+str(r["count"])+" 次"
        i["recommendation"]=tag
        i["reasons"].append(tag+" · "+self.title(r["condition"]))
        if not r["manual"]:
            i["reasons"].append("最近一次确认来自 "+r["example"]+"（"+r["last"]+"）")

    def listing(self):
        rows=self.read()
        rev=digest(rows)
        for r in rows:
            r["title"]=self.title(r["condition"])
            names=self.matches(r)
            r["hits"]=len(names)
            r["examples"]=names[:10]
        return dict(items=rows,rev=rev,kinds=self.kinds)

    def matches(self,rule):
        return [i["name"] for i in self.box.files.values()
                if not i["hold"] and self.applies(rule,i) and self.allowed(rule["target"],i)]

    def preview(self,args):
        self.pending.clear()
        rows=self.read()
        rev=digest(rows)
        if args.get("rev")!=rev:
            raise ValueError("规则或归档记录已更新，请重新打开规则管理")
        action,key=args.get("action"),args.get("id","")
        current=next((r for r in rows if r["id"]==key),None)
        if action not in ACTIONS or not current and (key!="" or action!="save"):
            raise ValueError("规则操作无效")
        if action=="save":
            if current and not current["manual"]:
                raise ValueError("请新建自定义规则，或停用原有习惯")
            keyword,kind,target=(args.get(k) for k in ("keyword","kind","target"))
            if (not isinstance(keyword,str) or len(self.norm(keyword))<2 or len(keyword)>80
                    or any(ord(x)<32 for x in keyword)):
                raise ValueError("文件名关键词需包含至少两个文字或数字，最多 80 个字符")
            if kind not in ["",*self.kinds] or not isinstance(target,str) or not self.allowed(target):
                raise ValueError("请从已登记的分类和目录中选择")
            self.box._check_folder(target)
            condition=dict(keyword=keyword.strip(),kind=kind)
            if any(r["manual"] and r["id"]!=key and r["target"]==target
                   and self.norm(r["condition"]["keyword"])==self.norm(keyword) and r["condition"]["kind"]==kind for r in rows):
                raise ValueError("已存在相同规则")
            rule=dict(id=key or "manual-"+secrets.token_hex(12),manual=True,condition=condition,
                      target=target,enabled=current["enabled"] if current else True)
        else:
            if (action=="delete" and not current["manual"]) or (action=="forget" and current["manual"]):
                raise ValueError("操作不适用于此规则")
            rule=dict(current)
            if action in ("enable","disable"):
                rule["enabled"]=action=="enable"
        matches=self.matches(rule)
        token=secrets.token_urlsafe(28)
        self.pending[token]=(rev,action,rule,time.monotonic()+300)
        return dict(token=token,action=ACTIONS[action],title=self.title(rule["condition"]),target=rule["target"],
                    previous=current["target"] if current and action=="save" else "",matches=matches[:5],count=len(matches))

    def confirm(self,args):
        plan=self.pending.pop(args.get("token"),None)
        if not plan or args.get("confirm") is not True or time.monotonic()>plan[3]:
            raise ValueError("规则确认已失效，请重新预览")
        rev,action,r,_=plan
        with closing(self.box.journal.open()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if digest(self._state(db))!=rev:
                raise ValueError("规则或归档记录已变化，请刷新后再试")
            identity=(self.owner,r["id"])
            if action in ("forget","delete"):
                db.execute("DELETE FROM filingRules WHERE owner=? AND id=?",identity)
                if action=="forget":
                    db.execute("DELETE FROM filingSamples WHERE owner=? AND rule=?",identity)
            else:
                spec=encode(dict(condition=r["condition"],target=r["target"])) if r["manual"] else None
                db.execute("INSERT OR REPLACE INTO filingRules VALUES(?,?,?,?)",(*identity,spec,int(r["enabled"])))
        return ACTIONS[action]+"成功。原文件和归档历史均保留。"
