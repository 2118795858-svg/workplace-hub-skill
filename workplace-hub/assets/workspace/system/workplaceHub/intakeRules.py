"""Local evidence for intake suggestions. Never load code from the inbox."""
from pathlib import Path
import re
import subprocess
import sys
import unicodedata
import zipfile

ROUTES={
 "采购清单":"electrical/bom/procurement","成本预算":"electrical/bom/estimation",
 "电气图纸":"electrical/drawings","机械图纸":"mechanical","I/O 点表":"automation/ioAndNetwork",
 "博图归档":"automation/plc/backups","EPLAN 归档":"electrical/eplan/backups",
 "PLC 工程压缩包":"automation/plc/backups","PLC 源程序":"automation/plc/source",
 "PLC 单文件工程":"automation/plc/source","PLC 文档":"automation/plc/documentation","PLC 导出":"automation/plc/exports",
 "机器人程序":"automation/robot","HMI 资料":"automation/hmi","调试记录":"commissioning",
 "技术协议":"requirements","设计方案":"design","项目参考":"references"}
SUPPORTED=set("pdf doc docx xls xlsx ppt pptx csv md txt png jpg jpeg dwg dxf stp step edz eds gsd gsdml esi xml zw1 zip rar 7z scl awl udt st l5x l5k acd ls tp".split())
PARTS="shared/electrical-design/eplan/parts/"
DEV="shared/devices/"
MODEL_EXTRA={
 "s71200":("plc","siemens","s71200","S7-1200"),
 "s71500":("plc","siemens","s71500","S7-1500"),
}


def norm(s):
    return re.sub(r"[\W_]+","",unicodedata.normalize("NFKC",s).casefold())


def hint(p,search):
    ext=p.suffix.lower()
    try:
        if ext==".pdf":
            with p.open("rb") as f:
                if b"%PDF-" not in f.read(1024):
                    return None
            # Isolate the optional PDF reader. No rendering, links, embedded files or OCR.
            out=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(Path(__file__).resolve()),str(p)],
                timeout=8,check=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW)
            return out.stdout.decode("utf8").strip() or None
        if ext==".xlsx" and p.stat().st_size<=2_000_000:
            return search.sheet_words(p)[:6000]
        if ext in (".txt",".md",".csv",".eds",".xml",".gsdml",".scl",".st",".udt",".awl",".l5x",".l5k",".ls",".docx"):
            if ext==".docx":
                if p.stat().st_size>8_000_000:
                    return ""
                with zipfile.ZipFile(p) as z,z.open("word/document.xml") as f:
                    return re.sub("<[^>]*>"," ",f.read(64000).decode("utf-8","ignore"))[:6000]
            with p.open("rb") as f:
                raw=f.read(24000)
            if raw.startswith((b"\xff\xfe",b"\xfe\xff")):
                return raw.decode("utf-16","ignore")[:6000]
            try:
                return raw.decode("utf-8-sig")[:6000]
            except UnicodeError:
                return raw.decode("gb18030","ignore")[:6000]
    except Exception:
        # Invalid Office files must not prevent the rest of the scan.
        return None
    return ""


def project_hits(projects,text):
    found={}
    for key,name in projects.items():
        for label in [key,name]:
            term=norm(label)
            if len(term)>=2 and term in text and len(term)>len(found.get(key,"")):
                found[key]=term
    return {k for k,t in found.items() if not any(t!=u and t in u for u in found.values())}



PACKS={"zip","7z","rar"}
ENTRY=re.compile(r"(.+)\.(z?ap(\d+(?:_\d+)?)|acd|s7p)$",re.I)
SOURCE={"scl","awl","udt","st"}
EXPORT={"l5x","l5k"}
PLC_PACK="PLC 工程压缩包"


def series_name(name):
    # Compare a complete engineering name, ignoring a trailing version only.
    name=Path(name).name
    name=re.sub(r"\.(?:z?ap\d+(?:_\d+)?|zip|7z|rar|acd|s7p)$","",name,flags=re.I)
    name=re.sub(r"(?i)(?:^|[ _.-])v(?:er)?\d+(?:[._-]\d+)*(?:[ _.-]\d{6,})?$","",name)
    key=norm(name)
    if len(key)<5 or re.fullmatch(r"(?:project|plc|station|test|demo|backup|program|automation|项目|工程|新建项目)\d*|\d+",key):
        return ""
    return key


def project_series(projects,tia,records):
    aliases={}
    def add(name,key):
        stem=series_name(name)
        if stem and key in projects:
            aliases.setdefault(stem,set()).add(key)
    for row in tia:
        if row.get("status") not in ("已报废","报废","待确认","待确认归属"):
            add(row.get("name") or row.get("path",""),row.get("key"))
    for r in records:
        if r.path.startswith("projects/industrial-automation/") and "/automation/plc/" in r.path:
            if ENTRY.fullmatch(r.name) or r.ext in PACKS and "/plc/backups/" in r.path:
                add(r.name,r.path.split("/")[2])
    return aliases


def archive_names(p):
    """List only. No unpack, execution, password prompt or nested inspection."""
    import os
    import threading
    exe=Path(os.environ["SystemRoot"])/"System32/tar.exe"
    cap=4*1024*1024
    with subprocess.Popen([str(exe),"-tf",str(p)],stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        timer=threading.Timer(5,proc.kill)
        timer.start()
        try:
            raw=proc.stdout.read(cap+1)
            if len(raw)>cap or raw.count(b"\n")>25000:
                raise ValueError("清单过大")
            if proc.wait()!=0:
                raise ValueError("目录不可读")
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
    return raw.decode("utf8","replace").splitlines()


def inspect_pack(path):
    try:
        names=archive_names(path)
    except (ValueError,OSError,subprocess.SubprocessError):
        return "压缩归档","","","无法完整读取清单，可能加密、损坏、格式不支持或超过限制，请手动选类",False
    entries=[]
    sources=exports=others=0
    for raw in names:
        name=raw.replace("\\","/")
        if name.startswith("/") or ".." in name.split("/") or ":" in name:
            return "压缩归档","","","包内路径异常，未推荐位置",False
        if name.endswith("/"):
            continue
        base=name.rsplit("/",1)[-1]
        match=ENTRY.fullmatch(base)
        if match:
            entries.append((base,match[3]))
        else:
            ext=base.rpartition(".")[2].lower()
            if ext in SOURCE:
                sources+=1
            elif ext in EXPORT:
                exports+=1
            elif ext not in ("txt","md","pdf"):
                others+=1
    if len(entries)>1:
        return "压缩归档","","",f"清单含 {len(entries)} 个工程入口，请核对项目和版本",False
    if entries:
        name,version=entries[0]
        system=("TIA Portal V"+version.replace("_",".") if version else
                "STEP 7" if name.lower().endswith(".s7p") else
                "Logix")
        return PLC_PACK,name,system,"包内入口 · "+name[:180]+"（仅读目录，未验证完整性）",True
    if not others and bool(sources)!=bool(exports):
        return ("PLC 源程序" if sources else "PLC 导出"),"","","包内仅发现 PLC 源文件或导出文件及说明",True
    return "压缩归档","","","未发现明确的 PLC 工程入口，请按实际用途选类",True


def identify(name,body,projects,matched,reasons,programs=None,entry=""):
    a=project_hits(projects,norm(name))
    b=project_hits(projects,norm(body))
    inner=project_hits(projects,norm(entry)) if entry else set()
    known=set()
    if programs is not None:
        for label in (name,entry):
            known.update(programs.get(series_name(label),()))
    hits=a|b|set(matched)|known|inner
    if inner:
        reasons.append("包内名称匹配项目 · "+"、".join(projects[k] for k in sorted(inner)))
    if known:
        reasons.append("本地同系列工程 · "+"、".join(projects[k] for k in sorted(known)))
    if a:
        reasons.append("文件名含项目线索 · "+"、".join(projects[k] for k in sorted(a)))
    if b:
        reasons.append("正文含项目线索 · "+"、".join(projects[k] for k in sorted(b)))
    if matched:
        reasons.append("项目库有同名文件，仅作归属线索")
    if len(hits)>1:
        reasons.append("涉及多个项目，请选择实际归属")
    elif len(hits)==1:
        k=next(iter(hits))
        if known:
            return k,sorted(hits)
        if a or b or inner:
            return k,sorted(hits)
    return "",sorted(hits)


def file_type(ext,name,body):
    if re.fullmatch("zap[0-9]+(?:_[0-9]+)?",ext):
        return "博图归档"
    if re.fullmatch("ap[0-9]+(?:_[0-9]+)?|elk|edb|s7p|al[0-9]+|isp[0-9]+",ext):
        return "原生工程入口"
    if ext in EXPORT or ext=="xml" and re.search(r"<(?:SW\.Blocks\.|SW\.Types\.|SW\.PlcTagTable\b|RSLogix5000Content\b)",body,re.I):
        return "PLC 导出"
    if ext in ("eds","gsd","esi","gsdml") or ext=="xml" and re.search(
        r"gsdml|ethercatinfo|ethercat|profinet|deviceprofile|iso15745profile|设备描述|beckhoff[ _-]+[a-z]{2}\d",name+" "+body,re.I):
        return "设备说明文件"
    if ext=="acd":
        return "PLC 单文件工程"
    if ext in SOURCE:
        return "PLC 源程序"
    fixed={"zw1":"EPLAN 归档","edz":"EPLAN 部件","stp":"机械图纸","step":"机械图纸",
           "ls":"机器人程序","tp":"机器人程序"}
    if ext in fixed:
        return fixed[ext]
    for text in (name,body[:1000]):
        for pattern,category in [
            ("成本预算|成本估算|预算|估价|报价清单","成本预算"),
            ("bom|采购清单|物料表|物料清单|设备清单|元件清单|订货号.{0,15}数量","采购清单"),
            (r"i[\s/._-]*o[\s_-]*(表|点|清单|信号|list|分配|地址)|点表|信号定义|变量表|信号交互","I/O 点表"),
            ("电气图|电气原理|电路图|原理图|接线图|端子图|eplan","电气图纸"),
            ("机械图|装配图|零件图|工件图","机械图纸"),
            ("调试记录|验收记录|问题单|调试报告|测试记录","调试记录"),
            ("技术协议|技术要求|客户需求|验收标准","技术协议"),
            ("控制方案|设计方案|工艺流程|时序图","设计方案"),
            ("操作sop|plc文档|程序说明|工程变更","PLC 文档"),
            ("手册|说明书|manual|datasheet|使用指南|操作指南|用户指南","设备手册"),
            ("hmi|触摸屏|组态画面","HMI 资料")]:
            if re.search(pattern,text,re.I):
                return category
    if ext in ("dwg","dxf"):
        return "工程图纸"
    if ext in ("zip","rar","7z"):
        return "压缩归档"
    return "待识别"


class Rules:
    def __init__(self,device,rows):
        self.brands={**device.BRANDS,"schneider":"施耐德 Schneider","abb":"ABB","mitsubishi":"三菱 Mitsubishi"}
        self.models=dict(MODEL_EXTRA)
        self.exact={}
        self.profiles={}
        for row in rows:
            parts=row[0].split("/")
            self.exact.setdefault(parts[-1].casefold(),set()).add((row[2],row[3]))
            if len(parts)<5 or parts[0]!="devices":
                continue
            _,cat,brand,series=parts[:4]
            if (brand in self.brands and cat in device.CATEGORIES and re.fullmatch(r"[a-z][A-Za-z0-9_]*",series)
                    and cat!="deviceDescriptions"):
                self.profiles[DEV+"/".join((cat,brand,series))+"/manuals"]=(
                    self.brands[brand]+" · "+device.CATEGORIES[cat]+" · "+device.MODELS.get(series,series))
            if brand not in self.brands or cat not in device.CATEGORIES or series in ("general","axis","etherCat","cSeries","xSeries"):
                continue
            if not re.fullmatch(r"[a-z][A-Za-z0-9_]*",series):
                continue
            title=device.MODELS.get(series,series)
            for value in (series,title):
                token=norm(value)
                if len(token)>=3:
                    self.models[token]=(cat,brand,series,title if title!=series else row[3] if norm(row[3])==norm(series) else series)
        self.aliases={norm(s):k for k,v in self.brands.items() for s in [k,*v.split()] if len(norm(s))>=2 and s!="Contact"}
        self.aliases.update({"发那克":"fanuc","法那科":"fanuc","sinamics":"siemens","simatic":"siemens","弗尼斯":"fronius"})

    def alternatives(self):
        mappings={"manual":self.profiles,"fieldbus":{},"parts":{}}
        for brand,title in self.brands.items():
            mappings["fieldbus"][DEV+"deviceDescriptions/"+brand+"/general/fieldbus"]=title
            mappings["parts"][PARTS+brand]=title
        return mappings

    def detect(self,name,body,ext,kind,reasons):
        text=norm(name)
        more=norm(body)
        brands={v for k,v in self.aliases.items() if k in text}
        if not brands:
            brands={v for k,v in self.aliases.items() if k in more}
        tokens=[k for k in self.models if k in text]
        if not tokens:
            tokens=[k for k in self.models if k in more]
        models={self.models[k] for k in tokens if not any(k!=u and k in u for u in tokens)}
        # Match full order numbers before generic alphanumeric filename fragments.
        source=name+" "+body[:1500]
        order=re.search(r"6ES7[\s-]?\d{3}[\s-]?[0-9A-Z]{5}[\s-]?[0-9A-Z]{4}",source,re.I)
        if order:
            brands.add("siemens")
            if norm(order[0]).startswith(("6es721","6es722","6es723")):
                models.add(MODEL_EXTRA["s71200"])
        if kind=="博图归档" or kind=="PLC 导出" and ext=="xml" and "<SW." in body:
            brands.add("siemens")
        if kind=="EPLAN 部件" and name.lower().startswith("sie."):
            brands.add("siemens")
        if kind=="机器人程序" and ext in ("ls","tp"):
            brands.add("fanuc")
        brands.update(m[1] for m in models)
        exact=self.exact.get(name.casefold(),set())
        model=""
        if len(exact)==1:
            b,m=next(iter(exact))
            if m!="通用资料":
                model=m[:100]
            brands.update(k for k,v in self.brands.items() if v==b)
            reasons.append("设备索引存在同名条目，品牌和型号供核对")
        if order:
            model=order[0].upper()
        elif models:
            model=" / ".join(sorted({m[3] for m in models})[:3])
            reasons.append("匹配本机设备系列或型号规则")
        if not model:
            hit=re.search(r"(?<![A-Z0-9])(?:[A-Z]{1,8}\d[\dA-Z-]{1,22}|[A-Z]{2,8}-[A-Z]*\d[\dA-Z-]{1,16})(?![A-Z0-9])",Path(name).stem,re.I)
            if hit and not re.match("^(?:v|rev|ver|pc|io|plc|bom|hmi|tia|gsdml)-?[0-9]",hit[0],re.I):
                model=hit[0].strip("-")+"（候选）"
        if len(brands)>1:
            reasons.append("含多个品牌，不能据此确定唯一设备")
        brand=next(iter(brands)) if len(brands)==1 else ""
        target=""
        if brand and kind=="EPLAN 部件":
            target=PARTS+brand
        elif brand and kind in ("设备说明文件","设备手册") and len(models)==1:
            cat,_,series,_=next(iter(models))
            if kind=="设备说明文件":
                cat="deviceDescriptions"
            target=f"{DEV}{cat}/{brand}/{series}/"+("fieldbus" if kind=="设备说明文件" else "manuals")
        elif brand and kind=="设备说明文件":
            series="etherCat" if "ethercat" in (text+more) else "profinet" if "gsdml" in (text+more) else "general"
            target=f"{DEV}deviceDescriptions/{brand}/{series}/fieldbus"
        elif brand and kind=="设备手册" and brand in ("kuka","fanuc"):
            target=DEV+"robots/"+brand+"/general/manuals"
        return " / ".join(sorted(self.brands[k] for k in brands)[:3]),model,target


if __name__=="__main__":
    import pymupdf
    with pymupdf.open(sys.argv[1],filetype="pdf") as pdf:
        if not pdf.needs_pass:
            print(" ".join(pdf[n].get_text("text")[:3000] for n in range(min(2,len(pdf)))))
