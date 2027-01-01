"""Install a clean Workplace Hub to a new local Windows directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

HERE = Path(__file__).resolve().parents[1]
ASSETS = HERE / "assets" / "workspace"
DIRS = ("projects/intake", "projects/industrial-automation/shared/electrical-selection",
        "shared/devices", "shared/electrical-design/eplan/parts", "shared/software",
        "shared/programLibrary", "shared/templates/industrialAutomation", "operations/meeting-notes",
        "knowledgeBase/lessonsLearned", "system/skillRegistry", "system/tiaManager/incoming",
        "system/tiaManager/assignments", "system/projectVersions")
JOBS = (("indexes/deviceSearch/buildDeviceIndex.py",), ("tiaManager/catalog.py",),
        ("indexes/workplaceSearch/search.py","--build"), ("maintenance/workspaceCare/care.py",))

def verify():
    files = json.loads((HERE / "assets" / "manifest.json").read_text("utf-8"))
    updates = json.loads((HERE / "assets" / "systemUpdates.json").read_text("utf-8"))
    if not isinstance(updates, dict) or any(
        not rel.startswith(("system/workplaceHub/", "system/indexes/workplaceSearch/"))
        or Path(rel).suffix not in {".py", ".css", ".js", ".html", ".md"}
        or any(part.startswith(".") for part in rel.split("/")) for rel in updates
    ):
        raise ValueError("增量清单仅允许工作台和检索工具源码")
    files.update(updates)
    for rel, expected in files.items():
        parts = rel.split("/")
        path = ASSETS
        for part in parts:
            if part in ("", ".", "..") or "\\" in part or ":" in part or os.path.isreserved(part):
                raise ValueError("非法模板路径")
            path = path / part
            if path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("模板中存在链接")
        if not path.resolve().is_relative_to(ASSETS.resolve()) or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("请重新获取完整模板 " + rel)
    return files

def install(target, files):
    root = target.expanduser().absolute()
    if os.path.lexists(root) or not root.parent.is_dir():
        raise ValueError("请指定已有父目录下尚不存在的新目录")
    root = root.resolve()
    if root.is_relative_to(HERE.parent) or str(root).startswith("\\\\"):
        raise ValueError("请选择 Skill 仓库以外的本地目录")
    root.mkdir()
    for d in DIRS:
        (root / d).mkdir(exist_ok=True, parents=True)
    for rel, expected in files.items():
        data = (ASSETS / rel).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("模板已变化")
        dest = root / rel
        dest.parent.mkdir(exist_ok=True, parents=True)
        with dest.open("xb") as f:
            f.write(b"*\n" if rel == ".gitignore" else data)
    for name, *flags in JOBS:
        subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(root / "system" / name), *flags],
                       cwd=root, check=True)
    print("双击启动", root / "workplaceHub.cmd")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    args = parser.add_mutually_exclusive_group(required=True)
    args.add_argument("--check", action="store_true")
    args.add_argument("--target", type=Path)
    a = parser.parse_args()
    if sys.platform != "win32" or sys.version_info < (3,13):
        parser.error("需要 Windows 和 Python 3.13 或更新版本")
    files = verify()
    print("已核对模板文件", len(files))
    if a.target:
        install(a.target, files)

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        raise SystemExit(str(e))
