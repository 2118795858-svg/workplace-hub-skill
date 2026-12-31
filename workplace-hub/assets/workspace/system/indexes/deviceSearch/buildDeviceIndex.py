"""Build the local SQLite and offline browser indexes for Workplace device files."""
import json
import importlib.util
import os
import re
import sqlite3
import stat
import subprocess
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("device_protocols", OUTPUT / "protocols.py")
protocols = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(protocols)
SHARED = OUTPUT.parents[2] / "shared"
DEVICES = SHARED / "devices"
PARTS = SHARED / "electrical-design/eplan/parts"

CATEGORIES = {
    "deviceDescriptions": "设备说明文件",
    "frequencyInverters": "变频器", "hmi": "HMI 触摸屏", "lasers": "激光器",
    "lowVoltage": "低压电器", "machineVision": "机器视觉", "motionControl": "运动控制",
    "plc": "PLC 控制器", "remoteIo": "远程 I/O", "robots": "机器人",
    "servoDrives": "伺服驱动", "weldingPowerSupplies": "焊接电源", "eplan": "EPLAN 部件",
}
BRANDS = {
    "siemens":"西门子 Siemens", "abb":"ABB", "omron":"欧姆龙 Omron",
    "schneider":"施耐德 Schneider", "mitsubishi":"三菱 Mitsubishi",
    "beckhoff":"倍福 Beckhoff", "fanuc":"发那科 FANUC", "kuka":"库卡 KUKA",
    "cognex":"康耐视 Cognex", "fronius":"伏能士 Fronius", "inovance":"汇川 Inovance",
}
MODELS = {"general":"通用资料", "s71200":"S7-1200", "s71500":"S7-1500"}
TOPICS = {
    "fieldbus": "现场总线 通讯 通信 设备描述", "communication": "通信 通讯",
    "ioWiring": "接线 信号 IO", "backupRestore": "备份 还原", "programming": "编程",
    "training": "培训", "software": "软件", "maintenance": "维护",
    "options": "选项包 工艺包", "archives": "归档", "hsp": "硬件支持包",
    "backups": "备份 配置", "configuration": "配置", "templates": "模板",
    "protocols": "协议", "functionBlocks": "功能块",
}
TITLES = {}
TYPES = {
    "手册文档": "pdf chm doc docx",
    "培训资料": "ppt pptx mp4",
    "图表清单": "xls xlsx dwg dxf",
    "通信文件": "eds gsd gsdml esi",
    "配置与选件": "kop isp20 dmb",
    "工程示例": "ap15 ap16 ap17 ap18 ap19 ap20 ap21 zap15 zap16 zap17 zap18 zap19 zap20 zap21 hcp hcpp fe project",
    "安装包与软件": "msi",
    "EPLAN 部件": "edz",
}
EXTENSIONS = {ext: kind for kind, extensions in TYPES.items() for ext in extensions.split()}
MAIN_PROGRAMS = {"setup.exe"}


def walk(folder):
    # Junctions preserve old absolute paths. Never follow them into duplicate trees.
    with os.scandir(folder) as entries:
        for entry in sorted(entries, key=lambda item: item.name.casefold()):
            info = entry.stat(follow_symlinks=False)
            if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                continue
            if entry.is_dir(follow_symlinks=False):
                yield from walk(Path(entry.path))
            elif entry.is_file(follow_symlinks=False) and not entry.name.startswith("~$"):
                yield Path(entry.path), info


def part_models(path):
    # List the 7z members only. EPLAN part identifiers and macro base names may differ.
    try:
        result = subprocess.run([str(Path(os.environ["SystemRoot"])/"System32/tar.exe"), "-tf", str(path)], capture_output=True,
                                check=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as exc:
        print("EDZ members unavailable:", path.name, exc)
        return path.stem
    names = result.stdout.decode("utf-8", "replace").splitlines()
    identifiers = []
    macros = []
    for member in names:
        if member.endswith(".part.xml"):
            identifiers.append(Path(member).name.removesuffix(".part.xml").split(".", 1)[-1])
        elif member.endswith(".ema") and member.startswith("items/macro/Siemens/"):
            macros.append(Path(member).stem.removesuffix("_3D").removesuffix("_2D"))
    return " / ".join(dict.fromkeys(identifiers + macros)) or path.stem


def describe(path, series):
    if path.suffix.lower() == ".edz":
        return part_models(path)
    if series == "dataMan":
        model = re.search(r"\bDM\d{2,4}[A-Za-z]?(?=[_./\\])", str(path), re.I)
        if model:
            return "DataMan " + model[0].upper()
    if series.startswith("kss8_"):
        return "KSS 8." + series[-1]
    if series in MODELS:
        return MODELS[series]
    if re.fullmatch(r"[a-z]+\d+[a-z]*", series):
        return series.upper()
    return series[:1].upper() + series[1:]


def classify(path, topic, depth):
    ext = path.suffix.lower().lstrip(".")
    name = path.name.lower()
    if name == "elemuseinfo.esi":
        # AutoShop project metadata, not an EtherCAT slave description.
        return "配套文件"
    if ext in EXTENSIONS:
        return EXTENSIONS[ext]
    if ext == "xml" and (topic == "fieldbus" or name.startswith("gsdml")):
        return "通信文件"
    if ext in {"rar", "zip", "7z"} and depth <= 6:
        if topic == "fieldbus":
            return "通信文件"
        if topic == "software":
            return "安装包与软件"
        return "压缩归档"
    if ext == "exe" and (depth <= 5 or name in MAIN_PROGRAMS):
        return "安装包与软件"
    if depth <= 5 and ext in {"txt", "jpg", "i6x"}:
        return "参考资料"
    return "配套文件"


def description_info(path, parts, model, kind, title, aliases):
    """Classify fieldbus resources without splitting vendor packages."""
    suffix = path.suffix.lower()
    if parts[0] == "deviceDescriptions":
        aliases.append("现场总线 设备描述 通信")
        if suffix in {".zip", ".rar", ".7z"}:
            kind = "通信文件"
        if len(parts) >= 3 and parts[2] == "etherCat":
            aliases.append("EtherCAT ESI")
            model = "EtherCAT"
            if suffix == ".xml":
                with path.open("rb") as source:
                    header = source.read(8192).replace(b"\0", b"")
                tag = re.search(rb"<(EtherCATInfo|EtherCATDict|EtherCATDiag)(?=[\s/>])", header)
                if tag:
                    model = re.sub(r" (?:Dict|Diag)$", "", path.stem.removeprefix("Beckhoff "))
                    if tag[1] == b"EtherCATInfo":
                        kind, title = "通信文件", "EtherCAT ESI 设备说明文件"
                    else:
                        kind = "配套文件"
                        title = "EtherCAT 对象字典" if tag[1] == b"EtherCATDict" else "EtherCAT 诊断文件"
        elif suffix == ".xml" and path.name.lower().startswith("gsdml"):
            kind = "通信文件"
    # A description supplied with an application stays in its original installation tree.
    if kind == "通信文件" and (suffix in {".gsd", ".gsdml", ".eds"} or
                         (suffix == ".xml" and path.name.lower().startswith("gsdml"))):
        aliases.append("设备说明文件 设备描述 现场总线")
    return model, kind, title




def facets_for(path, relative, topic, kind, title):
    """Navigation dimensions are separate from the existing files.kind field."""
    ext, name = path.suffix.lower(), path.name.lower()
    if kind == "配套文件":
        if title in {"EtherCAT 对象字典", "EtherCAT 诊断文件"}:
            return "设备说明文件", title.split()[-1], "EtherCAT", ""
        return "配套文件", "", "", ""
    protocol = protocols.device_labels(path, kind, relative, title)
    language = ""
    if kind in {"手册文档", "培训资料"}:
        for code,label in (("zh|chs|chinese|chn|cn","中文"), ("en|english|eng","英文"),
                           ("de|deutsch|ger","德文"), ("ja|jp|japanese|jpn","日文")):
            if re.search(r"(?:^|[._/ -])(?:"+code+r")(?=[._/ -]|$)",relative,re.I):
                language = label
                break
    if kind == "通信文件":
        family = "设备说明文件"
        usage = {".gsd":"GSD", ".gsdml":"GSDML", ".eds":"EDS", ".esi":"ESI",
                 ".zip":"描述文件包", ".rar":"描述文件包", ".7z":"描述文件包"}.get(ext,"总线文件")
        if ext == ".xml":
            if name.startswith("gsdml"):
                usage = "GSDML"
            elif "ESI" in title:
                usage = "ESI"
    elif kind == "手册文档":
        family = "手册文档"
        usage = {"programming":"编程手册","backupRestore":"备份还原","maintenance":"维护手册",
                 "communication":"通信手册","ioWiring":"接线说明","training":"培训资料",
                 "functions":"功能说明","examples":"例程说明","options":"选件手册",
                 "software":"软件文档","projects":"工程文档"}.get(topic,"设备手册")
        if ext == ".chm":
            usage = "帮助文档"
        elif re.search(r"接线|wiring",name):
            usage = "接线说明"
        elif re.search(r"快速|quick[ _-]?(start|reference)",name):
            usage = "快速指南"
        elif re.search(r"通信|通讯|communication",name):
            usage = "通信手册"
    elif kind == "安装包与软件":
        family = "软件与固件"
        if "firmware" in name:
            usage = "固件包"
        elif ext == ".exe" and name in MAIN_PROGRAMS - {"setup.exe"}:
            usage = "软件入口"
        elif ext == ".exe" and "setup" not in name and "installer" not in name:
            usage = "工具程序"
        else:
            usage = "安装与升级"
    elif kind == "配置与选件" or topic in {"configuration","options"}:
        family = "配置与选件"
        usage = {"backups":"参数备份","options":"选件包","hsp":"硬件支持包"}.get(topic,"配置文件")
    elif kind == "工程示例" or (topic in {"examples","templates"} and kind == "压缩归档"):
        family = "工程示例"
        usage = {"templates":"工程模板","functionBlocks":"功能块"}.get(topic,
            "工程压缩包" if kind == "压缩归档" or ext.startswith(".zap") else "示例程序")
    elif kind == "EPLAN 部件":
        family, usage = "EPLAN 部件", "EDZ"
    else:
        family, usage = "其他资料", kind
    return family, usage, protocol, language


def catalog(facets=None):
    for folder in (DEVICES, PARTS):
        for path, info in walk(folder):
            relative = path.relative_to(SHARED).as_posix()
            parts = path.relative_to(folder).parts
            if folder == PARTS:
                if path.suffix.lower() != ".edz":
                    continue
                category, brand, series, topic = "eplan", parts[0], "", ""
            else:
                if path.name == "README.md" and len(parts) == 1:
                    continue
                category, brand, series, topic = (list(parts[:-1]) + [""] * 4)[:4]
            kind = classify(path, topic, len(parts))
            if topic == "software" and path.name.lower() in {
                "7z.exe","rcc.exe","sqlite3.exe","lrelease.exe","uninst.exe","unins000.exe",
                "hmiautorun.exe","hmiruntime.exe","setupserverx64.exe","setupserverx86.exe",
                "closeprojecttrack.txt"
            }:
                kind = "配套文件"
            title = TITLES.get(path.name, "")
            aliases = [TOPICS.get(topic, "")]
            if brand == "cognex":
                aliases.append("扫码器 扫码枪 读码器 条码")
            if brand == "fronius":
                aliases.append("弗尼斯 福尼斯")
            if brand == "fanuc":
                aliases.append("发那克 法那科")
                if "PNS" in path.name or "RSR" in path.name:
                    aliases.append("选程 启动")
            if brand == "siemens" and series in {"v90", "s120", "g120"}:
                aliases.append("SINAMICS")
            if series in {"automationFramework", "tiaPortalV20"}:
                aliases.append("博图 博途 TIA Portal")
            if series == "dataMan" and "Communications" in parts:
                aliases.append("通信")
            if category == "weldingPowerSupplies":
                aliases.append("焊机")
            if category == "hmi":
                aliases.append("人机界面")
            if category == "remoteIo":
                aliases.append("分布式IO 远程IO")
            if kind == "手册文档":
                aliases.append("说明书 文档")
            if kind == "安装包与软件":
                aliases.append("安装包 软件")
            if "GSDML" in path.name.upper():
                aliases.append("PROFINET 通信")
            if "Chinese" in parts:
                aliases.append("中文")
            model = describe(path, series or "general")
            if folder == DEVICES:
                model, kind, title = description_info(path, parts, model, kind, title, aliases)
            facets_row = facets_for(path, relative, topic, kind, title)
            if facets_row[0] != "配套文件":
                if facets is not None:
                    facets.append((relative, *facets_row))
                aliases.extend(v for v in facets_row if v)
            yield (relative, path.name, CATEGORIES.get(category, category or "待分类"),
                   BRANDS.get(brand, brand or "待分类"), model,
                   kind, title, " ".join(aliases).strip(), info.st_size, int(info.st_mtime))


def build():
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with tempfile.TemporaryDirectory(dir=OUTPUT) as staging:
        db = Path(staging) / "devices.sqlite"
        script = Path(staging) / "catalog.js"
        connection = sqlite3.connect(db)
        try:
            with connection:
                connection.executescript("""
                    CREATE TABLE files (
                        path TEXT PRIMARY KEY, name TEXT, category TEXT, brand TEXT,
                        model TEXT, kind TEXT, title TEXT, aliases TEXT, bytes INTEGER, mtime INTEGER
                    );
                    CREATE INDEX by_model ON files(category, brand, model);
                    CREATE INDEX by_name ON files(name COLLATE NOCASE);
                    CREATE INDEX by_kind ON files(kind);
                    CREATE TABLE facets(path TEXT PRIMARY KEY, family TEXT, usage TEXT, protocol TEXT, language TEXT);
                    CREATE TABLE metadata(updated TEXT);
                """)
                facets = []
                connection.executemany("INSERT INTO files VALUES (?,?,?,?,?,?,?,?,?,?)", catalog(facets))
                connection.executemany("INSERT INTO facets VALUES (?,?,?,?,?)", facets)
                connection.execute("INSERT INTO metadata VALUES (?)", (stamp,))
                rows = list(connection.execute(
                    "SELECT path,category,brand,model,kind,title,aliases,bytes,mtime,"
                    "family,usage,protocol,language FROM files LEFT JOIN facets USING(path) "
                    "ORDER BY kind='配套文件', length(path), path"))
                if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise RuntimeError("Device catalog verification failed")
        finally:
            connection.close()
        data = json.dumps({"updated": stamp, "rows": rows}, ensure_ascii=False, separators=(",", ":"))
        script.write_text("window.deviceCatalog=" + data + ";\n", encoding="utf-8")
        db.replace(OUTPUT / db.name)
        script.replace(OUTPUT / script.name)
        print("Files:", len(rows), "Categories:", len(set(r[1] for r in rows)))
        print("Primary entries:", len(rows) - Counter(r[4] for r in rows)["配套文件"])


if __name__ == "__main__":
    build()
