#!/usr/bin/env python3
"""修复 macOS Electron 原生“编辑”菜单仍显示英文角色名称的问题。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path


RELATIVE = Path("Contents/Resources/app/out/main.js")
ORIGINAL = (
    'let l;return typeof t=="string"?l=t:Array.isArray(t)&&(l=t[0]),U&&('
    'l==="editor.action.clipboardCutAction"||l==="glass.osEditCut"?c.role="cut":'
    'l==="editor.action.clipboardCopyAction"||l==="glass.osEditCopy"?c.role="copy":'
    'l==="editor.action.clipboardPasteAction"||l==="glass.osEditPaste"?c.role="paste":'
    'l==="glass.osEditSelectAll"&&(c.role="selectAll"),l==="undo"?'
)
REPLACEMENT_V1 = (
    'let l;return typeof t=="string"?l=t:Array.isArray(t)&&(l=t[0]),'
    '(l==="undo"?c.label="撤销":l==="redo"?c.label="重做":'
    'l==="editor.action.clipboardCutAction"||l==="glass.osEditCut"?c.label="剪切":'
    'l==="editor.action.clipboardCopyAction"||l==="glass.osEditCopy"?c.label="复制":'
    'l==="editor.action.clipboardPasteAction"||l==="glass.osEditPaste"?c.label="粘贴":'
    'l==="glass.osEditSelectAll"||l==="editor.action.selectAll"?c.label="全选":0),'
    'U&&(l==="undo"?'
)
REPLACEMENT = REPLACEMENT_V1.replace(
    'l==="undo"?c.label="撤销":l==="redo"?c.label="重做":',
    'l==="undo"||s==="Undo"?c.label="撤销":l==="redo"||s==="Redo"?c.label="重做":',
)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    target = args.app / RELATIVE
    original = target.read_bytes()
    source = original.decode("utf-8")
    original_count = source.count(ORIGINAL)
    previous_count = source.count(REPLACEMENT_V1)
    if original_count == 1 and previous_count == 0:
        patched_source = source.replace(ORIGINAL, REPLACEMENT, 1)
    elif original_count == 0 and previous_count == 1:
        patched_source = source.replace(REPLACEMENT_V1, REPLACEMENT, 1)
    else:
        raise SystemExit(
            f"原生编辑菜单定位异常：原版 {original_count} 处，旧补丁 {previous_count} 处"
        )
    patched = patched_source.encode("utf-8")
    if not args.dry_run:
        atomic_write(target, patched)
    print(json.dumps({"dry_run": args.dry_run, "changes": 1,
                      "original_sha256": digest(original),
                      "patched_sha256": digest(patched)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
