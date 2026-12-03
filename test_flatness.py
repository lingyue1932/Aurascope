"""平面度计算：算法黄金用例（来自 Excel 样例）与 Tab 交互测试。"""

import json
import math
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from flatness import (compute_flatness, save_flatness_file, load_flatness_file)

# Excel 缓存值：Z1 Z2 Z3 Z4 长 宽 → 斜角 高差 平面度
GOLDEN = [
    (60, 41, 28, 49, 19.5, 19.5, 27.577164466275352, 0.032, 0.06648486735291234),
    (34, 11, -47, -21, 19.5, 19.5, 27.577164466275352, 0.081, 0.16828941206471526),
    (63, 39, -45, -19, 19.5, 19.5, 27.577164466275352, 0.108, 0.22438538087787654),
    (30, 2, -47, -19, 19.5, 19.5, 27.577164466275352, 0.077, 0.15997886813014875),
    (149, 118, 115, 147, 19.5, 19.5, 27.577164466275352, 0.034, 0.07064016747546925),
    (124, 97, 69, 98, 19.5, 19.5, 27.577164466275352, 0.055, 0.11427076554130833),
]

_app = None


def setUpModule():
    global _app
    _app = QApplication.instance() or QApplication([])


class ComputeFlatnessTests(unittest.TestCase):
    def test_golden_rows_from_excel(self):
        for z1, z2, z3, z4, length, width, diag, dh, angle in GOLDEN:
            with self.subTest(z=(z1, z2, z3, z4)):
                r = compute_flatness(z1, z2, z3, z4, length, width)
                self.assertAlmostEqual(r.diagonal_mm, diag, places=9)
                self.assertAlmostEqual(r.height_diff_mm, dh, places=9)
                self.assertAlmostEqual(r.angle_deg, angle, places=9)

    def test_equal_corners_give_zero_height_and_angle(self):
        r = compute_flatness(50, 50, 50, 50, 10, 10)
        self.assertEqual(r.height_diff_mm, 0.0)
        self.assertEqual(r.angle_deg, 0.0)
        self.assertAlmostEqual(r.diagonal_mm, math.hypot(10, 10), places=12)

    def test_negative_corners_use_range_not_abs(self):
        # -47 与 11：高差 = (11 - (-47)) / 1000 = 0.058，不是各值绝对值之差
        r = compute_flatness(-47, 11, -47, 11, 3, 4)
        self.assertAlmostEqual(r.height_diff_mm, 0.058, places=12)
        self.assertAlmostEqual(r.diagonal_mm, 5.0, places=12)
        self.assertAlmostEqual(r.angle_deg, math.degrees(math.atan(0.058 / 5.0)), places=12)

    def test_non_positive_size_rejected(self):
        for length, width in ((0, 10), (10, 0), (-1, 10), (10, -1)):
            with self.subTest(length=length, width=width):
                with self.assertRaises(ValueError):
                    compute_flatness(1, 2, 3, 4, length, width)

    def test_angle_matches_atan_of_ratio(self):
        r = compute_flatness(60, 41, 28, 49, 19.5, 19.5)
        self.assertAlmostEqual(
            r.angle_deg,
            math.degrees(math.atan(r.height_diff_mm / r.diagonal_mm)),
            places=12)


class FlatnessFileTests(unittest.TestCase):
    """JSON 持久化：只存输入、加载时重算结果。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.path = os.path.join(self.tmp, 'flatness.json')

    @staticmethod
    def _rec(z1, z2, z3, z4, length=19.5, width=19.5):
        return {'z1': z1, 'z2': z2, 'z3': z3, 'z4': z4,
                'length': length, 'width': width}

    def test_save_then_load_roundtrip(self):
        records = [self._rec(60, 41, 28, 49), self._rec(34, 11, -47, -21)]
        save_flatness_file(self.path, records, 0.1)
        loaded, limit = load_flatness_file(self.path)
        self.assertEqual(limit, 0.1)
        self.assertEqual(len(loaded), 2)
        for orig, got in zip(records, loaded):
            for key in ('z1', 'z2', 'z3', 'z4', 'length', 'width'):
                self.assertEqual(got[key], orig[key])
            r = compute_flatness(orig['z1'], orig['z2'], orig['z3'], orig['z4'],
                                 orig['length'], orig['width'])
            self.assertAlmostEqual(got['diagonal'], r.diagonal_mm, places=9)
            self.assertAlmostEqual(got['height_diff'], r.height_diff_mm, places=9)
            self.assertAlmostEqual(got['angle'], r.angle_deg, places=9)

    def test_file_stores_only_inputs(self):
        save_flatness_file(self.path, [self._rec(60, 41, 28, 49)], None)
        data = json.loads(Path(self.path).read_text(encoding='utf-8'))
        self.assertEqual(set(data['records'][0]),
                         {'z1', 'z2', 'z3', 'z4', 'length', 'width'})
        self.assertIsNone(data['limit'])

    def test_load_recomputes_results_and_ignores_stale_values(self):
        # 文件里的结果值故意写错，加载后必须被重算值覆盖
        Path(self.path).write_text(json.dumps({
            'version': 1, 'limit': None,
            'records': [{'z1': 60, 'z2': 41, 'z3': 28, 'z4': 49,
                         'length': 19.5, 'width': 19.5,
                         'diagonal': 1.0, 'height_diff': 2.0, 'angle': 3.0}],
        }), encoding='utf-8')
        loaded, _ = load_flatness_file(self.path)
        self.assertAlmostEqual(loaded[0]['diagonal'], 27.577164466275352, places=9)
        self.assertAlmostEqual(loaded[0]['height_diff'], 0.032, places=9)

    def test_load_missing_file_returns_empty(self):
        loaded, limit = load_flatness_file(os.path.join(self.tmp, 'nope.json'))
        self.assertEqual(loaded, [])
        self.assertIsNone(limit)

    def test_load_corrupt_file_raises(self):
        Path(self.path).write_text('{not json', encoding='utf-8')
        with self.assertRaises(ValueError):
            load_flatness_file(self.path)

    def test_load_skips_invalid_records(self):
        Path(self.path).write_text(json.dumps({
            'version': 1, 'limit': 0.5,
            'records': [
                {'z1': 60, 'z2': 41, 'z3': 28, 'z4': 49, 'length': 19.5, 'width': 19.5},
                {'z1': 'abc', 'z2': 41, 'z3': 28, 'z4': 49, 'length': 19.5, 'width': 19.5},
                {'z1': 1, 'z2': 2, 'z3': 3, 'z4': 4, 'length': 0, 'width': 19.5},
                {'z1': 1},
            ],
        }), encoding='utf-8')
        loaded, limit = load_flatness_file(self.path)
        self.assertEqual(limit, 0.5)
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0]['z1'], 60)

    def test_save_overwrites_without_temp_residue(self):
        save_flatness_file(self.path, [self._rec(1, 1, 1, 1)], None)
        save_flatness_file(self.path, [self._rec(2, 2, 2, 2), self._rec(3, 3, 3, 3)], 0.2)
        loaded, limit = load_flatness_file(self.path)
        self.assertEqual(len(loaded), 2)
        self.assertEqual(limit, 0.2)
        leftovers = [f for f in os.listdir(self.tmp) if f != 'flatness.json']
        self.assertEqual(leftovers, [])


class FlatnessTabTests(unittest.TestCase):
    def setUp(self):
        # 自动保存文件指到临时目录，测试不碰用户真实数据
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.auto_path = os.path.join(self.tmp, 'auto.json')
        env = patch.dict(os.environ, {'AURASCOPE_FLATNESS_FILE': self.auto_path})
        env.start()
        self.addCleanup(env.stop)
        from flatness_tab import FlatnessTab
        self.tab = FlatnessTab()

    def tearDown(self):
        self.tab.deleteLater()

    # ---- helpers ----

    def _fill(self, z1='60', z2='41', z3='28', z4='49', length='19.5', width='19.5'):
        for inp, text in zip(self.tab.inp_z, (z1, z2, z3, z4)):
            inp.setText(text)
        self.tab.inp_len.setText(length)
        self.tab.inp_wid.setText(width)

    def _add(self, **kw):
        self._fill(**kw)
        self.tab.btn_add.click()

    def _cell(self, row, col):
        return self.tab.table.item(row, col).text()

    def _add_two_and_select_first(self):
        self._add(z1='60', z2='41', z3='28', z4='49')
        self._add(z1='34', z2='11', z3='-47', z4='-21')
        self.tab.table.selectRow(0)

    # ---- 初始状态 ----

    def test_initial_state_disables_actions_and_shows_hint(self):
        self.assertFalse(self.tab.btn_add.isEnabled())
        self.assertFalse(self.tab.btn_csv.isEnabled())
        self.assertFalse(self.tab.btn_save_as.isEnabled())
        self.assertTrue(self.tab.btn_open.isEnabled())
        self.assertFalse(self.tab.btn_copy.isEnabled())
        self.assertFalse(self.tab.btn_del.isEnabled())
        self.assertFalse(self.tab.btn_undo.isEnabled())
        self.assertFalse(self.tab.btn_clear.isEnabled())
        self.assertTrue(self.tab.empty_hint.isVisibleTo(self.tab))
        self.assertFalse(self.tab.table.isVisibleTo(self.tab))
        self.assertIsNone(self.tab._preview)
        self.assertIn('—', self.tab.lbl_angle.text())
        self.assertFalse(os.path.exists(self.auto_path), '空启动不应写自动保存文件')

    # ---- 预览与添加 ----

    def test_full_inputs_fill_preview_and_enable_add(self):
        self._fill()
        self.assertTrue(self.tab.btn_add.isEnabled())
        self.assertIsNotNone(self.tab._preview)
        self.assertEqual(self.tab.lbl_diag.text(), '27.5772')
        self.assertEqual(self.tab.lbl_dh.text(), '0.0320')
        self.assertEqual(self.tab.lbl_angle.text(), '0.0665')

    def test_add_appends_row_and_keeps_size_clears_z(self):
        self._add()
        self.assertEqual(len(self.tab._records), 1)
        self.assertEqual(self.tab.table.rowCount(), 1)
        self.assertFalse(self.tab.empty_hint.isVisibleTo(self.tab))
        self.assertTrue(self.tab.table.isVisibleTo(self.tab))
        self.assertEqual(self._cell(0, 0), '1')
        self.assertEqual(self._cell(0, 1), '60')
        self.assertEqual(self._cell(0, 7), '27.5772')
        self.assertEqual(self._cell(0, 8), '0.0320')
        self.assertEqual(self._cell(0, 9), '0.0665')
        self.assertEqual([inp.text() for inp in self.tab.inp_z], ['', '', '', ''])
        self.assertEqual(self.tab.inp_len.text(), '19.5')
        self.assertEqual(self.tab.inp_wid.text(), '19.5')

    def test_incomplete_or_zero_size_disables_add(self):
        self._fill(z1='60', z2='41', z3='28', z4='')
        self.assertFalse(self.tab.btn_add.isEnabled())
        self.assertIn('—', self.tab.lbl_angle.text())
        self._fill(length='0')
        self.assertFalse(self.tab.btn_add.isEnabled())
        self.assertIn('—', self.tab.lbl_diag.text())

    # ---- 删除 ----

    def test_delete_selected_resequences(self):
        self._add_two_and_select_first()
        self.assertTrue(self.tab.btn_del.isEnabled())
        self.tab.btn_del.click()
        self.assertEqual(self.tab.table.rowCount(), 1)
        self.assertEqual(self._cell(0, 0), '1')
        self.assertEqual(self._cell(0, 1), '34')

    # ---- 合格判定 ----

    def test_limit_empty_shows_dash_and_count_only(self):
        self._add()
        self.assertEqual(self._cell(0, 10), '—')
        self.assertIn('1 条', self.tab.lbl_stats.text())
        self.assertNotIn('合格', self.tab.lbl_stats.text())

    def test_limit_marks_pass_and_fail(self):
        from styles import _C
        self._add(z1='60', z2='41', z3='28', z4='49')   # 0.0665°
        self._add(z1='63', z2='39', z3='-45', z4='-19')  # 0.2244°
        self.tab.inp_limit.setText('0.1')
        self.assertEqual(self._cell(0, 10), '合格')
        self.assertEqual(self._cell(1, 10), '超差')
        self.assertEqual(
            self.tab.table.item(0, 10).foreground().color().name(),
            _C['success'].lower())
        self.assertEqual(
            self.tab.table.item(1, 10).foreground().color().name(),
            _C['danger'].lower())
        self.assertIn('合格 1', self.tab.lbl_stats.text())
        self.assertIn('超差 1', self.tab.lbl_stats.text())

    # ---- 复制 ----

    def test_copy_selected_puts_results_on_clipboard(self):
        self._add()
        self.tab.table.selectRow(0)
        self.assertTrue(self.tab.btn_copy.isEnabled())
        self.tab.btn_copy.click()
        text = QApplication.clipboard().text()
        self.assertEqual(
            text, '斜角长度 27.5772 mm · 高度差 0.0320 mm · 平面度 0.0665 °')

    # ---- CSV ----

    def test_export_csv_writes_rows_with_headers(self):
        self._add()
        self._add(z1='34', z2='11', z3='-47', z4='-21')
        self.tab.inp_limit.setText('0.1')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'out.csv'
            with patch('flatness_tab.QFileDialog.getSaveFileName',
                       return_value=(str(path), '')):
                self.tab.btn_csv.click()
            self.assertTrue(path.exists())
            lines = path.read_text(encoding='utf-8-sig').splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(
            lines[0].split(','),
            ['序号', 'Z1(μm)', 'Z2(μm)', 'Z3(μm)', 'Z4(μm)', '长(mm)', '宽(mm)',
             '斜角长度(mm)', '高度差(mm)', '平面度(°)', '判定'])
        self.assertEqual(
            lines[1].split(','),
            ['1', '60', '41', '28', '49', '19.5', '19.5',
             '27.5772', '0.0320', '0.0665', '合格'])
        self.assertEqual(lines[2].split(',')[-1], '超差')

    def test_export_csv_appends_extension(self):
        self._add()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'plain'
            with patch('flatness_tab.QFileDialog.getSaveFileName',
                       return_value=(str(path), '')):
                self.tab.btn_csv.click()
            self.assertTrue(Path(str(path) + '.csv').exists())
            self.assertFalse(path.exists())

    # ---- 清零 ----

    def test_reset_clears_inputs_and_records(self):
        self._add()
        self.tab.inp_limit.setText('0.1')
        with patch.dict(os.environ, {'AURASCOPE_AUTO_CONFIRM': '1'}):
            self.tab.btn_clear.click()
        self.assertEqual([inp.text() for inp in self.tab.inp_z], ['', '', '', ''])
        self.assertEqual(self.tab.inp_len.text(), '')
        self.assertEqual(self.tab.inp_wid.text(), '')
        self.assertEqual(self.tab.inp_limit.text(), '')
        self.assertEqual(self.tab._records, [])
        self.assertEqual(self.tab.table.rowCount(), 0)
        self.assertFalse(self.tab.btn_csv.isEnabled())

    # ---- 回车添加 ----

    def test_return_key_in_any_input_adds_record(self):
        self._fill()
        QTest.keyClick(self.tab.inp_wid, Qt.Key.Key_Return)
        self.assertEqual(len(self.tab._records), 1)
        self._fill(z1='34', z2='11', z3='-47', z4='-21')
        QTest.keyClick(self.tab.inp_z[0], Qt.Key.Key_Return)
        self.assertEqual(len(self.tab._records), 2)

    def test_return_key_does_nothing_when_invalid(self):
        self._fill(z4='')
        QTest.keyClick(self.tab.inp_wid, Qt.Key.Key_Return)
        self.assertEqual(self.tab._records, [])

    def test_return_in_limit_box_does_not_add(self):
        self._fill()
        QTest.keyClick(self.tab.inp_limit, Qt.Key.Key_Return)
        self.assertEqual(self.tab._records, [])

    # ---- 撤回 ----

    def test_undo_delete_restores_record(self):
        self._add(z1='60', z2='41', z3='28', z4='49')
        self._add(z1='34', z2='11', z3='-47', z4='-21')
        self.tab.table.selectRow(0)
        self.tab.btn_del.click()
        self.assertEqual(len(self.tab._records), 1)
        self.tab.undo()
        self.assertEqual(len(self.tab._records), 2)
        self.assertEqual(self.tab._records[0]['z1'], 60)
        self.assertEqual(self.tab.table.rowCount(), 2)

    def test_undo_add_removes_last_record(self):
        self._add()
        self.assertTrue(self.tab.btn_undo.isEnabled())
        self.tab.undo()
        self.assertEqual(self.tab._records, [])
        self.assertFalse(self.tab.btn_undo.isEnabled())

    def test_undo_clear_restores_all(self):
        self._add()
        self._add(z1='1', z2='2', z3='3', z4='4')
        with patch.dict(os.environ, {'AURASCOPE_AUTO_CONFIRM': '1'}):
            self.tab.btn_clear.click()
        self.assertEqual(self.tab._records, [])
        self.tab.undo()
        self.assertEqual(len(self.tab._records), 2)

    def test_undo_empty_stack_is_noop(self):
        self.tab.undo()
        self.assertEqual(self.tab._records, [])

    def test_undo_writes_auto_file(self):
        self._add()
        self.tab.undo()
        data = json.loads(Path(self.auto_path).read_text(encoding='utf-8'))
        self.assertEqual(data['records'], [])

    def test_ctrl_z_shortcut_triggers_undo(self):
        self._add()
        self.tab.show()
        QApplication.processEvents()
        self.tab.activateWindow()
        QTest.keyClick(self.tab, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.tab._records, [])

    # ---- 自动保存 ----

    def test_change_writes_auto_file(self):
        self._add()
        self.tab.inp_limit.setText('0.1')
        self.assertTrue(os.path.exists(self.auto_path))
        data = json.loads(Path(self.auto_path).read_text(encoding='utf-8'))
        self.assertEqual(len(data['records']), 1)
        self.assertEqual(data['limit'], 0.1)

    def test_new_tab_restores_records_and_limit(self):
        self._add()
        self._add(z1='1', z2='2', z3='3', z4='4')
        self.tab.inp_limit.setText('0.2')
        from flatness_tab import FlatnessTab
        tab2 = FlatnessTab()
        try:
            self.assertEqual(len(tab2._records), 2)
            self.assertEqual(tab2.inp_limit.text(), '0.2')
            self.assertEqual(tab2.table.rowCount(), 2)
            self.assertFalse(tab2.btn_undo.isEnabled(), '恢复的记录不应可撤回')
        finally:
            tab2.deleteLater()

    def test_corrupt_auto_file_does_not_block_startup(self):
        Path(self.auto_path).write_text('{bad', encoding='utf-8')
        from flatness_tab import FlatnessTab
        tab2 = FlatnessTab()
        try:
            self.assertEqual(tab2._records, [])
        finally:
            tab2.deleteLater()

    # ---- 另存为 / 打开 ----

    def test_save_as_writes_json(self):
        self._add()
        self.tab.inp_limit.setText('0.1')
        target = Path(self.tmp) / 'manual.json'
        with patch('flatness_tab.QFileDialog.getSaveFileName',
                   return_value=(str(target), '')):
            self.tab.btn_save_as.click()
        self.assertTrue(target.exists())
        data = json.loads(target.read_text(encoding='utf-8'))
        self.assertEqual(len(data['records']), 1)
        self.assertEqual(data['limit'], 0.1)

    def test_save_as_appends_json_extension(self):
        self._add()
        target = Path(self.tmp) / 'noext'
        with patch('flatness_tab.QFileDialog.getSaveFileName',
                   return_value=(str(target), '')):
            self.tab.btn_save_as.click()
        self.assertTrue(Path(str(target) + '.json').exists())
        self.assertFalse(target.exists())

    def test_open_replaces_records_and_is_undoable(self):
        self._add(z1='1', z2='2', z3='3', z4='4')
        src = Path(self.tmp) / 'src.json'
        save_flatness_file(str(src), [{'z1': 60, 'z2': 41, 'z3': 28, 'z4': 49,
                                        'length': 19.5, 'width': 19.5}], 0.05)
        with patch('flatness_tab.QFileDialog.getOpenFileName',
                   return_value=(str(src), '')):
            self.tab.btn_open.click()
        self.assertEqual(len(self.tab._records), 1)
        self.assertEqual(self.tab._records[0]['z1'], 60)
        self.assertEqual(self.tab.inp_limit.text(), '0.05')
        self.tab.undo()
        self.assertEqual(self.tab._records[0]['z1'], 1)

    def test_open_corrupt_file_shows_error_and_keeps_records(self):
        self._add()
        bad = Path(self.tmp) / 'bad.json'
        bad.write_text('{bad', encoding='utf-8')
        with patch('flatness_tab.QFileDialog.getOpenFileName',
                   return_value=(str(bad), '')), \
                patch('flatness_tab.show_error') as err:
            self.tab.btn_open.click()
        err.assert_called_once()
        self.assertEqual(len(self.tab._records), 1)
        self.assertTrue(self.tab.btn_undo.isEnabled(), '失败的打开不应消耗撤回栈')


if __name__ == '__main__':
    unittest.main()
