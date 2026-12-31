"""Workplace project templates and verified, append-only snapshots. Python 3.13 / Windows."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]
KEY = re.compile(r"[a-z][a-zA-Z0-9]{0,55}")
VERSION = re.compile(r"v([1-9]\d{0,8})_(0|[1-9]\d{0,8})")
MIN_FREE = 2 * 1024 ** 3
BLOCK = 1024 ** 2


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def plain(path, directory=True):
    st = path.lstat()
    require(not st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT, f"拒绝联接或链接路径 {path}")
    require((stat.S_ISDIR if directory else stat.S_ISREG)(st.st_mode), f"路径类型错误 {path}")
    return path


def child_dir(base, name, create=False):
    p = base / name
    if create:
        p.mkdir(exist_ok=True)
    return plain(p)


def valid_key(key):
    require(KEY.fullmatch(key) and not os.path.isreserved(key) and key.casefold() != "shared",
            "请输入英文小驼峰项目代号，如 demoCell，不能使用保留名称")
    return key


def safe_rel(s):
    require(isinstance(s, str) and s and "\\" not in s and all(
        x not in ("", ".", "..") and not os.path.isreserved(x) for x in s.split("/")), f"无效相对路径 {s}")
    return s


def number(s):
    match = VERSION.fullmatch(s)
    require(match, "快照编号应为 v1_0、v1_1 等")
    return tuple(map(int, match.groups()))


def sha(path):
    with plain(path, False).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def transfer(inp, out=None):
    h = hashlib.sha256()
    while chunk := inp.read(BLOCK):
        h.update(chunk)
        if out is not None:
            out.write(chunk)
    return h.hexdigest()


def compare(before, after):
    a, b = before["files"], after["files"]
    result = {"新增": sorted(b.keys()-a.keys()), "删除": sorted(a.keys()-b.keys()),
              "修改": sorted(k for k in a.keys() & b.keys() if a[k]["sha256"] != b[k]["sha256"])}
    old, new = set(before["dirs"]), set(after["dirs"])
    result["新增目录"] = sorted(new-old)
    result["删除目录"] = sorted(old-new)
    return result


EMPTY = {"files": {}, "dirs": []}


def scan(base):
    """Do not follow junctions. Refuse unrepresented external resources or partial reads."""
    files, dirs, aliases, locks = {}, [], [], []
    def walk(folder):
        plain(folder)
        with os.scandir(folder) as items:
            entries = sorted(items, key=lambda e: e.name.casefold())
        for entry in entries:
            p = Path(entry.path)
            name = safe_rel(p.relative_to(base).as_posix())
            st = entry.stat(follow_symlinks=False)
            if st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                require(p.is_junction() and p.resolve(strict=True).is_relative_to(base),
                        f"存在外部链接或特殊文件，暂停归档 {name}")
                aliases.append(name)
            elif stat.S_ISDIR(st.st_mode):
                dirs.append(name)
                walk(p)
            else:
                require(stat.S_ISREG(st.st_mode), f"无法完整归档 {name}")
                if entry.name.startswith("~$") and p.suffix.lower() in {
                        ".xls",".xlsx",".xlsm",".doc",".docx",".ppt",".pptx"}:
                    locks.append(name)
                    continue
                files[name] = {"bytes": st.st_size, "mtime": st.st_mtime_ns}
    walk(base)
    directories = {s.casefold() for s in dirs}
    for rel in files:
        if rel.lower().endswith(".elk"):
            require(rel[:-4].casefold()+".edb" in directories, "缺少同名 EPLAN 数据目录 "+rel)
    return {"files": files, "dirs": dirs, "skippedJunctions": aliases, "skippedLocks": locks}


def signature(tree):
    return (tree["dirs"], tree["skippedJunctions"],
            {p:(v["bytes"], v["mtime"]) for p, v in tree["files"].items()})


def size(tree):
    return sum(x["bytes"] for x in tree["files"].values())


def reserve(dest, total):
    free = shutil.disk_usage(dest).free
    require(free > total * 1.02 + MIN_FREE, "磁盘余量不足，需容纳完整副本并保留至少 2 GiB")


class Manager:
    def __init__(self, root=ROOT, template=None):
        self.root = plain(Path(root).absolute())
        self.projects = child_dir(child_dir(self.root, "projects"), "industrial-automation")
        self.system = child_dir(self.root, "system")
        self.template = template or child_dir(child_dir(child_dir(self.root, "shared"), "templates"), "industrialAutomation")

    def names(self):
        items = {}
        for p in sorted(self.projects.iterdir()):
            if not KEY.fullmatch(p.name) or p.name.lower()=="shared":
                continue
            if p.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or not p.is_dir():
                continue
            title = p.name
            try:
                with plain(p/"README.md", False).open(encoding="utf-8-sig") as f:
                    s = f.readline(160).strip()
                    if s.startswith("# "):
                        title = s[2:]
            except (OSError, ValueError):
                pass
            items[p.name] = title
        return items

    def project(self, key):
        valid_key(key)
        require(key in self.names(), "请选择真实项目目录，不能使用旧名或目录联接")
        return child_dir(self.projects, key)

    def originals(self, key):
        """List existing native archives from the read-only Phase 5 catalog."""
        base = self.project(key)
        database = plain(self.system/"indexes/workplaceSearch/workplace.sqlite",False)
        db = sqlite3.connect(database.as_uri()+"?mode=ro&immutable=1",uri=True)
        prefix = base.relative_to(self.root).as_posix()+"/"
        try:
            result = []
            for path, ext, length, modified in db.execute(
                    "SELECT path,ext,bytes,mtime FROM files WHERE instr(path,?)=1 ORDER BY mtime DESC", (prefix,)):
                rel = safe_rel(path[len(prefix):])
                if (re.fullmatch(r"zap\d+[a-z_0-9]*|zw[1-9]|projectarchive",ext)
                    or (ext in {"zip","rar","7z","bak","tar","gz"} and
                        {"backups","archive","automation","eplan"} & set(rel.split("/")[:-1]))):
                    result.append((rel, length, modified))
            return result
        finally:
            db.close()

    def create(self, key, title):
        target = self.projects / valid_key(key)
        require(not os.path.lexists(target), f"已存在或与旧路径重名，未写入 {target}")
        title = title.strip()
        require(title and len(title)<=80 and title.isprintable() and not any(c in title for c in "[]<>|"),
                "项目名称须为单行文本，最多 80 字")
        layout = plain(self.template / "layout.txt", False).read_text(encoding="utf-8-sig").splitlines()
        text = plain(self.template / "projectReadme.md", False).read_text(encoding="utf-8-sig")
        text = text.replace("{{date}}",datetime.now().date().isoformat()).replace("{{key}}",key).replace("{{title}}",title)
        with tempfile.TemporaryDirectory(dir=self.system, prefix=".newProject") as td:
            work = Path(td) / key
            work.mkdir()
            for name in layout:
                require(all(KEY.fullmatch(x) for x in safe_rel(name).split("/")), f"模板目录不合规范 {name}")
                (work/name).mkdir()
            (work/"README.md").write_text(text, encoding="utf-8")
            work.rename(target)  # Windows rejects an existing destination.
        return target

    def vault(self, key, create=False):
        valid_key(key)
        v = self.system / "projectVersions"
        if not create and not os.path.lexists(v):
            return None
        v = child_dir(self.system, "projectVersions", create)
        if not create and not os.path.lexists(v/key):
            return None
        return child_dir(v, key, create)

    def versions(self, key):
        v = self.vault(key)
        return sorted((p.name for p in v.iterdir() if VERSION.fullmatch(p.name)), key=number) if v else []

    def read(self, key, ver):
        number(ver)
        v = self.vault(key)
        require(v, "尚无快照")
        folder = child_dir(v, ver)
        raw = plain(folder/"manifest.json",False).read_bytes()
        receipt = plain(folder/"manifest.sha256",False).read_text(encoding="ascii").strip()
        require(hashlib.sha256(raw).hexdigest()==receipt, f"{ver} 清单校验失败")
        m = json.loads(raw)
        require(m["schema"]==1 and m["key"]==key and m["version"]==ver, "清单与项目版本不符")
        safe_rel(m["package"])
        require("/" not in m["package"] and m["package"].endswith(".zip"), "备份包路径无效")
        for rel in list(m["files"]) + m["dirs"]:
            safe_rel(rel)
        return m

    def preview(self, key):
        tree = scan(self.project(key))
        return {"files":len(tree["files"]), "dirs":len(tree["dirs"]), "bytes":size(tree),
                "skippedJunctions":tree["skippedJunctions"], "skippedLocks":tree["skippedLocks"],
                "versions":self.versions(key)}

    def snapshot(self, key, note="", major=False, automatic=False, progress=lambda s:None):
        base = self.project(key)
        progress("正在核对文件清单")
        tree = scan(base)
        require(tree["files"], "项目中没有文件")
        versions = self.versions(key)
        prev = self.read(key,versions[-1]) if versions else EMPTY
        if versions:
            package = self.vault(key)/versions[-1]/prev["package"]
            st = plain(package,False).stat()
            if st.st_size != prev["packageBytes"] or st.st_mtime_ns != prev["packageTime"]:
                require(sha(package)==prev["packageSha256"],"上一版归档被修改或损坏，请先核查")
        if automatic:
            newest = max(v["mtime"] for v in tree["files"].values())
            if time.time_ns() - newest < 120 * 10**9:
                return "文件刚有写入，等待下次检查"
            if versions and signature(tree)==signature(prev):
                return "无变化"
        for i, (rel, row) in enumerate(tree["files"].items()):
            if i%100==0:
                progress(f"计算校验值  {i+1} / {len(tree['files'])}")
            row["sha256"] = sha(base/rel)
        changes = compare(prev,tree)
        if versions and not any(changes.values()):
            if not automatic:
                self.verify(key,versions[-1])
            return "内容无变化，未生成重复版本"
        a,b = number(versions[-1]) if versions else (0,0)
        ver = f"v{a+1}_0" if major or not versions else f"v{a}_{b+1}"
        number(ver)
        reserve(self.system, size(tree))
        vault = self.vault(key,True)
        now = datetime.now().astimezone()
        filename = f"{key}Snapshot_{now:%Y%m%d}_{ver.replace('_','.')}.zip"
        tree.update(schema=1, key=key, version=ver, created=now.isoformat(timespec="seconds"),
                    parent=versions[-1] if versions else "", package=filename,
                    note=note.strip()[:500], automatic=automatic, changes=changes)
        with tempfile.TemporaryDirectory(dir=vault, prefix=".building") as tmp:
            work = Path(tmp) / ver
            work.mkdir()
            package = work / filename
            with zipfile.ZipFile(package, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=2,
                                 allowZip64=True, strict_timestamps=False) as z:
                for rel in tree["dirs"]:
                    z.mkdir(rel+"/")
                for i,rel in enumerate(tree["files"]):
                    if i%100==0:
                        progress(f"写入快照  {i+1} / {len(tree['files'])}")
                    z.write(plain(base/rel,False), rel)
            progress("正在逐文件核验快照")
            tree["packageSha256"] = sha(package)
            tree["packageBytes"] = package.stat().st_size
            tree["packageTime"] = package.stat().st_mtime_ns
            self.unpack(work, tree)
            require(signature(tree)==signature(scan(base)), "归档期间源文件发生变化，未发布快照")
            raw = json.dumps(tree,ensure_ascii=False,indent=2).encode("utf-8")
            (work/"manifest.json").write_bytes(raw)
            (work/"manifest.sha256").write_text(hashlib.sha256(raw).hexdigest(),encoding="ascii")
            require(self.versions(key)==versions, "另一个任务已经产生新版本，请重试")
            work.rename(vault/ver)
        return ver

    @staticmethod
    def unpack(folder, m, dest=None):
        package = plain(folder/m["package"],False)
        require(sha(package)==m["packageSha256"], "ZIP 包校验不一致")
        expected = set(m["files"]) | {p+"/" for p in m["dirs"]}
        with zipfile.ZipFile(package) as z:
            entries = z.infolist()
            require(set(z.namelist())==expected and len(entries)==len(expected), "文件清单不一致")
            for info in entries:
                name = safe_rel(info.filename.rstrip("/"))
                if info.is_dir():
                    if dest:
                        (dest/name).mkdir(parents=True,exist_ok=True)
                    continue
                row = m["files"][name]
                require(info.file_size==row["bytes"], "长度不符 "+name)
                with z.open(info) as src:
                    if dest:
                        path = dest/name
                        path.parent.mkdir(parents=True,exist_ok=True)
                        with path.open("xb") as out:
                            digest = transfer(src,out)
                        os.utime(path,ns=(row["mtime"],row["mtime"]))
                        require(sha(path)==digest, "恢复后回读失败 "+name)
                    else:
                        digest = transfer(src)
                require(digest==row["sha256"], "文件校验失败 "+name)

    def verify(self,key,ver):
        m=self.read(key,ver)
        self.unpack(self.vault(key)/ver,m)
        return f"{ver} 校验通过，共 {len(m['files'])} 个文件"

    def restore(self,key,ver):
        m=self.read(key,ver)
        reserve(self.system,size(m))
        folder=child_dir(child_dir(self.system,"projectRecovery",True),key,True)
        target=folder/(ver+datetime.now().strftime("_%Y%m%d_%H%M%S_%f"))
        with tempfile.TemporaryDirectory(dir=folder,prefix=".restore") as tmp:
            work=Path(tmp)/"copy"
            work.mkdir()
            self.unpack(self.vault(key)/ver,m,work)
            work.rename(target)
        return target

    def enabled(self,key):
        v=self.vault(key)
        if not v or not os.path.lexists(v/"auto.json"):
            return False
        return json.loads(plain(v/"auto.json",False).read_text(encoding="utf-8")).get("enabled") is True

    def enable(self,key,on):
        self.project(key)
        v=self.vault(key,True)
        if os.path.lexists(v/"auto.json"):
            plain(v/"auto.json",False)
        with tempfile.TemporaryDirectory(dir=v,prefix=".config") as td:
            p=Path(td)/"auto.json"
            p.write_text(json.dumps({"enabled":bool(on)}),encoding="utf-8")
            p.replace(v/"auto.json")

    def auto(self):
        report={}
        for key in self.names():
            try:
                if self.enabled(key):
                    report[key]=self.snapshot(key,"定时监测到内容变化",automatic=True)
            except Exception as exc:
                report[key]="失败 "+str(exc)
        return report


def main():
    parser=argparse.ArgumentParser(description="Workplace 项目管理")
    subs=parser.add_subparsers(dest="action",required=True)
    for action in ("projects","create","preview","originals","save","history","diff","verify","restore","enable","disable","auto"):
        sub=subs.add_parser(action)
        if action not in ("projects","auto"):
            sub.add_argument("key")
        if action=="create":
            sub.add_argument("title")
        if action=="save":
            sub.add_argument("--note",default="")
            sub.add_argument("--major",action="store_true")
        if action in ("verify","restore","diff"):
            sub.add_argument("version")
        if action=="diff":
            sub.add_argument("second")
    args=parser.parse_args()
    mgr=Manager()
    k=getattr(args,"key","")
    act=args.action
    if act=="projects": out=mgr.names()
    elif act=="create": out=mgr.create(k,args.title)
    elif act=="preview": out=mgr.preview(k)
    elif act=="originals": out=mgr.originals(k)
    elif act=="save": out=mgr.snapshot(k,args.note,args.major)
    elif act=="history":
        out=[{x:m[x] for x in ("version","created","note","package")} for m in
             (mgr.read(k,v) for v in mgr.versions(k))]
    elif act=="diff": out=compare(mgr.read(k,args.version),mgr.read(k,args.second))
    elif act=="verify": out=mgr.verify(k,args.version)
    elif act=="restore": out=mgr.restore(k,args.version)
    elif act in ("enable","disable"):
        mgr.enable(k,act=="enable")
        out="已启用" if mgr.enabled(k) else "已关闭"
    else: out=mgr.auto()
    print(json.dumps(out,ensure_ascii=False,indent=2) if isinstance(out,(dict,list)) else out)
    if act=="auto" and any(v.startswith("失败") for v in out.values()):
        raise SystemExit(1)


if __name__=="__main__":
    try:
        main()
    except Exception as error:
        raise SystemExit(str(error))
