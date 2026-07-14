#!/usr/bin/env python3
"""修复 Cursor 与新版中文语言包模块名不匹配导致的原生菜单漏译。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

APP_ROOT = Path("/Applications/Cursor.app/Contents/Resources/app")
USER_DATA = Path.home() / "Library/Application Support/Cursor"

# Electron 主进程和自定义标题栏使用两套模块；两套都补齐才能覆盖真实菜单。
MENU_TRANSLATIONS = {
    "mFile": "&&文件",
    "mEdit": "&&编辑",
    "mSelection": "&&选择",
    "mView": "&&查看",
    "mGoto": "&&转到",
    "mRun": "&&运行",
    "mTerminal": "&&终端",
    "mWindow": "窗口",
    "mHelp": "&&帮助",
}
TARGET_MODULES = (
    "vs/platform/menubar/electron-main/menubar",
    "vs/workbench/browser/parts/titlebar/menubarControl",
)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def json_bytes(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode if path.exists() else None
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if mode is not None:
            os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def language_pack_source(user_data: Path) -> Path:
    packs = read_json(user_data / "languagepacks.json")
    entry = packs.get("zh-cn")
    if not entry:
        raise SystemExit("未找到 zh-cn 语言包注册信息")
    source = entry.get("translations", {}).get("vscode")
    if not source:
        raise SystemExit("zh-cn 语言包没有 vscode 翻译入口")
    return Path(source)


def cache_files(user_data: Path) -> list[Path]:
    packs = read_json(user_data / "languagepacks.json")
    entry = packs.get("zh-cn")
    if not entry or not isinstance(entry.get("hash"), str):
        raise SystemExit("zh-cn 语言包配置无效")
    root = user_data / "clp" / f"{entry['hash']}.zh-cn"
    return sorted(root.glob("*/nls.messages.json"))


def nls_indices(app_root: Path) -> dict[int, str]:
    keys = read_json(app_root / "out/nls.keys.json")
    result: dict[int, str] = {}
    offset = 0
    for module, names in keys:
        if module in TARGET_MODULES:
            for local_index, key in enumerate(names):
                if key in MENU_TRANSLATIONS:
                    result[offset + local_index] = MENU_TRANSLATIONS[key]
        offset += len(names)
    if not result:
        raise SystemExit("当前 Cursor NLS 元数据中未找到菜单键")
    return result


def render_source(path: Path) -> tuple[bytes, int]:
    data = read_json(path)
    contents = data.setdefault("contents", {})
    changed = 0
    for module in TARGET_MODULES:
        messages = contents.setdefault(module, {})
        for key, value in MENU_TRANSLATIONS.items():
            if messages.get(key) != value:
                messages[key] = value
                changed += 1
    return json_bytes(data), changed


def render_cache(path: Path, indices: dict[int, str]) -> tuple[bytes, int]:
    messages = read_json(path)
    if not isinstance(messages, list) or max(indices) >= len(messages):
        raise SystemExit(f"NLS 缓存与当前 Cursor 元数据不匹配：{path}")
    changed = 0
    for index, value in indices.items():
        if messages[index] != value:
            messages[index] = value
            changed += 1
    return json_bytes(messages), changed


def prepare(app_root: Path, user_data: Path):
    indices = nls_indices(app_root)
    source = language_pack_source(user_data)
    if not source.is_file():
        raise SystemExit(f"语言包翻译文件不存在：{source}")
    targets = [(source, *render_source(source))]
    for cache in cache_files(user_data):
        targets.append((cache, *render_cache(cache, indices)))
    return indices, targets


def inspect(args) -> None:
    indices, targets = prepare(args.app_root, args.user_data)
    print(json.dumps({
        "indices": indices,
        "targets": [{"path": str(path), "changes": changed} for path, _, changed in targets],
        "requires_restart": True,
    }, ensure_ascii=False, indent=2))


def apply(args) -> None:
    _, targets = prepare(args.app_root, args.user_data)
    backup = args.backup_dir or Path(__file__).resolve().parent / "backups" / time.strftime("native-menu-%Y%m%d-%H%M%S")
    records = []
    for number, (path, patched, changed) in enumerate(targets):
        original = path.read_bytes()
        saved = backup / f"{number}-{path.name}"
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, saved)
        records.append({
            "target": str(path), "backup": str(saved), "changes": changed,
            "original_sha256": digest(original), "patched_sha256": digest(patched),
        })
    atomic_write(backup / "restore_manifest.json", json_bytes({"records": records}))
    if not args.dry_run:
        for path, patched, _ in targets:
            atomic_write(path, patched)
    print(json.dumps({
        "dry_run": args.dry_run,
        "files": len(targets),
        "changes": sum(changed for _, _, changed in targets),
        "backup": str(backup),
        "requires_restart": True,
    }, ensure_ascii=False))


def restore(args) -> None:
    manifest = read_json(args.backup_dir / "restore_manifest.json")
    prepared = []
    for record in manifest["records"]:
        target, saved = Path(record["target"]), Path(record["backup"])
        if digest(target.read_bytes()) != record["patched_sha256"]:
            raise SystemExit(f"目标文件已发生其他变化，拒绝覆盖：{target}")
        original = saved.read_bytes()
        if digest(original) != record["original_sha256"]:
            raise SystemExit(f"备份哈希错误：{saved}")
        prepared.append((target, original))
    if not args.dry_run:
        for target, original in prepared:
            atomic_write(target, original)
    print(json.dumps({"dry_run": args.dry_run, "files": len(prepared)}, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("inspect", "apply", "restore"))
    parser.add_argument("--app-root", type=Path, default=APP_ROOT)
    parser.add_argument("--user-data", type=Path, default=USER_DATA)
    parser.add_argument("--backup-dir", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.command == "inspect":
        inspect(args)
    elif args.command == "apply":
        apply(args)
    else:
        if not args.backup_dir:
            parser.error("restore 必须提供 --backup-dir")
        restore(args)


if __name__ == "__main__":
    main()
