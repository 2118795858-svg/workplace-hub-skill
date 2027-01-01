"""Read-only projections for the knowledge tab. No user-supplied file paths."""
from collections import Counter
from pathlib import PurePosixPath
import re
import hashlib
import json
from pathlib import Path
import os
import stat
import tempfile
from urllib.parse import quote

LIBRARY = "shared/programLibrary/README.md"
DOMAINS = {"PLC":"PLC", "HMI":"HMI", "ROB":"机器人", "ELE":"电气设计",
           "AI":"AI 工作过程","WF":"工作流程","COM":"通信","VIS":"机器视觉",
           "MOT":"运动控制","WLD":"焊接","SEL":"设备选型"}
FOLDERS = {"plc":"PLC","troubleshooting":"故障排查","electrical":"电气设计",
           "communication":"通信","robot":"机器人","hmi":"HMI","machineVision":"机器视觉",
           "welding":"焊接","motionControl":"运动控制","deviceSelection":"设备选型"}
PENDING = {"待复测","待核对","待审核"}


FIELDS={
 "electrical":("电气设计",{"配电设计":"配电|短路|断路器","元件选型":"选型|采购|清单|订货号","安全回路":"安全回路|急停","EPLAN 制图":"eplan|图纸|接线"}),
 "plc":("PLC 编程",{"工程版本":"归档|备份|版本管理","配方与数据处理":"配方|合并单元格|数据处理","扫码与帧解析":"扫码|dataman|数据帧","报警管理":"报警|alarm","I/O 分配":"i/o|点表|选择开关","程序架构":"程序架构|状态机|模块化"}),
 "hmi":("人机界面",{"报警与历史记录":"报警|历史记录|alarm","画面与交互":"画面|按钮|权限","变量连接":"变量|通讯|通信"}),
 "robot":("工业机器人",{"选程与应答":"pns|选程|应答","运动与轨迹":"轨迹|坐标|示教","外部控制":"握手|外部控制|远程"}),
 "motionControl":("运动控制",{"伺服调试":"伺服|整定","定位与回零":"回零|定位","多轴联动":"同步轴|多轴|插补"}),
 "communication":("工业通信",{"工业网络":"profinet|ethercat|profibus","数据交换":"modbus|tcp|串口|通信协议","信号握手":"握手|应答"}),
 "machineVision":("机器视觉",{"读码识别":"扫码|读码|dataman","标定与定位":"标定|定位","图像采集":"图像|光源|曝光"}),
 "welding":("焊接工艺",{"工艺参数":"热丝|tig|电流|工艺参数","过程控制":"起弧|收弧|送丝|焊接顺序"}),
 "commissioning":("现场调试",{"联动排查":"扫码|机器人|联动|握手","测试与验收":"验收|测试|仿真","故障定位":"排查|故障|诊断"}),
 "standards":("工作规范",{"资料归属":"供应商|项目命名|项目归属","版本管理":"归档|恢复|版本管理","验证与汇报":"证据|复测|验证|汇报","目录管理":"目录|分类|整理"}),
 "other":("待分类",{})
}
LEGACY={"PLC":"plc","电气设计":"electrical","设备选型":"electrical","HMI":"hmi","通信":"communication",
        "机器人":"robot","运动控制":"motionControl","焊接":"welding","机器视觉":"machineVision",
        "故障排查":"commissioning","工作流程":"standards","AI 工作过程":"standards"}


def classify(item):
    """Use structured metadata before textual hints. Do not infer categories from project names."""
    parts=PurePosixPath(item["path"]).parts
    field=LEGACY.get(item["domain"])
    if not field and parts and parts[0]=="knowledgeBase":
        field=next((k for k in parts[1:-1] if k in FIELDS),None)
    text=item["title"]+" "+item["tags"]
    if not field:
        for candidate,pattern in (("robot","fanuc|机器人|pns"),("hmi","hmi|触摸屏"),("plc","配方|plc|报警|scl"),
                                  ("motionControl","伺服|运动控制"),("communication","modbus|profinet|ethercat"),
                                  ("machineVision","机器视觉|相机"),("electrical","电气|eplan"),("welding","焊接工艺")):
            if re.search(pattern,text,re.I):
                field=candidate
                break
    field=field or "other"
    label,topics=FIELDS[field]
    topic=next((name for name,pattern in topics.items() if re.search(pattern,text,re.I)),"通用" if topics else "待分类")
    section=item["group"]
    if section=="rules":
        bucket=next((title for title,pattern in FIELDS["standards"][1].items()
                     if re.search(pattern,text,re.I)),"通用规范")
        return dict(field="rules-"+bucket,discipline=bucket,topic=bucket,section=section)
    if section=="module" and item["path"].startswith("shared/programLibrary/python/"):
        return dict(field="tools",discipline="工程辅助工具",topic="Python 工具",section=section)
    return dict(field=field,discipline=label,topic=topic,section=section)


def modules(text, registry, warn):
    section=""
    for line_no,line in enumerate(text.splitlines(),1):
        if line.startswith("## "):
            section=line[3:].strip()
        if section not in ("已发布","候选") or not line.startswith("|"):
            continue
        cols=[part.strip() for part in line.strip().strip("|").split("|")]
        if cols[0]=="模块" or re.fullmatch(r"[:\- ]+",cols[0]):
            continue
        match=registry.LINK.fullmatch(cols[0])
        if not match or len(cols)!=(3 if section=="已发布" else 4):
            warn(f"程序库第 {line_no} 行未能解析")
            continue
        path=registry.target(LIBRARY,match[2])
        if not path.startswith("shared/programLibrary/") or not path.endswith(".md"):
            warn(f"程序库第 {line_no} 行的说明路径无效")
            continue
        yield dict(id="module/"+path,code="",title=match[1],kind="程序模块",group="module",
                   state=section,tags=cols[1],check=cols[3] if section=="候选" else "",
                   evidence=cols[2],path=path,domain="程序模块")


def match(item,words,engine):
    if not words:
        return 1
    code=engine.norm(item["code"])
    title=engine.kb_norm(engine.norm(item["title"]))
    parts=[item[key] for key in ("kind","tags","check","evidence","domain","state","path")]
    parts+=item["projects"]+[item.get("discipline",""),item.get("topic","")]
    info=engine.kb_norm(" ".join(engine.norm(s) for s in parts))
    text=title+" "+info
    if "dataman" in text:
        text+=" cognex 扫码"
    if "fanuc" in text or "pns" in text:
        text+=" fanuc 机器人"
    score=1
    for word in words:
        alarm=re.fullmatch(r"报警(f?\d{3,})",word)
        if engine.KB_ID.fullmatch(word):
            if word!=code:
                return 0
            score+=20
        elif word in engine.KB_STATES or word in {"已发布","候选"}:
            if word!=item["state"]:
                return 0
        elif alarm or word.isdecimal():
            number=alarm[1] if alarm else word
            if not re.search(r"(?<![a-z0-9])"+re.escape(number)+r"(?!\d)",text):
                return 0
            if alarm and not any(s in text for s in ("报警","误报","报"+number,"故障码")):
                return 0
        elif word in title:
            score+=5
        elif word not in text and word not in code:
            return 0
    return score


def snapshot(catalog,registry,doc):
    warnings=[]
    def load(key):
        try:
            return doc(key)["text"]
        except (OSError,ValueError):
            warnings.append("无法读取 "+key)
            return ""
    rows=[]
    registration=[]
    for name in registry.INDEXES:
        if name in registry.OPTIONAL and name not in catalog.paths:
            continue
        text=load(name)
        if not text:
            continue
        for entry in registry.parse(name,text,lambda title,key,tip:warnings.append(key+" "+title)):
            registration.append(entry)
    counts=Counter(e.code for e in registration)
    for entry in registration:
        if counts[entry.code]!=1:
            warnings.append("编号重复，已跳过 "+entry.code)
            continue
        group=registry.section(entry.index,entry.code)
        if entry.state not in (registry.METHOD if group=="method" else registry.ISSUE):
            warnings.append(entry.code+" 的状态未登记")
            continue
        path=entry.path
        if not registry.allowed(group,path):
            warnings.append(entry.code+" 的原文超出资料范围")
            continue
        domain=DOMAINS.get(entry.code.split("-")[0],FOLDERS.get(PurePosixPath(path).parent.name,"综合"))
        rows.append(dict(id=entry.code,code=entry.code,title=entry.title,group=group,
                         kind=entry.kind,state=entry.state,tags=entry.tags,check=entry.check,
                         evidence=entry.evidence,path=path,domain=domain))
    rows.extend(modules(load(LIBRARY),registry,warnings.append))
    # Users with plain Markdown folders may not have a formal registry yet.
    existing={row["path"] for row in rows}
    for r in catalog.records:
        if (r.ext!="md" or r.path in existing or r.name.casefold() in ("readme.md","agents.md","skill.md","moduletemplate.md")
                or not r.path.startswith(("knowledgeBase/","shared/programLibrary/","operations/aiRules/"))):
            continue
        if r.path.startswith("knowledgeBase/checklists/"):
            continue
        group=("rules" if r.path.startswith("operations/aiRules/") else
               "module" if r.path.startswith("shared/") else "lesson" if "/lessonsLearned/" in r.path else "method")
        rows.append(dict(id="file/"+r.path,title=r.name[:-3],path=r.path,group=group,code="",kind="本地文档",
                         state="未登记",check="",evidence="仅按文件位置收录，请核对原文和适用范围。",
                         domain="程序模块" if group=="module" else "AI 工作过程" if group=="rules" else "综合",tags=""))
    records={r.path:r for r in catalog.records if r.ext=="md"}
    seen=set()
    sources={}
    documents={}
    items=[]
    for item in rows:
        if item["id"] in seen:
            warnings.append("已跳过重复登记 "+item["title"])
            continue
        seen.add(item["id"])
        path=item["path"]
        rec=records.get(path)
        item["updated"]=rec.mtime if rec else None
        item["available"]=path in catalog.paths
        item["pending"]=item["state"] in PENDING
        # Only use explicit project paths, never guess from client or supplier names.
        if path not in sources:
            refs=[path]
            if item["available"] and path.startswith(("knowledgeBase/","shared/programLibrary/","operations/aiRules/")):
                documents[path]=load(path)[:64000]
                refs.extend(registry.target(path,url) for _,url in registry.LINK.findall(documents[path]))
            keys={p.split("/")[2] for p in refs if p.startswith("projects/industrial-automation/")}
            sources[path]=sorted({catalog.projects[k]["name"].split(" · ")[0] for k in keys if k in catalog.projects})
        item["projects"]=sources[path]
        if not item["available"]:
            warnings.append((item["code"] or item["title"])+" 的原文未索引，请核对链接并刷新索引")
        item.update(classify(item))
        items.append(item)
    relations(items,documents,registry)
    text={k:re.sub(r"[\W_]+","",v.casefold()) for k,v in documents.items()}
    return dict(items=items,text=text,warnings=list(dict.fromkeys(warnings))[:8])

def relations(items,documents,registry):
    """Group exact references separately from weaker topic matches. Bound dense groups."""
    from collections import defaultdict
    groups=defaultdict(list)
    direct=defaultdict(set)
    names=defaultdict(set)
    paths=defaultdict(set)
    for i in items:
        key=i["id"]
        paths[i["path"]].add(key)
        for label in (i["code"],i["title"],PurePosixPath(i["path"]).stem):
            if label:
                names[label.casefold()].add(key)
        groups[(2,"同一原文",i["path"])].append(key)
        for p in i["projects"]:
            groups[(4,"项目",p)].append(key)
        if i["domain"] not in ("综合","程序模块"):
            groups[(5,"专题",i["domain"])].append(key)
        for term in sorted(set(re.split(r"[\s,，、;；|/]+",i["tags"].casefold())))[:36]:
            if 2<=len(term)<=28 and not term.isdecimal() and term not in ("项目","程序","现场","待定","其他"):
                groups[(3,"关键词",term)].append(key)
    for path,body in documents.items():
        targets=set()
        for _,url in registry.LINK.findall(body):
            targets.update(paths.get(registry.target(path,url),()))
        for label in re.findall(r"\[\[([^\]#|\n]+)(?:[#|][^\]\n]*)?\]\]",body):
            matches=names.get(label.strip().casefold(),())
            if len(matches)==1:
                targets.update(matches)
        for k in paths[path]:
            for t in targets:
                if k!=t and t not in paths[path]:
                    direct[k].add(t)
                    direct[t].add(k)
    edges=defaultdict(dict)
    for k,neighbors in direct.items():
        for t in sorted(neighbors)[:60]:
            edges[k][t]=(1,"原文链接")
    for (rank,kind,value),members in sorted(groups.items()):
        if len(members)<2:
            continue
        title=kind if rank==2 else kind+" · "+value
        for n,k in enumerate(members):
            # Use a small window for very large subjects, never a complete graph.
            width=2 if rank>=4 else 12
            for t in members[max(0,n-width):n+width+1]:
                if k!=t and len(edges[k])<60:
                    edges[k].setdefault(t,(rank,title))
    for i in items:
        i["links"]=[dict(id=k,reason=label,rank=rank) for k,(rank,label) in
                    sorted(edges[i["id"]].items(),key=lambda p:(p[1],p[0]))[:24]]


def retrieve(content,engine,text,expanded):
    """Keep item numbers, alarm numbers and explicit states as hard constraints."""
    if not isinstance(expanded,list) or len(expanded)>8 or not all(isinstance(t,str) and len(t)<=32 for t in expanded):
        raise ValueError("扩展检索词无效")
    words=engine.knowledge_words(text)
    strict=[w for w in words if engine.KB_ID.fullmatch(w) or w in engine.KB_STATES or
            re.fullmatch(r"(?:报警)?f?\d{3,}",w) or w in ("已发布","候选")]
    for state in engine.KB_STATES|{"已发布","候选"}:
        if state in text and state not in strict:
            strict.append(state)
    for code in re.findall(r"(?i)(?:KB|AI|PLC|ELE|HMI|ROB|WF|COM|VIS|MOT|WLD|SEL)-\d{3,}",text):
        if engine.norm(code) not in strict:
            strict.append(engine.norm(code))
    for n in re.findall(r"(?:报警|告警|故障码?|报错)\s*[:：]?\s*(f?\d{3,})(?!\d)",text.casefold()):
        if "报警"+n not in strict:
            strict.append("报警"+n)
    clean=re.sub(r"请问|帮我|查找|查一下|如何|为什么|出现|怎么|处理|排查|解决|问题|应该|哪些|相关|办法|怎样|需要|查看|一下|是否|有哪些|有无|的|了|[？?，,。！!]"," ",text)
    pieces=engine.knowledge_words(clean)
    terms=list(dict.fromkeys([w for w in words+pieces if len(w)>=2 and w not in strict]))
    more=[engine.kb_norm(engine.norm(t)) for t in expanded]
    results=[]
    for item in content["items"]:
        score=match(item,words,engine)
        reason=""
        if not strict or match(item,strict,engine):
            if score:
                score=100+score
                reason="登记匹配"
            elif words:
                hits=[t for t in terms if match(item,[t],engine)]
                extra=[t for t in more if len(t)>1 and match(item,[t],engine)]
                body=content.get("text",{}).get(item["path"],"")
                found=[t for t in terms+more if len(t)>1 and t in body and t not in hits+extra]
                if hits or extra or found or (strict and not terms):
                    score=1+8*len(hits)+4*len(extra)+min(len(found),3)
                    reason=("关键词" if hits else "AI 扩展" if extra else "原文" if found else "编号")+" · "+ "、".join((hits or extra or found or strict)[:3])
        else:
            score=0
        results.append(dict(item,score=score,reason=reason))
    return dict(items=results,warnings=content["warnings"])


def query(snapshot,engine,text,smart=False,expanded=None,scope="engineering"):
    if scope not in ("engineering","rules"):
        raise ValueError("请选工程知识或 AI 工作规范")
    data=_query(snapshot,engine,text,smart,expanded)
    explicit=engine.norm(text)
    selected=[i for i in data["items"] if (i["group"]=="rules")== (scope=="rules")
              and (i["group"]!="tracking" or explicit==engine.norm(i["code"]))]
    visible={i["id"] for i in selected}
    data["items"]=[dict(i,links=[e for e in i["links"] if e["id"] in visible]) for i in selected]
    fields={k:(title,list(topics)) for k,(title,topics) in FIELDS.items() if k!="standards"}
    fields["tools"]=("工程辅助工具",["Python 工具"])
    if scope=="rules":
        fields={}
    for item in selected:
        _,topics=fields.setdefault(item["field"],(item["discipline"],[]))
        if item["topic"] not in topics:topics.append(item["topic"])
    data["fields"]=[dict(key=k,label=v[0],topics=v[1]) for k,v in fields.items()]
    return data


def _query(snapshot,engine,text,smart,expanded):
    if not isinstance(text,str) or len(text)>160:
        raise ValueError("请缩短检索词。")
    if smart and text.strip():
        return retrieve(snapshot,engine,text,expanded if expanded is not None else [])
    words=engine.knowledge_words(text)
    return dict(items=[dict(item,score=match(item,words,engine)) for item in snapshot["items"]],
                warnings=snapshot["warnings"])


# Only signed navigation pages are maintained here.
VAULT="system/workplaceHub/.local/workplaceNotes"
SECTIONS={"method":("methods","工程方法"),"lesson":("checks","问题与检查"),"module":("modules","程序模块"),"rules":("aiRules","AI 工作规范")}


def note_pages(snapshot,local):
    if snapshot["warnings"]:
        raise ValueError("登记表暂不完整，已保留原导航。请在知识库核对提示后重试。")
    def plain(text):
        # Keep registry labels inert, including Obsidian embeds and comments.
        return re.sub(r"[^\w\u3400-\u9fff .，、（）·()+\-]", " ", " ".join(text.split()))[:160].strip()
    home=["# Workplace","本地导航 · 打开原文前请核对状态和适用范围。"]
    pages={}
    slots=[]
    targets={"home":("workplace","")}
    for group,(name,title) in SECTIONS.items():
        entries=[i for i in snapshot["items"] if i["group"]==group or (group=="lesson" and i["group"]=="tracking")]
        home.append(f"## [[{name}|{title}]]　{sum(i['group']==group for i in entries)}")
        lines=[f"# {title}","[[workplace|返回导航]]　·　"+"　·　".join(
            f"[[{other}|{label}]]" for other,label in SECTIONS.values() if other!=name)]
        if group=="module":
            lines.append("> 候选模块仅供评估。复用前请核对原文中的接口、依赖和验证范围。")
        for item in entries:
            key=item["id"]
            label=plain(item["title"])
            heading=item["code"] or label
            if not heading or key in targets or (item["code"] and not re.fullmatch(r"[A-Z]+-[0-9]+",heading)):
                raise ValueError("条目编号异常，请核对登记表。")
            if (name,heading) in targets.values():
                heading+=" · "+hashlib.sha256(key.encode()).hexdigest()[:6]
            targets[key]=(name,heading)
            state=plain(item["state"])
            if item["group"]!="tracking":
                home.append(f"- [[{name}#{heading}|{label}]]　{state}")
            elif not any(line=="### 历史编号与项目提醒" for line in lines):
                lines.append("### 历史编号与项目提醒")
            lines.extend([f"## {heading}",f"**{label}**　·　{state}" if item["code"] else state])
            slots.append((name,len(lines),item))
            lines.append("")
            rel=item["path"]
            if rel.startswith(("knowledgeBase/","shared/programLibrary/","operations/aiRules/")) and rel.lower().endswith(".md"):
                try:
                    source=local(rel)
                    if source.is_file():
                        lines.append(f"[打开原文](<{source.as_uri()}>)　·　[所在目录](<{source.parent.as_uri()}>)")
                        continue
                except (OSError,ValueError):
                    pass
            lines.append("请在工作台按编号核对原文。")
        pages[name]=lines
    for name,index,item in slots:
        links=[]
        # Preserve explicit references across sections without mixing in incidental project matches.
        for edge in item.get("links",[]):
            if edge.get("rank",3)>2 and (targets[edge["id"]][0]=="aiRules")!=(name=="aiRules"):
                continue
            if len(links)>=4:
                break
            other,heading=targets[edge["id"]]
            links.append(f"[[{other}#{heading}|{heading}]]（{plain(edge['reason'])}）")
        if links:
            pages[name][index]="相关导航 · "+"　".join(links)
    # Older versions placed AI rules and other non-KB codes under checks.
    for item in snapshot["items"]:
        code=item["code"]
        if code and (item["group"]=="rules" or (item["group"]=="method" and not code.startswith("KB-"))):
            page,heading=targets[item["id"]]
            pages["checks"].append(f"## {code}\n\n[[{page}#{heading}|现行条目]]")
    pages={k:"\n\n".join(x for x in lines if x) for k,lines in pages.items()}
    pages["workplace"]="\n\n".join(home)
    return pages,targets


def sync_pages(folder,pages):
    # Never edit a user note or follow a junction. Preflight every output first.
    def checked(path):
        try:
            st=path.lstat()
        except FileNotFoundError:
            return None
        if (st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or st.st_nlink!=1
            or not stat.S_ISREG(st.st_mode) or st.st_size>4_194_304):
            raise ValueError("导航页路径异常，已停止更新。")
        raw=path.read_bytes()
        body,_,mark=raw.rpartition(b"\n")
        if not body or mark!=marker(body):
            raise ValueError(path.name+" 有手工改动，已保留。请先另存到其他文件名。")
        return raw
    def marker(body):
        return b"%% Workplace "+hashlib.sha256(body).hexdigest().encode()+b" %%"
    changes=[]
    for name in ("methods","checks","modules","aiRules","workplace"):
        dest=folder/(name+".md")
        old=checked(dest)
        body=(pages[name]+"\n\n---\n\n本页由 Workplace 生成。个人笔记请另建文件。\n").encode()
        new=body+b"\n"+marker(body)
        if new!=old:
            changes.append((dest,old,new))
    for dest,old,new in changes:
        with tempfile.NamedTemporaryFile(dir=folder,suffix=".tmp",delete=False) as f:
            tmp=dest.with_name(os.path.basename(f.name))
            f.write(new)
        try:
            if checked(dest)!=old:
                raise ValueError("导航页正在编辑，请稍后重试。")
            if old is None:
                tmp.rename(dest)
            else:
                tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)
    return len(changes)


def navigation(snapshot,local,key):
    pages,targets=note_pages(snapshot,local)
    if key in SECTIONS:
        name,heading=SECTIONS[key][0],""
    elif key in targets:
        name,heading=targets[key]
    else:
        raise ValueError("请从已登记的条目打开 Obsidian。")
    folder=local("system/workplaceHub")
    for sub in PurePosixPath(VAULT).parts[2:]:
        folder=folder/sub
        folder.mkdir(exist_ok=True)
        st=folder.lstat()
        if st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or not stat.S_ISDIR(st.st_mode):
            raise ValueError("导航库路径异常，未写入。")
    changed=sync_pages(folder,pages)
    path=str(folder/(name+".md"))+("#"+heading if heading else "")
    return dict(path=str(folder),updated=changed,uri="obsidian://open?path="+quote(path,safe=""))


def registered(folder):
    try:
        config=Path(os.environ["APPDATA"])/"obsidian"/"obsidian.json"
        vaults=json.loads(config.read_text(encoding="utf-8-sig")).get("vaults",{})
        return any(Path(entry["path"])==Path(folder) for entry in vaults.values())
    except (OSError,KeyError,TypeError,AttributeError,ValueError):
        return False


def open_notes(snapshot,local,key,action):
    if action not in ("open","folder","manager","sync"):
        raise ValueError("不支持的导航操作")
    nav=navigation(snapshot,local,key)
    folder=nav["path"]
    ready=registered(folder)
    opened=False
    if action=="folder":
        os.startfile(folder)
    elif action=="manager" or action=="open" and ready:
        try:
            if action=="manager":
                # On a fresh Windows install, the application registers its URI on first run.
                import winreg
                try:
                    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,r"obsidian\shell\open\command"):
                        target="obsidian://choose-vault"
                except FileNotFoundError:
                    target=Path(os.environ["LOCALAPPDATA"])/"Programs/Obsidian/Obsidian.exe"
                    if not target.is_file():
                        raise FileNotFoundError()
                os.startfile(str(target))
            else:
                os.startfile(nav["uri"])
            opened=True
        except OSError as exc:
            raise ValueError("请先启动一次 Obsidian，完成后再试。") from exc
    return dict(path=folder,ready=ready,opened=opened,updated=nav["updated"])


# Standalone search vocabulary for an empty installation. No local project aliases.
import unicodedata
KB_ID=re.compile(r"(?:kb|ai|plc|ele|hmi|rob|wf|com|vis|mot|wld|sel)\d{3,}")
KB_STATES={"已修正","已复测","待核对","待复测","持续检查","有效","待审核","已废弃","未登记"}


def norm(value):
    return re.sub(r"[\W_]+","",unicodedata.normalize("NFKC",value).casefold())


def kb_norm(word):
    for source,target in (("触摸屏","hmi"),("读码器","扫码"),("扫码枪","扫码"),("告警","报警"),("博途","博图")):
        word=word.replace(source,target)
    return word


def knowledge_words(q):
    value=re.sub(r"(?:故障码?|告警|报警码?|报错)\s*[:：]?\s*(f?\d{3,})(?!\d)",r" 报警\1 ",q.casefold())
    return list(dict.fromkeys(kb_norm(norm(t)) for t in re.split(r"[\s*，,]+",value) if norm(t)))
