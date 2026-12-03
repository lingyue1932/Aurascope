# 设计规格：平面度计算 Tab（MEMS 四角 Z 值 → 对角倾角）

> 版本：v1.0 · 2026-12-03
> 状态：设计已与用户对齐，待实现
> 来源表格：`MEMS 平面度测算.xlsx`（Sheet1，6 行样例）
> 相关文档：README.md、说明书.md、CHANGELOG.md、DESIGN_分块批量空洞分析.md、.qoder/skills/roi-page-ui-design/SKILL.md

---

## 1. 背景与目标

工艺工程师用轮廓仪/千分尺测 MEMS 芯片四个角的高度 Z1~Z4（μm），连同芯片外形长、宽（mm），在 Excel 里手算三个量：对角线长度（斜角长度）、四角最高与最低之差（高度差）、二者之比的反正切（平面度，单位 °）。Excel 公式散落在单元格里，现场复制粘贴易错，且无法与剪切力等计算器并列使用。

本期目标：把这个表格做成 Aurascope 的第 5 个顶层 Tab「平面度计算」，支持多行记录、合格判定与 CSV 导出；算法与 UI 分离，可用 Excel 样例做黄金用例单测。

非目标：不修改其余 6 个 Tab；不新增 QSS token；不做记录持久化；不做图表；不做单位切换；不读取 Excel 文件。

---

## 2. 功能清单

| # | 功能 | 验收口径 |
|---|------|---------|
| F1 | 六项输入 | Z1~Z4（μm，可负，3 位小数）、长、宽（mm，> 0）；`QDoubleValidator` 限制非法字符；空值或非法值不触发计算、不报错 |
| F2 | 实时预览 | 六项全部合法时，左侧立即显示斜角长度、高度差、平面度三项；任一非法显示 `—`；无需点击 |
| F3 | 添加记录 | 预览有效时「添加记录」可点；点击后追加一行到右侧表格；清空 Z1~Z4，**保留长、宽**；焦点回 Z1；toast「已添加第 N 条」 |
| F4 | 记录表格 | 11 列：# / Z1 / Z2 / Z3 / Z4 / 长 / 宽 / 斜角长度 / 高度差 / 平面度(°) / 判定（屏幕表头沿用 Excel 原名不带单位，单位见左栏标签）；只读、整行单选、数值右对齐、等宽字体 |
| F5 | 删除选中 | 选中一行后可用；删除后序号从 1 重排；无选中时禁用 |
| F6 | 合格判定 | 上限框为空 → 判定列 `—`；填了（°）→ 平面度 ≤ 上限「合格」（success 色），否则「超差」（danger 色）；改上限后重绘表格时直接取已存的三项结果，不重调 `compute_flatness` |
| F7 | 统计 | 左栏「合格判定」区上限框下方一行 `create_info_label`：`N 条`；有上限时追加 `· 合格 a · 超差 b`。不放右栏工具行——7 个按钮单行已占满右栏宽度，长统计会把按钮挤截 |
| F8 | 复制选中 | 选中一行后可用；剪贴板文本 `斜角长度 27.5772 mm · 高度差 0.0320 mm · 平面度 0.0665 °` |
| F9 | CSV 导出 | 无记录时禁用；`QFileDialog.getSaveFileName` 默认名 `平面度计算_YYYYMMDD_HHMMSS.csv`；路径无扩展名自动补 `.csv`；走 `csv_export.write_csv`，utf-8-sig，列 = 表格 11 列 |
| F10 | 一键清零 | `confirm_action` 二次确认；清空六项输入、上限、全部记录 |
| F11 | 公式说明 | 左栏底部 `create_info_label` 列出三条公式及单位约定 |
| F12 | 撤回 | 快照栈（上限 50 步）覆盖添加 / 删除 / 清零 / 打开文件；「撤回 (Ctrl+Z)」按钮 + `Ctrl+Z` 快捷键（`WidgetWithChildren` 上下文，主窗口 `on_undo` 在平面度页激活时分发兜底）；栈空时按钮禁用、快捷键无操作；toast「已撤回：添加记录」 |
| F13 | 回车添加 | 6 个输入框任一 `returnPressed`，预览有效即添加；上限框不连 |
| F14 | 自动保存 | 每次记录或上限变更后写 `AURASCOPE_FLATNESS_FILE`（默认 `%LOCALAPPDATA%\Aurascope\flatness.json`），启动时恢复记录与上限；空启动不落空文件；文件损坏只记日志不阻塞；写入失败记日志并只提示一次 |
| F15 | 另存为 / 打开 | 「另存为」`getSaveFileName` 默认 `平面度计算_YYYYMMDD_HHMMSS.json`，补 `.json`；「打开」`getOpenFileName` 读同格式，替换记录与上限且入撤回栈；文件损坏 `show_error` 且保留当前记录与撤回栈 |

---

## 3. 架构与文件

| 文件 | 变更 | 职责 |
|------|------|------|
| `flatness.py` | 新增（≈110 行） | 纯函数 `compute_flatness()` 与 `FlatnessResult` dataclass；`make_record()`；`save_flatness_file()` / `load_flatness_file()` JSON 持久化（只存输入、加载重算、原子写）；无 Qt 依赖 |
| `flatness_tab.py` | 新增 `FlatnessTab(QWidget)` | 左输入卡片 + 右记录卡片；参数组装、表格渲染、撤回栈、自动保存、CSV / JSON 导出、打开 |
| `main_window.py` | 新增 import；`addTab` 放在剪切力之后；`on_undo` 平面度页分发 | 3 处改动，不动其他 Tab |
| `test_flatness.py` | 新增 | 算法黄金用例 + Tab 交互（offscreen） |
| `test_area_tab.py` | 修改主窗口 Tab 数断言 | 6 → 7，名单插入「平面度计算」 |
| `README.md` | 功能表 + 文件树各加一行 | 与剪切力条目同格式 |
| `说明书.md` | 新增章节「平面度计算」，后续章节序号顺延 | 与「剪切力计算」章节同结构 |
| `CHANGELOG.md` | 「未发布」段新增 2~3 条 | 与现有条目同风格 |

**不动**：`styles.py`（复用 `SidebarCard` / `ResultCard` / `StatValue` / `ForceValue` / `SuccessValue` / `ErrorValue` / `WarningBox` / `InfoLabel` / `StepTitle` / `CardSubtitle` 及全局 `QTableWidget` 样式）、`ui_components.py`（工厂够用）、`csv_export.py`（接口直接复用）、`help_dialogs.py`（有用户未提交修改）。

分层约束沿用项目规范：控件一律 `create_*` 工厂 + objectName；颜色只从 `styles._C` 取；表格单元格着色用 `QTableWidgetItem.setForeground(QBrush(QColor(_C['success'])))`，不在页面里写裸 hex。

---

## 4. 算法与数据流

### 4.1 `flatness.py`

```python
@dataclass(frozen=True)
class FlatnessResult:
    diagonal_mm: float    # 斜角长度
    height_diff_mm: float # 高度差
    angle_deg: float      # 平面度（对角倾角）

def compute_flatness(z1, z2, z3, z4, length_mm, width_mm) -> FlatnessResult
```

```text
斜角长度(mm) = hypot(长, 宽)
高度差(mm)   = (max(Z1..Z4) − min(Z1..Z4)) / 1000      # μm → mm
平面度(°)    = degrees(atan2(高度差, 斜角长度))          # 与 Excel ATAN 等价（高差 ≥ 0，斜角 > 0）
```

- `length_mm <= 0 or width_mm <= 0` → `ValueError`。Tab 层前置校验，不依赖异常做流程控制。
- 入参全部为 `float`，不做字符串解析；解析在 Tab 层用 `float(text)`。

**黄金用例**（来自 Excel 缓存值，单测误差 < 1e-9）：

| Z1 | Z2 | Z3 | Z4 | 长 | 宽 | 斜角 | 高差 | 平面度 |
|---|---|---|---|---|---|---|---|---|
| 60 | 41 | 28 | 49 | 19.5 | 19.5 | 27.577164466275352 | 0.032 | 0.06648486735291234 |
| 34 | 11 | −47 | −21 | 19.5 | 19.5 | 27.577164466275352 | 0.081 | 0.16828941206471526 |
| 63 | 39 | −45 | −19 | 19.5 | 19.5 | 27.577164466275352 | 0.108 | 0.22438538087787654 |
| 30 | 2 | −47 | −19 | 19.5 | 19.5 | 27.577164466275352 | 0.077 | 0.15997886813014875 |
| 149 | 118 | 115 | 147 | 19.5 | 19.5 | 27.577164466275352 | 0.034 | 0.07064016747546925 |
| 124 | 97 | 69 | 98 | 19.5 | 19.5 | 27.577164466275352 | 0.055 | 0.11427076554130833 |

边界：四角相等 → 高差 0、平面度 0；含负 Z 正常；长或宽 ≤ 0 抛错。

### 4.2 显示精度与格式

- 表格与 CSV 统一 **4 位小数**：`f"{v:.4f}"`；Z 与长宽用紧凑格式 `f"{v:g}"`（`60` 而非 `60.0`，与 Excel 原样一致）。
- 预览卡三列「标题 / 数值」竖排：标题带单位 `斜角长度(mm)` / `高度差(mm)` / `平面度(°)`，数值不带单位 `27.5772` / `0.0320` / `0.0665`；无效时 `—`。
- CSV 列名：`序号, Z1(μm), Z2(μm), Z3(μm), Z4(μm), 长(mm), 宽(mm), 斜角长度(mm), 高度差(mm), 平面度(°), 判定`；判定列写 `合格` / `超差` / 空串。

### 4.3 记录模型

```python
# 每条记录为 dict，由 flatness.make_record() 生成，三项结果随记录缓存
{'z1': 60.0, 'z2': 41.0, 'z3': 28.0, 'z4': 49.0,
 'length': 19.5, 'width': 19.5,
 'diagonal': 27.577164466275352, 'height_diff': 0.032, 'angle': 0.06648486735291234}
```

Tab 持有 `self._records: list[dict]`；增删后调用 `_rebuild_table()` 全量重绘（量级几十行，无需增量更新）。`seq` 在重绘时按列表下标 +1 生成，不持久存入 dict，避免删除后错位。

撤回栈 `self._undo_stack: list[(label, snapshot)]`，snapshot 为操作前的 `list(self._records)` 浅拷贝——记录 dict 只增删不修改，浅拷贝足够。

### 4.4 持久化格式（JSON，`version: 1`）

```json
{
  "version": 1,
  "saved": "2026-12-03T17:30:00",
  "limit": 0.1,
  "records": [
    {"z1": 60.0, "z2": 41.0, "z3": 28.0, "z4": 49.0, "length": 19.5, "width": 19.5}
  ]
}
```

- **只存六项输入与上限**；三项结果在加载时用 `make_record()` 重算，文件里的结果字段即使存在也不读——改公式或手改文件都不会读到过期数字。
- 单条记录缺键 / 非数字 / 长宽 ≤ 0 → 跳过该条，其余正常加载。
- 顶层不是字典或 JSON 损坏 → `ValueError`：自动加载路径记日志忽略；「打开」路径 `show_error`。
- 写入：同目录临时文件 + `os.replace` 原子替换；失败清理临时文件后抛出。

---

## 5. 交互与显示

### 5.1 布局

- 顶层 `QHBoxLayout` margins 16、spacing 16 → `QSplitter(Horizontal)`，`childrenCollapsible=False`，stretch 0:1，默认 `setSizes([300, 700])`。
- 左、右均为 `QFrame#SidebarCard`；左卡 `minimumWidth 280`，内 `QScrollArea`（widgetResizable、NoFrame、关横向滚动）；右卡 `minimumWidth 360`，直接放工具行 + 表格。
- 1081×585（用户实际窗口）下左栏「添加记录」完整可见、表格 11 列无横向滚动；更小窗口左栏可滚动、分隔条可拖。

### 5.2 左栏顺序（自上而下）

```text
CardTitle      MEMS 平面度计算
CardSubtitle   四角 Z 值 + 外形尺寸 → 对角倾角
StepTitle      四角高度 (μm)
QGridLayout 2×2   [Z1 ] [Z2 ] / [Z3 ] [Z4 ]        placeholder「输入 Z1」…
StepTitle      外形尺寸 (mm)
QHBoxLayout      长 [____]   宽 [____]               placeholder「输入长度」「输入宽度」
ResultCard       ┌ 斜角长度(mm) ┬ 高度差(mm) ┬ 平面度(°) ┐   三列并排，各列「标题 / 数值」竖排
                 │   27.5772    │   0.0320   │   0.0665    │   无效时 —；无单独 StepTitle
PrimaryBtn       [ 添加记录 ]
StepTitle      合格判定
QHBoxLayout      平面度上限(°) [____]                 placeholder「不填则不判定」
InfoLabel        2 条 · 合格 1 · 超差 1                 统计，无上限时只显示「N 条」
StepTitle      计算公式
InfoLabel        斜角长度 = √(长² + 宽²)
InfoLabel        高度差 = (max Z − min Z) ÷ 1000
InfoLabel        平面度 = atan(高度差 ÷ 斜角长度)
```

- 三个预览值放在一个 `ResultCard` 里三列并排，每列 `StatValue` 标题 + `ForceValue` 数值，居中；无新增 objectName。
- 输入框 `QLineEdit` + `QDoubleValidator`：Z 用 `(-99999.0, 99999.0, 3)`，长宽与上限用 `(0.0, 99999.0, 3)` / `(0.0, 99999.0, 4)`。Validator 只拦非法字符；`float()` 解析失败一律视为无效。

### 5.3 右栏

```text
QHBoxLayout   [打开] [另存为] [CSV 导出] [一键清零] [复制选中] [删除选中] [撤回 (Ctrl+Z)]   <stretch>
QTableWidget  11 列，只读，整行单选，隐藏 verticalHeader，
              header ResizeToContents + StretchLastSection（判定列填满剩余），
              # 列固定 28px；最低高 160
```

- 七个按钮均 `create_secondary_button`，单行（1081 宽下 7 个共 666px，右栏 743px 放得下）。统计标签在左栏「合格判定」区（见 5.2）。
- 无记录时「另存为」「CSV 导出」「一键清零」禁用；无选中时「复制选中」「删除选中」禁用；撤回栈空时「撤回」禁用；「打开」始终可用。
- 空表时表格隐藏，原位显示 `create_info_label` 引导（`Expanding` 撑满剩余空间，保证按钮行停在顶部）：「在左侧输入四角高度与外形尺寸，点「添加记录」加入表格」；有记录后引导隐藏、表格显示。

### 5.4 事件流

```text
任一输入 textChanged
  → _refresh_preview()
      六项 float() 全成功且 长>0 宽>0 → compute_flatness → 填三个预览、启用添加
      否则 → 预览 —、禁用添加

任一输入 returnPressed → _on_return()：添加可用 → add_record()

添加记录
  → _push_undo("添加记录") → make_record 追加 → _rebuild_table()
  → 清 Z1~Z4，长宽保留 → Z1.setFocus() → _save_auto() → show_toast「已添加第 N 条」

上限 textChanged / 添加 / 删除 / 清零 / 撤回 / 打开
  → _commit() = _rebuild_table() + _save_auto()
      数值列取自已存结果，判定列按当前上限计算并着色 → 更新统计标签

Ctrl+Z 或「撤回」
  → 栈非空 → pop 快照 → self._records = 快照 → _commit() → show_toast「已撤回：添加记录」
  → 栈空 → 无操作

表格 itemSelectionChanged
  → 有选中 → 启用复制/删除；无 → 禁用

另存为 → getSaveFileName → 补 .json → save_flatness_file → toast 文件名
打开 → getOpenFileName → load_flatness_file
     → 成功：_push_undo("打开文件") → 替换记录与上限（blockSignals）→ _commit()
     → ValueError：show_error，当前记录与撤回栈不动
CSV 导出 → getSaveFileName → 补 .csv → write_csv(rows, headers) → toast 显示保存路径
复制选中 → clipboard.setText(三项结果文本，4 位小数)
删除选中 → _push_undo("删除记录") → 直接删除，不二次确认 → _commit()
一键清零 → confirm_action → _push_undo("清空记录") → 清六项输入、上限、_records → _commit()

启动 → init_ui() → _load_auto()
  → 文件不存在 → 不做任何事（也不落空文件）
  → 成功 → 恢复 records 与上限（blockSignals）→ _rebuild_table()；撤回栈为空
  → ValueError → 记日志忽略
```

---

## 6. 错误处理

| 情况 | 处理 |
|------|------|
| 输入为空 / 非数字 / 长宽 ≤ 0 | 预览 `—`，添加禁用，不弹窗、不记日志 |
| CSV 写入失败（目标不可写等） | `show_error`（ui_dialogs 自动记 'Aurascope' 日志 + 打开日志入口），保留记录 |
| CSV 路径无扩展名 | 自动追加 `.csv` |
| 上限填非法值 | Validator 拦截；解析失败视同未填 |
| `compute_flatness` 抛 `ValueError` | Tab 层前置校验已保证不会触发；若触发按「输入无效」处理 |
| 自动保存写入失败 | 记日志；`show_warning` 只提示一次（`_auto_save_warned`），避免每次按键弹窗 |
| 自动保存文件损坏 | 启动时记 warning 日志、忽略、从空开始；不覆盖损坏文件直到下一次变更 |
| 「打开」的文件损坏 / 顶层非字典 | `show_error`，当前记录与撤回栈不动 |

---

## 7. 测试（`test_flatness.py`，`QT_QPA_PLATFORM=offscreen`）

### 7.1 算法层（无 Qt）

- 6 行黄金用例，三项结果误差 < 1e-9
- 四角相等 → 高差 0、平面度 0
- 含负 Z → 高差 = (max − min) / 1000
- 长或宽 ≤ 0 → `ValueError`
- `atan2` 与 `atan(h/d)` 在 h ≥ 0 时等价

### 7.2 持久化层（无 Qt，临时目录）

- 保存 → 加载 roundtrip：六项输入一致，三项结果与 `compute_flatness` 一致，`limit` 一致
- 文件里只存六键；`limit=None` 写 `null`
- 文件里的结果字段故意写错 → 加载后被重算值覆盖
- 文件不存在 → `([], None)`；JSON 损坏 → `ValueError`
- 缺键 / 非数字 / 长宽 ≤ 0 的记录被跳过，其余正常
- 二次保存覆盖且无临时文件残留

### 7.3 Tab 层（`AURASCOPE_FLATNESS_FILE` 指向临时目录）

- 初始状态：添加 / 导出 / 另存为 / 复制 / 删除 / 撤回 / 清零禁用，打开可用，空表引导可见，**不落自动保存文件**
- 填齐六项 → 预览三项正确、添加启用
- 添加 → 行数 +1、表格首行数值 = 预览、Z 清空、长宽保留
- 填部分或长宽为 0 → 添加禁用、预览 `—`
- 删除后重编号；上限判定着色与统计；复制文本；CSV 内容与补扩展名；清零
- 回车：任一输入框 `Return` 添加；无效时不添加；上限框 `Return` 不添加
- 撤回：删除后撤回恢复、添加后撤回移除、清零后撤回恢复全部、空栈无操作、撤回后自动保存同步、`Ctrl+Z` 快捷键触发
- 自动保存：变更后文件存在且内容正确；新建 Tab 恢复记录与上限且撤回栈为空；损坏文件不阻塞启动
- 另存为：写 JSON 含记录与上限、补 `.json`
- 打开：替换记录与上限、入撤回栈可撤回；损坏文件 `show_error`、记录与撤回栈不动
- 主窗口：平面度页激活时 `on_undo()` 转给 Tab，不弹空洞分析的「没有更多可撤销」

### 7.4 回归

- `test_area_tab.py` 主窗口 Tab 断言改为 7 个，顺序：ROI / 空洞分析 / 示教/批量 / 剪切力计算 / 平面度计算 / 物料计数 / 图像拼接
- 全量跑 `test_area_tab` `test_teach_batch_logic` `test_update_check` `test_shear` `test_flatness`
- 启动冒烟：主窗口出现「平面度计算」导航按钮，点击切到该页

---

## 8. 文档同步

- **README.md**：功能表新增一行「**平面度计算** | 四角 Z 值与外形尺寸 → 斜角长度 / 高度差 / 对角倾角，支持多行记录与 CSV 导出」；文件树新增 `flatness_tab.py # 平面度计算 Tab`、`flatness.py # 平面度计算公式`
- **说明书.md**：新增章节「平面度计算」（输入说明、公式、合格判定、CSV 导出），原「八、图像拼接」及之后章节序号顺延；第一节功能列表加一条
- **CHANGELOG.md**：「未发布」段新增条目：新增「平面度计算」Tab；输入 Z1~Z4 / 长 / 宽，输出斜角长度、高度差、平面度（°），支持多行记录、合格上限判定、CSV 导出

---

## 9. 验收清单

- [ ] Tab 顺序：ROI / 空洞分析 / 示教/批量 / 剪切力计算 / **平面度计算** / 物料计数 / 图像拼接
- [ ] Excel 6 行样例逐一输入，三项结果与表格缓存值一致（4 位小数内）
- [ ] 添加后 Z 清空、长宽保留、焦点回 Z1
- [ ] 上限为空不判定；填后合格/超差着色正确，统计同步
- [ ] CSV 双击打开不乱码，列齐全，数值 4 位小数
- [ ] 无记录时导出禁用；无选中时复制/删除禁用
- [ ] 清零有二次确认
- [ ] 删除 / 清零 / 添加后 Ctrl+Z 或「撤回」能恢复，栈空时按钮禁用
- [ ] 任一输入框回车即添加；填一半回车不添加
- [ ] 关软件重开，记录与上限自动恢复；`%LOCALAPPDATA%\Aurascope\flatness.json` 存在
- [ ] 「另存为」的 JSON 能被「打开」回读，打开后可撤回
- [ ] 1081×585 下「添加记录」完整可见、11 列无横向滚动；1000×600 下 11 列仍完整可见
- [ ] 无新增 QSS、无散写 hex、字号只用既有字阶
- [ ] 全量测试通过，启动冒烟通过

---

## 10. 实施记录

### 10.1 v1 基础功能（2026-12-03）

**TDD 落地顺序**：`test_flatness.py` 算法黄金用例（5）→ `flatness.py` → Tab 交互用例（11）→ `flatness_tab.py` → `test_area_tab` 改 7 Tab 断言 → `main_window.py` 接入。每步先看失败再实现。全量回归 135/135 通过。

**与初稿的差异**（截图驱动，均已在正文同步）：

| # | 初稿 | 实际 | 原因 |
|---|------|------|------|
| 1 | 预览三行各带单位 | 一个 `ResultCard` 三列并排，标题带单位、数值不带 | 三行占 110px，1081×585 下「添加记录」被挤出视口 |
| 2 | 表头带单位 | 屏幕表头沿用 Excel 原名；CSV 表头保留单位 | 11 列在 1000 宽下放不下，单位左栏标签已有 |
| 3 | 左栏 `setSizes([340, 640])` | `[300, 700]` | 给右栏腾 40px 放下 11 列 |
| 4 | 单独「结果预览」StepTitle | 去掉 | 预览卡列标题已说明内容，省 39px |
| 5 | 判定区多一行说明 InfoLabel | 去掉 | 与 placeholder 重复 |
| 6 | Splitter 左栏无 minimumWidth | 左 280 / 右 360 | 防止拖到内容不可读 |
| 7 | `#` 列 ResizeToContents | 固定 28px | 序号只有两位数，省出的宽度给结果列 |

**截图验证过程中的一个坑**：offscreen 环境下 Qt 找不到系统字体目录，等宽字体回退到 13px/字符的默认字体（Consolas 约 7.2px），导致按截图判断的「列被截断」被放大了 45%。冒烟脚本必须显式 `QFontDatabase.addApplicationFont('consola.ttf')` 后再量宽度、看截图，否则会为假问题改真代码。

**空状态的一个坑**：表格 `setVisible(False)` 后右栏 `QVBoxLayout` 失去唯一的 stretch 项，按钮行漂到卡片中间。引导 `QLabel` 设 `Expanding` 策略后由它撑满剩余空间。

### 10.2 v2 撤回 / 回车 / 持久化（2026-12-03，用户反馈三项）

用户反馈：删除和清零没有撤回（含快捷键）、没有在软件里保存的功能、输完回车应能添加。保存形态用户选「自动 + 手动都有」。

**TDD 顺序**：持久化纯函数用例（7）→ `flatness.py` 加 `save_flatness_file / load_flatness_file / make_record` → Tab 用例（17）→ `flatness_tab.py` 加撤回栈 / 回车 / 自动保存 / 另存为 / 打开 → 主窗口分发用例（1）→ `main_window.on_undo`。全量 159/159。

**关键决策**：

| 决策 | 选择 | 理由 |
|---|---|---|
| 撤回实现 | 快照栈（操作前 `list(_records)` 浅拷贝），上限 50 | 记录 dict 只增删不改，浅拷贝够；比命令模式简单一个量级 |
| Ctrl+Z 与主窗口同键冲突 | Tab 内 `QShortcut` 用 `WidgetWithChildrenShortcut` 上下文 + 主窗口 `on_undo` 按当前页分发兜底 | Qt 按上下文精度分层匹配，焦点在 Tab 内时 Tab 的更精确而胜出；焦点在菜单等 Tab 外时由主窗口分发，两种情况都不弹空洞分析的「没有更多可撤销」 |
| 持久化存什么 | 只存六项输入与上限，三项结果加载时重算 | 文件里的结果不被信任——改公式或手改文件都不会读到过期数字 |
| 自动保存失败提示 | 记日志 + `show_warning` 只提示一次 | 每次按键都弹窗会把人逼疯 |
| 空启动 | 不落空文件 | 避免「没记录的空文件」覆盖语义混乱 |
| 工具行 | 单行 7 个按钮；统计标签挪到左栏「合格判定」区 | 初版拆两行，用户要求一行；实测一行放得下 666px，但有上限时长统计会把「撤回 (Ctrl+Z)」挤截，把统计挪走即可 |

**本轮踩坑**：
- `make_record(**values)` 键名 `length` 对不上形参 `length_mm` → 改为位置参数
- 测试 cleanup 用 `os.remove` 删非空目录在 Windows 上 `PermissionError` → `shutil.rmtree(ignore_errors=True)`
- 主窗口 `on_undo` 空栈会弹模态 `show_info`，offscreen 测试卡死 → 测试打桩并断言未被调用
