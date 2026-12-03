"""平面度计算 Tab — MEMS 四角 Z 值 + 外形尺寸 → 斜角长度 / 高度差 / 平面度。

左栏输入并实时预览，「添加记录」或回车追加到右栏表格；支持撤回（Ctrl+Z）、
合格上限判定、CSV / JSON 导出、JSON 打开、一键清零。记录与上限自动保存到
用户数据目录，下次启动恢复。公式与文件格式见 flatness.py。
"""

import logging
import os
from datetime import datetime

from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
                             QFrame, QScrollArea, QLabel, QLineEdit, QSplitter,
                             QTableWidget, QTableWidgetItem, QAbstractItemView,
                             QHeaderView, QFileDialog, QApplication, QSizePolicy)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import (QDoubleValidator, QBrush, QColor, QShortcut,
                         QKeySequence)

from styles import _C
from app_paths import local_data_dir
from ui_components import (create_primary_button, create_secondary_button,
                           create_step_title, create_card_title,
                           create_card_subtitle, create_info_label,
                           confirm_action)
from ui_dialogs import show_toast, show_error, show_warning
from csv_export import write_csv
from flatness import (compute_flatness, make_record, save_flatness_file,
                      load_flatness_file)

_logger = logging.getLogger('Aurascope')

CSV_HEADERS = ['序号', 'Z1(μm)', 'Z2(μm)', 'Z3(μm)', 'Z4(μm)', '长(mm)', '宽(mm)',
               '斜角长度(mm)', '高度差(mm)', '平面度(°)', '判定']
# 屏幕上单位已在左栏标签与预览标题里，表头沿用 Excel 原名以节省宽度
TABLE_HEADERS = ['#', 'Z1', 'Z2', 'Z3', 'Z4', '长', '宽',
                 '斜角长度', '高度差', '平面度(°)', '判定']
COL_VERDICT = 10
INPUT_KEYS = ('z1', 'z2', 'z3', 'z4', 'length', 'width')
PLACEHOLDER = '—'
UNDO_LIMIT = 50


def _auto_save_path():
    """自动保存文件：默认用户数据目录；环境变量可覆盖（测试隔离用）。"""
    override = os.environ.get('AURASCOPE_FLATNESS_FILE')
    if override:
        return override
    return os.path.join(local_data_dir(), 'flatness.json')


class FlatnessTab(QWidget):

    def __init__(self):
        super().__init__()
        self._records = []
        self._preview = None
        self._undo_stack = []          # [(操作说明, 操作前记录快照)]
        self._auto_save_warned = False
        self.init_ui()
        self._load_auto()

    def init_ui(self):
        lo = QHBoxLayout(self)
        lo.setContentsMargins(16, 16, 16, 16)
        lo.setSpacing(16)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_input_card())
        splitter.addWidget(self._build_table_card())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([300, 700])
        lo.addWidget(splitter)
        self._refresh_preview()

        # 与主窗口空洞分析的 Ctrl+Z（WindowShortcut）同键：本页用更精确的
        # WidgetWithChildren 上下文，焦点在本页内时优先命中本页，其他页不受影响
        shortcut = QShortcut(QKeySequence('Ctrl+Z'), self)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(self.undo)

    # ---- 左栏：输入与预览 ----

    def _build_input_card(self):
        card = QFrame()
        card.setObjectName("SidebarCard")
        card.setMinimumWidth(280)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget()
        v = QVBoxLayout(content)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(14)
        v.setAlignment(Qt.AlignmentFlag.AlignTop)

        v.addWidget(create_card_title("MEMS 平面度计算"))
        v.addWidget(create_card_subtitle("四角 Z 值 + 外形尺寸 → 对角倾角"))

        v.addWidget(create_step_title("四角高度 (μm)"))
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.inp_z = []
        for i, name in enumerate(('Z1', 'Z2', 'Z3', 'Z4')):
            grid.addWidget(QLabel(name), i // 2, (i % 2) * 2)
            inp = self._make_input(f"输入 {name}", allow_negative=True)
            inp.textChanged.connect(self._refresh_preview)
            inp.returnPressed.connect(self._on_return)
            self.inp_z.append(inp)
            grid.addWidget(inp, i // 2, (i % 2) * 2 + 1)
        v.addLayout(grid)

        v.addWidget(create_step_title("外形尺寸 (mm)"))
        size_lo = QHBoxLayout()
        size_lo.setSpacing(12)
        size_lo.addWidget(QLabel("长"))
        self.inp_len = self._make_input("输入长度")
        self.inp_len.textChanged.connect(self._refresh_preview)
        self.inp_len.returnPressed.connect(self._on_return)
        size_lo.addWidget(self.inp_len)
        size_lo.addWidget(QLabel("宽"))
        self.inp_wid = self._make_input("输入宽度")
        self.inp_wid.textChanged.connect(self._refresh_preview)
        self.inp_wid.returnPressed.connect(self._on_return)
        size_lo.addWidget(self.inp_wid)
        v.addLayout(size_lo)

        # 预览卡三列自带标题，不再单独加 StepTitle，给小窗口省一行
        result = QFrame()
        result.setObjectName("ResultCard")
        r_lo = QHBoxLayout(result)
        r_lo.setContentsMargins(12, 8, 12, 8)
        r_lo.setSpacing(8)
        self.lbl_diag = self._make_preview_col(r_lo, "斜角长度(mm)")
        self.lbl_dh = self._make_preview_col(r_lo, "高度差(mm)")
        self.lbl_angle = self._make_preview_col(r_lo, "平面度(°)")
        v.addWidget(result)

        self.btn_add = create_primary_button("添加记录", self.add_record)
        v.addWidget(self.btn_add)

        v.addWidget(create_step_title("合格判定"))
        limit_lo = QHBoxLayout()
        limit_lo.setSpacing(12)
        limit_lo.addWidget(QLabel("平面度上限(°)"))
        self.inp_limit = self._make_input("不填则不判定", decimals=4)
        self.inp_limit.textChanged.connect(self._on_limit_changed)
        limit_lo.addWidget(self.inp_limit)
        v.addLayout(limit_lo)
        # 统计放这里而不是工具行：7 个按钮单行已占满右栏宽度，有上限时统计文字会把按钮挤截
        self.lbl_stats = create_info_label("0 条")
        v.addWidget(self.lbl_stats)

        v.addWidget(create_step_title("计算公式"))
        for text in ("斜角长度 = √(长² + 宽²)",
                     "高度差 = (max Z − min Z) ÷ 1000（μm → mm）",
                     "平面度 = atan(高度差 ÷ 斜角长度)"):
            v.addWidget(create_info_label(text))
        v.addStretch()

        outer = QVBoxLayout(card)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        scroll.setWidget(content)
        return card

    @staticmethod
    def _make_input(placeholder, allow_negative=False, decimals=3):
        low = -99999.0 if allow_negative else 0.0
        inp = QLineEdit()
        inp.setPlaceholderText(placeholder)
        inp.setValidator(QDoubleValidator(low, 99999.0, decimals))
        return inp

    @staticmethod
    def _make_preview_col(layout, title):
        """一列「标题 / 数值」竖排，三列并排以节省侧栏高度。"""
        col = QVBoxLayout()
        col.setSpacing(2)
        title_lb = QLabel(title)
        title_lb.setObjectName("StatValue")
        title_lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        value_lb = QLabel(PLACEHOLDER)
        value_lb.setObjectName("ForceValue")
        value_lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(title_lb)
        col.addWidget(value_lb)
        layout.addLayout(col, 1)
        return value_lb

    # ---- 右栏：记录表 ----

    def _build_table_card(self):
        card = QFrame()
        card.setObjectName("SidebarCard")
        card.setMinimumWidth(360)
        v = QVBoxLayout(card)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(12)

        # 工具行单行放 7 个按钮；统计标签在左栏「合格判定」区
        file_row = QHBoxLayout()
        file_row.setSpacing(8)
        self.btn_open = create_secondary_button("打开", self.open_file)
        self.btn_save_as = create_secondary_button("另存为", self.save_as)
        self.btn_csv = create_secondary_button("CSV 导出", self.export_csv)
        self.btn_clear = create_secondary_button("一键清零", self.reset_all)
        self.btn_copy = create_secondary_button("复制选中", self.copy_selected)
        self.btn_del = create_secondary_button("删除选中", self.delete_selected)
        self.btn_undo = create_secondary_button("撤回 (Ctrl+Z)", self.undo)

        for btn in (self.btn_open, self.btn_save_as, self.btn_csv, self.btn_clear, self.btn_copy, self.btn_del, self.btn_undo):
            file_row.addWidget(btn)
        file_row.addStretch()
        v.addLayout(file_row)

        self.empty_hint = create_info_label("在左侧输入四角高度与外形尺寸，点「添加记录」加入表格")
        self.empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # 表格隐藏时由引导文字撑满剩余空间，否则按钮行会漂到卡片中间
        self.empty_hint.setSizePolicy(QSizePolicy.Policy.Expanding,
                                      QSizePolicy.Policy.Expanding)
        v.addWidget(self.empty_hint)

        self.table = QTableWidget(0, len(TABLE_HEADERS))
        self.table.setHorizontalHeaderLabels(TABLE_HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(160)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        # 序号列只有两位数，固定窄宽给结果列腾位置
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(0, 28)
        self.table.itemSelectionChanged.connect(self._sync_actions)
        v.addWidget(self.table, 1)

        self._rebuild_table()
        return card

    # ---- 解析与预览 ----

    @staticmethod
    def _parse(text):
        try:
            return float(text)
        except (TypeError, ValueError):
            return None

    def _read_inputs(self):
        """六项全部有效且长宽 > 0 → (zs, length, width)，否则 None。"""
        zs = [self._parse(inp.text()) for inp in self.inp_z]
        length = self._parse(self.inp_len.text())
        width = self._parse(self.inp_wid.text())
        if any(v is None for v in zs) or length is None or width is None:
            return None
        if length <= 0 or width <= 0:
            return None
        return zs, length, width

    def _refresh_preview(self):
        inputs = self._read_inputs()
        self._preview = None
        if inputs is not None:
            zs, length, width = inputs
            self._preview = compute_flatness(*zs, length, width)
        if self._preview is None:
            for lb in (self.lbl_diag, self.lbl_dh, self.lbl_angle):
                lb.setText(PLACEHOLDER)
        else:
            self.lbl_diag.setText(f"{self._preview.diagonal_mm:.4f}")
            self.lbl_dh.setText(f"{self._preview.height_diff_mm:.4f}")
            self.lbl_angle.setText(f"{self._preview.angle_deg:.4f}")
        self.btn_add.setEnabled(self._preview is not None)

    def _current_limit(self):
        return self._parse(self.inp_limit.text())

    def _verdict(self, angle):
        """True 合格 / False 超差 / None 未设上限。"""
        limit = self._current_limit()
        if limit is None:
            return None
        return angle <= limit

    # ---- 表格渲染 ----

    @staticmethod
    def _format_inputs(rec):
        return [f"{rec[k]:g}" for k in INPUT_KEYS]

    @staticmethod
    def _format_results(rec):
        return [f"{rec['diagonal']:.4f}", f"{rec['height_diff']:.4f}",
                f"{rec['angle']:.4f}"]

    def _rebuild_table(self):
        limit = self._current_limit()
        passed = failed = 0
        self.table.setRowCount(len(self._records))
        for row, rec in enumerate(self._records):
            verdict = self._verdict(rec['angle'])
            if verdict is True:
                passed += 1
            elif verdict is False:
                failed += 1
            values = [str(row + 1)] + self._format_inputs(rec) + self._format_results(rec)
            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                align = (Qt.AlignmentFlag.AlignCenter if col == 0
                         else Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                item.setTextAlignment(align)
                self.table.setItem(row, col, item)
            self.table.setItem(row, COL_VERDICT, self._make_verdict_item(verdict))

        has = bool(self._records)
        self.table.setVisible(has)
        self.empty_hint.setVisible(not has)
        stats = f"{len(self._records)} 条"
        if limit is not None:
            stats += f" · 合格 {passed} · 超差 {failed}"
        self.lbl_stats.setText(stats)
        self._sync_actions()

    @staticmethod
    def _make_verdict_item(verdict):
        if verdict is None:
            text, color = PLACEHOLDER, _C['text3']
        elif verdict:
            text, color = "合格", _C['success']
        else:
            text, color = "超差", _C['danger']
        item = QTableWidgetItem(text)
        item.setForeground(QBrush(QColor(color)))
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        return item

    def _sync_actions(self):
        has = bool(self._records)
        selected = has and self._selected_index() is not None
        self.btn_csv.setEnabled(has)
        self.btn_save_as.setEnabled(has)
        self.btn_clear.setEnabled(has)
        self.btn_copy.setEnabled(selected)
        self.btn_del.setEnabled(selected)
        self.btn_undo.setEnabled(bool(self._undo_stack))

    def _selected_index(self):
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    # ---- 撤回 / 自动保存 ----

    def _push_undo(self, label):
        """破坏性操作前记录当前快照；栈满时丢弃最早一步。"""
        self._undo_stack.append((label, list(self._records)))
        if len(self._undo_stack) > UNDO_LIMIT:
            self._undo_stack.pop(0)

    def undo(self):
        if not self._undo_stack:
            return
        label, snapshot = self._undo_stack.pop()
        self._records = snapshot
        self.table.clearSelection()
        self._commit()
        show_toast(self, f"已撤回：{label}")

    def _commit(self):
        """记录或上限变化后的统一收尾：重绘表格 + 自动保存。"""
        self._rebuild_table()
        self._save_auto()

    def _on_limit_changed(self):
        self._commit()

    def _save_auto(self):
        if not self._records and self._current_limit() is None \
                and not os.path.exists(_auto_save_path()):
            return   # 空启动不必落一个空文件
        try:
            save_flatness_file(_auto_save_path(), self._records, self._current_limit())
        except Exception:
            _logger.warning('平面度记录自动保存失败', exc_info=True)
            if not self._auto_save_warned:
                self._auto_save_warned = True
                show_warning(self, "自动保存失败", "记录无法写入用户数据目录，关闭软件后本次变更会丢失。")

    def _load_auto(self):
        path = _auto_save_path()
        if not os.path.exists(path):
            return
        try:
            records, limit = load_flatness_file(path)
        except ValueError as exc:
            _logger.warning('平面度自动保存文件损坏，已忽略：%s', exc)
            return
        self._records = records
        self.inp_limit.blockSignals(True)
        self.inp_limit.setText('' if limit is None else f"{limit:g}")
        self.inp_limit.blockSignals(False)
        self._rebuild_table()

    # ---- 动作 ----

    def _on_return(self):
        """任一输入框回车：预览有效即添加。"""
        if self.btn_add.isEnabled():
            self.add_record()

    def add_record(self):
        if self._preview is None:
            return
        zs = [float(inp.text()) for inp in self.inp_z]
        self._push_undo("添加记录")
        self._records.append(make_record(*zs, float(self.inp_len.text()),
                                          float(self.inp_wid.text())))
        # 同批样品尺寸通常一致：只清 Z，长宽留给下一条
        for inp in self.inp_z:
            inp.clear()
        self.inp_z[0].setFocus()
        self._commit()
        show_toast(self, f"已添加第 {len(self._records)} 条")

    def delete_selected(self):
        idx = self._selected_index()
        if idx is None:
            return
        self._push_undo("删除记录")
        self._records.pop(idx)
        self.table.clearSelection()
        self._commit()

    def copy_selected(self):
        idx = self._selected_index()
        if idx is None:
            return
        rec = self._records[idx]
        QApplication.clipboard().setText(
            f"斜角长度 {rec['diagonal']:.4f} mm · "
            f"高度差 {rec['height_diff']:.4f} mm · "
            f"平面度 {rec['angle']:.4f} °")

    def save_as(self):
        if not self._records:
            return
        default = f"平面度计算_{datetime.now():%Y%m%d_%H%M%S}.json"
        path, _ = QFileDialog.getSaveFileName(self, "另存为 JSON", default, "JSON 文件 (*.json)")
        if not path:
            return
        if not path.lower().endswith('.json'):
            path += '.json'
        try:
            save_flatness_file(path, self._records, self._current_limit())
        except Exception as exc:
            show_error(self, "保存失败", f"无法写入 {path}", detail=str(exc))
            return
        show_toast(self, f"已保存 {len(self._records)} 条到 {os.path.basename(path)}")

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "打开记录", "", "JSON 文件 (*.json)")
        if not path:
            return
        try:
            records, limit = load_flatness_file(path)
        except ValueError as exc:
            show_error(self, "无法打开", f"{os.path.basename(path)} 不是有效的平面度记录文件",
                       detail=str(exc))
            return
        self._push_undo("打开文件")
        self._records = records
        self.inp_limit.blockSignals(True)
        self.inp_limit.setText('' if limit is None else f"{limit:g}")
        self.inp_limit.blockSignals(False)
        self._commit()
        show_toast(self, f"已打开 {len(records)} 条记录")

    def export_csv(self):
        if not self._records:
            return
        default = f"平面度计算_{datetime.now():%Y%m%d_%H%M%S}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "导出 CSV", default, "CSV 文件 (*.csv)")
        if not path:
            return
        if not path.lower().endswith('.csv'):
            path += '.csv'
        rows = []
        for i, rec in enumerate(self._records):
            verdict = self._verdict(rec['angle'])
            values = ([i + 1] + self._format_inputs(rec) + self._format_results(rec)
                      + ['' if verdict is None else ('合格' if verdict else '超差')])
            rows.append(dict(zip(CSV_HEADERS, values)))
        try:
            write_csv(path, rows, CSV_HEADERS)
        except Exception as exc:
            show_error(self, "导出失败", f"无法写入 {path}", detail=str(exc))
            return
        show_toast(self, f"已导出 {len(rows)} 条到 {os.path.basename(path)}")

    def reset_all(self):
        n = len(self._records)
        if not confirm_action(self, "一键清零", f"将清空全部输入、上限设置与 {n} 条记录，是否继续？"):
            return
        self._push_undo("清空记录")
        for inp in (*self.inp_z, self.inp_len, self.inp_wid, self.inp_limit):
            inp.clear()
        self._records.clear()
        self._commit()
