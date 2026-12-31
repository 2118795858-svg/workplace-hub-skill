"""Review one local Windows folder and copy selected loose documents to an inbox."""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile

DOCUMENTS = set("pdf doc docx xls xlsx ppt pptx csv txt png jpg jpeg dwg dxf edz eds gsd gsdml esi xml".split())
NATIVE = re.compile(r"\.(ap\d+(?:_\d+)?|elk|edb|isp\d+)$", re.I)
BLOCK = (stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_HIDDEN |
         stat.FILE_ATTRIBUTE_SYSTEM | stat.FILE_ATTRIBUTE_OFFLINE)


def local_dir(path):
    p = Path(os.path.abspath(path))
    if not p.drive or str(p).startswith("\\\\") or p == p.parent:
        raise ValueError("请选择本机的具体资料目录")
    for part in [*reversed(p.parents), p]:
        st = part.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("目录无效或经过联接")
        if part != part.parent and (part.name.startswith(".") or NATIVE.search(part.name)):
            raise ValueError("请避开隐藏目录与工程目录")
    return p


def eligible(p):
    s = p.lstat()
    if (not stat.S_ISREG(s.st_mode) or s.st_file_attributes & BLOCK or s.st_nlink != 1
            or not s.st_size or p.name.startswith((".", "~$")) or os.path.isreserved(p.name)
            or p.suffix.lower()[1:] not in DOCUMENTS):
        return None
    raw = json.dumps([str(p), s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns])
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def inventory(src):
    entries = sorted(src.iterdir(), key=lambda x: x.name.casefold())
    if any(NATIVE.search(p.name) or p.name.casefold() in {".git", "workplacehub.cmd"} for p in entries):
        raise ValueError("发现工程、仓库或工作区入口，停止处理该层")
    result = {}
    for p in entries:
        key = eligible(p)
        if key:
            if key in result:
                raise ValueError("编号冲突")
            result[key] = p
    return result, len(entries) - len(result)


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").digest()


def stage(src, root, files, ids):
    if len(ids) > 50 or len(set(ids)) != len(ids) or not set(ids) <= files.keys():
        raise ValueError("选择重复、失效或超出 50 项，请重新预览")
    if src.is_relative_to(root) or root.is_relative_to(src):
        raise ValueError("来源与工作区必须分开")
    inbox = local_dir(root / "projects/intake")
    if not (root / "workplaceHub.cmd").is_file() or not (root / "system/workplaceHub/hub.py").is_file():
        raise ValueError("找不到工作台入口")
    if any(NATIVE.search(p.name) for p in inbox.iterdir()):
        raise ValueError("收件箱存在工程入口，停止复制")
    if any(os.path.lexists(inbox / files[k].name) for k in ids):
        raise ValueError("收件箱存在同名项，未覆盖")
    with tempfile.TemporaryDirectory(dir=inbox, prefix=".staging-") as folder:
        for key in ids:
            p = files[key]
            tmp = Path(folder) / p.name
            if eligible(p) != key:
                raise ValueError("来源已变化")
            shutil.copyfile(p, tmp)
            if digest(tmp) != digest(p) or eligible(p) != key:
                raise ValueError("文件校验失败")
        for key in ids:
            name = files[key].name
            # Windows rename fails if the destination already exists.
            (Path(folder) / name).rename(inbox / name)
            print("已复制", key, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="包含文件名和选择编号")
    mode.add_argument("--copy", nargs="+", metavar="ID")
    parser.add_argument("--workspace", type=Path)
    a = parser.parse_args()
    if sys.platform != "win32" or sys.version_info < (3, 13):
        parser.error("需要 Windows 和 Python 3.13+")
    if bool(a.copy) != bool(a.workspace):
        parser.error("--copy 和 --workspace 应同时使用")
    src = local_dir(a.source)
    files, skipped = inventory(src)
    if a.copy:
        stage(src, local_dir(a.workspace), files, a.copy)
        return
    summary = {"counts": dict(collections.Counter(p.suffix.lower() for p in files.values())),
               "skipped": skipped}
    if a.list:
        summary["files"] = [dict(id=k, name=p.name, bytes=p.stat().st_size) for k, p in files.items()]
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except ValueError as e:
        raise SystemExit(str(e))
    except OSError as e:
        raise SystemExit(f"文件访问失败 ({e.errno})，核对占用、权限、空间和已复制编号")
