# Cursor 简体中文完整汉化补丁

面向 macOS Cursor `3.11.19` 的简体中文界面补丁。项目只提供补丁工具、翻译数据和验证报告，不包含或分发 Cursor 应用程序及其二进制文件。

## 覆盖范围

- 4,278 条唯一界面文案
- 8,919 个 Workbench 实际补丁位置
- Cursor 设置、Agent、模型、工具、浏览器、Git/PR、通知和自动化等界面
- macOS 原生菜单：文件、编辑、选择、查看、转到、运行、终端、窗口、帮助
- 原生编辑菜单：撤销、重做、剪切、复制、粘贴、全选
- 3 个主要 Workbench bundle 已通过 JavaScript 语法检查
- 补丁哈希、文件大小和字节级恢复验证均通过

## 重要说明

- 补丁仅适用于 Cursor `3.11.19`。其他版本会因文件哈希不同而被工具拒绝。
- 请从 Cursor 官方渠道自行安装原版软件。
- Cursor 更新后通常需要重新提取和生成补丁。
- 动态网络内容及第三方插件可能仍显示其自身提供的语言。
- 本项目与 Cursor、Anysphere 或 Microsoft 无隶属或授权关系；相关商标归其权利人所有。

## 使用方法

先在 Cursor 扩展市场安装 Microsoft 的 `Chinese (Simplified) Language Pack`，将显示语言设为 `zh-cn`，保存工作并彻底退出 Cursor。

```bash
git clone https://github.com/happywa147/cursor-zh-full.git
cd cursor-zh-full

SOURCE="/Applications/Cursor.app"
TARGET="$HOME/Applications/Cursor 中文完整版 3.11.19 v4.app"

ditto --norsrc --noextattr --noacl --noqtn "$SOURCE" "$TARGET"

python3 versions/3.11.19/apply_v3_combined.py \
  --app "$TARGET" \
  --dry-run

python3 versions/3.11.19/apply_v3_combined.py \
  --app "$TARGET"

python3 versions/3.11.19/apply_v3_combined.py \
  --app "$TARGET" \
  --plan versions/3.11.19/residual_v4_patch_plan.json \
  --dry-run

python3 versions/3.11.19/apply_v3_combined.py \
  --app "$TARGET" \
  --plan versions/3.11.19/residual_v4_patch_plan.json

python3 versions/3.11.19/patch_native_edit_menu.py \
  --app "$TARGET"

python3 patch_native_menu.py apply \
  --app-root "$TARGET/Contents/Resources/app" \
  --backup-dir "$HOME/.cursor-zh-full-backup/native-menu"

codesign --force --deep --sign - "$TARGET"
codesign --verify --deep --strict "$TARGET"

open "$TARGET"
```

`--dry-run` 会先验证 Cursor 版本、原文件哈希、源码上下文和全部补丁输出哈希，不会写入文件。建议始终先执行。

## 文件说明

- `versions/3.11.19/apply_v3_combined.py`：独立补丁应用器。
- `versions/3.11.19/v3_combined_plan.json`：版本锁定的最终补丁计划。
- `versions/3.11.19/residual_v4_patch_plan.json`：v4 残留清扫补丁。
- `versions/3.11.19/patch_native_edit_menu.py`：修复 Electron 原生编辑菜单。
- `versions/3.11.19/translations_*.json`：最终翻译数据。
- `versions/3.11.19/v3_verification.json`：语法、哈希及恢复验证报告。
- `patch_native_menu.py`：修复 macOS 原生菜单语言包模块映射。

## 验证

```bash
python3 -m py_compile \
  patch_native_menu.py \
  versions/3.11.19/apply_v3_combined.py \
  versions/3.11.19/patch_native_edit_menu.py

python3 test_patch_native_menu.py
```

补丁应用器采用原文件 SHA-256、字符串位置、前后文哈希和补丁后 SHA-256 多重校验。任何不匹配都会停止操作，不会尝试模糊写入。
