"""Explicit protocol labels for device and workspace search. No document execution."""
import re
import unicodedata

RULES = [
    ("PROFINET", r"profi[\s_-]?net|gsdml"),
    ("EtherCAT", r"ether[\s_-]?cat"),
    ("EtherNet/IP", r"ethernet[\s./_-]?ip(?![a-z])|/eipeds/"),
    ("CANopen", r"can[\s_-]?open"),
    ("PROFIBUS", r"profi[\s_-]?bus"),
    ("DeviceNet", r"device[\s_-]?net"),
    ("Modbus TCP", r"modbus[\s._/-]*tcp|tcp[\s._/-]*modbus"),
    ("Modbus RTU", r"modbus[\s._/-]*rtu|rtu[\s._/-]*modbus"),
    ("OPC UA", r"opc[\s._-]?ua"),
    ("IO-Link", r"(?<![a-z])io[\s_-]?link(?![a-z])"),
    ("CC-Link", r"cc[\s_-]?link"),
    ("MQTT", r"mqtt"),
    ("EtherNet POWERLINK", r"ethernet[\s_-]*powerlink"),
]
MATCHERS = [(label,re.compile(pattern,re.I)) for label,pattern in RULES]


def labels(path, title="", known="", kind=""):
    """Keep multiple matches. Generic Ethernet, PN and EDS alone are ambiguous."""
    text=unicodedata.normalize("NFKC",path+" "+title).casefold()
    names=[label for label,rx in MATCHERS if rx.search(text)]
    if path.lower().endswith(".gsd") and "PROFIBUS" not in names:
        names.append("PROFIBUS")
    if "modbus" in text and not any(x.startswith("Modbus ") for x in names):
        names.append("Modbus")
    for label in known.split(" | "):
        if label and label not in names and label!="待核对":
            names.append(label)
    if not names and (kind=="通信文件" or path.lower().endswith(".eds")):
        names.append("待核对")
    return names


def device_labels(path,kind,relative,title):
    known=""
    if path.suffix.lower()==".eds" and kind=="通信文件":
        with path.open("rb") as f:
            head=f.read(32768).lower()
        if b"canopen" in head:
            known="CANopen"
        elif re.search(rb"ethernet[ /_-]?ip",head):
            known="EtherNet/IP"
        elif b"devicenet" in head:
            known="DeviceNet"
    return " | ".join(labels(relative,title,known,kind))
