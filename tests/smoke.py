"""Exercise a fresh installation, using disposable synthetic files only."""
from pathlib import Path
from http.client import HTTPConnection
import json
import subprocess
import sys
import tempfile
import threading
import time

REPO = Path(__file__).resolve().parents[1]
INIT = REPO / "workplace-hub/scripts/initialize.py"


def run(*args, ok=True):
    r = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", *args],
                       capture_output=True, encoding="utf8", timeout=90)
    if ok != (r.returncode == 0):
        raise RuntimeError(r.stdout + r.stderr)
    return r.stdout.strip()


def wait(c, op="inboxStatus"):
    for _ in range(300):
        status = c.dispatch({"op": op})
        if not status["running" if op=="duplicateStatus" else "busy"]:
            return status
        time.sleep(.1)
    raise TimeoutError(op)


def check_http(hub):
    with hub.create() as s:
        th = threading.Thread(target=s.serve_forever, daemon=True)
        th.start()
        try:
            h = HTTPConnection(s.host, timeout=10)
            for route in hub.STATIC:
                h.request("GET", route)
                r = h.getresponse()
                assert r.status == 200 and r.read(), route
            for key, status in (("wrong", 403), (s.token, 200)):
                h.request("POST", "/api", '{"op":"state"}',
                          {"X-Workplace": key, "Origin": "http://" + s.host})
                r = h.getresponse()
                assert r.status == status
                r.read()
            h.close()
        finally:
            s.shutdown()
            th.join()


def exercise(root):
    run(INIT, "--check")
    run(INIT, "--target", root)
    run(INIT, "--target", root, ok=False)
    sys.path.insert(0, str(root / "system/workplaceHub"))
    import hub
    assert hub.ROOT == root.resolve()
    c = hub.Catalog()
    d = c.refresh()
    assert not (d["projects"] or d["tia"] or d["warnings"] or d["report"]["findings"]), d["report"]
    assert not hub.device_catalog()["rows"]
    for entries in (hub.DOCS, hub.FOLDERS, hub.TOOLS):
        for rel in entries.values():
            hub.local(rel)
    check_http(hub)
    print("PASS clean install, overwrite refusal, navigation, HTTP assets and session check")
    mgr = root / "system/projectManager/manager.py"
    run(mgr, "create", "demoCell", "样例单元")
    run(mgr, "create", "demoCell", "another", ok=False)
    project = root / hub.IA / "demoCell"
    assert len([p for p in project.rglob("*") if p.is_dir()]) == 28
    for name in ("a.txt", "b.txt"):
        (project / "design" / name).write_text("same synthetic content", encoding="utf8")
    version = run(mgr, "save", "demoCell", "--note", "sample")
    run(mgr, "verify", "demoCell", version)
    dev = root / "shared/devices/deviceDescriptions/example/etherCat/fieldbus"
    dev.mkdir(parents=True)
    (dev / "example.xml").write_text("<EtherCATInfo/>", encoding="utf8")
    run(root / hub.DEVICE / "buildDeviceIndex.py")
    run(root / hub.INDEX / "search.py", "--build")
    assert c.refresh()["projects"][0]["snapshot"] == version
    assert c.query({"q": "样例单元"})["total"]
    assert "EtherCAT" in hub.device_catalog()["rows"][0][-2]
    choices = c.query({"group":"设备资料"})["choices"]
    assert choices["protocol"]["EtherCAT"] == 1
    assert "EtherCAT" not in c.query({"group":"工程知识"})["choices"]["protocol"]
    assert c.query({"group":"项目资料","key":"demoCell","area":"设计方案","ext":"txt"})["total"] == 2
    c.dispatch(dict(op="personal", action="star", kind="project", key="demoCell"))
    assert c.refresh()["personal"]["stars"]
    c.dispatch(dict(op="duplicateStart", scope="projects"))
    assert wait(c, "duplicateStatus")["report"]["groups"]
    print("PASS project, snapshot, search, protocol, favorite and duplicate detection")
    paths = [root / "projects/intake" / ("demoCell_BOM_" + x + ".txt") for x in ("A","B")]
    for p in paths:
        p.write_text("采购清单 " + p.name, encoding="utf8")
    c.intake({"op": "inboxScan"})
    items = wait(c)["result"]["items"]
    assert len(items) == 2 and all(i["project"] == "demoCell" and i["kind"] == "采购清单" for i in items)
    plan = c.intake(dict(op="inboxPlan", items=[dict(id=i["id"], project=i["project"], route=i["kind"]) for i in items]))
    assert all(p.is_file() for p in paths)
    for undo in (False, True):
        if undo:
            history = c.intake(dict(op="inboxHistory"))["items"]
            assert len(history) == 2 and all(r["undoable"] for r in history)
            plan = c.intake(dict(op="inboxUndoPlan", items=[dict(id=r["id"]) for r in history]))
        assert all(p.exists() != undo for p in paths)
        c.intake(dict(op="inboxConfirm", confirm=True, token=plan["token"], undo=undo,
                      ids=[i["id"] for i in plan["items"]], remember=not undo))
        wait(c)
        assert all(p.exists() == undo for p in paths)
    assert all(p.read_text("utf8") == "采购清单 " + p.name for p in paths)
    print("PASS intake, review, batch filing, history and undo")
    # Disposable sample installation only. The shipped vault contains no examples.
    assert not c.dispatch(dict(op="knowledge"))["items"]
    assert not c.dispatch(dict(op="knowledge",scope="rules"))["items"]
    assert any(step["area"]=="知识库健康" and not step["issues"] for step in d["report"]["steps"])
    docs=root/"knowledgeBase"
    demo=docs/"sampleGuide.md"
    sample=root/"shared/programLibrary/exampleDrive.md"
    demo.write_text("运动控制 [[exampleDrive]]",encoding="utf8")
    sample.write_text("示例驱动器",encoding="utf8")
    run(root / hub.INDEX / "search.py", "--build")
    c.refresh()
    cards=c.dispatch(dict(op="knowledge",q="运动控制",smart=True))["items"]
    assert sum(bool(row["score"]) for row in cards)==1
    assert len(cards)==2 and all(row["links"][0]["rank"]==1 for row in cards)
    vault=root/"system/workplaceHub/.local/workplaceNotes"
    assert not vault.exists()
    c.dispatch(dict(op="obsidian",action="sync",key="home"))
    assert "[[modules#exampleDrive" in (vault/"methods.md").read_text("utf8")
    assert demo.read_text("utf8")=="运动控制 [[exampleDrive]]"
    assert sample.read_text("utf8")=="示例驱动器"
    print("PASS local graph, private lookup, Obsidian links and unchanged originals")
    rules=root/"operations/aiRules"
    (rules/"example.md").write_text("虚构样例",encoding="utf8")
    legacy=docs/"lessonsLearned"
    (legacy/"old.md").write_text("旧样例",encoding="utf8")
    def register(folder,row):
        with (folder/"README.md").open("a",encoding="utf8") as f:
            f.write("| "+row+" |\n")
    register(docs,"KB-891 | [示例伺服定位](sampleGuide.md) | 方法 | 有效 | 运动控制 | 核对 | 样例")
    register(legacy,"AI-892 | [示例检查](old.md) | 预防检查 | 持续检查 | 验证 | 核对 | 样例")
    register(rules,"AI-893 | [示例规则](example.md) | 预防检查 | 持续检查 | 目录 | 核对 | 样例")
    register(docs/"checklists","WF-894 | [旧示例](../sampleGuide.md) | 预防检查 | 持续检查 | 历史 | 核对 | 样例")
    run(root/hub.INDEX/"search.py","--build")
    c.refresh()
    def lookup(q="",scope="engineering"):
        reply=c.dispatch(dict(op="knowledge",q=q,scope=scope,smart=True))
        assert not reply["warnings"],reply["warnings"]
        return [i for i in reply["items"] if i["score"]]
    assert len(lookup())==2 and lookup("KB-891")[0]["field"]=="motionControl"
    assert not lookup("AI-893") and not lookup("KB-891","rules")
    assert {i["code"] for i in lookup("","rules")}=={"AI-892","AI-893"}
    assert [i["code"] for i in lookup("WF-894")]==["WF-894"]
    assert c.query(dict(group="AI 工作规范",q="example.md"))["items"][0]["path"]=="operations/aiRules/example.md"
    c.dispatch(dict(op="obsidian",action="sync",key="home"))
    assert "[[aiRules#AI-892" in (vault/"checks.md").read_text("utf8")
    manual=vault/"aiRules.md"
    manual.write_text("hand edited",encoding="utf8")
    try:
        c.dispatch(dict(op="obsidian",action="sync",key="home"))
    except ValueError:
        pass
    else:
        raise AssertionError("Edited navigation must be protected")
    assert manual.read_text("utf8")=="hand edited"
    audit=hub.module("system/maintenance/workspaceCare/care.py","sampleAudit").Audit()
    audit.area="知识库健康"
    audit.inventory()
    assert "AI 规范 2" in audit.knowledge() and not audit.findings,audit.findings
    register(rules,"AI-893 | [测试](missing.md) | 预防检查 | 待复测 | 示例 | 核对 | 样例")
    audit.knowledge()
    assert {"编号重复","登记原文缺失"}<={f["title"] for f in audit.findings}
    print("PASS scope separation, old IDs, links, manual notes and registry health")
    import zipfile
    stamp = c.dispatch({"op":"inboxStamp"})
    pack = root / "projects/intake/incoming.zip"
    with zipfile.ZipFile(pack, "w") as z:
        z.writestr("test/demoCell_V2.ap20", "synthetic entry")
    c.intake({"op":"inboxScan"})
    result = wait(c)["result"]
    assert stamp != result["stamp"] == c.dispatch({"op":"inboxStamp"})
    row = next(i for i in result["items"] if i["name"] == pack.name)
    assert row["platform"] == "TIA Portal V20" and row["kind"] == "PLC 工程压缩包", row
    assert row["target"] == hub.IA + "/demoCell/automation/plc/backups" and pack.is_file()
    print("PASS offline PLC recognition, suggested path and scoped search filters")
    assert hub.VERSION in hub.doc(hub.DOCS["changes"])["text"]
    cfg=c.dispatch(dict(op="inboxAiMode",enabled=True,scopes=["inbox"],provider="OpenAI",key="test-only"))
    from unittest.mock import patch
    with patch("http.client.HTTPSConnection") as network:
        preview=c.dispatch(dict(op="inboxAiPreview",session=cfg["session"],ids=[row["id"]]))
        assert "demoCell" not in json.dumps(preview["packet"])
        assert preview["packet"]["items"][0]["platform"]=="TIA Portal V20"
        c.dispatch(dict(op="inboxAiMode",enabled=False))
        try:
            c.dispatch(dict(op="inboxAiAsk",session=cfg["session"],token=preview["token"],confirm=True))
        except ValueError:
            pass
        else:
            raise AssertionError("Offline mode must revoke pending requests")
        network.assert_not_called()
    with patch("http.client.HTTPSConnection") as network,patch("subprocess.run") as agent:
        ask=dict(op="inboxAiChat",question="帮我查样例单元的设计方案")
        found=c.dispatch(ask)
        assert found["key"]=="demoCell" and found["total"]==2
        assert c.dispatch(dict(ask,question="最新程序"))["intent"]=="choose"
        assert c.dispatch(dict(ask,question="哪个是最新的 PLC 程序",key="demoCell"))["intent"]=="latest"
        assert c.dispatch(dict(ask,question="检查归档错误"))["intent"]=="audit"
        assert c.dispatch(dict(ask,question="删除项目资料"))["intent"]=="choose"
        network.assert_not_called()
        agent.assert_not_called()
    print("PASS offline project dialogue, version scope, read-only archive review")
    ai=hub.module("system/workplaceHub/aiReview.py","smokeAgent")
    client=ai.Session(None)
    mode=dict(op="inboxAiMode",enabled=True,provider="Codex",scopes=["search"],limit=1)
    def refuse(data):
        try:
            client.handle(data)
        except ValueError:
            return
        raise AssertionError("Missing permission or budget check")
    with patch.object(ai.Codex,"detect",return_value=True),patch.object(ai.Codex,"send",return_value=["PLC"]) as send:
        refuse(dict(mode,scopes=["unknown"]))
        session=client.handle(mode)["session"]
        question=dict(op="knowledgeExpand",question="demo",session=session,confirm=True)
        refuse(dict(question,op="inboxAiPreview",test=True))
        refuse(dict(question,op="inboxAiPreview",history=True))
        refuse(dict(question,confirm=False))
        send.assert_not_called()
        assert client.handle(question)==client.handle(question)==["PLC"]
        refuse(dict(question,question="other"))
        client.handle(dict(op="inboxAiMode",enabled=False))
        refuse(question)
        assert not client.cache and client.used==client.hits==1
        send.assert_called_once()
    print("PASS mocked Agent, independent permissions, budget, cache and offline revocation")
    print("PASS offline default, private preview, revoke before send and changelog")



    # Deliberately unrelated projects and fictitious documents in a temporary installation.
    run(mgr,"create","secondCell","独立样例")
    other=root/hub.IA/"secondCell/electrical/bom/other.csv"
    other.write_text("型号,数量\nZ99,20",encoding="utf8")
    io=project/"automation/ioAndNetwork"
    io.mkdir(exist_ok=True)
    examples=[io/"one.csv",io/"two.csv",project/"electrical/bom/a.csv",project/"electrical/bom/b.csv"]
    for file,body in zip(examples,["地址,信号名称\n%I0.0,Run\nQ2.1,Stop","Enable,Bool,I0.0\nStop,Bool,Q2.1",
        "型号,数量\nA11,2\nB22,1\nB22,3\nC33,=1+1","型号,数量\nA11,3\nD44,5"]):
        file.write_text(body,encoding="utf8")
    program=project/"automation/plc/backups/Demo_V2.1.zap20"
    program.parent.mkdir(parents=True,exist_ok=True)
    program.write_bytes(b"not an archive")
    intro=project/"README.md"
    intro.write_text("# 样例单元\n[找不到](design/missing.txt)\nPLC / plc",encoding="utf8")
    rel=lambda f:f.relative_to(root).as_posix()
    (root/"system/tiaManager/projectMap.json").write_text(json.dumps(dict(time="test",projects={"demoCell":"demo"},
        rows=[dict(key="demoCell",path=rel(program),note="用户确认的最新本机归档")],
        vm=[dict(project="demoCell",path="Demo_V2.0.ap20",note="用户确认当前使用的虚拟机工作工程")])),encoding="utf8")
    run(root/hub.INDEX/"search.py","--build")
    c.refresh()
    snapshot={p:p.read_bytes() for p in examples+[other,intro,program]}
    req=dict(op="projectBrief",key="demoCell",task="PLC 编程")
    a=c.dispatch(req)
    assert a["focus"]=="plc" and a["hints"]==["PLC"] and len(a["summary"])<=1900
    assert len(a["categories"])==8 and "secondCell" not in json.dumps(a)
    assert all(t in a["summary"] for t in ["V2.1","V2.0","版本标识不同","说明链接不可用"])
    assert c.dispatch(dict(op="inboxAiChat",key="demoCell",question="汇总项目资料"))["intent"]=="brief"
    assert c.dispatch(dict(op="inboxAiChat",key="",question="检查版本冲突"))["choices"]
    cmd=root/"system/workplaceHub/projectBrief.py"
    cli=json.loads(run(cmd,"--project","demoCell","--task","PLC 编程","--json"))
    assert cli["versions"]==a["versions"] and "secondCell" not in cli["summary"]
    run(cmd,"--project","..",ok=False)
    def pair(x,y):return dict(op="compareSheets",key="demoCell",paths=[rel(x),rel(y)])
    io_diff=c.dispatch(pair(*examples[:2]))
    assert io_diff["changed"]==1 and io_diff["common"]==2 and io_diff["rows"][0]["key"]=="I0.0"
    bom_diff=c.dispatch(pair(*examples[2:]))
    assert bom_diff["changed"]==1 and bom_diff["right"]==1 and bom_diff["skipped"]==[3,0]
    for bad in [dict(req,key="../secondCell"),dict(req,focus="invalid"),pair(examples[0],examples[2]),pair(examples[3],other)]:
        try:c.dispatch(bad)
        except ValueError:pass
        else:raise AssertionError("Invalid scope accepted")
    assert all(file.read_bytes()==body for file,body in snapshot.items())
    examples[0].write_bytes(b"modified")
    try:c.dispatch(pair(*examples[:2]))
    except ValueError:pass
    else:raise AssertionError("Stale file accepted")
    print("PASS project brief, scoped context, missing references, version checks and read-only sheet comparison")

def check_intake(root):
    helper = INIT.with_name("organize.py")
    source = root.parent / "sample"
    source.mkdir()
    inbox = root / "projects/intake"
    before = set(inbox.iterdir())
    a = source / "doc.txt"
    a.write_text("synthetic data", encoding="utf8")
    (source / "skip.exe").write_bytes(b"skip")
    (source / "nested").mkdir()
    (source / "nested/ignore.pdf").write_bytes(b"skip")
    args = (helper, "--source", source)
    assert json.loads(run(*args)) == {"counts": {".txt": 1}, "skipped": 2}
    item, = json.loads(run(*args, "--list"))["files"]
    assert item["name"] == a.name and set(inbox.iterdir()) == before
    a.write_text("modified synthetic data", encoding="utf8")
    run(*args, "--workspace", root, "--copy", item["id"], ok=False)
    assert set(inbox.iterdir()) == before
    key = json.loads(run(*args, "--list"))["files"][0]["id"]
    run(*args, "--workspace", root, "--copy", key)
    assert (inbox / a.name).read_bytes() == a.read_bytes()
    run(*args, "--workspace", root, "--copy", key, ok=False)
    (source / "native.ap20").write_text("test", encoding="utf8")
    run(*args, "--list", ok=False)
    assert set(inbox.iterdir()) == before | {inbox / a.name}
    print("PASS metadata, explicit copy, stale ID, collision and project protection")



def check_transfers(root):
    """Exercise the loopback upload endpoint and non-destructive copy plans."""
    from urllib.parse import quote
    import hub
    inbox = root / "projects/intake"
    folder = inbox / "fixtureKit"
    folder.mkdir()
    (folder / "empty").mkdir()
    (folder / "part.txt").write_bytes(b"synthetic")
    archive = inbox / "fixture.zap20"
    archive.write_bytes(b"synthetic-archive")
    mapping = root / "system/tiaManager/projectMap.json"
    config = json.loads(mapping.read_text("utf8"))
    config["rows"] = [{"key":"intake", "path":"projects/intake/fixture.zap20"}]
    mapping.write_text(json.dumps(config), encoding="utf8")
    with hub.create() as server:
        c = server.catalog
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            c.dispatch(dict(op="inboxScan"))
            wait(c)
            def send(name, status, key=server.token, payload=b"sample"):
                h = HTTPConnection(server.host, timeout=10)
                h.request("POST", "/intake-file", payload, {
                    "Origin":"http://" + server.host, "X-Workplace":key,
                    "X-File-Name":quote(name), "Content-Type":"application/octet-stream"})
                r = h.getresponse()
                assert r.status == status, (name, r.status)
                r.read()
                h.close()
            send("test.txt",403,key="invalid")
            send("../outside.txt",400)
            send("program.ap20",400)
            send("示例 #1.txt",200)
            send("示例 #1.txt",400,payload=b"replacement")
            assert (inbox / "示例 #1.txt").read_bytes() == b"sample"
            assert not (inbox.parent / "outside.txt").exists()
        finally:
            server.shutdown()
            th.join()

        def plan(name, project):
            c.dispatch(dict(op="inboxScan"))
            result = wait(c)["result"]
            item = next(i for i in result["items"] if i["name"] == name)
            assert item["hold"] and item["copyMode"]
            return c.dispatch(dict(op="inboxCopyPlan", id=item["id"], project=project))

        def confirm(p):
            c.dispatch(dict(p, op="inboxCopyConfirm", confirm=True))
            return wait(c)

        preview = plan(folder.name, "@software")
        assert preview["count"] == 1 and not (root / preview["target"]).exists()
        (folder / "part.txt").write_bytes(b"updated")
        confirm(preview)
        assert not (root / preview["target"]).exists()
        copy = plan(folder.name, "@software")
        confirm(copy)
        assert (root / copy["target"] / "part.txt").read_bytes() == (folder / "part.txt").read_bytes()
        assert (root / copy["target"] / "empty").is_dir()
        try:
            plan(folder.name, "@software")
        except ValueError:
            pass
        else:
            raise AssertionError("An existing destination must block copying")
        backup = plan(archive.name, "demoCell")
        confirm(backup)
        assert (root / backup["target"]).read_bytes() == archive.read_bytes()
        receipts = c.dispatch(dict(op="inboxHistory"))["items"]
        copies = [r for r in receipts if r["state"] == "copied"]
        assert len(copies) == 2 and all(not r["undoable"] for r in copies)
        print("PASS intake transfer, changed-source guard, whole package, referenced archive and history")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "试装 space"
        exercise(root)
        check_intake(root)
        check_transfers(root)
