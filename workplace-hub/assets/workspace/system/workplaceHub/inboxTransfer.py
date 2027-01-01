"""Local-only file intake and verified copy of protected packages."""
from pathlib import Path
from urllib.parse import unquote
from contextlib import closing
import hashlib
import json
import sqlite3
import os
import re
import secrets
import shutil
import stat
import tempfile
import time

ROOT = "projects/intake"
BASE = "projects/industrial-automation/"
MAX_FILE = 2 * 1024**3
REPARSE = stat.FILE_ATTRIBUTE_REPARSE_POINT
GUARD = {"readme.md", "agents.md", "skill.md", "desktop.ini", "thumbs.db"}
NATIVE = re.compile(r"\.(ap\d+(?:_\d+)?|elk|edb|s7p|al\d+|isp\d+)$", re.I)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def clean(name):
    return (isinstance(name, str) and 0 < len(name) <= 255 and name.isprintable()
            and not name.startswith((".", "~$")) and name == name.strip()
            and not name.endswith(".") and not os.path.isreserved(name)
            and not any(x in name for x in ("\\", "/", ":")))


def approved(name, rules):
    return (clean(name) and name.casefold() not in GUARD and
            (Path(name).suffix[1:].lower() in rules.SUPPORTED or re.search(r"\.zap\d+(?:_\d+)?$", name, re.I)))


def receive(local, rules, stream, header, size):
    check(os.name == "nt", "请使用 Windows 工作台")
    name = unquote(header, encoding="utf-8", errors="strict")
    check(approved(name, rules), "仅接收独立资料或工程归档包。成套软件请用“打开收件文件夹”整体复制。")
    check(0 < size <= MAX_FILE, "请选择非空且不超过 2 GiB 的文件")
    folder = local(ROOT)
    check(not any(NATIVE.search(p.name) for p in folder.iterdir()), "收件箱含原生工程入口，请先核对配套文件")
    check(not os.path.lexists(folder / name), "已有同名文件，已跳过。请核对版本。")
    check(shutil.disk_usage(folder).free > size + 32 * 1024**2, "收件箱磁盘空间不足")
    # Keep partial uploads out of the indexed directories. Windows rename refuses replacement.
    with tempfile.TemporaryDirectory(dir=local("system/workplaceHub"), prefix=".upload-") as work:
        tmp = Path(work) / "payload"
        remaining = size
        with tmp.open("xb") as f:
            while remaining:
                buf = stream.read(min(1024 * 1024, remaining))
                check(buf, "传输中断，未写入收件箱")
                f.write(buf)
                remaining -= len(buf)
        # Browser File objects omit the original Windows security zone.
        with open(str(tmp) + ":Zone.Identifier", "xb") as ads:
            ads.write(b"[ZoneTransfer]\r\nZoneId=3\r\n")
        check(local(ROOT) == folder, "收件目录已变化")
        try:
            tmp.rename(folder / name)
        except FileExistsError:
            raise ValueError("已有同名文件，已跳过") from None
    return {"name": name, "size": size}


def snapshot(src):
    """Collect a sorted digest of the whole package, including empty subfolders."""
    rows = []
    stack = [src]
    total = count = 0
    while stack:
        p = stack.pop()
        st = p.lstat()
        check(not st.st_file_attributes & REPARSE and clean(p.name), "包含联接或特殊路径，保留原位")
        check(not NATIVE.search(p.name), "包含原生工程，请使用对应工程软件归档")
        rel = p.relative_to(src).as_posix()
        if stat.S_ISDIR(st.st_mode):
            check(p.name.casefold() not in {"node_modules", "windows", "system volume information"}, "请单独核对该目录")
            rows.append((rel, None))
            stack.extend(p.iterdir())
        else:
            check(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "仅支持独立文件")
            with p.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            end = p.lstat()
            check((st.st_ino, st.st_size, st.st_mtime_ns) == (end.st_ino, end.st_size, end.st_mtime_ns),
                  "源文件正在变化，请稍后再试")
            rows.append((rel, digest))
            total += st.st_size
            count += 1
    check(count and total, "没有可复制的文件")
    return sorted(rows), total, count


def describe(src, directory):
    rows, total, count = snapshot(src)
    check((rows[0][1] is None) == directory, "项目类型已变化")
    return rows, total, count


def destination(box, project, directory):
    if directory and project == "@software":
        return "shared/software"
    check(project in box.projects and clean(project), "请选择有效项目")
    return BASE + project + ("/references" if directory else "/automation/plc/backups")


def prepare(box, args):
    item = box.files.get(args.get("id"))
    check(item and item.get("copyMode"), "请重新识别并选择可复制的资料")
    directory = item["copyMode"] == "folder"
    folder = destination(box, args.get("project"), directory)
    name = item["name"]
    check(clean(name), "无效的文件名")
    source, target = ROOT + "/" + name, folder + "/" + name
    check(not os.path.lexists(box.local(folder) / name), "目标已存在，未覆盖。请先核对版本。")
    check(target.casefold() not in box._references(), "目标路径已被博图清单引用")
    rows, total, count = describe(box.local(source), directory)
    if not directory:
        check(rows[0][1] == item["_hash"], "文件已变化，请重新识别")
    check(shutil.disk_usage(box.local(folder)).free > total, "目标空间不足")
    token = secrets.token_urlsafe(28)
    preview = dict(source=source, target=target, size=total, count=count, directory=directory)
    box.plans.clear()
    box.copy_plan = (token, time.monotonic() + 300, preview, rows)
    return dict(token=token, **preview)


def confirm(box, args):
    plan, box.copy_plan = box.copy_plan, None
    check(plan and args.get("confirm") is True and args.get("token") == plan[0] and
          time.monotonic() < plan[1], "确认已失效，请重新预览")
    _, _, info, rows = plan
    check(all(args.get(k) == info[k] for k in ("source","target")), "确认路径与预览不一致")
    box.message = ""
    box._begin("正在复制并校验，原件留在收件箱", lambda: execute(box, info, rows))
    return box.status()


def execute(box, info, rows):
    source, target = info["source"], info["target"]
    try:
        src = box.local(source)
        folder, name = target.rsplit("/", 1)
        dest = box.local(folder)
        check(not os.path.lexists(dest / name), "目标已存在，未覆盖")
        check(snapshot(src)[0] == rows, "来源已变化，取消复制")
        with tempfile.TemporaryDirectory(dir=box.local("system/workplaceHub"), prefix=".copy-") as work:
            tmp = Path(work) / "package"
            for rel, digest in rows:
                path = tmp if rel == "." else tmp / rel
                if digest is None:
                    path.mkdir()
                else:
                    p = box.local(source if rel == "." else source + "/" + rel)
                    shutil.copy2(p, path, follow_symlinks=False)
            check(snapshot(tmp)[0] == rows and snapshot(src)[0] == rows, "校验失败，未发布副本")
            check(box.local(folder) == dest and target.casefold() not in box._references(), "目标已变化")
            check(os.name == "nt", "仅支持 Windows")
            digest = (hashlib.sha256(json.dumps(rows).encode()).hexdigest() if info["directory"] else rows[0][1])
            entry = dict(id=secrets.token_hex(12), batch=secrets.token_hex(10), parent=None,
                         source=source, target=target, size=info["size"], sig=(), digest=digest)
            with closing(box.journal.open()) as db:
                box.journal.start(db, [entry])
                try:
                    tmp.rename(dest / name)
                except OSError:
                    box.journal.finish(db, entry, "failed", "未能写入副本，原件保留")
                    raise
                reason = "目录清单 SHA-256" if info["directory"] else "文件 SHA-256"
                box.journal.finish(db, entry, "copied", reason + " 已核对。保留原件，副本不支持移动撤销。")
        box.message = "已复制至 " + target + "。原件保留在收件箱，原路径仍可使用。"
        try:
            box._refresh_indexes(False)
        except Exception:
            box.message += " 请在搜索中心按 F5 更新索引。"
    except sqlite3.Error:
        box.message = "归档记录写入异常，请先核对副本和归档历史，勿重复提交。"
    except (ValueError, OSError) as exc:
        box.message = str(exc) if isinstance(exc, ValueError) else "复制未完成，请核对路径、重名、空间或文件占用"
    return box._scan()
