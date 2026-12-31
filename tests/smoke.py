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


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "试装 space"
        exercise(root)
        check_intake(root)
