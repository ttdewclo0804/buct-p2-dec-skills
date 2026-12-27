#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""XRD 双面板图稿自查与修复脚本。

用法:
    python -X utf8 fix_figure.py <图稿包目录> <输出目录>

输出（写入 <输出目录>）:
    figure.svg   修复后的矢量图（无改动时与输入一致）
    figure.png   从修复后 figure.svg 以 >=300 dpi 重新导出的位图
    issues.json  逐项 element/problem/fix 报告

约定:
    - data.json 是唯一依据；只改出错元素，曲线 path/points 与正确内容原样保留。
    - 依赖 Python 标准库 + lxml + Pillow（均可缺失时降级运行）。
"""
import sys
import os
import re
import json
import subprocess
import shutil

try:
    from lxml import etree as ET
except Exception:  # pragma: no cover
    ET = None
try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None

SVG_NS = "{http://www.w3.org/2000/svg}"
SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")

NAMED_COLORS = {
    "black": "#000000", "white": "#ffffff", "red": "#ff0000", "green": "#008000",
    "blue": "#0000ff", "orange": "#ffa500", "purple": "#800080", "gray": "#808080",
    "grey": "#808080", "cyan": "#00ffff", "magenta": "#ff00ff", "yellow": "#ffff00",
    "brown": "#a52a2a", "navy": "#000080", "olive": "#808000", "teal": "#008080",
}


def local_name(tag):
    return str(tag).rsplit("}", 1)[-1]


def norm_text(s):
    return "" if s is None else s.translate(SUBSCRIPTS).strip()


def norm_color(c):
    if c is None:
        return None
    c = c.strip().lower()
    if c in NAMED_COLORS:
        return NAMED_COLORS[c]
    m = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", c)
    if m:
        return "#%02x%02x%02x" % (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if c.startswith("#") and len(c) == 4:
        return "#" + c[1] * 2 + c[2] * 2 + c[3] * 2
    return c


def parse_float(s):
    if s is None:
        return None
    m = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", str(s))
    return float(m.group(0)) if m else None


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def find_id(root, idv):
    for el in root.iter():
        if el.get("id") == idv:
            return el
    return None


def inner(el, *names):
    """第一个本地名属于 names 的后代元素。"""
    if el is None:
        return None
    for d in el.iter():
        if local_name(d.tag) in names:
            return d
    return None


def text_of(g):
    t = inner(g, "text")
    if t is None:
        return None
    return "".join(t.itertext()).strip()


def get_color(g, kind):
    if g is None:
        return None
    el = inner(g, "path", "polyline", "line", "rect", "text", "tspan")
    if el is None:
        el = g
    v = el.get(kind)
    if v and v.strip():
        return norm_color(v.strip())
    st = el.get("style")
    if st:
        for part in st.split(";"):
            if ":" in part:
                k, val = part.split(":", 1)
                if k.strip() == kind and val.strip():
                    return norm_color(val.strip())
    return None


def set_color(g, color, kind):
    if g is None:
        return
    el = inner(g, "path", "polyline", "line", "rect", "text", "tspan")
    if el is None:
        el = g
    el.set(kind, color)
    st = el.get("style")
    if st:
        parts = []
        for part in st.split(";"):
            if ":" in part:
                k, val = part.split(":", 1)
                parts.append((k.strip() + ": " + color) if k.strip() == kind else part)
        el.set("style", ";".join(parts))


def append_formula(parent, s):
    """把化学式中的计量数（字母后的数字串，含小数）写成下标 tspan。"""
    matches = list(re.finditer(r"(?<=[A-Za-z])\d+(?:\.\d+)?", s))
    if not matches:
        parent.text = s
        return
    first = matches[0]
    if first.start() > 0:
        parent.text = s[:first.start()]
    for idx, m in enumerate(matches):
        sub = ET.SubElement(parent, SVG_NS + "tspan")
        sub.set("baseline-shift", "sub")
        sub.text = m.group(0)
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(s)
        if m.end() < end:
            sub.tail = s[m.end():end]


def set_text(g, s, subscript=False):
    t = inner(g, "text")
    if t is None:
        t = g
    for c in list(t):
        t.remove(c)
    t.text = None
    if subscript:
        append_formula(t, s)
    else:
        t.text = s


def collect_ticks(root, panel):
    ticks = []
    for el in root.iter():
        idv = el.get("id")
        if not idv or not re.fullmatch(rf"xtick-{panel}\d+", idv):
            continue
        t = inner(el, "text")
        label = "".join(t.itertext()).strip() if t is not None else None
        x = parse_float(t.get("x")) if t is not None else None
        if x is not None:
            ticks.append({"id": idv, "label": label, "x": x, "g": el})
    return ticks


def lin_fit(xs, ys):
    n = len(xs)
    if n < 2:
        return None
    xm = sum(xs) / n
    ym = sum(ys) / n
    sxx = sum((x - xm) ** 2 for x in xs)
    if sxx == 0:
        return None
    b = sum((x - xm) * (y - ym) for x, y in zip(xs, ys)) / sxx
    return (ym - b * xm, b)


def panel_map(root, panel):
    """由 xtick 标签与位置建立 2θ -> x 的线性映射；不可靠返回 None。"""
    ticks = sorted(collect_ticks(root, panel), key=lambda t: t["x"])
    pts = [(t["x"], parse_float(t["label"])) for t in ticks]
    pts = [(x, y) for x, y in pts if y is not None]
    if len(pts) < 2:
        return None
    ab = lin_fit([p[0] for p in pts], [p[1] for p in pts])
    if ab is None:
        return None
    a, b = ab
    if b == 0:
        return None
    return lambda tt: (tt - a) / b


def fmt_tick(v, x_range):
    prec = 0 if (x_range[1] - x_range[0]) >= 10 else 1
    r = round(v, prec)
    if prec == 0:
        return "%d" % int(r)
    return ("%." + str(prec) + "f") % r


def fix_ticks(root, data, issues):
    for panel in ("a", "b"):
        rng = data.get("panels", {}).get(panel, {}).get("x_range")
        if not rng or len(rng) != 2:
            continue
        ticks = sorted(collect_ticks(root, panel), key=lambda t: t["x"])
        pts = [(t["x"], parse_float(t["label"])) for t in ticks]
        pts = [(x, y) for x, y in pts if y is not None]
        if len(pts) < 3:
            continue
        step = (max(y for _, y in pts) - min(y for _, y in pts)) / (len(pts) - 1)
        tol = max(0.4, 0.6 * abs(step)) if step else 0.4
        working = list(pts)
        min_keep = max(3, len(pts) // 2 + 1)
        while len(working) > min_keep:
            ab = lin_fit([p[0] for p in working], [p[1] for p in working])
            if ab is None:
                break
            a, b = ab
            resid = [(abs(y - (a + b * x)), x, y) for x, y in working]
            worst = max(resid)
            if worst[0] <= tol:
                break
            working = [(x, y) for r, x, y in resid if not (x == worst[1] and y == worst[2])]
        ab = lin_fit([p[0] for p in working], [p[1] for p in working])
        if ab is None:
            continue
        a, b = ab
        for t, (x, y) in zip(ticks, pts):
            expected = a + b * x
            if abs(y - expected) > tol:
                new = fmt_tick(expected, rng)
                if new != norm_text(t["label"]):
                    set_text(t["g"], new)
                    issues.append({
                        "element": t["id"],
                        "problem": "横轴刻度与 x_range 不一致",
                        "fix": "修正为 " + new,
                    })


def stick_x(el):
    x1 = parse_float(el.get("x1")) if el.get("x1") is not None else None
    if x1 is None and local_name(el.tag) == "rect":
        x0 = parse_float(el.get("x"))
        w = parse_float(el.get("width"))
        if x0 is not None and w is not None:
            return x0 + w / 2.0
    return x1 if x1 is not None else parse_float(el.get("x2"))


def fix_sticks(root, data, issues):
    for i, sample in enumerate(data.get("samples", []), 1):
        card = sample.get("card")
        if not card:
            continue
        try:
            ctt = sorted(float(v) for v in card.get("two_theta", []))
        except Exception:
            continue
        if not ctt:
            continue
        g = find_id(root, "sticks-%d" % i)
        if g is None:
            continue
        lines = [d for d in g.iter() if local_name(d.tag) in ("line", "rect")]
        xs = sorted(v for v in (stick_x(d) for d in lines) if v is not None)
        if len(xs) != len(ctt):
            issues.append({
                "element": "sticks-%d" % i,
                "problem": "卡片竖线数量与 card.two_theta 不符",
                "fix": "按 card.two_theta 校正竖线",
            })
            continue
        chosen = None
        for panel in ("b", "a"):
            mp = panel_map(root, panel)
            if mp is None:
                continue
            expected = sorted(mp(t) for t in ctt)
            span = (max(expected) - min(expected)) or 1.0
            tol = max(2.0, 0.05 * span)
            if all(abs(a - e) <= tol for a, e in zip(xs, expected)):
                chosen = (panel, expected)
                break
            if chosen is None:
                chosen = (panel, expected)
        if chosen is None:
            continue
        panel, expected = chosen
        span = (max(expected) - min(expected)) or 1.0
        tol = max(2.0, 0.05 * span)
        if all(abs(a - e) <= tol for a, e in zip(xs, expected)):
            continue
        for d, ex in zip(sorted(lines, key=stick_x), expected):
            if local_name(d.tag) == "rect":
                w = parse_float(d.get("width")) or 0.0
                d.set("x", "%.3f" % (ex - w / 2.0))
            else:
                d.set("x1", "%.3f" % ex)
                d.set("x2", "%.3f" % ex)
        issues.append({
            "element": "sticks-%d" % i,
            "problem": "卡片竖线坐标与 card.two_theta 不对应",
            "fix": "按 card.two_theta 校正竖线坐标",
        })


def fix_text_and_color(root, data, issues):
    for i, sample in enumerate(data.get("samples", []), 1):
        name = str(sample.get("name", ""))
        for key, target, sub, desc in (
            ("name-%d" % i, name, True, "样品名"),
            ("legend-%d" % i, name, True, "图例文字"),
        ):
            g = find_id(root, key)
            if g is not None:
                txt = text_of(g)
                if txt is not None and norm_text(txt) != norm_text(target):
                    set_text(g, target, subscript=sub)
                    issues.append({
                        "element": key,
                        "problem": "%s与 data.json 不一致" % desc,
                        "fix": "修正为 " + target,
                    })
        card = sample.get("card")
        if card:
            cname = str(card.get("name", ""))
            g = find_id(root, "card-%d" % i)
            if g is not None:
                txt = text_of(g)
                if txt is not None and norm_text(txt) != norm_text(cname):
                    set_text(g, cname, subscript=True)
                    issues.append({
                        "element": "card-%d" % i,
                        "problem": "卡片名称与 data.json 不一致",
                        "fix": "修正为 " + cname,
                    })
        for j, p in enumerate(sample.get("peaks", []), 1):
            target = "%.1f" % float(p)
            g = find_id(root, "plabel-%d-%d" % (i, j))
            if g is not None:
                txt = text_of(g)
                if txt is not None and norm_text(txt) != target:
                    set_text(g, target, subscript=False)
                    issues.append({
                        "element": "plabel-%d-%d" % (i, j),
                        "problem": "峰位标注与 data.json peaks 不一致",
                        "fix": "修正为 " + target,
                    })


def fix_colors(root, data, issues):
    for i, sample in enumerate(data.get("samples", []), 1):
        base = get_color(find_id(root, "curve-a%d" % i), "stroke")
        if base is None:
            continue
        for key, kind in (
            ("curve-b%d" % i, "stroke"),
            ("name-%d" % i, "fill"),
            ("card-%d" % i, "fill"),
            ("legend-%d" % i, "fill"),
            ("leghandle-%d" % i, "stroke"),
            ("sticks-%d" % i, "stroke"),
        ):
            g = find_id(root, key)
            if g is None:
                continue
            c = get_color(g, kind)
            if c is not None and c != base:
                set_color(g, base, kind)
                issues.append({
                    "element": key,
                    "problem": "颜色与同一样品曲线不一致",
                    "fix": "改为曲线颜色",
                })


def export_png(svg_in, png_out, width_cm, pkg_dir, issues):
    dpi = 300
    svg2png = os.path.join(pkg_dir, "tools", "svg2png.py")
    ok = False
    if os.path.isfile(svg2png):
        try:
            r = subprocess.run(
                [sys.executable, "-X", "utf8", svg2png, svg_in, png_out, str(dpi)],
                cwd=pkg_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=100)
            ok = r.returncode == 0 and os.path.isfile(png_out) and os.path.getsize(png_out) > 0
        except Exception:
            ok = False
    if not ok:
        try:
            import cairosvg
            cairosvg.svg2png(url=svg_in, write_to=png_out, dpi=dpi)
            ok = os.path.isfile(png_out) and os.path.getsize(png_out) > 0
        except Exception:
            ok = False
    if not ok:
        try:
            import fitz
            doc = fitz.open(svg_in)
            pix = doc[0].get_pixmap(matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0), alpha=False)
            pix.save(png_out)
            doc.close()
            ok = os.path.isfile(png_out) and os.path.getsize(png_out) > 0
        except Exception:
            ok = False
    if ok and Image is not None:
        try:
            im = Image.open(png_out)
            exp_w = max(1, int(round(width_cm / 2.54 * dpi)))
            w, h = im.size
            if w != exp_w:
                im = im.resize((exp_w, max(1, int(round(h * exp_w / w)))), Image.LANCZOS)
            im.save(png_out, format="PNG", dpi=(dpi, dpi))
        except Exception:
            pass
    if not ok:
        issues.append({
            "element": "figure.png",
            "problem": "无法从修复后 figure.svg 导出 PNG",
            "fix": "重试以 300 dpi 从修复后 figure.svg 导出",
        })
    return ok


def main():
    if len(sys.argv) < 3:
        sys.stderr.write("usage: fix_figure.py <图稿包目录> <输出目录>\n")
        return 1
    pkg_dir, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    issues = []
    data = None
    data_path = os.path.join(pkg_dir, "data.json")
    svg_path = os.path.join(pkg_dir, "figure.svg")
    try:
        data = load_json(data_path)
    except Exception as e:
        issues.append({"element": "data.json", "problem": "缺失或解析失败", "fix": str(e)})
    if ET is not None and os.path.isfile(svg_path) and data is not None:
        try:
            raw = open(svg_path, "rb").read()
            parser = ET.XMLParser(remove_blank_text=False)
            root = ET.fromstring(raw, parser)
            fix_text_and_color(root, data, issues)
            fix_colors(root, data, issues)
            fix_ticks(root, data, issues)
            fix_sticks(root, data, issues)
            if issues:
                out_svg = os.path.join(out_dir, "figure.svg")
                tree = ET.ElementTree(root)
                tree.write(out_svg, encoding="utf-8", xml_declaration=raw.lstrip().startswith(b"<?xml"),
                           pretty_print=False)
            else:
                shutil.copyfile(svg_path, os.path.join(out_dir, "figure.svg"))
        except Exception as e:
            issues.append({"element": "figure.svg", "problem": "SVG 解析失败", "fix": str(e)})
            shutil.copyfile(svg_path, os.path.join(out_dir, "figure.svg"))
    else:
        if os.path.isfile(svg_path):
            shutil.copyfile(svg_path, os.path.join(out_dir, "figure.svg"))

    width_cm = 8.3
    if data is not None:
        width_cm = float(data.get("width_cm", 8.3))
    export_png(os.path.join(out_dir, "figure.svg"), os.path.join(out_dir, "figure.png"),
               width_cm, pkg_dir, issues)

    # 去重（同元素只留一条，问题与修复合并）
    seen = []
    keys = set()
    for it in issues:
        k = (it.get("element"), it.get("problem"))
        if k not in keys:
            keys.add(k)
            seen.append(it)
    with open(os.path.join(out_dir, "issues.json"), "w", encoding="utf-8") as f:
        json.dump(seen, f, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
