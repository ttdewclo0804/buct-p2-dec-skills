#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_plot.py <raw.csv> <design.json> <out_dir>

生物实验样本计数与误差线（challenge-c4f793cd）。

读取 design.json（组别/独立个体/技术重复/配对/误差线/线性或对数口径）与 raw.csv（长表），
完成：技术重复聚合 -> 个体层级中心值 -> 配对缺失个体剔除 -> 均值/几何均值与误差线(SD/SEM/CI95)
-> 绘制个体散点 + 均值标记 + 误差线 + n 标注 + 配对连线 -> figure.svg(svg.fonttype='none') /
figure.png(600 dpi) / caption.txt(英文图注)。

调用：python -X utf8 make_plot.py <raw.csv> <design.json> <out_dir>
仅依赖 numpy / pandas / scipy / matplotlib。
"""
import os
import sys
import json
import math
import traceback

import numpy as np
import pandas as pd
from scipy import stats as sstats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["svg.fonttype"] = "none"
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Helvetica", "DejaVu Sans"]


def _read_csv(path):
    df = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _num(series):
    # 空/NA/nan/带空白 -> NaN；科学计数法可解析
    s = series.astype(str).str.strip()
    s = s.replace({"": np.nan, "NA": np.nan, "N/A": np.nan, "nan": np.nan,
                   "NaN": np.nan, "None": np.nan})
    return pd.to_numeric(s, errors="coerce")


def load_data(raw_path, design):
    cols = design["columns"]
    g_col, u_col, t_col, v_col = (
        str(cols["group"]).strip(), str(cols["unit"]).strip(),
        (str(cols["technical"]).strip() if cols.get("technical") else None),
        str(cols["value"]).strip())
    df = _read_csv(raw_path)
    need = [c for c in (g_col, u_col, v_col) if c] + ([t_col] if t_col else [])
    missing = [c for c in need if c not in df.columns]
    if missing:
        raise ValueError("raw.csv missing columns: %s" % missing)

    df["__g"] = df[g_col].astype(str).str.strip()
    df["__u"] = df[u_col].astype(str).str.strip()
    if t_col:
        df["__t"] = df[t_col].astype(str).str.strip()
    df["__v"] = _num(df[v_col])

    groups = [str(g).strip() for g in design["groups"]]
    df = df[df["__g"].isin(groups)].copy()
    df = df.dropna(subset=["__v"]).copy()
    df["__g"] = df["__g"].map({g: i for i, g in enumerate(groups)})

    scale = design.get("scale", "linear")
    if scale == "log":
        df = df[df["__v"] > 0].copy()  # 对数口径丢弃非正值
        df["__work"] = np.log10(df["__v"])
    else:
        df["__work"] = df["__v"]
    return df, groups, t_col


def summarize(df):
    """技术重复 -> 个体层级中心值（在工作尺度上取均值）。"""
    return df.groupby(["__g", "__u"], as_index=False).agg(__work=("__work", "mean"))


def compute_groups(per, groups, design):
    scale = design.get("scale", "linear")
    err_type = design["error_bar"]
    stats = []
    for i, gname in enumerate(groups):
        sub = per[per["__g"] == i]["__work"].astype(float)
        n = int(sub.shape[0])
        if n == 0:
            stats.append({"group": gname, "n": 0, "center": np.nan,
                          "err": np.nan, "low": np.nan, "high": np.nan})
            continue
        center = float(sub.mean())
        if n >= 2:
            sd = float(sub.std(ddof=1))
            if err_type == "SD":
                err = sd
            elif err_type == "SEM":
                err = sd / math.sqrt(n)
            else:  # CI95，t 分布 95% 置信区间，自由度 n-1
                err = float(sstats.t.ppf(0.975, n - 1)) * sd / math.sqrt(n)
        else:
            err = np.nan
        if scale == "log":
            disp_c = float(10.0 ** center)
            low = float(10.0 ** (center - err)) if not math.isnan(err) else np.nan
            high = float(10.0 ** (center + err)) if not math.isnan(err) else np.nan
        else:
            disp_c, low, high = center, center - err, center + err
        stats.append({"group": gname, "n": n, "center": disp_c,
                      "err": err, "low": low, "high": high})
    return stats


def build_units(per, groups, paired):
    """返回 {group_index: {unit_id: work_value}}；配对时仅保留所有组共有的个体。"""
    unit_map = {i: {} for i in range(len(groups))}
    for _, row in per.iterrows():
        unit_map[int(row["__g"])][str(row["__u"])] = float(row["__work"])
    if not paired:
        return unit_map, None
    common = None
    for i in range(len(groups)):
        ks = set(unit_map[i].keys())
        common = ks if common is None else (common & ks)
    common = sorted(common or [])
    for i in range(len(groups)):
        unit_map[i] = {k: unit_map[i][k] for k in common}
    return unit_map, common


def to_display(v, scale):
    return float(10.0 ** v) if scale == "log" else float(v)


def draw(raw_path, design, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    df, groups, t_col = load_data(raw_path, design)
    scale = design.get("scale", "linear")
    err_type = design["error_bar"]
    paired = bool(design.get("paired", False))
    unit_name = str(design.get("unit_name", "individuals"))
    y_label = str(design.get("y_label", "value"))
    width_cm = float(design.get("width_cm", 8.3))

    per = summarize(df)
    unit_map, common = build_units(per, groups, paired)
    if paired:
        per = per[per["__u"].astype(str).isin(set(common or []))].copy()

    stats = compute_groups(per, groups, design)

    # ---------- 绘图 ----------
    W = width_cm / 2.54
    H = min(7.0, 8.0) / 2.54  # 高度 <= 8 cm
    fig, ax = plt.subplots(figsize=(W, H))
    rng = np.random.default_rng(20261227)

    pts_all, err_low_all, err_high_all = [], [], []
    for i, gname in enumerate(groups):
        keys = sorted(unit_map[i].keys(), key=lambda s: (len(s), s))
        ys = [to_display(unit_map[i][k], scale) for k in keys]
        xs = [i + float(rng.uniform(-0.12, 0.12)) for _ in keys]
        for j, (x, y) in enumerate(zip(xs, ys)):
            ln = ax.plot([x], [y], marker="o", linestyle="none", markersize=3.0,
                         markerfacecolor="#4C72B0", markeredgecolor="black",
                         markeredgewidth=0.5, zorder=3, clip_on=False)
            ln[0].set_gid("pts-%d-%d" % (i + 1, j + 1))
            pts_all.append(y)
        # 均值/几何均值标记
        s = stats[i]
        if not np.isnan(s["center"]):
            m = ax.plot([i], [s["center"]], marker="D", linestyle="none",
                        markersize=5.0, markerfacecolor="black",
                        markeredgecolor="black", zorder=4, clip_on=False)
            m[0].set_gid("mean-%d" % (i + 1))
            pts_all.append(s["center"])
            if not np.isnan(s["low"]) and not np.isnan(s["high"]):
                ln = ax.plot([i, i], [s["low"], s["high"]], color="black",
                             linewidth=1.0, zorder=4, clip_on=False)
                ln[0].set_gid("err-%d" % (i + 1))
                for capy, tag in ((s["low"], "cap0"), (s["high"], "cap1")):
                    c = ax.plot([i - 0.06, i + 0.06], [capy, capy], color="black",
                                linewidth=1.0, zorder=4, clip_on=False)
                    c[0].set_gid("err-%d-%s" % (i + 1, tag))
                err_low_all.append(s["low"])
                err_high_all.append(s["high"])
        # 配对连线（同一个体跨组的折线；仅在首个组循环时绘制一次）
        if paired and common and i == 0:
            for k in common:
                seq = [to_display(unit_map[gi][k], scale) for gi in range(len(groups))]
                ln = ax.plot(list(range(len(groups))), seq, color="#999999",
                             linewidth=0.7, alpha=0.8, zorder=1, clip_on=False)
                ln[0].set_gid("pair-%s" % k)

    # 纵轴（对数口径使用 log10 轴）
    if scale == "log":
        ax.set_yscale("log")
        pos = [p for p in pts_all + err_low_all + err_high_all if p and p > 0]
        lo = (min(pos) / 1.6) if pos else 1e-3
        hi = (max(pos) * 1.8) if pos else 1e3
        ax.set_ylim(lo, hi)
    else:
        vals = pts_all + err_low_all + err_high_all
        if vals:
            vmin, vmax = min(vals), max(vals)
            pad = (vmax - vmin) * 0.18 if vmax > vmin else 1.0
            ax.set_ylim(vmin - pad, vmax + pad)
        else:
            ax.set_ylim(0, 1)

    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups, fontsize=7)
    ax.set_ylabel(y_label, fontsize=8)
    ax.tick_params(axis="x", labelsize=7, length=3)
    ax.tick_params(axis="y", labelsize=7, length=3)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)

    # n 标注（每组附近，不重叠、不出画布）
    ylim = ax.get_ylim()
    n_y = (ylim[1] / 1.15) if scale == "log" else (ylim[1] - (ylim[1] - ylim[0]) * 0.05)
    for i, s in enumerate(stats):
        ax.text(i, n_y, "n = %d" % s["n"], ha="center", va="bottom",
                fontsize=7, clip_on=False)

    fig.tight_layout(pad=0.4)
    fig.savefig(os.path.join(out_dir, "figure.svg"), format="svg")
    fig.savefig(os.path.join(out_dir, "figure.png"), format="png", dpi=600)
    plt.close(fig)

    # ---------- 英文图注 ----------
    n_list = [s["n"] for s in stats]
    if len(set(n_list)) == 1:
        n_txt = "n = %d" % n_list[0]
    else:
        n_txt = ", ".join("%s: n = %d" % (groups[gi], n_list[gi])
                          for gi in range(len(groups)))
    central = "geometric mean" if scale == "log" else "arithmetic mean"
    err_desc = {"SD": "standard deviation (SD)",
                "SEM": "standard error of the mean (SEM)",
                "CI95": "95% confidence interval (CI, t-distribution, n-1 df)"}[err_type]
    lines = [
        "Data are shown as individual points with the %s and %s error bars."
        % (central, err_desc),
        "Each point represents one individual; n is the number of %s (%s)."
        % (unit_name, n_txt),
    ]
    if t_col:
        lines.append("Each point is the mean of technical replicates.")
    if scale == "log":
        lines.append("Measurements were log10-transformed, summarized in log space, "
                     "and back-transformed (geometric mean); the y-axis is log10 scale.")
    if paired:
        lines.append("Lines connect paired measurements from the same individual; "
                     "individuals missing data in any condition were excluded.")
    caption = " ".join(lines) + "\n"
    with open(os.path.join(out_dir, "caption.txt"), "w", encoding="utf-8") as f:
        f.write(caption)

    # ---------- 汇总信息（供 result.json 使用，打印到 stdout） ----------
    summary = {
        "groups": [{"name": s["group"], "n": s["n"], "center": s["center"],
                    "low": s["low"], "high": s["high"]} for s in stats],
        "scale": scale, "error_bar": err_type, "paired": paired,
        "technical_aggregated": bool(t_col), "unit_name": unit_name,
    }
    print(json.dumps(summary, ensure_ascii=False, allow_nan=True))
    return summary


def main(raw_path, design_path, out_dir):
    with open(design_path, "r", encoding="utf-8-sig") as f:
        design = json.load(f)
    if "columns" not in design or "groups" not in design or "error_bar" not in design:
        raise ValueError("design.json missing columns/groups/error_bar")
    draw(raw_path, design, out_dir)
    print("wrote figure.svg / figure.png(600dpi) / caption.txt to %s" % out_dir)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("usage: python -X utf8 make_plot.py <raw.csv> <design.json> <out_dir>",
              file=sys.stderr)
        sys.exit(2)
    try:
        main(sys.argv[1], sys.argv[2], sys.argv[3])
    except Exception as exc:  # 失败写 stderr，不抛异常
        traceback.print_exc()
        print("make_plot failed: %s" % exc, file=sys.stderr)
        sys.exit(1)
