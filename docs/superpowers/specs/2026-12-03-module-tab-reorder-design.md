# 设计规格：导航条（AppHeader）按钮拖动排序

> 版本：v1.0 · 2026-12-03
> 状态：已实现
> 相关文档：.qoder/skills/roi-page-ui-design/SKILL.md（AppHeader / ModuleTab 视觉由该规范约束）

---

## 1. 背景

顶部模块导航条是 7 个 `QPushButton#ModuleTab` 横排，顺序固定等于 `QTabWidget` 的 Tab 顺序。用户希望按自己的使用频率把常用页挪到前面，且重启后保留。

## 2. 功能清单

| # | 功能 | 验收口径 |
|---|------|---------|
| F1 | 拖动换位 | 按住任一导航按钮移动超过系统拖动阈值（`QApplication.startDragDistance()`）起 `QDrag`；拖到另一个导航按钮上释放 → 源按钮插到目标当前位置（与浏览器 Tab 拖动语义一致）；拖到空白处或其他控件 → 不变 |
| F2 | 普通点击不受影响 | 未超过阈值的按下/释放仍是点击；起拖前 `setDown(False)`，拖完按钮不留在按下态、不触发 `clicked` |
| F3 | 点击与高亮按 Tab 名匹配 | 换位后点按钮仍切到对应页；`currentChanged` 高亮跟着按钮走，不依赖按钮序号 |
| F4 | 顺序持久化 | 换位后立即写 `QSettings` 的 `ui/module_order`（Tab 名列表）；下次启动恢复 |
| F5 | 脏数据回退 | 保存的顺序与当前 Tab 集合不一致（改名 / 增删页）→ 保持默认顺序，不报错 |
| F6 | 测试隔离 | `AURASCOPE_SETTINGS_FILE` 指向 ini 时，主窗口全部 QSettings 读写走该文件；原 4 处直接构造 `QSettings('Aurascope','Aurascope')` 收口到 `self._settings()` |

非目标：不改 `QTabWidget` 自身的 Tab 顺序（`tab_widget` 内部顺序固定，只有导航按钮顺序变）；不做拖动过程中的目标高亮动画；不做重置默认顺序按钮（删注册表键即可）。

## 3. 架构与文件

| 文件 | 变更 |
|------|------|
| `ui_components.py` | 新增 `DraggableModuleTab(QPushButton)`：`mousePress/Move/Release` + `dragEnter/dragMove/drop`；`drop_received(source)` 信号上抛源按钮 |
| `main_window.py` | `_build_app_header` 改用 `DraggableModuleTab`，点击/高亮按 `tab_key` 匹配；新增 `_activate_module` / `_reorder_module_tab` / `_relayout_module_buttons` / `_apply_module_order` / `_save_module_order` / `_settings`；4 处 QSettings 改走 `_settings()`；`_restore_window_state` 恢复顺序 |
| `test_area_tab.py` | AreaUITests 新增 5 个用例 |

## 4. 关键决策

| 决策 | 选择 | 理由 |
|---|---|---|
| 拖放载体 | 子类 QPushButton 自实现 DnD | 现有导航是自绘按钮不是 `QTabWidget.tabBar()`（已隐藏），`QTabBar.setMovable` 用不上；`QToolBar` 样式与 ModuleTab 不一致 |
| 源按钮识别 | `event.source()` 直接拿源 widget，不走 mimeData 解析 | PyQt6 的 `QDropEvent.source()` 返回起 `QDrag` 的 widget，省一次字符串编解码 |
| 顺序键 | 用 Tab 名（`tabText().strip()`）而不是 objectName | 零侵入（不用给 7 个 Tab 设 objectName）；Tab 改名时顺序自然回退默认 |
| 一致性校验 | `sorted(order) == sorted(keys)` | 既排除不存在的页，也排除缺页/重复 |
| 测试隔离 | `AURASCOPE_SETTINGS_FILE` → `QSettings(ini, IniFormat)` | 测试直接写注册表会污染用户真实的窗口状态与最近打开记录 |
| Tab 内部顺序 | 不动 | `ui/tab`（上次页）按索引保存，Tab 顺序不变才安全；`setCurrentWidget` 调用点全部按 widget 引用，不受影响 |

## 5. 测试

- 默认顺序 = Tab 顺序（回归保护）
- 换位三种方向：末尾拖到最前 / 最前拖到中间 / 中间拖到最前，每种之后点击映射与高亮正确
- 换位后写 ini；第二个窗口读同一 ini 顺序一致
- ini 里存了不存在的页 → 回退默认
- 切页（`setCurrentWidget`）后高亮在换过位的按钮上

DnD 事件链（`dragEnterEvent` / `dropEvent` 的 accept/ignore）在 offscreen 下无法模拟 `QDrag.exec()`，这部分由真实桌面手动验证；信号之后的逻辑全部有自动化覆盖。

## 6. 实施记录（2026-12-03）

TDD：先写 5 个用例看 3 个因 `drop_received` 缺失失败 → 实现 `DraggableModuleTab` + 主窗口逻辑 → 全量 164/164。截图验证换位后导航渲染与高亮。

踩坑：`QMimeData` 在 `PyQt6.QtCore` 不在 `QtGui`。
