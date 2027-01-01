"""Offline project context. Read a single project's index and small local registries on demand."""
from contextlib import closing
from pathlib import Path, PurePosixPath
from urllib.parse import unquote
from collections import defaultdict, Counter
import json
import os
import re
import sqlite3
import stat

ROOT=Path(__file__).resolve().parents[2]
IA="projects/industrial-automation/"
DB="system/indexes/workplaceSearch/workplace.sqlite"
LABELS={"spec":"需求与协议","bom":"BOM 与采购","io":"I/O 与变量表","plc":"PLC 程序","drawing":"电气图纸",
        "test":"调试与验证","robot":"机器人程序","hmi":"HMI 工程"}
FOCUS={"overview":"项目概览","plc":"PLC 编程","selection":"设备选型","debug":"现场调试","robot":"机器人"}
ORDER={"overview":"spec bom io plc drawing test robot hmi","plc":"plc io spec test drawing hmi robot bom",
       "selection":"spec bom drawing io plc robot hmi test","debug":"test plc io drawing robot hmi spec bom",
       "robot":"robot io plc test spec drawing bom hmi"}
WORDS={"plc":"plc|博图|程序|配方|数据块","selection":"选型|采购|bom|元件|物料|核价|电气",
       "debug":"调试|故障|报警|复测|排查","robot":"机器人|选程|fanuc|pns"}
VERSION=re.compile(r"(?<![a-z])v(\d+(?:\.\d+){0,4})(?!\d)",re.I)
IGNORE=re.compile(r"报废|作废|废弃|示例|(?:^|[_./-])(?:example|sample|demo)(?:[_./-]|\d)|/(?:archive|history|obsolete|discarded|example[^/]*|samples?|\.agents)/",re.I)

def focus_for(task):
    return next((k for k in ("debug","selection","robot","plc") if re.search(WORDS[k],task,re.I)),"overview")

def safe(root,rel):
    p=root
    for part in rel.split("/"):
        if not part or part in (".","..") or "\\" in part or ":" in part or os.path.isreserved(part):
            raise ValueError("路径不在本机工作区内")
        p=p/part
        if p.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("跳过目录联接或链接")
    return p

def text(root,rel,limit=131072):
    path=safe(root,rel)
    if not path.is_file() or path.stat().st_size>limit:
        raise ValueError("文件过大或类型不支持")
    with path.open("rb") as f:
        raw=f.read(limit+1)
    if len(raw)>limit:
        raise ValueError("文件已发生变化")
    return raw.decode("utf-8-sig")

def folder(root,key):
    if (not isinstance(key,str) or not key or key.startswith(".") or "/" in key or key.lower()=="shared"
        or key!=key.strip() or not safe(root,IA+key).is_dir()):
        raise ValueError("请先选择一个已存在的项目")
    return IA+key+"/"

def area(rel):
    p=rel.casefold()
    name=p.rsplit("/",1)[-1]
    ext=name.rsplit(".",1)[-1]
    if (name in ("readme.md","agents.md") or name.startswith(("~",".")) or
        IGNORE.search("/"+p) or any(x.startswith(".") or x.endswith(".edb") for x in p.split("/")[:-1])):
        return
    if p.startswith("automation/plc/") and (re.fullmatch(r"z?ap\d+(?:_\d+)?|acd|s7p|project|scl|st|awl|l5x|l5k|prg|s7dcl",ext)
        or ("backups/" in p and ext in ("zip","7z","rar"))):
        return "plc"
    if p.startswith("automation/robot/") and ext in ("ls","tp","src","mod","jbi","urp","script","zip","rar","7z"):
        return "robot"
    if p.startswith("automation/hmi/") and ext in ("hmi","emtp","mtp","exob","cxp","zip","7z","rar"):
        return "hmi"
    if p.startswith("electrical/") and ext in ("elk","zw1","dwg","dxf") and "/bom/" not in p:
        return "drawing"
    if ext not in ("xlsx","xls","xlsm","pdf","csv","txt","md","doc","docx","xml","json","pptx","tsv"):
        return
    if p.startswith("commissioning/"):
        if "/reuse/" in p or "/audits/" in p or "plan." in name or "计划" in name:return
        if ext not in ("xml","json") or "report" in p:return "test"
        return
    if p.startswith("electrical/bom/") or re.search("bom|物料清单|采购清单|设备清单",name):return "bom"
    if p.startswith("automation/ioandnetwork/") or re.search(r"点表|信号定义|变量表|(?:^|[^a-z])i[_ -]?o(?:[^a-z]|$)",name):return "io"
    if p.startswith("requirements/") or re.search("技术协议|技术要求|需求书",name):return "spec"
    if p.startswith("electrical/") and ext=="pdf" and not re.search("手册|说明书",name):return "drawing"
    if "调试记录" in name:return "test"

def index(root,prefix):
    uri=safe(root,DB).as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri,uri=True,timeout=.4)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        info=json.loads(db.execute("SELECT report FROM info").fetchone()[0])
        rows=db.execute("SELECT path,bytes,mtime FROM files WHERE path>=? AND path<? AND aux=0 ORDER BY path",
                        (prefix,prefix[:-1]+"0")).fetchall()
    return info,[(p,n,t) for p,n,t in rows if p.startswith(prefix) and "\\" not in p and not {"",".",".."}.intersection(p.split("/"))]

def valid(root,path,n,t):
    try:
        st=safe(root,path).stat()
        return stat.S_ISREG(st.st_mode) and st.st_size==n and int(st.st_mtime)==t
    except (OSError,ValueError):
        return False

def registry(root,prefix,task,focus,issues):
    """Rank small registry entries, never expand whole collections or follow links."""
    import importlib.util
    spec=importlib.util.spec_from_file_location("briefRegistry",safe(root,"system/indexes/workplaceSearch/knowledge.py"))
    reg=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reg)
    rows=[]
    def warn(*args):
        if "部分登记格式异常，请检查知识库" not in issues:issues.append("部分登记格式异常，请检查知识库")
    for path in reg.INDEXES:
        try:
            rows.extend(reg.parse(path,text(root,path,524288),warn))
        except (OSError,ValueError):
            if path not in getattr(reg,"OPTIONAL",()):issues.append("登记不可读 · "+path)
    codes=Counter(r.code for r in rows)
    tokens=set(re.findall(r"[a-z]+\d*|\d{3,}|[\u4e00-\u9fff]{2,}",task.lower()))
    tokens.update(t for t in ("报警","配方","故障","扫码","安全","选型","触点","接线","核价","版本","地址","选程","归档","验证","汇报","调试","项目归属") if t in task)
    ranked=[]
    for r in rows:
        if r.state in ("已废弃","待审核") or codes[r.code]!=1:continue
        if r.path.startswith("projects/") and not r.path.startswith(prefix):continue
        if not r.path.startswith(("knowledgeBase/","operations/aiRules/",prefix)):continue
        if r.index==reg.TRACKING and not r.path.startswith(prefix) and r.code.lower() not in task.lower():continue
        hay=(r.title+" "+r.tags+" "+r.code).lower()
        score=sum(5 for t in tokens if len(t)>1 and t in hay)
        if r.code.lower() in task.lower():score+=100
        if r.path.startswith(prefix):score+=4
        if focus in WORDS and re.search(WORDS[focus],hay,re.I):score+=2
        if r.code.startswith("AI-") and focus=="plc" and "验证" in hay:score+=3
        if score:ranked.append((-score,r.code,r))
    hits=[]
    for _,_,r in sorted(ranked):
        try:
            if not safe(root,r.path).is_file():continue
        except (OSError,ValueError):continue
        hits.append(dict(code=r.code,title=r.title[:78],check=r.check[:100],state=r.state,path=r.path))
        if len(hits)==4:break
    return hits

def version(value):
    m=VERSION.search(value)
    return "V"+m[1] if m else ""

def build(root,key,task="",focus="",plan=None,with_links=True):
    prefix=folder(root,key)
    if not isinstance(task,str) or len(task)>160 or not isinstance(focus,str) or (focus and focus not in FOCUS):
        raise ValueError("请检查任务和项目范围")
    focus=focus or focus_for(task)
    issues=[]
    try:info,rows=index(root,prefix)
    except (OSError,ValueError,TypeError,sqlite3.Error):
        raise ValueError("本机索引不可用，请先更新统一索引") from None
    if any(str(e[0]).replace("\\","/").startswith(prefix) for e in info.get("errors",[]) if e):
        issues.append("部分目录未能索引，需核对读取权限")
    if not rows:issues.append("该项目暂无索引记录，请核对目录并刷新索引")
    intro=prefix+"README.md"
    try:body=text(root,intro)
    except (OSError,ValueError):
        body=""
    if not body.strip():issues.append("项目说明缺失、过大或不可读")
    title=(body.splitlines() or [""])[0].lstrip("# ").strip()[:96] or key
    from posixpath import normpath
    links=set()
    for url in re.findall(r"\]\(([^)\n]+)\)",body)[:80]:
        rel=unquote(url.split("#")[0]).replace("\\","/").strip("<>")
        if not rel or ":" in rel or rel.startswith("/"):continue
        path=normpath(prefix+rel)
        if not path.startswith(prefix) or path in links:continue
        links.add(path)
        try:safe(root,path)
        except (OSError,ValueError):issues.append("说明链接不可用 · "+path[len(prefix):][:140])
    try:
        meta=json.loads(text(root,"system/tiaManager/projectMap.json",8388608))
        if not all(isinstance(meta.get(x),list) for x in ("rows","vm")):raise ValueError()
    except (OSError,ValueError,AttributeError):
        meta={}
        issues.append("博图盘点不可用，暂不判断登记版本")
    # Quote only known technical tokens from the project description, not free-form instructions.
    visible=re.sub(r"\]\([^)]*\)","]",body)
    hints=list(dict.fromkeys(m[0].upper() for m in re.finditer(
        r"(?<![A-Za-z0-9])(?:S7[- ]?(?:1200|1500|300|400)|CPU ?1[25]\d{2}[A-Z]*|6ES7[\dA-Z-]{5,}|Modbus(?: TCP| RTU)?|PROFINET|EtherCAT|WinCC(?: Unified)?|EPLAN|TIA Portal(?: V\d+)?|FANUC|ABB|KUKA|PLC|HMI)(?![a-z0-9])",visible,re.I)))[:10]
    versions=[]
    obsolete=set()
    indexed={p:(n,t) for p,n,t in rows}
    confirmed=set()
    for vm,pattern in [(False,"用户确认的最新本机归档"),(True,"用户确认当前使用的虚拟机工作工程")]:
        label="虚拟机工作工程" if vm else "本机归档"
        found=set()
        for r in meta.get("vm" if vm else "rows",[]):
            if not isinstance(r,dict) or r.get("project" if vm else "key")!=key:continue
            path=r.get("path")
            if not isinstance(path,str) or not path:continue
            if not vm and (not path.startswith(prefix) or ".." in path.split("/") or "\\" in path):continue
            if "报废" in str(r.get("status")) or re.search("报废|作废|废弃|/obsolete/|/discarded/",path.replace("\\","/"),re.I):
                obsolete.add(path)
            elif pattern in str(r.get("note","")):found.add(path)
        found-=obsolete
        if len(found)>1:issues.append(label+"存在多个当前登记，请核对博图清单")
        for path in sorted(found)[:3]:
            name=re.split(r"[\\/]",path)[-1]
            ok=vm or path in indexed and valid(root,path,*indexed[path])
            if not ok:issues.append("已登记归档未索引、缺失或已变化 · "+name)
            if not vm and ok:confirmed.add(path)
            if IGNORE.search(path.replace("\\","/")):issues.append(label+"登记名称含示例或历史标记，请检查用途")
            versions.append(dict(label=label,name=name,version=version(name),path=path if not vm and ok else "",vm=vm,ok=ok))
    plan=plan if isinstance(plan,dict) else {}
    work=str(plan.get("version",""))[:90]
    if work:versions.insert(0,dict(label="手工登记",name=work,version=version(work),path="",vm=False,ok=True))
    if len({r["version"] for r in versions if r["version"]})>1:
        issues.append("登记版本标识不同，请核对变更记录与归档内容。文件名差异不能证明程序不同")
    referenced={p for p in links if re.search(r"\.zap\d+$",p,re.I)}
    if referenced and confirmed and not referenced.intersection(confirmed):
        issues.append("项目说明引用的归档与当前登记未重合，请核对文档版本")
    grouped=defaultdict(list)
    tables=[]
    for path,n,t in rows:
        if path in obsolete:continue
        rel=path[len(prefix):]
        kind="plc" if path in confirmed and re.search(r"\.zap\d+(?:_\d+)?$",rel,re.I) else area(rel)
        if not kind:continue
        native=bool(re.search(r"\.(?:z?ap\d+|s7p|acd|elk|zw1)$",rel,re.I))
        priority=(path in confirmed,path in links,native,not re.search("备份|副本|草稿|估算|预算|backup_",rel,re.I),t)
        grouped[kind].append((priority,path,n,t))
        if kind in ("io","bom") and rel.lower().endswith((".csv",".tsv",".xlsx")):
            tables.append(dict(path=path,kind=kind))
    categories=[]
    for kind in ORDER[focus].split():
        pool=sorted(grouped[kind],reverse=True)
        examples=[]
        for rank,path,n,t in pool[:6]:
            if not n or not valid(root,path,n,t):
                issues.append("文件为空或索引已变化 · "+path[len(prefix):][:140])
                continue
            examples.append(dict(path=path,mtime=t,source="当前登记" if rank[0] else "说明引用" if rank[1] else "索引候选"))
            if len(examples)==3:break
        categories.append(dict(key=kind,label=LABELS[kind],count=len(pool),examples=examples))
    if len(tables)>160:issues.append("表格选项仅显示前 160 份，请从项目搜索核对其余资料")
    if grouped["plc"] and not confirmed:
        issues.append("有 PLC 候选文件，尚未核实当前归档")
    checks=registry(root,prefix,task,focus,issues) if with_links else []
    todos=[str(t.get("text",""))[:100] for t in plan.get("tasks",[]) if isinstance(t,dict) and not t.get("done")][:3]
    out=dict(key=key,name=title,hints=hints,focus=focus,label=FOCUS[focus],status=plan.get("status","未登记"),todos=todos,
             index=info.get("updated"),inventory=meta.get("time"),categories=categories,tables=tables[:160],
             versions=versions,issues=issues[:18],more=max(0,len(issues)-18),checks=checks,readme=bool(body))
    out["summary"]=summary(out)
    return out

def summary(d):
    lines=[d["name"]+" ("+d["key"]+") · "+d["label"]+" · 本地只读，现场版本未核实",
           "索引 "+str(d["index"] or "未知")+" · 博图盘点 "+str(d["inventory"] or "无")]
    if d["hints"]:lines.append("项目说明线索（待核） "+" · ".join(d["hints"]))
    if d["status"]!="未登记":lines.append("项目状态 "+str(d["status"]))
    lines.extend(v["label"]+" "+v["name"][:85]+("" if v["ok"] else "（需核对）") for v in d["versions"])
    for item in d["categories"]:
        if item["examples"]:
            f=item["examples"][0]
            lines.append(item["label"]+" · "+f["source"]+" · "+f["path"].split("/",3)[3][:140])
    unseen=[r["label"] for r in d["categories"] if not r["examples"]]
    if unseen:lines.append("未见可用候选（按范围复核） "+"、".join(unseen))
    lines.extend("核对 "+s[:110] for s in d["issues"][:4])
    lines.extend("待办 "+s for s in d["todos"][:2])
    lines.extend(r["code"]+" "+r["state"]+" · "+r["check"][:65] for r in d["checks"])
    return "\n".join(lines)[:1900]

def spreadsheet(path):
    """Read a bounded first sheet. No macros, formulas, external resources or extraction."""
    import csv,io,zipfile
    from xml.etree import ElementTree as ET
    with path.open("rb") as f:
        raw=f.read(4_194_305)
    if len(raw)>4_194_304:raise ValueError("仅支持 4 MB 内的表格")
    if path.suffix.lower()!=".xlsx":
        try:s=raw.decode("utf-8-sig")
        except UnicodeError:s=raw.decode("gb18030")
        delim="\t" if path.suffix.lower()==".tsv" or "\t" in s[:200] else ","
        for i,row in enumerate(csv.reader(io.StringIO(s),delimiter=delim,strict=True),1):
            if i>5000 or len(row)>128:raise ValueError("请将表格缩小至 5000 行、128 列内")
            yield i,dict(enumerate(row))
        return
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        def xml(key):
            entry=z.getinfo(key)
            if entry.file_size>4_194_304 or entry.flag_bits&1:raise ValueError("不支持加密或过大的工作表")
            b=z.read(entry)
            if b"\0" in b or b"<!" in b.upper():raise ValueError("不支持特殊 XML 声明")
            return ET.fromstring(b)
        sheet=xml("xl/workbook.xml").find("./{*}sheets/{*}sheet")
        if sheet is None or sheet.get("state","visible")!="visible":raise ValueError("首张工作表不存在或已隐藏")
        rid=next((v for k,v in sheet.attrib.items() if k.endswith("}id")),None)
        target=next((r.get("Target","") for r in xml("xl/_rels/workbook.xml.rels")
                     if rid and r.get("Id")==rid and r.get("TargetMode")!="External"),"")
        if not re.fullmatch(r"(?:/xl/)?worksheets/sheet\d+\.xml",target):raise ValueError("不支持该工作表结构")
        shared=[]
        def value(node):return "".join(t.text or "" for t in node.iterfind(".//{*}t"))
        if "xl/sharedStrings.xml" in z.namelist():shared=[value(x) for x in xml("xl/sharedStrings.xml")]
        for i,row in enumerate(xml("xl/"+target.removeprefix("/xl/")).iterfind("./{*}sheetData/{*}row"),1):
            if i>5000:raise ValueError("请将表格缩小至 5000 行内")
            cells={}
            for c in row.iterfind("{*}c"):
                col=re.match("[A-Z]+",c.get("r",""))
                if not col:continue
                v=c.findtext("{*}v","")
                if c.find("{*}f") is not None or c.get("t")=="e":v=None
                elif c.get("t")=="s":
                    ix=int(v)
                    if not 0<=ix<len(shared):raise ValueError("无效的共享字符串")
                    v=shared[ix]
                elif c.get("t")=="inlineStr":v=value(c)
                cells[col[0]]=v
            yield int(row.get("r",i)),cells

def records(path,kind):
    import unicodedata
    def norm(v):return re.sub(r"[\s%]+","",unicodedata.normalize("NFKC",v or "")).upper()
    headers=(("地址|PLC地址|I/O地址|IO地址|ADDRESS|逻辑地址|点位地址|点位","信号名称|变量名称|变量名|信号名|名称|NAME|变量|信号|TAG|功能描述|点位名称")
             if kind=="io" else ("订货号|物料编码|物料号|型号|规格型号|产品型号|型号规格|ORDERNO|PARTNUMBER|货号","数量|QTY|QUANTITY|采购数量|用量|总数量"))
    data={}
    seen=set()
    duplicate=set()
    keytype="地址"
    def header(v):return re.sub(r"[.。]+","",norm(v))
    skipped=0
    keys=None
    for number,row in spreadsheet(path):
        if keys is None:
            matches=[[k for k,v in row.items() if header(v) in group.split("|") or
                      (v and any(header(part) in group.split("|") for part in v.splitlines()))] for group in headers]
            if all(matches):
                if any(len(m)!=1 for m in matches):raise ValueError("表头存在多个候选列，请先选取唯一的对照列")
                keys=[m[0] for m in matches]
                if kind=="bom":
                    col=header(row[keys[0]])
                    keytype="订货号" if any(t in col for t in ("订货号","ORDERNO","PARTNUMBER")) else "物料编码" if "物料" in col else "型号"
                continue
            # Headerless Boolean tag export: adjacent symbol, type and bit address.
            if kind!="io":continue
            cols=sorted(row)
            pairs=[(cols[j+1],cols[j-1]) for j in range(1,len(cols)-1)
                   if norm(row[cols[j]])=="BOOL" and re.fullmatch(r"[IQM]\d+\.[0-7]",norm(row[cols[j+1]]))]
            if not pairs:continue
            if len(pairs)>1:raise ValueError("表中有多组地址，请拆成单组后比较")
            keys=pairs[0]
        left,right=(row.get(k,"") for k in keys)
        if not row or not any(v not in ("",None) for v in row.values()):continue
        if any(str(v).lstrip().startswith("=") for v in (left,right)):
            skipped+=1
            continue
        key=norm(left)
        if (not key or not norm(right) or len(key)>120 or len(str(right))>180 or
            (kind=="io" and not re.fullmatch(r"[IQM]\d+\.[0-7]",key)) or
            (kind=="bom" and not re.fullmatch(r"\d+(?:\.\d+)?",norm(right)))):
            skipped+=1
            continue
        if key in seen:
            data.pop(key,None)
            skipped+=1+(key not in duplicate)
            duplicate.add(key)
            continue
        seen.add(key)
        data[key]=(str(right).strip(),number)
    if keys is None:raise ValueError("未识别唯一表头，请使用地址与信号名称，或型号与数量")
    if not data:raise ValueError("没有可比的唯一行，请检查公式、重复键和表头")
    return data,skipped,keytype

def compare(root,key,paths):
    prefix=folder(root,key)
    if not isinstance(paths,list) or len(paths)!=2 or not all(isinstance(p,str) for p in paths) or paths[0]==paths[1]:
        raise ValueError("请选择两份不同的同类表格")
    _,rows=index(root,prefix)
    allowed={p:(n,t) for p,n,t in rows if p.lower().endswith((".xlsx",".csv",".tsv"))}
    kind=area(paths[0][len(prefix):])
    if kind not in ("io","bom") or not all(p in allowed and area(p[len(prefix):])==kind and valid(root,p,*allowed[p]) for p in paths):
        raise ValueError("仅能核对当前项目内未变动的两份同类表格，请刷新索引并重选")
    import csv,zipfile
    from decimal import Decimal
    from xml.etree import ElementTree as ET
    try:
        (a,x,ka),(b,y,kb)=[records(safe(root,p),kind) for p in paths]
    except (UnicodeError,KeyError,IndexError,ET.ParseError,zipfile.BadZipFile,csv.Error,RuntimeError,OverflowError,OSError) as e:
        raise ValueError("无法读取该表，建议另存为 UTF-8 CSV 再比对") from e
    if not all(valid(root,p,*allowed[p]) for p in paths):raise ValueError("表格已变化，请更新索引")
    if ka!=kb:raise ValueError("两表对照列不同，请使用相同的订货号、型号或编码列")
    def equal(u,v):
        if kind=="bom":return Decimal(u)==Decimal(v)
        return u==v
    diff=[k for k in sorted(a.keys() & b.keys()) if not equal(a[k][0],b[k][0])]
    left=sorted(a.keys()-b.keys())
    right=sorted(b.keys()-a.keys())
    def label(row):
        return "第 "+str(row[1])+" 行 · "+row[0] if row else "未匹配"
    return dict(column=ka,common=len(a.keys()&b.keys()),changed=len(diff),left=len(left),right=len(right),skipped=[x,y],
        rows=[dict(key=k,a=label(a.get(k)),b=label(b.get(k))) for k in (diff+left+right)[:24]])


def context(root,key,task,with_links=True):
    import importlib.util
    spec=importlib.util.spec_from_file_location("briefPersonal",safe(root,"system/workplaceHub/personal.py"))
    lib=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lib)
    folder(root,key)
    user=lib.Personal(root/"system/workplaceHub/.personal")
    plan={}
    try:
        user.safe()
        if user.path.is_file():
            with closing(sqlite3.connect(user.path.as_uri()+"?mode=ro",uri=True,timeout=.3)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                row=db.execute("SELECT status,version,tasks FROM plans WHERE project=?",(key,)).fetchone()
                if row:plan=dict(status=row[0],version=row[1],tasks=json.loads(row[2]))
    except (OSError,ValueError,sqlite3.Error):
        plan={}
    return build(root,key,task,plan=plan,with_links=with_links)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",required=True)
    parser.add_argument("--task",default="")
    parser.add_argument("--json",action="store_true")
    args=parser.parse_args()
    try:
        result=context(ROOT,args.project,args.task)
    except (ValueError,OSError,sqlite3.Error) as exc:
        parser.error("请核对项目代号、索引和访问权限。"+str(exc))
    print(json.dumps(result,ensure_ascii=False) if args.json else result["summary"])
