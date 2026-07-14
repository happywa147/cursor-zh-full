#!/usr/bin/env python3
"""在 /tmp 的真实资源副本中验证原生菜单补丁和字节级恢复。"""
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "patch_native_menu.py"
REAL_APP = Path("/Applications/Cursor.app/Contents/Resources/app")
REAL_USER = Path.home() / "Library/Application Support/Cursor"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args):
    return subprocess.run(["python3", str(SCRIPT), *map(str, args)], check=True,
                          text=True, capture_output=True)


with tempfile.TemporaryDirectory(prefix="cursor-native-menu-") as directory:
    tmp = Path(directory)
    app = tmp / "app"
    user = tmp / "user"
    backup = tmp / "backup"
    (app / "out").mkdir(parents=True)
    shutil.copy2(REAL_APP / "out/nls.keys.json", app / "out/nls.keys.json")
    shutil.copy2(REAL_APP / "out/nls.messages.json", app / "out/nls.messages.json")

    packs = json.loads((REAL_USER / "languagepacks.json").read_text(encoding="utf-8"))
    source = Path(packs["zh-cn"]["translations"]["vscode"])
    copied_source = tmp / "language-pack/main.i18n.json"
    copied_source.parent.mkdir()
    shutil.copy2(source, copied_source)
    packs["zh-cn"]["translations"]["vscode"] = str(copied_source)
    user.mkdir()
    (user / "languagepacks.json").write_text(json.dumps(packs), encoding="utf-8")
    cache_root = user / "clp" / f"{packs['zh-cn']['hash']}.zh-cn"
    real_caches = sorted((REAL_USER / "clp" / f"{packs['zh-cn']['hash']}.zh-cn").glob("*/nls.messages.json"))
    for real in real_caches:
        target = cache_root / real.parent.name / real.name
        target.parent.mkdir(parents=True)
        shutil.copy2(real, target)

    files = [copied_source, *sorted(cache_root.glob("*/nls.messages.json"))]
    before = {path: sha(path) for path in files}
    dry = json.loads(run("apply", "--app-root", app, "--user-data", user,
                         "--backup-dir", backup, "--dry-run").stdout)
    assert all(sha(path) == value for path, value in before.items())

    applied = json.loads(run("apply", "--app-root", app, "--user-data", user,
                             "--backup-dir", backup).stdout)
    assert applied["requires_restart"] is True
    cache = json.loads(files[1].read_text(encoding="utf-8"))
    assert cache[2131] == "&&查看" and cache[2136] == "&&帮助"
    source_data = json.loads(copied_source.read_text(encoding="utf-8"))["contents"]
    for module in ("vs/platform/menubar/electron-main/menubar",
                   "vs/workbench/browser/parts/titlebar/menubarControl"):
        assert source_data[module]["mView"] == "&&查看"
        assert source_data[module]["mHelp"] == "&&帮助"

    run("restore", "--backup-dir", backup)
    assert all(sha(path) == value for path, value in before.items())
    print(json.dumps({
        "tmp_copy_only": True,
        "files": len(files),
        "dry_run_changes": dry["changes"],
        "applied_changes": applied["changes"],
        "native_view": "查看",
        "native_help": "帮助",
        "byte_exact_restore": True,
        "requires_restart": True,
    }, ensure_ascii=False, indent=2))
