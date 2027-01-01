"""Offline release preparation. Reads only approved source files, never invokes Git or a network API."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import unicodedata
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LIST = "tools/release-files.txt"
MANIFEST = "workplace-hub/assets/manifest.json"
UPDATES = "workplace-hub/assets/systemUpdates.json"
TEMPLATE = "workplace-hub/assets/workspace/"
EXT = {".cmd", ".py", ".cs", ".js", ".css", ".svg", ".html", ".md", ".yaml"}
OTHER = {MANIFEST, UPDATES, LIST, ".gitattributes", TEMPLATE + ".gitignore",
         TEMPLATE + "shared/templates/industrialAutomation/layout.txt"}
RULES = {
    "local path": r"(?<!\w)[A-Za-z]:[\\/]|(?:Users|Desktop)[\\/]|\\\\(?:vmware|server)[\\.]",
    "mail address": r"[\w.%+-]+@[\w.-]+\.[a-z]{2,}",
    "phone number": r"(?<!\d)1[3-9]\d{9}(?!\d)",
    "internal address": r"\b(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+\b",
    "credential": r"gh[pousr]_[a-z0-9]{16,}|github[_]pat_[a-z0-9_]{20,}|sk-[a-z0-9]{16,}|AKIA[A-Z0-9]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|(?:api_key|password|passwd|secret|token)\s*=\s*['\x22][^'\x22]{8,}",
    "encoded content": r"[a-z0-9+/]{110,}",
}


def stop(message):
    raise ValueError(message)


def check_item(path, directory):
    st = path.lstat()
    if (getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or
            stat.S_ISLNK(st.st_mode) or
            (not stat.S_ISDIR(st.st_mode) if directory else
             not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > 1024 * 1024)):
        stop("Link, special item or oversized file detected")


def approved():
    check_item(ROOT / "tools", True)
    check_item(ROOT / LIST, False)
    lines = (ROOT / LIST).read_text("utf-8").splitlines()
    expected = set(lines)
    if len({n.casefold() for n in lines}) != len(lines) or not {LIST, MANIFEST, UPDATES, "tools/prepare_release.py"} <= expected:
        stop("Invalid release list")
    for rel in lines:
        p = PurePosixPath(rel)
        if (not rel or p.is_absolute() or p.as_posix() != rel or ".." in p.parts or
                not re.fullmatch(r"[A-Za-z0-9_./-]+", rel) or
                (rel not in OTHER and (p.suffix not in EXT or any(c.startswith(".") for c in p.parts)))):
            stop("Unapproved path or file type in release list")
    seen = set()
    folders = [ROOT]
    while folders:
        folder = folders.pop()
        for p in folder.iterdir():
            rel = p.relative_to(ROOT).as_posix()
            if rel == ".git":
                continue
            if rel in expected:
                check_item(p, False)
                seen.add(rel)
            elif any(n.startswith(rel + "/") for n in expected):
                check_item(p, True)
                folders.append(p)
            else:
                stop("Unexpected item outside release list. Review locally before packaging.")
    if expected != seen:
        stop("Missing approved file")
    return sorted(expected)


def scan(data, terms):
    patterns = [(k, re.compile(v, re.I)) for k, v in RULES.items()]
    for name, raw in data.items():
        text = unicodedata.normalize("NFKC", raw.decode("utf-8-sig"))
        if "\0" in text:
            stop("Binary content detected")
        for i, line in enumerate([name, *text.splitlines()]):
            if any(t in line.casefold() for t in terms):
                stop(f"{name} line {i} matches a private term")
            for label, regex in patterns:
                if regex.search(line):
                    stop(f"{name} line {i} needs review ({label})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-terms", type=Path, help="UTF-8 file outside repository, one term per line")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--zip", type=Path, help="New output file outside the repository")
    mode.add_argument("--refresh-manifest", action="store_true")
    args = parser.parse_args()
    terms = []
    if args.private_terms:
        if args.private_terms.resolve().is_relative_to(ROOT):
            stop("Keep private terms outside repository")
        terms = [unicodedata.normalize("NFKC", t.strip()).casefold()
                 for t in args.private_terms.read_text("utf-8-sig").splitlines() if t.strip()]
        if not terms:
            stop("Private term list is empty")
    data = {n: (ROOT / n).read_bytes() for n in approved()}
    scan(data, terms)
    expected = {k[len(TEMPLATE):]: hashlib.sha256(raw).hexdigest()
                for k, raw in data.items() if k.startswith(TEMPLATE)}
    if not expected:
        stop("No template files")
    # Keep the published starter layout immutable. Only tool code gets incremental hashes.
    baseline = json.loads(data[MANIFEST])
    delta = {rel: value for rel, value in expected.items() if baseline.get(rel) != value}
    if baseline.keys() - expected.keys() or any(not rel.startswith(("system/workplaceHub/", "system/indexes/workplaceSearch/"))
                                               or Path(rel).suffix not in {".py", ".css", ".js", ".html", ".md"} for rel in delta):
        stop("Non-tool template change requires separate review")
    if json.loads(data[UPDATES]) != delta:
        if not args.refresh_manifest:
            stop("Template changed. Review the diff before refreshing manifest.")
        (ROOT / UPDATES).write_text(json.dumps(delta, indent=2) + "\n", encoding="utf-8", newline="\n")
        print("Tool checksums updated. Review changes and rerun checks.")
        return
    print(f"Checked {len(data)} files and {len(expected)} templates. Private terms: {len(terms)}.")
    if args.zip:
        out = args.zip.resolve()
        if out.is_relative_to(ROOT) or out.suffix.lower() != ".zip":
            stop("Choose a new ZIP outside repository")
        with zipfile.ZipFile(out, "x") as archive:
            for rel, raw in data.items():
                info = zipfile.ZipInfo("workplace-hub-skill/" + rel)
                archive.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        print("ZIP SHA256", hashlib.sha256(out.read_bytes()).hexdigest())


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc))
