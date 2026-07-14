#!/usr/bin/env python3
"""把已验证的 v3 合并补丁应用到独立 Cursor 副本。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_PLAN = ROOT / "v3_combined_plan.json"


def digest(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def render(raw: bytes, changes: list[dict], relative: str) -> bytes:
    source = raw.decode("utf-8")
    ordered = sorted(changes, key=lambda row: (row["offset"], row["end"]))
    parts, cursor = [], 0
    for change in ordered:
        start, end = int(change["offset"]), int(change["end"])
        if start < cursor or source[start:end] != change["original_literal"]:
            raise SystemExit(f"原文定位或补丁范围不一致：{relative}@{start}")
        before, after = change["context_before"], change["context_after"]
        if (source[max(0, start - len(before)):start] != before or
                source[end:end + len(after)] != after or
                digest(before + "<STRING>" + after) != change["context_sha256"]):
            raise SystemExit(f"补丁上下文不一致：{relative}@{start}")
        parts.extend((source[cursor:start], change["replacement_literal"]))
        cursor = end
    parts.append(source[cursor:])
    return "".join(parts).encode("utf-8")


def atomic_write(path: Path, data: bytes) -> None:
    mode = path.stat().st_mode
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    with (args.app / "Contents/Info.plist").open("rb") as stream:
        version = plistlib.load(stream)["CFBundleShortVersionString"]
    if version != plan.get("cursor_version"):
        raise SystemExit(f"Cursor 版本不一致：应用 {version}，计划 {plan.get('cursor_version')}")

    prepared = []
    for entry in plan["files"]:
        target = args.app / entry["relative_path"]
        original = target.read_bytes()
        if digest(original) != entry["original_sha256"]:
            raise SystemExit(f"原版哈希不一致：{entry['relative_path']}")
        patched = render(original, entry["changes"], entry["relative_path"])
        if digest(patched) != entry["patched_sha256"]:
            raise SystemExit(f"补丁哈希不一致：{entry['relative_path']}")
        prepared.append((target, patched))

    if not args.dry_run:
        for target, patched in prepared:
            atomic_write(target, patched)
    print(json.dumps({"dry_run": args.dry_run, "files": len(prepared),
                      "locations": plan["combined_location_count"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
