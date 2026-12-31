"""Read-only TIA file inspection. Writes metadata in this tool directory only."""
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
AP=re.compile(r"\.ap(\d{1,2}(?:_\d+)?)$",re.I)
ZAP=re.compile(r"\.zap(\d{1,2}(?:_\d+)?)$",re.I)
DIGEST=re.compile("[0-9a-f]{64}")
MAX_ENTRY=4*1024*1024
GROUPS={"siemensFramework":"通用资料 · 西门子框架与学习测试","independentTest":"独立试验工程",
        "retired":"已报废 · 禁止作为复用依据"}
def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def normal(path):
    return not path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def save(path,obj):
    text=obj if isinstance(obj,str) else json.dumps(obj,ensure_ascii=False,indent=2)
    with tempfile.NamedTemporaryFile("w",encoding="utf-8",dir=path.parent,delete=False) as stream:
        stream.write(text)
    Path(stream.name).replace(path)


def files(base,issues):
    pending=[base]
    while pending:
        directory=pending.pop()
        try:
            if not normal(directory):
                continue
            with os.scandir(directory) as items:
                for e in items:
                    if e.name.startswith((".","~$")) or e.name in ("node_modules","__pycache__"):
                        continue
                    if e.stat(follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                        continue
                    if e.is_dir(follow_symlinks=False):
                        pending.append(Path(e.path))
                    elif e.is_file(follow_symlinks=False):
                        yield Path(e.path)
        except OSError as exc:
            issues.append(str(exc))


def metadata(raw):
    check(len(raw)<=MAX_ENTRY and b"<!DOCTYPE" not in raw.upper(),"AP 入口格式不支持")
    node=ET.fromstring(raw)
    check(node.get("Type")=="Project","未识别 AP 项目头")
    return node.get("Name",""),node.get("ProjectCompatibilityVersion",""),hashlib.sha256(raw).hexdigest()


def row(p,member,raw,data,package):
    name,compat,ap=metadata(raw)
    path=p.relative_to(ROOT).as_posix()
    key=path.split("/")[2] if path.startswith("projects/industrial-automation/") else "intake"
    version=AP.search(member)[1].replace("_",".")
    note=""
    if compat and not (compat+".").startswith(version+"."):
        note+=" 入口后缀与兼容版本需核对"
    if not data:
        note+=" 未取得工程数据校验值"
    return dict(key=key,path=path,member=member,name=name,compat=compat,tia=version,
                ap=ap,data=data,package=package,note=note.strip(),report="",snapshots=[])


def read_zip(p):
    with zipfile.ZipFile(p,metadata_encoding="gb18030") as z:
        projects=[i for i in z.infolist() if AP.search(i.filename) and not i.is_dir()]
        if not projects:
            check(not ZAP.search(p.name),"归档中没有发现 AP 入口")
            return []
        members={e.filename.replace("\\","/").lower():e for e in z.infolist()}
        result=[]
        package=digest(p)
        for item in projects:
            check(item.file_size<=MAX_ENTRY,"AP 入口过大")
            name=item.filename.replace("\\","/")
            folder=name[:-len(name.split("/")[-1])]
            plf=members.get((folder+"System/PEData.plf").lower())
            data=""
            if plf and plf.file_size<2**31:
                with z.open(plf) as f:
                    data=hashlib.file_digest(f,"sha256").hexdigest()
            result.append(row(p,name,z.read(item),data,package))
        return result


def tar(p,member=None):
    exe=Path(os.environ["SystemRoot"])/"System32/tar.exe"
    cmd=[str(exe),"-tf" if member is None else "-xOf",str(p)]
    if member:
        check(not any(c in member for c in "*?[]"),"包内路径有通配符")
        cmd.extend(["--",member])
    # Only read the selected member through stdout, never extract files onto disk.
    with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        import threading
        timer=threading.Timer(65,proc.kill)
        timer.start()
        try:
            limit=MAX_ENTRY if member and AP.search(member) else 32*1024*1024
            h=hashlib.sha256() if member and member.lower().endswith(".plf") else None
            if h is not None:
                while part:=proc.stdout.read(1048576):
                    h.update(part)
                data=h.hexdigest()
            else:
                data=proc.stdout.read(limit+1)
                if len(data)>limit:
                    proc.kill()
                    raise ValueError("目录或 AP 内容过大")
            check(proc.wait()==0,"tar 未能完整读取")
            return data
        finally:
            timer.cancel()


def read_tar(p):
    raw=tar(p)
    try:
        text=raw.decode("utf-8")
    except UnicodeError:
        text=raw.decode("gb18030")
    names=text.splitlines()
    members={s.lower():s for s in names}
    result=[]
    for name in names:
        if AP.search(name):
            folder=name[:-len(name.split("/")[-1])]
            plf=members.get((folder+"System/PEData.plf").lower())
            result.append(row(p,name,tar(p,name),tar(p,plf) if plf else "",digest(p)))
    return result


def reports():
    folder=HERE/"incoming"
    if not folder.exists():
        return []
    check(normal(folder),"盘点目录不能是联接")
    latest={}
    for path in sorted(folder.glob("vm_*.json")):
        check(normal(path) and path.stat().st_size<=64*1024*1024,"清单路径或大小异常")
        report=json.loads(path.read_text("utf-8-sig"))
        check(report["schema"]==1 and isinstance(report["rows"],list),"盘点格式错误")
        for r in report["rows"]:
            check(isinstance(r["path"],str) and (AP.search(r["path"]) or ZAP.search(r["path"])),"清单路径异常")
            for field in ("ap","package","data"):
                check(not r[field] or DIGEST.fullmatch(r[field]),"清单哈希异常")
        report["source"]=path.name
        latest[report["computer"].casefold()]=report
    return list(latest.values())


def match(vm,local_rows):
    # A name or a shared AP header is never sufficient evidence for a version.
    options=[]
    for r in local_rows:
        if vm["package"] and vm["package"]==r["package"]:
            score,label=4,"完整归档一致"
        elif vm["ap"] and vm["data"] and (vm["ap"],vm["data"])==(r["ap"],r["data"]):
            score,label=3,"入口及 PLF 一致"
        elif vm["data"] and vm["data"]==r["data"]:
            score,label=2,"仅 PLF 一致"
        elif vm["ap"] and vm["ap"]==r["ap"]:
            score,label=1,"仅入口一致"
        elif vm["name"] and vm["name"]==r["name"]:
            score,label=0,"仅同名"
        else:
            continue
        options.append((score,label,r))
    if not options:
        return -1,"暂无对应文件",[]
    best=max(v[0] for v in options)
    hits=[v for v in options if v[0]==best]
    label=hits[0][1]
    if best<=1 and vm["data"] and all(v[2]["data"] for v in hits):
        label+="，PLF 不同"
    return best,label,[v[2] for v in hits]


def history():
    folder=HERE/"assignments"
    if not folder.exists():
        return {}
    check(normal(folder),"登记目录不能是联接")
    events={}
    for p in sorted(folder.glob("*.json")):
        check(normal(p),"登记文件不能是联接")
        item=json.loads(p.read_text("utf8"))
        events[item["id"]]=item
    return events


def identifier(machine,row):
    uid=[machine.casefold(),row["path"].casefold(),row["ap"],row["data"],row["package"]]
    return hashlib.sha256(json.dumps(uid).encode()).hexdigest()[:16]


def merge(local_info, inventories, assignments):
    local_rows=local_info["rows"]
    for r in local_rows:
        if r['key']=="intake":
            r["id"]=identifier("local",r)
            bind=assignments.get(r["id"],{})
            r["assigned"]=bind.get("project","")
    vm_rows=[]
    for report in inventories:
        for vm in report["rows"]:
            ident=identifier(report["computer"],vm)
            binding=assignments.get(ident,{})
            score,label,choices=match(vm,local_rows)
            keys={x.get("assigned") or x["key"] for x in choices}
            target=binding.get("project","")
            status=("路径推定" if binding.get("basis")=="path" else "人工登记") if target else "待确认"
            if target and score>=3 and keys and target not in keys and "intake" not in keys:
                status="登记与文件匹配冲突"
            if target=="retired":
                status="已报废"
                choices=[]
                label="只保留记录，不参与版本推荐"
            if not target and score>=3 and len(keys)==1 and "intake" not in keys:
                target=next(iter(keys))
                status="按文件匹配"
            # A shared header across customers must not imply a cross-project version link.
            if target and target!="retired" and score<3:
                choices=[r for r in choices if (r.get("assigned") or r["key"])==target]
                if not choices:
                    label="本类暂无本机工程对应项"
            vm_rows.append(dict(vm,id=ident,computer=report["computer"],source=report["source"],
                                status=status,project=target,reason=label,score=score,
                                candidates=[r["path"] for r in choices],note=binding.get("note","")))
    return vm_rows


def assign(doc,ident,key,note,basis="manual"):
    check(key in doc["projects"] or key=="pending","请使用现有项目代号或 pending")
    check(note.strip(),"请填写确认来源")
    matches=[r for r in doc["vm"]+doc["rows"] if r.get("id")==ident]
    check(len(matches)==1,"请核对本次盘点记录 ID")
    row=matches[0]
    dest=HERE/"assignments"
    dest.mkdir(exist_ok=True)
    check(normal(dest),"登记目录不能是联接")
    check(basis in ("manual","path"),"不支持的登记来源")
    event=dict(id=ident,project="" if key=="pending" else key,note=note,basis=basis,
               at=datetime.now().isoformat(timespec="seconds"),path=row["path"],
               source=row.get("source","本机待认领"),computer=row.get("computer","local"),
               ap=row["ap"],data=row["data"],package=row["package"])
    save(dest/(str(time.time_ns())+"_"+ident+".json"),event)


def render(info):
    doc={k:v for k,v in info.items() if k!="tarCache"}
    doc["projects"]={**doc["projects"],**GROUPS}
    inputs=reports()
    doc["vm"]=merge(doc,inputs,history())
    doc["inputs"]=[{k:v for k,v in d.items() if k!="rows"} for d in inputs]
    doc["root"]=str(ROOT)
    text=json.dumps(doc,ensure_ascii=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    check((HERE/"view.html").is_file(),"缺少界面模板")
    save(HERE/"projectMap.json",doc)
    save(ROOT/"tiaManager.html",(HERE/"view.html").read_text("utf8").replace("/*CATALOG*/null",text))
    return doc




def inspect(p):
    if AP.search(p.name):
        folder=p.parent/"System"
        plf=folder/"PEData.plf"
        data=digest(plf) if folder.is_dir() and normal(folder) and plf.is_file() and normal(plf) else ""
        with p.open("rb") as f:
            return [row(p,p.name,f.read(MAX_ENTRY+1),data,"")]
    if p.suffix.lower() in (".rar",".7z"):
        return read_tar(p)
    return read_zip(p)


def local(refresh=False):
    prior=HERE/"local.json"
    previous=json.loads(prior.read_text("utf-8")) if prior.exists() else {}
    cache={} if refresh else previous.get("tarCache",{})
    issues=[]
    rows=[]
    reports={}
    keys={}
    stamps={}
    for p in sorted(files(ROOT/"projects",issues)):
        rel=p.relative_to(ROOT).as_posix()
        parts=rel.split("/")
        try:
            if len(parts)==4 and parts[1]=="industrial-automation" and parts[2]!="shared" and p.name=="README.md":
                keys[parts[2]]=p.read_text("utf-8-sig").splitlines()[0].strip("# ")
            if "/compileReports/" in rel and p.suffix.lower()==".json":
                d=json.loads(p.read_text("utf-8-sig"))
                if isinstance(d,dict):
                    archive=d.get("archive")
                    sha=d.get("sha256") or (archive.get("sha256") if isinstance(archive,dict) else None)
                    if sha:
                        reports[parts[2],sha.lower()]=rel
                continue
            if not (AP.search(p.name) or ZAP.search(p.name) or p.suffix.lower() in {".zip",".rar",".7z"}):
                continue
            old=p.stat()
            stamp=[old.st_mtime_ns,old.st_size]
            is_tar=p.suffix.lower() in {".rar",".7z"}
            if is_tar and cache.get(rel,{}).get("stamp")==stamp:
                found=cache[rel]["rows"]
            else:
                found=inspect(p)
            new=p.stat()
            check(stamp==[new.st_mtime_ns,new.st_size],"扫描期间文件有变化，请重试")
            if is_tar:
                stamps[rel]={"stamp":stamp,"rows":found}
            rows.extend(found)
        except Exception as exc:
            issues.append(rel+"  "+str(exc))
    check(rows or not previous.get("rows"),"本机未找到工程，保留原清单")
    for r in rows:
        r["report"]=reports.get((r["key"],r["package"]),"")
        r["snapshots"]=[]
    versions=ROOT/"system/projectVersions"
    if versions.is_dir() and normal(versions):
        for m in files(versions,issues):
            if m.name!="manifest.json": continue
            try:
                doc=json.loads(m.read_text("utf8"))
                check(digest(m)==m.with_name("manifest.sha256").read_text("ascii").strip(),"快照清单校验失败")
                for r in rows:
                    if doc["key"]==r["key"]:
                        rel=r["path"].split("/",3)[-1]
                        if doc["files"].get(rel,{}).get("sha256")== (r["package"] or r["ap"]):
                            r["snapshots"].append(doc["version"])
            except Exception as exc:
                issues.append(str(m)+" "+str(exc))
    result=dict(time=datetime.now().isoformat(timespec="seconds"),projects=keys,rows=rows,
                issues=issues,tarCache=stamps)
    save(prior,result)
    return result


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description="博图工程盘点与版本对照")
    parser.add_argument("--full",action="store_true",help="重读全部 RAR 和 7z")
    parser.add_argument("--import-only",action="store_true",help="仅导入虚拟机盘点")
    parser.add_argument("--assign",nargs=3,metavar=("ID","PROJECT","NOTE"))
    args=parser.parse_args()
    info=json.loads((HERE/"local.json").read_text("utf8")) if args.import_only else local(args.full)
    doc=render(info)
    if args.assign:
        assign(doc,*args.assign)
        doc=render(info)
    print(f"本机记录 {len(doc['rows'])}   虚拟机记录 {len(doc['vm'])}   扫描异常 {len(doc['issues'])}")
    for r in doc["vm"]:
        print(r["id"],r["status"],r["project"],r["path"],r["reason"])
