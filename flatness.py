"""平面度计算公式（MEMS 四角 Z 值 → 对角倾角）与记录 JSON 持久化。

与《MEMS 平面度测算.xlsx》的公式一致：
- 斜角长度(mm) = √(长² + 宽²)
- 高度差(mm)   = (max Z − min Z) / 1000      # Z 单位 μm
- 平面度(°)    = atan(高度差 / 斜角长度)

持久化只存六项输入与合格上限，三项结果在加载时重算——文件里的结果值
不被信任，改了公式或手改了文件也不会读到过期数字。

纯函数、无 Qt 依赖，供 flatness_tab 调用并可独立单测。
"""

import json
import math
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime

UM_PER_MM = 1000.0
FILE_VERSION = 1
INPUT_KEYS = ('z1', 'z2', 'z3', 'z4', 'length', 'width')


@dataclass(frozen=True)
class FlatnessResult:
    diagonal_mm: float    # 斜角长度
    height_diff_mm: float  # 高度差
    angle_deg: float      # 平面度（对角倾角）


def compute_flatness(z1, z2, z3, z4, length_mm, width_mm):
    """由四角高度与外形尺寸算斜角长度、高度差与平面度。

    z1~z4 单位 μm（可负），length_mm / width_mm 单位 mm 且必须 > 0。
    """
    if length_mm <= 0 or width_mm <= 0:
        raise ValueError('长和宽必须大于 0')
    diagonal = math.hypot(length_mm, width_mm)
    height_diff = (max(z1, z2, z3, z4) - min(z1, z2, z3, z4)) / UM_PER_MM
    angle = math.degrees(math.atan2(height_diff, diagonal))
    return FlatnessResult(diagonal_mm=diagonal, height_diff_mm=height_diff,
                          angle_deg=angle)


def make_record(z1, z2, z3, z4, length_mm, width_mm):
    """六项输入 → 含三项结果的完整记录字典（Tab 添加与文件加载共用）。"""
    r = compute_flatness(z1, z2, z3, z4, length_mm, width_mm)
    return {'z1': z1, 'z2': z2, 'z3': z3, 'z4': z4,
            'length': length_mm, 'width': width_mm,
            'diagonal': r.diagonal_mm, 'height_diff': r.height_diff_mm,
            'angle': r.angle_deg}


def save_flatness_file(path, records, limit):
    """写 JSON（只存输入与上限）；先写同目录临时文件再原子替换。"""
    data = {
        'version': FILE_VERSION,
        'saved': datetime.now().isoformat(timespec='seconds'),
        'limit': limit,
        'records': [{k: float(rec[k]) for k in INPUT_KEYS} for rec in records],
    }
    directory = os.path.dirname(os.path.abspath(path)) or '.'
    handle, temp_path = tempfile.mkstemp(prefix='.flatness_', suffix='.tmp',
                                          dir=directory)
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
        os.replace(temp_path, path)
    except Exception:
        try:
            os.remove(temp_path)
        except OSError:
            pass
        raise


def load_flatness_file(path):
    """读 JSON → (records, limit)。

    文件不存在 → ([], None)；JSON 损坏或顶层不是字典 → ValueError（由调用方
    决定是提示还是忽略）；单条记录不合法（缺键 / 非数字 / 长宽 ≤ 0）则跳过。
    """
    if not os.path.exists(path):
        return [], None
    try:
        with open(path, encoding='utf-8') as stream:
            data = json.load(stream)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f'无法读取平面度记录：{exc}') from exc
    if not isinstance(data, dict):
        raise ValueError('平面度记录文件格式不正确')
    try:
        raw_limit = data.get('limit')
        limit = float(raw_limit) if raw_limit is not None else None
    except (TypeError, ValueError):
        limit = None
    records = []
    for item in data.get('records') or []:
        try:
            values = [float(item[k]) for k in INPUT_KEYS]
        except (KeyError, TypeError, ValueError):
            continue
        try:
            records.append(make_record(*values))
        except ValueError:
            continue
    return records, limit
