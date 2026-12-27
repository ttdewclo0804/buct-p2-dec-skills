#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""digitize.py <图片> <meta.json> <输出目录>

从曲线图片（PNG/JPG 二维折线图或竖棒图）恢复可辨认的系列数据，并重绘为可编辑矢量图。

输入：
  <图片>       PNG 或 JPG 曲线图片
  <meta.json>  坐标刻度、轴类型（linear/log/proportional）、轴名、系列（名称/颜色/类型）
  <输出目录>   写入 data.csv、figure.svg

输出（写入 <输出目录>）：
  data.csv   表头固定 series,x,y
  figure.svg 文字可编辑（<text>）、曲线/竖棒为真实 SVG 矢量图元（<path>/<rect>）
stdout 打印一行 JSON 摘要（系列、点数、轴标定类型、告警），供组装 result.json。

依赖：仅 numpy + PIL（Pillow）；无外网。失败写 stderr，不崩溃。
"""
import sys
import os
import re
import json
import math
import traceback

import numpy as np
from PIL import Image

# --------------------------------------------------------------------------
# 颜色解析
# --------------------------------------------------------------------------
NAMED_COLORS = {
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0),
    "green": (0, 128, 0), "blue": (0, 0, 255), "orange": (255, 165, 0),
    "purple": (128, 0, 128), "gray": (128, 128, 128), "grey": (128, 128, 128),
    "cyan": (0, 255, 255), "magenta": (255, 0, 255), "fuchsia": (255, 0, 255),
    "yellow": (255, 255, 0), "brown": (165, 42, 42), "navy": (0, 0, 128),
    "olive": (128, 128, 0), "teal": (0, 128, 128), "lime": (0, 255, 0),
    "maroon": (128, 0, 0), "gold": (255, 215, 0), "pink": (255, 192, 203),
    "crimson": (220, 20, 60), "darkblue": (0, 0, 139), "darkgreen": (0, 100, 0),
    "darkred": (139, 0, 0), "steelblue": (70, 130, 180), "salmon": (250, 128, 114),
    "tomato": (255, 99, 71), "violet": (238, 130, 238), "indigo": (75, 0, 130),
    "chocolate": (210, 105, 30), "darkorange": (255, 140, 0),
    "tab:blue": (31, 119, 180), "tab:orange": (255, 127, 14),
    "tab:green": (44, 160, 44), "tab:red": (214, 39, 40),
    "tab:purple": (148, 103, 189), "tab:brown": (140, 86, 75),
    "tab:pink": (227, 119, 194), "tab:gray": (127, 127, 127),
    "tab:olive": (188, 189, 34), "tab:cyan": (23, 190, 207),
    "c0": (31, 119, 180), "c1": (255, 127, 14), "c2": (44, 160, 44),
    "c3": (214, 39, 40), "c4": (148, 103, 189), "c5": (140, 86, 75),
    "c6": (227, 119, 194), "c7": (127, 127, 127), "c8": (188, 189, 34),
    "c9": (23, 190, 207),
}


def parse_color(c):
    if c is None:
        return None
    if isinstance(c, (list, tuple)) and len(c) >= 3:
        try:
            return tuple(int(round(float(x))) for x in c[:3])
        except Exception:
            return None
    s = str(c).strip().lower()
    if s in NAMED_COLORS:
        return NAMED_COLORS[s]
    s = s.lstrip("#")
    if re.fullmatch(r"[0-9a-f]{3}", s):
        return tuple(int(ch * 2, 16) for ch in s)
    if re.fullmatch(r"[0-9a-f]{6}", s):
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    m = re.match(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)", s)
    if m:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return None


def to_hex(rgb):
    return "#%02x%02x%02x" % tuple(int(x) for x in rgb)


# --------------------------------------------------------------------------
# meta.json 解析（容错多套字段命名）
# --------------------------------------------------------------------------
def to_num(x):
    try:
        return float(x)
    except Exception:
        return None


def first_key(d, *keys):
    if not isinstance(d, dict):
        return None
    for k in keys:
        if k in d and d[k] is not None:
            return d[k]
    return None


def pick(d, *keys):
    """大小写不敏感 + 中英文同义键查找。"""
    if not isinstance(d, dict):
        return None
    low = {str(k).strip().lower(): v for k, v in d.items()}
    for k in keys:
        kk = str(k).strip().lower()
        if kk in low and low[kk] is not None:
            return low[kk]
    return None


def norm_axis_type(v):
    if v is None:
        return "linear"
    s = str(v).strip().lower()
    if any(t in s for t in ("log", "对数", "對數")):
        return "log"
    if any(t in s for t in ("prop", "ratio", "比例", "按框", "box")):
        return "proportional"
    if "线性" in s or "linear" in s or s == "lin":
        return "linear"
    return "linear"


def extract_ticks(obj, axis):
    """返回 [(value, position_or_None), ...]，value 为 float。"""
    if obj is None:
        return []
    out = []
    if isinstance(obj, dict):
        # 支持 {"values":[...], "positions":[...]} / {"labels":[...], "pixels":[...]}
        vals = first_key(obj, "values", "labels", "tick_values", "tick_labels", "value")
        poss = first_key(obj, "positions", "pixels", "tick_positions", "tick_pixels", "position")
        if isinstance(vals, (list, tuple)) and not isinstance(vals, str):
            if isinstance(poss, (list, tuple)) and not isinstance(poss, str) and len(poss) == len(vals):
                for v, p in zip(vals, poss):
                    nv = to_num(v)
                    out.append((nv, to_num(p) if p is not None else None))
            else:
                for v in vals:
                    out.append((to_num(v), None))
            return [t for t in out if t[0] is not None]
        # dict: {value: position} 或 {position: value}
        mapping = first_key(obj, "ticks", "map", "mapping")
        if isinstance(mapping, dict):
            for k, v in mapping.items():
                nk, nv = to_num(k), to_num(v)
                if nk is None and nv is None:
                    continue
                # 值通常比像素小/带负号；像素通常为 0..图宽。粗判：较大者视为位置
                a, b = nk, nv
                if a is not None and b is not None and a > b:
                    a, b = b, a
                out.append((a, b))
            return [t for t in out if t[0] is not None]
        # obj 本身可能就是 {value: position} 映射
        if obj and all(to_num(k) is not None for k in obj.keys()):
            for k, v in obj.items():
                nk, nv = to_num(k), to_num(v)
                a, b = nk, nv
                if b is not None and a > b:
                    a, b = b, a
                out.append((a, b))
            return [t for t in out if t[0] is not None]
        return out
    if isinstance(obj, (list, tuple)):
        for it in obj:
            if isinstance(it, dict):
                v = first_key(it, "value", "label", "text", "v", "val")
                p = first_key(it, "position", "pos", "pixel", "px", "p")
                if p is None:
                    p = first_key(it, "x" if axis == "x" else "y")
                nv = to_num(v)
                out.append((nv, to_num(p) if p is not None else None))
            else:
                out.append((to_num(it), None))
        return [t for t in out if t[0] is not None]
    return out


def extract_axis(meta, axis):
    """axis 为 'x' 或 'y'。返回 {'type','label','ticks','min','max','box'}。"""
    cand = {}
    axes = pick(meta, "axes", "axis")
    if isinstance(axes, dict):
        sub = pick(axes, axis, axis + "_axis", axis + "axis", axis + "-axis")
        if isinstance(sub, dict):
            cand.update(sub)
    nested = pick(meta, axis + "_axis", axis + "axis", axis + "-axis")
    if isinstance(nested, dict):
        cand.update(nested)
    d = pick(meta, axis)
    if isinstance(d, dict):
        cand.update(d)
    # 扁平键：x_label / x_type / x_ticks / x_tick_positions 等
    flat = {}
    prefix = (axis + "_").lower()
    for k, v in meta.items():
        if isinstance(k, str) and k.strip().lower().startswith(prefix):
            flat[k.strip().lower()[len(prefix):]] = v
    if flat:
        cand = {**flat, **cand}

    result = {}
    result["type"] = norm_axis_type(pick(cand, "type", "scale", "axis_type", "scale_type"))
    result["label"] = pick(cand, "label", "name", "title", "text", "axis_label", "unit")
    result["label"] = "" if result["label"] is None else str(result["label"])
    ticks_raw = pick(cand, "ticks", "tick_values", "values", "labels", "刻度", "tick")
    result["ticks"] = extract_ticks(ticks_raw, axis) if ticks_raw is not None else []
    # 值/位置分列时配对
    if result["ticks"] and all(p is None for _, p in result["ticks"]):
        poss = pick(cand, "positions", "pixels", "tick_positions", "tick_pixels", "坐标", "位置")
        if isinstance(poss, (list, tuple)) and not isinstance(poss, str) and len(poss) == len(result["ticks"]):
            result["ticks"] = [(v, to_num(p)) for (v, _), p in zip(result["ticks"], poss)]
    lo = pick(cand, "min", "minimum", "vmin", "lower")
    hi = pick(cand, "max", "maximum", "vmax", "upper")
    rng = pick(cand, "range", "limits")
    if lo is None and isinstance(rng, (list, tuple)) and len(rng) >= 2:
        lo, hi = rng[0], rng[1]
    result["min"] = to_num(lo)
    result["max"] = to_num(hi)
    result["box"] = pick(cand, "box", "bbox", "plot_box", "frame", "axis_box")
    return result


def extract_series(meta):
    raw = pick(meta, "series", "data_series", "lines", "curves", "samples", "traces")
    if not isinstance(raw, list):
        raw = [raw] if isinstance(raw, dict) else []
    out = []
    for i, s in enumerate(raw, 1):
        if not isinstance(s, dict):
            continue
        name = pick(s, "name", "label", "title", "series_name", "legend")
        name = "series_%d" % i if name is None else str(name)
        color = pick(s, "color", "colour", "stroke", "line_color", "rgb")
        typ = str(pick(s, "type", "chart_type", "kind", "plot_type", "样式") or "line").lower()
        if any(k in typ for k in ("bar", "column", "竖", "柱", "stick", "棒")):
            typ = "bar"
        else:
            typ = "line"
        out.append({"name": name, "color": parse_color(color), "type": typ})
    # 若无系列，退回图例颜色未知 → 空
    return out


def extract_plot_box(meta):
    box = pick(meta, "plot_box", "axis_box", "box", "bbox", "frame", "axes_bbox")
    if isinstance(box, dict):
        vals = [to_num(pick(box, k)) for k in ("x0", "y0", "x1", "y1")]
        if all(v is not None for v in vals):
            return [int(vals[0]), int(vals[1]), int(vals[2]), int(vals[3])]
    if isinstance(box, (list, tuple)) and len(box) >= 4:
        vals = [to_num(x) for x in box[:4]]
        if all(v is not None for v in vals):
            return [int(v) for v in vals]
    return None


def normalize_meta(meta):
    if not isinstance(meta, dict):
        raise ValueError("meta.json 顶层必须是对象")
    x_axis = extract_axis(meta, "x")
    y_axis = extract_axis(meta, "y")
    series = extract_series(meta)
    tol = to_num(pick(meta, "color_tolerance", "tolerance", "color_threshold"))
    return {
        "x_axis": x_axis,
        "y_axis": y_axis,
        "series": series,
        "color_tolerance": tol if tol is not None else 90.0,
        "plot_box": extract_plot_box(meta),
    }


# --------------------------------------------------------------------------
# 图像与坐标框
# --------------------------------------------------------------------------
def load_image(path):
    im = Image.open(path)
    im = im.convert("RGB")
    return np.asarray(im, dtype=np.uint8)


def _cluster_centers(idx, min_gap=4):
    if len(idx) == 0:
        return []
    groups = []
    s = p = int(idx[0])
    for x in idx[1:]:
        x = int(x)
        if x - p <= min_gap:
            p = x
        else:
            groups.append((s + p) // 2)
            s = p = x
    groups.append((s + p) // 2)
    return groups


def detect_plot_box(img):
    """检测坐标框（黑色边框矩形）。失败返回 None。"""
    gray = img.astype(np.float32).mean(axis=2)
    H, W = gray.shape
    dark = gray < 190
    row_sum = dark.sum(axis=1)
    col_sum = dark.sum(axis=0)
    # 实线（长）行/列
    h_rows = np.where(row_sum > 0.55 * W)[0]
    v_cols = np.where(col_sum > 0.55 * H)[0]
    hg = _cluster_centers(h_rows, min_gap=3)
    vg = _cluster_centers(v_cols, min_gap=3)
    if len(hg) >= 2 and len(vg) >= 2:
        top = min(hg)
        bottom = max(hg)
        left = min(vg)
        right = max(vg)
        if bottom - top > 20 and right - left > 20:
            return [left, top, right, bottom]
    # 退而求其次：取 1%/99% 分位的暗像素包围框
    ys, xs = np.where(dark)
    if len(xs) < 100:
        return None
    lo_x, hi_x = int(np.percentile(xs, 1)), int(np.percentile(xs, 99))
    lo_y, hi_y = int(np.percentile(ys, 1)), int(np.percentile(ys, 99))
    if hi_x - lo_x > 20 and hi_y - lo_y > 20:
        return [lo_x, lo_y, hi_x, hi_y]
    return None


def detect_ticks(gray, box, axis):
    """检测轴刻度像素位置（无 meta 位置时的兜底）。"""
    x0, y0, x1, y1 = box
    dark = gray < 160
    if axis == "x":
        band = dark[max(0, y1 - 5):y1 + 6, x0:x1 + 1]
        if band.size == 0:
            return []
        proj = band.sum(axis=0)
        thr = max(3, 0.35 * band.shape[0])
        cand = np.where(proj >= thr)[0]
        return _cluster_centers(cand + x0, min_gap=3)
    else:
        band = dark[y0:y1 + 1, max(0, x0 - 5):x0 + 6]
        if band.size == 0:
            return []
        proj = band.sum(axis=1)
        thr = max(3, 0.35 * band.shape[1])
        cand = np.where(proj >= thr)[0]
        return _cluster_centers(cand + y0, min_gap=3)


# --------------------------------------------------------------------------
# 像素↔数值 标定
# --------------------------------------------------------------------------
class AxisMap:
    def __init__(self, type_, a, b, lo, hi, tick_values):
        self.type = type_        # 'linear' | 'log' | 'proportional'
        self.a = a               # 数值（或 log10 数值）= a + b * pixel
        self.b = b
        self.lo = lo
        self.hi = hi
        self.tick_values = sorted(set(tick_values))

    def px_to_val(self, p):
        v = self.a + self.b * p
        return (10.0 ** v) if self.type == "log" else v

    def val_to_px(self, v):
        if self.type == "log":
            v = max(v, 1e-300)
            return (math.log10(v) - self.a) / self.b
        return (v - self.a) / self.b


def build_axis_map(axis_cfg, box, gray, is_x):
    """构建标定；返回 AxisMap 或 None。"""
    ticks = axis_cfg["ticks"]
    pairs = [(p, v) for v, p in ticks if v is not None and p is not None]
    vals = sorted([v for v, _ in ticks])

    px_arr = val_arr = None
    if len(pairs) >= 2:
        px_arr = np.array([p for p, v in pairs], dtype=float)
        val_arr = np.array([v for p, v in pairs], dtype=float)
    elif box is not None and axis_cfg.get("min") is not None and axis_cfg.get("max") is not None:
        lo, hi = axis_cfg["min"], axis_cfg["max"]
        if is_x:
            px_arr = np.array([box[0], box[2]], dtype=float)
            val_arr = np.array([lo, hi], dtype=float)
        else:
            # y：图顶像素(y0) 对应大值，图底像素(y3) 对应小值
            px_arr = np.array([box[1], box[3]], dtype=float)
            val_arr = np.array([hi, lo], dtype=float)
    elif vals and box is not None:
        # 用图像刻度检测，再与 meta 值配对
        pos = detect_ticks(gray, box, "x" if is_x else "y")
        if len(pos) >= 2:
            pos = sorted(pos)
            n = min(len(pos), len(vals))
            if n >= 2:
                if is_x:
                    px_arr = np.array(pos[:n], dtype=float)
                    val_arr = np.array(vals[:n], dtype=float)
                else:
                    # 图像 y 坐标向下；大值在顶部
                    px_arr = np.array(pos[:n], dtype=float)
                    val_arr = np.array(list(reversed(vals[-n:])), dtype=float)

    if px_arr is None or len(px_arr) < 2:
        return None

    if axis_cfg["type"] == "log":
        keep = val_arr > 0
        px_arr, val_arr = px_arr[keep], val_arr[keep]
        if len(px_arr) < 2:
            return None
        b, a = np.polyfit(px_arr, np.log10(val_arr), 1)
        lo = min(val_arr)
        hi = max(val_arr)
        tv = [v for v in vals if v > 0]
        return AxisMap("log", a, b, lo, hi, tv)
    b, a = np.polyfit(px_arr, val_arr, 1)
    lo = min(val_arr)
    hi = max(val_arr)
    tv = vals
    typ = "proportional" if axis_cfg["type"] == "proportional" else "linear"
    return AxisMap(typ, a, b, lo, hi, tv)


# --------------------------------------------------------------------------
# 系列分离与数据提取
# --------------------------------------------------------------------------
def _weighted_median(values, weights):
    order = np.argsort(values)
    v = values[order]
    w = weights[order]
    cw = np.cumsum(w)
    cutoff = cw[-1] / 2.0
    i = int(np.searchsorted(cw, cutoff))
    return v[min(i, len(v) - 1)]


def label_components(mask):
    """4 邻接连通域标记。返回 (labels, comps)；comps 含 minx/maxx/miny/maxy/area。"""
    from collections import deque
    H, W = mask.shape
    labels = np.zeros((H, W), dtype=np.int32)
    visited = np.zeros((H, W), dtype=bool)
    comps = []
    ys, xs = np.where(mask)
    lbl = 0
    for sy, sx in zip(ys.tolist(), xs.tolist()):
        if visited[sy, sx]:
            continue
        lbl += 1
        q = deque([(sy, sx)])
        visited[sy, sx] = True
        minx = maxx = sx
        miny = maxy = sy
        area = 0
        while q:
            y, x = q.popleft()
            labels[y, x] = lbl
            area += 1
            if x < minx:
                minx = x
            elif x > maxx:
                maxx = x
            if y < miny:
                miny = y
            elif y > maxy:
                maxy = y
            for ny, nx in ((y - 1, x - 1), (y - 1, x), (y - 1, x + 1), (y, x - 1),
                            (y, x + 1), (y + 1, x - 1), (y + 1, x), (y + 1, x + 1)):
                if 0 <= ny < H and 0 <= nx < W and mask[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    q.append((ny, nx))
        comps.append({"minx": minx, "maxx": maxx, "miny": miny, "maxy": maxy, "area": area})
    return labels, comps


def _moving_median(vals, k):
    vals = np.asarray(vals, dtype=float)
    n = len(vals)
    if n < 3:
        return vals
    out = vals.copy()
    half = k // 2
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        out[i] = np.median(vals[lo:hi])
    return out


def trace_line(dist_img, color, thr, box):
    """连通域 + 逐列加权中位 y；返回 (xs_pixel, ys_pixel)。丢弃图例短线段。"""
    x0, y0, x1, y1 = box
    region = dist_img[y0:y1 + 1, x0:x1 + 1]
    H, W = region.shape
    mask = region < thr
    labels, comps = label_components(mask)
    box_w = x1 - x0 + 1
    box_h = y1 - y0 + 1
    if not comps:
        return [], []
    kept = [i + 1 for i, c in enumerate(comps)
            if c["area"] >= 3 and ((c["maxx"] - c["minx"]) >= 0.10 * box_w
                                   or (c["maxy"] - c["miny"]) >= max(8, 0.05 * box_h))]
    if not kept:
        big = max(comps, key=lambda c: c["area"])
        kept = [comps.index(big) + 1]
    kept_set = set(kept)
    xs, ys = [], []
    for c in range(W):
        col_mask = mask[:, c]
        if not col_mask.any():
            continue
        col_lbl = labels[:, c]
        idx = np.where(col_mask & np.isin(col_lbl, list(kept_set)))[0]
        if idx.size == 0:
            continue
        w = thr - region[idx, c]
        yrel = _weighted_median(idx.astype(float), w.astype(float))
        xs.append(x0 + c)
        ys.append(y0 + float(yrel))
    # 补 1~3 列小缺口（线性插值），保持曲线连续
    xs, ys = _fill_gaps(xs, ys)
    return xs, ys


def _fill_gaps(xs, ys, max_gap=3):
    if len(xs) < 3:
        return xs, ys
    out_x, out_y = [xs[0]], [ys[0]]
    for i in range(1, len(xs)):
        gap = xs[i] - xs[i - 1]
        if 1 < gap <= max_gap:
            for k in range(1, gap):
                f = k / gap
                out_x.append(xs[i - 1] + k)
                out_y.append(ys[i - 1] + (ys[i] - ys[i - 1]) * f)
        out_x.append(xs[i])
        out_y.append(ys[i])
    return out_x, out_y


def trace_bars(dist_img, thr, box):
    """连通域识别竖棒：贴底或足够高的连通块，丢弃图例小块。返回 [(x_center, y_top)]。"""
    x0, y0, x1, y1 = box
    region = dist_img[y0:y1 + 1, x0:x1 + 1]
    H, W = region.shape
    mask = region < thr
    labels, comps = label_components(mask)
    box_h = y1 - y0 + 1
    kept = []
    for c in comps:
        if c["area"] < 10:
            continue
        bottom_near = c["maxy"] >= (H - 1) - 0.20 * box_h
        tall = (c["maxy"] - c["miny"]) >= 0.25 * box_h
        if bottom_near or tall:
            kept.append(c)
    kept.sort(key=lambda c: c["minx"])
    xs = [x0 + (c["minx"] + c["maxx"]) / 2.0 for c in kept]
    ys = [y0 + float(c["miny"]) for c in kept]
    return xs, ys


# --------------------------------------------------------------------------
# CSV
# --------------------------------------------------------------------------
def fmt_num(v):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return ""
    if abs(v) >= 1e6 or abs(v) < 1e-4:
        return "%.6g" % v
    return "%.6f" % v


def write_csv(path, series_data):
    lines = ["series,x,y"]
    for s in series_data:
        for x, y in s["points"]:
            lines.append("%s,%s,%s" % (s["name"], fmt_num(x), fmt_num(y)))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


# --------------------------------------------------------------------------
# SVG 重绘（手写矢量，文字为可编辑 <text>）
# --------------------------------------------------------------------------
def xml_escape(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def nice_ticks(lo, hi, is_log, n=6):
    if is_log:
        if lo <= 0:
            lo = 1e-3
        a, b = math.floor(math.log10(lo)), math.ceil(math.log10(hi))
        out = []
        for e in range(a, b + 1):
            for m in (1, 2, 5):
                v = m * (10 ** e)
                if lo <= v <= hi * (1 + 1e-9):
                    out.append(v)
        return out if out else [lo, hi]
    span = hi - lo
    if span == 0:
        return [lo]
    step = 10 ** math.floor(math.log10(span / max(1, n - 1)))
    for m in (1, 2, 2.5, 5, 10):
        if span / (m * step) <= n:
            step = m * step
            break
    start = math.ceil(lo / step) * step
    out = []
    v = start
    while v <= hi + step * 1e-6:
        out.append(v)
        v += step
    return out


def fmt_tick(v):
    if v == 0:
        return "0"
    av = abs(v)
    if av >= 1e5 or av < 1e-3:
        return "%.6g" % v
    if abs(v - round(v)) < 1e-9:
        return "%d" % int(round(v))
    return ("%.6g" % v).rstrip("0").rstrip(".")


def render_svg(meta, series_data, xmap, ymap, out_path):
    PL = 64.0     # 左留白（y 轴名/刻度）
    PR = 24.0
    PT = 30.0     # 顶留白（图例）
    PB = 52.0     # 底留白（x 轴名/刻度）
    PW, PH = 560.0, 380.0
    W = PL + PW + PR
    H = PT + PH + PB
    # 数据值 → svg 坐标（用标定的逆映射，linear/log/proportional 通用）
    def sx(v):
        p_left = xmap.val_to_px(xmap.lo)
        p_right = xmap.val_to_px(xmap.hi)
        p = xmap.val_to_px(v)
        f = (p - p_left) / (p_right - p_left) if p_right != p_left else 0.0
        return PL + f * PW

    def sy(v):
        p_top = ymap.val_to_px(ymap.hi)
        p_bot = ymap.val_to_px(ymap.lo)
        p = ymap.val_to_px(v)
        f = (p - p_top) / (p_bot - p_top) if p_bot != p_top else 0.0
        return PT + f * PH

    parts = []
    parts.append('<?xml version="1.0" encoding="UTF-8"?>')
    parts.append('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
                 'viewBox="0 0 %d %d" font-family="Arial, sans-serif">' % (W, H, W, H))
    parts.append('<rect x="0" y="0" width="%d" height="%d" fill="white"/>' % (W, H))

    # 坐标框
    parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" '
                 'stroke="#000000" stroke-width="1"/>' % (PL, PT, PW, PH))

    # 刻度 + 刻度文字
    xt = xmap.tick_values if xmap.tick_values else nice_ticks(xmap.lo, xmap.hi, False)
    yt = ymap.tick_values if ymap.tick_values else nice_ticks(ymap.lo, ymap.hi, ymap.type == "log")
    for v in xt:
        px = sx(v)
        if PL - 0.5 <= px <= PL + PW + 0.5:
            parts.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#000000" '
                         'stroke-width="1"/>' % (px, PT + PH, px, PT + PH + 4))
            parts.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="middle" '
                         'fill="#000000">%s</text>' % (px, PT + PH + 18, xml_escape(fmt_tick(v))))
    for v in yt:
        py = sy(v)
        if PT - 0.5 <= py <= PT + PH + 0.5:
            parts.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#000000" '
                         'stroke-width="1"/>' % (PL, py, PL - 4, py))
            parts.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="end" '
                         'fill="#000000">%s</text>' % (PL - 7, py + 4, xml_escape(fmt_tick(v))))

    # 轴名
    xlabel = meta["x_axis"].get("label") or "x"
    ylabel = meta["y_axis"].get("label") or "y"
    parts.append('<text x="%.1f" y="%.1f" font-size="12" text-anchor="middle" '
                 'fill="#000000">%s</text>' % (PL + PW / 2, H - 8, xml_escape(xlabel)))
    parts.append('<text x="%.1f" y="%.1f" font-size="12" text-anchor="middle" fill="#000000" '
                 'transform="rotate(-90 %.1f %.1f)">%s</text>'
                 % (16, PT + PH / 2, 16, PT + PH / 2, xml_escape(ylabel)))

    # 数据图元（真实矢量）
    for i, s in enumerate(series_data, 1):
        col = to_hex(s["color"]) if s["color"] else "#1f77b4"
        if s["type"] == "bar":
            for x, y in s["points"]:
                bx = sx(x)
                by = sy(y)
                b0 = sy(ymap.lo)
                parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" '
                             'stroke="none" gid="bar-%d"/>'
                             % (bx - 3, by, 6, max(0.0, b0 - by), col, i))
        else:
            d = ""
            pts = s["points"]
            if pts:
                px0, py0 = sx(pts[0][0]), sy(pts[0][1])
                d = "M %.2f %.2f" % (px0, py0)
                for x, y in pts[1:]:
                    d += " L %.2f %.2f" % (sx(x), sy(y))
            parts.append('<path d="%s" fill="none" stroke="%s" stroke-width="1.6" '
                         'stroke-linejoin="round" stroke-linecap="round" gid="curve-%d"/>'
                         % (d, col, i))

    # 图例
    lx = PL + 12
    ly = PT + 12
    for i, s in enumerate(series_data, 1):
        col = to_hex(s["color"]) if s["color"] else "#1f77b4"
        parts.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
                     'stroke-width="2"/>' % (lx, ly + i * 16, lx + 16, ly + i * 16, col))
        parts.append('<text x="%.1f" y="%.1f" font-size="11" fill="#000000">%s</text>'
                     % (lx + 20, ly + i * 16 + 4, xml_escape(s["name"])))
    parts.append('</svg>')

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(parts) + "\n")


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def main(argv):
    if len(argv) != 4:
        sys.stderr.write("usage: digitize.py <图片> <meta.json> <输出目录>\n")
        return 1
    img_path, meta_path, out_dir = argv[1], argv[2], argv[3]
    os.makedirs(out_dir, exist_ok=True)

    with open(meta_path, "r", encoding="utf-8") as f:
        meta_raw = json.load(f)
    meta = normalize_meta(meta_raw)

    img = load_image(img_path)
    H, W = img.shape[:2]
    gray = img.astype(np.float32).mean(axis=2)

    box = meta["plot_box"]
    if box is None:
        box = detect_plot_box(img)
    if box is not None:
        box = [max(0, box[0]), max(0, box[1]), min(W - 1, box[2]), min(H - 1, box[3])]

    warnings = []
    xmap = build_axis_map(meta["x_axis"], box, gray, True)
    ymap = build_axis_map(meta["y_axis"], box, gray, False)
    if xmap is None or ymap is None:
        warnings.append("轴标定失败：meta 未给出足够刻度/范围，且无法从图像检测")
        # 尝试兜底：数据范围取图像框，标定为 0..1（仅保证不崩溃）
        if box is None:
            box = [int(W * 0.05), int(H * 0.05), int(W * 0.95), int(H * 0.95)]
        if xmap is None:
            xmap = AxisMap("linear", 0.0, 1.0, box[0], box[2], [])
        if ymap is None:
            ymap = AxisMap("linear", 0.0, 1.0, box[1], box[3], [])

    tol = meta["color_tolerance"]
    series_data = []
    for s in meta["series"]:
        if s["color"] is None:
            warnings.append("系列 '%s' 颜色无法解析，已跳过" % s["name"])
            continue
        color = np.array(s["color"], dtype=np.float32)
        dist = np.sqrt(((img.astype(np.float32) - color) ** 2).sum(axis=2))
        if box is not None:
            if s["type"] == "bar":
                xs, ys = trace_bars(dist, tol, box)
            else:
                xs, ys = trace_line(dist, color, tol, box)
        else:
            xs, ys = trace_line(dist, color, tol, [0, 0, W - 1, H - 1])
        if len(xs) < 2:
            warnings.append("系列 '%s' 未在图中识别到足够像素" % s["name"])
            continue
        # 像素 → 数值
        xv = [xmap.px_to_val(p) for p in xs]
        yv = [ymap.px_to_val(p) for p in ys]
        # 排序、轻平滑、降采样
        order = np.argsort(xv)
        xv = np.array(xv)[order]
        yv = np.array(yv)[order]
        if s["type"] == "line":
            yv = _moving_median(yv, 5)
        n = len(xv)
        max_pts = 2000
        if n > max_pts:
            keep = np.linspace(0, n - 1, max_pts).astype(int)
            xv, yv = xv[keep], yv[keep]
        pts = list(zip((float(x) for x in xv), (float(y) for y in yv)))
        series_data.append({"name": s["name"], "color": s["color"], "type": s["type"], "points": pts})

    if not series_data:
        warnings.append("未识别到任何系列数据")

    write_csv(os.path.join(out_dir, "data.csv"), series_data)
    render_svg(meta, series_data, xmap, ymap, os.path.join(out_dir, "figure.svg"))

    summary = {
        "data_csv": "data.csv",
        "figure_svg": "figure.svg",
        "n_series": len(series_data),
        "series": [{"name": s["name"], "type": s["type"], "color": to_hex(s["color"]),
                    "n_points": len(s["points"])} for s in series_data],
        "x_axis": {"type": xmap.type, "range": [xmap.lo, xmap.hi]},
        "y_axis": {"type": ymap.type, "range": [ymap.lo, ymap.hi]},
        "warnings": warnings,
    }
    print(json.dumps(summary, ensure_ascii=False))
    sys.stderr.write("OK data.csv + figure.svg (series=%d)\n" % len(series_data))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except SystemExit:
        raise
    except (FileNotFoundError, OSError) as exc:
        sys.stderr.write("ERROR: 文件不可读：%s\n" % exc)
        sys.exit(2)
    except json.JSONDecodeError as exc:
        sys.stderr.write("ERROR: meta.json 解析失败：%s\n" % exc)
        sys.exit(2)
    except Exception as exc:  # 失败写 stderr，不崩溃
        traceback.print_exc()
        sys.stderr.write("FAILED: %r\n" % exc)
        sys.exit(1)
