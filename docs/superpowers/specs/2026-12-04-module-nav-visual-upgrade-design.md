# 设计规格：模块导航栏（AppHeader）视觉与交互升级

> 版本：v1.0 · 2026-12-04
> 状态：待实现
> 上游规格：`docs/superpowers/specs/2026-12-03-module-tab-reorder-design.md`（拖动排序与顺序持久化，本规格在其之上改造，不推翻其行为约定）
> 效果图：`docs/nav-mockup.png`（真实 QSS 离线渲染产物，仅作验证用，可删）

---

## 1. 背景

导航条目前是「7 个 `QPushButton#ModuleTab` 横排在 56px 通栏白条里」，能用但视觉层级弱：

- 悬停态是 54px 通栏直角色块，且文字直接变 accent，与选中态混淆
- 选中态只有文字变色 + 2px 下划线，字重与未选中相同（都是 600）
- 指示条不滑动、切换无过渡
- `outline: none` 抹掉焦点环且无替代，键盘用户看不到焦点
- 拖动时落点无任何反馈
- 无键盘导航（方向键 / Ctrl+Tab）

调研参考：PyQt-Fluent-Widgets 的 `NavigationPanel`（36px 圆角项 + 悬停墨色底 + 滑动指示）与 `Pivot`（`paintEvent` 自绘指示条 + `slideAni` 驱动）、Qt-Material 的纯 QSS tab（静态下划线，无法动画）。结论：QSS 只能做到静态下划线，动画与胶囊必须自绘。

## 2. 目标与非目标

| # | 目标 |
|---|------|
| G1 | 导航条从「通栏直角白条」改为「圆角浮动栏」，高度 56 → 44px |
| G2 | 三态层级清晰：未选中 / 悬停（中性灰胶囊）/ 选中（浅蓝胶囊 + 深蓝字 + 字重 600） |
| G3 | 选中胶囊在项间平滑滑动（200ms · OutCubic） |
| G4 | 恢复键盘焦点环（仅键盘可见），补齐方向键与 Ctrl+Tab 导航 |
| G5 | 拖动时给出落点反馈（浅底 + 插入线），并按落点左右半决定插入前后 |

非目标：不改左侧栏形态；不引入图标与折叠/紧凑模式；不做页面切换淡入；不做拖动时邻居让位动画；不改 `QTabWidget` 内部 Tab 顺序（`ui/tab` 按索引持久化，顺序必须稳定）。

## 3. 视觉参数（styles.py）

### 3.1 新增 token

| token | 值 | 用途 |
|---|---|---|
| `ink_tint` | `rgba(27, 35, 51, 0.06)` | 导航项悬停底 |
| `ink_tint2` | `rgba(27, 35, 51, 0.10)` | 导航项按下底、拖动落点底 |

### 3.2 QSS（**替换**现有 `#AppHeader` / `#ModuleTab` 段，不得追加）

| 选择器 | 关键属性 |
|---|---|
| `QFrame#AppHeader` | `background: surface`；`border: 1px solid border`；`border-radius: 12px`（去掉只有底边的 1px） |
| `QPushButton#ModuleTab` | 透明底；`color: text2`；`border: none`；`border-radius: 6px`；`padding: 0 12px`；`min-height: 32px`；`font-size: 14px`；`font-weight: 500` |
| `#ModuleTab:hover` | `background: ink_tint`；`color: text`（**文字不变 accent**） |
| `#ModuleTab:pressed` | `background: ink_tint2` |
| `#ModuleTab:checked` | `color: accent_a`；`font-weight: 600`；`background: transparent`；`border: none`（底色由容器绘制） |
| `#ModuleTab[kb_focus="true"]` | `border: 2px solid accent`；`padding: 0 10px` |
| `#ModuleTab[drop_target="true"]` | `background: ink_tint2` |
| `#ModuleTab[drop_side="left" / "right"]` | `border-left` / `border-right: 2px solid accent` |
| `#ModuleTab[dragging="true"]` | `color: text3` |
| `#ModuleTab:focus` | `outline: none`（保留，焦点环改由 `kb_focus` 承担） |

容器几何：高度 44px；内边距 6px；项间距 2px；胶囊 32px 高、圆角 6px（嵌套圆角 = 外圆角 12 − 内边距 6）。

选中胶囊：`accent` 以 **alpha 0.18** 填充（等价于 `accent_tint2`），圆角 6px，覆盖整个按钮矩形。文字 `accent_a` 在该底色上对比度 **6.8:1**（AA 稳过）。

## 4. 组件与文件

| 文件 | 变更 |
|---|---|
| `styles.py` | 新增 `ink_tint` / `ink_tint2`；替换 `#AppHeader` 与 `#ModuleTab` QSS；删除 `QTabBar` / `QTabBar::tab` 死规则（**保留** `QTabWidget::pane`，pane 仍可见） |
| `ui_components.py` | 新增 `ModuleTabBar(QFrame)`：圆角浮动栏容器，持有按钮顺序、自绘选中胶囊、`QPropertyAnimation` 滑动、`navigation_requested` 信号；`DraggableModuleTab` 扩展：`kb_focus` 属性（按 `focusInEvent` 的 reason 判定）、`drop_target` / `drop_side` / `dragging` 属性、`nav_key_pressed` 信号、`drop_received` 改为 `(source, side)` |
| `main_window.py` | `_build_app_header` 用带 `(16, 8, 16, 8)` 边距的包裹容器承载 `ModuleTabBar`（否则圆角被窗口边缘切掉）；`_sync_module_tabs` 同步驱动胶囊；`_reorder_module_tab` 按 side 决定插入前/后；接线方向键与 `Ctrl+Tab` / `Ctrl+Shift+Tab` |
| `test_area_tab.py` | 既有 5 个导航用例改为 `emit(source, side)`；新增胶囊几何、键盘导航、焦点属性、落点方向、offscreen 即时到位等用例 |

## 5. 关键决策

| 决策 | 选择 | 理由 |
|---|---|---|
| 导航形态 | 保留顶部栏 | 图像分析工具最缺横向空间；7 个模块一行放得下 |
| 选中态配色 | 浅蓝底（18%）+ `accent_a` 字 | 实心 `accent` 过重；10% 与悬停灰层次拉不开；白字在浅蓝上对比度不足（实心浅蓝 + 白字仅 2.5:1） |
| 悬停/按下/落点 | 中性墨色而非蓝色 | 蓝 = 选中、灰 = 悬停/落点，语义不撞色 |
| 胶囊绘制位置 | 容器 `paintEvent`，按钮保持透明底 | 只有容器自绘才能做滑动动画；按钮自绘无法跨项移动 |
| 文字颜色动画 | 不做 | 浅蓝底 + 蓝字在滑动全程可读（实心胶囊 + 白字方案才需要，已放弃） |
| 动画参数 | 200ms · OutCubic，插值胶囊 `QRectF` | 与 Fluent Pivot 量级一致；`offscreen` 或系统关闭动画效果时直接到位，保证测试可断言 |
| 焦点环 | `kb_focus` 动态属性 | Qt QSS 无 `:focus-visible`；`focusInEvent` 的 reason 为 `MouseFocusReason` 时不显示 |
| 键盘导航顺序 | 按**按钮顺序**（用户拖动后的顺序） | 与视觉一致；`QTabWidget` 内部索引顺序不动 |
| 落点语义 | `drop_received(source, side)`，side 由落点 x 位于目标左/右半决定 | 插入线画在左/右侧，插入位置必须与之对应，否则视觉与行为不一致 |
| QSS 落地方式 | 替换而非追加 | 旧 `:checked { border-bottom }` 优先级高于基础规则，追加会与自绘胶囊叠出两条线（离线渲染已复现） |
| 依赖 | 不引入 PyQt-Fluent-Widgets | 第三方依赖 + 打包体积 + 与 `_C` token 双主题体系冲突 |

## 6. 测试

- 既有：默认顺序 = Tab 顺序；换位后点击映射与高亮正确；顺序持久化与恢复；脏数据回退；切页后高亮跟随（全部改为 `emit(source, side)`）
- 新增：
  - 选中胶囊几何 = 当前按钮在容器内的几何
  - 换位后胶囊跟随到新位置的当前按钮
  - 方向键（`→` / `←` / `Home` / `End`）按按钮顺序切页
  - 键盘获得焦点时 `kb_focus=True`，鼠标点击获得焦点时 `kb_focus=False`
  - `side='right'` 时源按钮插到目标之后，`side='left'` 时插到之前
  - `offscreen` 下 `set_current(animate=True)` 胶囊立即到位（无动画）

## 7. 实施记录

已按本规格实施（2026-12-04）。全程 TDD：先写失败用例并确认失败原因指向缺失功能，再写实现。

### 落地内容

- `styles.py`：新增 `ink_tint` / `ink_tint2`；**替换** `#AppHeader` 与 `#ModuleTab` QSS（未追加）；删除整段 `QTabBar` 死规则，保留 `QTabWidget::pane`。
- `ui_components.py`：新增 `ModuleTabBar(QFrame)`（自绘胶囊 + `QVariantAnimation` 200ms·OutCubic）；`DraggableModuleTab` 扩展 `kb_focus` / `drop_target` / `drop_side` / `dragging` 动态属性与 `nav_key_pressed` 信号，`drop_received` 改为 `(source, side)`。
- `main_window.py`：`_build_app_header` 改为 `(16, 8, 16, 8)` 包裹容器 + `ModuleTabBar`；`_sync_module_tabs` 驱动胶囊；`_reorder_module_tab(source, side)` 按落点方向插入；新增 `_navigate_module` / `_cycle_module` 与 `Ctrl+Tab` / `Ctrl+Shift+Tab` 快捷键。

### 实施中修正的两处

1. **方向键锚点**：初版以「当前选中项」为锚点，拖动换位后按 → 不是从焦点按钮出发。改为以 `sender()`（获得焦点的按钮）为锚点，符合 tablist 语义。
2. **QSS 注释自伤**：写在样式表里的注释本身含 `QTabBar::tab` 字面量，被「死 QSS 已删除」的断言命中。改写注释措辞。

### 验证

- 导航 14 个用例 + 全量 174 个用例全部通过。
- 离屏渲染真实 `MainWindow`（Fusion + 全局 QSS，与 `main.py` 一致）人工核对：浮动栏 44px、按钮 47×32、浅蓝胶囊 + `accent_a` 文字、键盘焦点环、中性灰悬停、落点插入线、拖动源变灰均符合设计。
- 动画插值链路用直接驱动 `QVariantAnimation` 的用例覆盖，并做过变异检查（把回调改成不更新 → 用例变红）。

### 未验证 / 需人工确认

- **真实桌面上的滑动观感**：offscreen 下动画被禁用，200ms·OutCubic 的实际手感未在真机确认。
- **真实拖放事件链**：`QDrag.exec` 在 offscreen 无法模拟，落点插入线与插入方向的联动只在信号层测过。
