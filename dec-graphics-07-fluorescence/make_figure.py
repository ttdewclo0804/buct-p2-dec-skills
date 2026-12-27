#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_figure.py <input_dir> <output_dir>

荧光显微组图与比例尺（challenge-b4718418）。
读取 figure.json + 多页 16 位灰度 TIFF（元数据：内嵌 OME-XML 或同名 JSON），
输出 figure.svg（文字可编辑）/ figure.pdf / figure.png(300 dpi) / figure_info.json。
仅依赖 matplotlib / numpy / PIL（无 tifffile、无 scikit-image）。
"""
import os
import sys
import json
import math
import traceback
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import matplotlib.patheffects as pe

plt.rcParams["svg.fonttype"] = "none"


# ---------- 元数据解析 ----------

def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _to_um(value, unit):
    v = float(value)
    u = (unit or "µm").strip().lower()
    for ch in ("µ", "μ"):
        u = u.replace(ch, "u")
    return v / 1000.0 if u == "nm" else v  # 其余(um/micron/未知)按 µm


def _parse_ome(xml_text):
    root = ET.fromstring(xml_text)
    pixels = None
    for el in root.iter():
        if _local(el.tag) == "Pixels":
            pixels = el
            break
    if pixels is None:
        raise ValueError("no <Pixels> in OME-XML")
    px = pixels.get("PhysicalSizeX", pixels.get("PhysicalSizeY"))
    if px is None:
        raise ValueError("no PhysicalSizeX in OME-XML")
    pixel_um = _to_um(px, pixels.get("PhysicalSizeXUnit") or "µm")
    bit_depth = int(float(pixels.get("SignificantBits") or 16))
    channels, tiffdata = [], []
    for el in list(pixels):
        ln = _local(el.tag)
        if ln == "Channel":
            wl = el.get("EmissionWavelength")
            channels.append({"name": el.get("Name") or "",
                             "wl": float(wl) if wl else 0.0})
        elif ln == "TiffData":
            ifd, fc = el.get("IFD"), el.get("FirstC")
            if ifd is not None and fc is not None:
                fz = int(float(el.get("FirstZ") or 0))
                ft = int(float(el.get("FirstT") or 0))
                tiffdata.append((int(ifd), int(fc), fz, ft))
    best = {}
    for ifd, fc, fz, ft in tiffdata:  # 每通道取 (Z,T) 最小平面
        cur = best.get(fc)
        if cur is None or (fz, ft) < (cur[1], cur[2]):
            best[fc] = (ifd, fz, ft)
    return {"pixel_um": pixel_um, "bit_depth": bit_depth, "channels": channels,
            "page_of_ch": {fc: v[0] for fc, v in best.items()}}


def _lc(d):
    return {str(k).lower(): v for k, v in d.items()} if isinstance(d, dict) else d


def _parse_json_meta(obj):
    d = _lc(obj)
    px = d.get("physicalsizex")
    if px is None:
        raise ValueError("no PhysicalSizeX in JSON metadata")
    pixel_um = _to_um(px, d.get("physicalsizexunit") or "µm")
    bit_depth = int(float(d.get("significantbits") or 16))
    channels = []
    for c in (d.get("channels") or []):
        c = _lc(c)
        wl = c.get("emissionwavelength")
        channels.append({"name": c.get("name") or "",
                         "wl": float(wl) if wl else 0.0})
    return {"pixel_um": pixel_um, "bit_depth": bit_depth, "channels": channels,
            "page_of_ch": {}}


def _get_desc(img):
    try:
        tag = img.tag_v2.get(270)  # ImageDescription
    except Exception:
        return None
    if isinstance(tag, tuple):
        tag = tag[0] if tag else None
    if isinstance(tag, (bytes, bytearray)):
        tag = tag.decode("utf-8", "ignore")
    return tag


def load_sample(in_dir, s):
    name = s.get("name") or os.path.splitext(s["file"])[0]
    tif_path = os.path.join(in_dir, s["file"])
    if not os.path.exists(tif_path):
        raise FileNotFoundError(tif_path)
    img = Image.open(tif_path)
    n = int(getattr(img, "n_frames", 1) or 1)
    frames = []
    for i in range(n):
        img.seek(i)
        frames.append(np.asarray(img).astype(np.float64))
    img.seek(0)
    desc = _get_desc(img)
    img.close()
    meta = None
    if desc:
        a, b = desc.find("<"), desc.rfind(">")
        xml_cand = desc[a:b + 1] if (a >= 0 and b > a) else desc
        if "OME" in xml_cand:
            try:
                meta = _parse_ome(xml_cand)
            except Exception:
                meta = None
    if meta is None:  # 普通 TIFF + 同名 JSON
        base = os.path.splitext(tif_path)[0]
        if base.lower().endswith(".ome"):
            base = base[:-4]
        jp = base + ".json"
        if not os.path.exists(jp):
            raise FileNotFoundError("no metadata for %s (tried %s)" % (tif_path, jp))
        with open(jp, "r", encoding="utf-8-sig") as f:
            meta = _parse_json_meta(json.load(f))
    ch_arrays = {}
    page_of_ch = meta["page_of_ch"]
    if page_of_ch:
        for fc, ifd in page_of_ch.items():
            if fc < len(meta["channels"]) and ifd < len(frames):
                ch_arrays[fc] = frames[ifd]
    else:
        for i in range(min(len(meta["channels"]), len(frames))):
            ch_arrays[i] = frames[i]
    return {"name": name, "pixel_um": meta["pixel_um"], "bit_depth": meta["bit_depth"],
            "channels": meta["channels"], "ch_arrays": ch_arrays}


# ---------- 显示范围 / 伪彩 / 比例尺 ----------

def compute_lut(per_sample, global_names):
    lut = {}
    for n in global_names:
        stacks = [s["by_name"][n].ravel() for s in per_sample if s["by_name"].get(n) is not None]
        if not stacks:
            lut[n] = (0.0, 1.0)
            continue
        allv = np.concatenate(stacks)
        p99 = float(np.percentile(allv, 99, method="higher"))  # 任意分位法都 ≤ 该值
        dmax = max(1.0, p99)
        lut[n] = (0.0, dmax)  # 0 ≤ 中位数恒成立
    return lut


def _channel_color(wl):
    if wl < 490:
        return (0.0, 0.0, 1.0)      # 蓝
    if wl < 560:
        return (0.0, 1.0, 0.0)      # 绿
    if wl < 640:
        return (1.0, 0.0, 1.0)      # 品红
    return (1.0, 1.0, 1.0)          # 灰白


def make_merge(arrays, names, name_wl, lut):
    h, w = arrays[0].shape
    rgb = np.zeros((h, w, 3), dtype=np.float64)
    for a, n in zip(arrays, names):
        dmin, dmax = lut[n]
        comp = np.clip((a - dmin) / (dmax - dmin), 0.0, 1.0) if dmax > dmin else np.zeros_like(a)
        c = _channel_color(name_wl[n])
        for k in range(3):
            rgb[..., k] += comp * c[k]
    rgb = np.clip(rgb, 0.0, 1.0)
    return (rgb * 255.0 + 0.5).astype(np.uint8)


def choose_scalebar(width_um):
    if width_um <= 0:
        return 1.0
    target = 0.2 * width_um
    cands = [m * (10.0 ** n) for n in range(-6, 10) for m in (1, 2, 5)
             if 0.08 <= (m * (10.0 ** n)) / width_um <= 0.40]
    if cands:
        return min(cands, key=lambda v: abs(v - target))
    exp = math.floor(math.log10(target))
    return min([m * (10.0 ** n) for n in range(exp - 2, exp + 3) for m in (1, 2, 5)],
               key=lambda v: abs(v - target))


def format_scale(bar_um):
    if bar_um >= 1.0:
        return "%g µm" % bar_um
    return "%g nm" % (bar_um * 1000.0)


# ---------- 主流程 ----------

def main(in_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(in_dir, "figure.json"), "r", encoding="utf-8-sig") as f:
        fig_cfg = json.load(f)
    width_cm = float(fig_cfg["width_cm"])
    samples = fig_cfg["samples"]
    per_sample = [load_sample(in_dir, s) for s in samples]

    name_wl = {}
    for s in per_sample:
        for ch in s["channels"]:
            name_wl.setdefault(ch["name"], ch["wl"])
    global_names = sorted(name_wl, key=lambda n: name_wl[n])
    n_ch = len(global_names)
    if n_ch == 0:
        raise ValueError("no channels found")
    for s in per_sample:
        s["by_name"] = {s["channels"][i]["name"]: s["ch_arrays"].get(i)
                        for i in range(len(s["channels"]))}
        s["arrays"] = [s["by_name"][n] for n in global_names]
        if any(a is None for a in s["arrays"]):
            raise ValueError("sample %s missing a channel" % s["name"])

    lut = compute_lut(per_sample, global_names)
    merges = [make_merge(s["arrays"], global_names, name_wl, lut) if n_ch >= 2 else None
              for s in per_sample]

    n_samples = len(samples)
    ncols = n_ch + (1 if n_ch >= 2 else 0)
    W_in = width_cm / 2.54
    left, right, top, bottom = 0.75, 0.12, 0.28, 0.12
    hgap, vgap = 0.10, 0.18
    w_ax = (W_in - left - right - (ncols - 1) * hgap) / ncols

    heights = []
    for s in per_sample:
        hs = [w_ax * a.shape[0] / a.shape[1] for a in s["arrays"]]
        if n_ch >= 2:
            hs.append(w_ax * s["arrays"][0].shape[0] / s["arrays"][0].shape[1])
        heights.append(max(hs))
    total_h = sum(heights) + (n_samples - 1) * vgap
    H_in = top + bottom + total_h

    fig = plt.figure(figsize=(W_in, H_in), dpi=300)
    row_centers = []
    y_top = H_in - top
    for i, s in enumerate(per_sample):
        row_h = heights[i]
        y_bot = y_top - row_h
        for j in range(ncols):
            x = left + j * (w_ax + hgap)
            if j < n_ch:
                a = s["arrays"][j]
                hh = w_ax * a.shape[0] / a.shape[1]
                im = None
            else:
                hh = w_ax * s["arrays"][0].shape[0] / s["arrays"][0].shape[1]
            panel_top = y_top - (row_h - hh) / 2.0
            ax = fig.add_axes([x / W_in, (panel_top - hh) / H_in, w_ax / W_in, hh / H_in])
            ax.set_axis_off()
            if j < n_ch:
                a = s["arrays"][j]
                im = ax.imshow(a, cmap="gray", vmin=lut[global_names[j]][0],
                               vmax=lut[global_names[j]][1],
                               interpolation="nearest", aspect="auto")
                im.set_gid("img-%d-%d" % (i + 1, j + 1))
                if j == 0:
                    _draw_scalebar(ax, a, s, i)
            else:
                im = ax.imshow(merges[i], interpolation="nearest", aspect="auto")
                im.set_gid("merge-%d" % (i + 1))
        row_centers.append(y_top - row_h / 2.0)
        y_top = y_bot - vgap

    for j in range(n_ch):
        xc = (left + j * (w_ax + hgap) + w_ax / 2.0) / W_in
        t = fig.text(xc, (H_in - top * 0.5) / H_in, global_names[j],
                     ha="center", va="center", fontsize=7)
        t.set_gid("chlabel-%d" % (j + 1))
    if n_ch >= 2:
        xc = (left + n_ch * (w_ax + hgap) + w_ax / 2.0) / W_in
        t = fig.text(xc, (H_in - top * 0.5) / H_in, "Merge",
                     ha="center", va="center", fontsize=7)
        t.set_gid("chlabel-merge")
    for i, s in enumerate(per_sample):
        t = fig.text((left - 0.05) / W_in, row_centers[i] / H_in, s["name"],
                     ha="right", va="center", fontsize=7)
        t.set_gid("name-%d" % (i + 1))

    fig.savefig(os.path.join(out_dir, "figure.svg"), format="svg")
    fig.savefig(os.path.join(out_dir, "figure.pdf"), format="pdf")
    fig.savefig(os.path.join(out_dir, "figure.png"), format="png", dpi=300)
    plt.close(fig)

    info = {"samples": []}
    for s in per_sample:
        info["samples"].append({
            "name": s["name"],
            "pixel_size_um": round(float(s["pixel_um"]), 6),
            "bit_depth": int(s["bit_depth"]),
            "channels": [{"name": n,
                          "display_min": int(round(lut[n][0])),
                          "display_max": int(round(lut[n][1]))} for n in global_names],
        })
    with open(os.path.join(out_dir, "figure_info.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2, ensure_ascii=False)
    print("wrote figure.svg/pdf/png/figure_info.json to %s" % out_dir)


def _draw_scalebar(ax, arr, s, idx):
    H, W = arr.shape
    bar_um = choose_scalebar(W * s["pixel_um"])
    bar_px = bar_um / s["pixel_um"]
    x0, y0 = 0.08 * W, 0.10 * H
    line = Line2D([x0, x0 + bar_px], [y0, y0], color="white", linewidth=4,
                  solid_capstyle="butt", zorder=5)
    line.set_gid("scalebar-%d" % (idx + 1))
    line.set_path_effects([pe.Stroke(linewidth=6, foreground="black", capstyle="butt"),
                           pe.Normal()])
    ax.add_line(line)
    lab = ax.text((2 * x0 + bar_px) / 2.0, y0 + 0.12 * H, format_scale(bar_um),
                  ha="center", va="bottom", fontsize=7, color="white", zorder=6)
    lab.set_gid("scalelabel-%d" % (idx + 1))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("usage: make_figure.py <input_dir> <output_dir>", file=sys.stderr)
        sys.exit(2)
    try:
        main(sys.argv[1], sys.argv[2])
    except Exception as exc:  # 失败写 stderr，不抛异常
        traceback.print_exc()
        print("make_figure failed: %s" % exc, file=sys.stderr)
        sys.exit(1)
