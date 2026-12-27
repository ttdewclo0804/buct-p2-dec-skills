#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plot_cycles.py <data.csv> <request.json> <output_dir>

电池充放电曲线 + 循环性能作图脚本（评测入口）。
只依赖 numpy / pandas / matplotlib，无外网；单案例限时 120 秒。

输出：
  <output_dir>/figure.svg   必填，可编辑矢量（svg.fonttype='none'）
  <output_dir>/figure.png   可选预览
stdout 打印 JSON 摘要（实际绘制的圈、跳过的圈、指标口径），供组装 result.json。
"""

import os
import sys
import json
import re
from collections import OrderedDict

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def fail(msg, code=2):
    log("ERROR: " + msg)
    sys.exit(code)


# --------------------------- 列名 / 单位识别 ---------------------------

def _norm(name):
    s = str(name).strip().lower()
    s = s.replace("\u00b7", ".").replace("\uff08", "(").replace("\uff09", ")")
    s = s.replace("ma.h", "mah").replace("a.h", "ah").replace("w.h", "wh")
    return s


def _alpha(name):
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", _norm(name))


def detect_capacity_unit(name):
    s = _norm(name)
    if "mah" in s or "\u6beb\u5b89" in s or "\u6beb\u5b89\u65f6" in s:
        return "mAh"
    if "ah" in s or "\u5b89\u65f6" in s:
        return "Ah"
    return "mAh"


def detect_voltage_unit(name):
    return "mV" if ("mv" in _norm(name) or "\u6beb\u4f0f" in str(name)) else "V"


def detect_current_unit(name):
    return "mA" if ("ma" in _norm(name) or "\u6beb\u5b89" in str(name)) else "A"


def is_cycle_col(name):
    a = _alpha(name)
    raw = str(name)
    return "cycle" in a or "\u5faa\u73af" in raw or "\u5708" in raw


def is_step_col(name):
    a = _alpha(name)
    raw = str(name)
    return "step" in a or "\u5de5\u6b65" in raw or "\u72b6\u6001" in raw


def is_voltage_col(name):
    a = _alpha(name)
    raw = str(name)
    return "voltage" in a or "\u7535\u538b" in raw or "potential" in a or "\u7535\u4f4d" in raw


def is_current_col(name):
    a = _alpha(name)
    raw = str(name)
    return "current" in a or "\u7535\u6d41" in raw


def is_capacity_col(name):
    a = _alpha(name)
    raw = str(name)
    if "spec" in a and ("capacity" in a or "cap" in a):
        return False  # 已是比容量列，不参与换算
    return ("capacity" in a or "\u5bb9\u91cf" in raw or "cap" in a or "charge" in a
            or "discharge" in a or "chg" in a or "dchg" in a
            or "\u5145\u7535" in raw or "\u653e\u7535" in raw)


def classify_capacity_cols(cap_cols):
    chg = dchg = single = None
    for c in cap_cols:
        a = _alpha(c)
        raw = str(c)
        if "discharge" in a or "dchg" in a or "\u653e\u7535" in raw:
            dchg = c
        elif "charge" in a or "chg" in a or "\u5145\u7535" in raw:
            chg = c
        else:
            single = c
    if chg is not None and dchg is not None:
        return "dual", chg, dchg, None
    col = single if single is not None else (chg if chg is not None else dchg)
    return "single", None, None, col


def classify_by_current(cur):
    if cur is None or (isinstance(cur, float) and np.isnan(cur)):
        return None
    if abs(cur) < 1e-9:
        return "rest"
    return "charge" if cur > 0 else "discharge"


def classify_step(step_val, current):
    s = _norm(step_val).replace("_", "").replace(" ", "").replace("-", "").replace(".", "")
    if s in ("", "rest", "\u9759\u7f6e", "\u4f11\u606f", "\u6401\u7f6e", "standby"):
        return "rest"
    if any(k in s for k in ("dchg", "discharge", "\u653e\u7535")):
        return "discharge"
    if any(k in s for k in ("chg", "charge", "\u5145\u7535")):
        return "charge"
    return classify_by_current(current)


def to_num(series):
    return pd.to_numeric(series, errors="coerce")


# --------------------------- 主流程 ---------------------------

def main(argv):
    if len(argv) != 4:
        fail("usage: plot_cycles.py <data.csv> <request.json> <output_dir>")

    data_path, req_path, out_dir = argv[1], argv[2], argv[3]

    with open(req_path, "r", encoding="utf-8") as f:
        req = json.load(f)

    active_mass = req.get("active_mass")
    mass_unit = req.get("active_mass_unit", "mg")
    cycles = list(req.get("cycles", []))
    retention_base = req.get("retention_base_cycle")
    retention_of = req.get("retention_of", "discharge")
    ce_def = req.get("coulombic_efficiency", "discharge/charge")
    width_cm = float(req.get("width_cm", 8.3))

    if active_mass is None:
        fail("request.json 缺少 active_mass")
    mass_g = float(active_mass) / 1000.0 if mass_unit == "mg" else float(active_mass)
    if mass_g <= 0:
        fail("active_mass 非法（<=0）")

    df = pd.read_csv(data_path, encoding="utf-8-sig")
    df.columns = [str(c).strip().lstrip("\ufeff") for c in df.columns]

    cols = {}
    cap_cols = []
    for c in df.columns:
        if "cycle" not in cols and is_cycle_col(c):
            cols["cycle"] = c
        elif "step" not in cols and is_step_col(c):
            cols["step"] = c
        elif "voltage" not in cols and is_voltage_col(c):
            cols["voltage"] = c
        elif "current" not in cols and is_current_col(c):
            cols["current"] = c
        elif is_capacity_col(c):
            cap_cols.append(c)

    if "cycle" not in cols:
        fail("找不到圈号列（Cycle ID / Cycle_Index / cycle number / Cycle / 循环号 等）")
    if "voltage" not in cols:
        fail("找不到电压列（Voltage / 电压 / Potential 等）")
    if not cap_cols:
        fail("找不到容量列（Capacity / 容量 / Charge / Discharge 等）")

    cap_model, chg_cap_col, dchg_cap_col, single_cap_col = classify_capacity_cols(cap_cols)
    v_factor = 0.001 if detect_voltage_unit(cols["voltage"]) == "mV" else 1.0
    cur_factor = 0.001 if ("current" in cols and detect_current_unit(cols["current"]) == "mA") else 1.0

    if cap_model == "single":
        cap_factor = 1000.0 if detect_capacity_unit(single_cap_col) == "Ah" else 1.0
    else:
        cap_factor_chg = 1000.0 if detect_capacity_unit(chg_cap_col) == "Ah" else 1.0
        cap_factor_dchg = 1000.0 if detect_capacity_unit(dchg_cap_col) == "Ah" else 1.0

    # 逐行解析为统一的记录
    cycle_vals = to_num(df[cols["cycle"]])
    volt_vals = to_num(df[cols["voltage"]])
    cur_vals = to_num(df[cols["current"]]) if "current" in cols else pd.Series([np.nan] * len(df))
    step_raws = df[cols["step"]] if "step" in cols else pd.Series([None] * len(df))
    if cap_model == "single":
        cap_vals = to_num(df[single_cap_col])
    else:
        cap_chg_vals = to_num(df[chg_cap_col])
        cap_dchg_vals = to_num(df[dchg_cap_col])

    rows = []
    for i in range(len(df)):
        cyc = cycle_vals.iloc[i]
        if pd.isna(cyc):
            continue
        cyc = int(round(float(cyc)))
        volt = volt_vals.iloc[i]
        if pd.isna(volt):
            continue
        volt = float(volt) * v_factor
        cur = cur_vals.iloc[i]
        cur_v = None if pd.isna(cur) else float(cur) * cur_factor
        sr = step_raws.iloc[i]
        has_step = sr is not None and not (isinstance(sr, float) and np.isnan(sr))
        kind = classify_step(sr, cur_v) if has_step else classify_by_current(cur_v)
        step_name = _norm(sr).replace("_", "").replace(" ", "") if has_step else None
        rec = {"cycle": cyc, "kind": kind, "volt": volt, "step": step_name, "idx": i}
        if cap_model == "single":
            v = cap_vals.iloc[i]
            rec["cap_mAh"] = float(v) * cap_factor if not pd.isna(v) else 0.0
        else:
            vc = cap_chg_vals.iloc[i]
            vd = cap_dchg_vals.iloc[i]
            rec["cap_chg_mAh"] = float(vc) * cap_factor_chg if not pd.isna(vc) else 0.0
            rec["cap_dchg_mAh"] = float(vd) * cap_factor_dchg if not pd.isna(vd) else 0.0
        rows.append(rec)

    if not rows:
        fail("CSV 无有效数据行")

    by_cycle = OrderedDict()
    for r in rows:
        by_cycle.setdefault(r["cycle"], []).append(r)

    # 逐圈构建充/放曲线（比容量基准为 mAh，后面统一 /mass_g）与半圈总容量
    profiles = {}
    totals = {}
    for cyc, rlist in by_cycle.items():
        chg_x, chg_y, dchg_x, dchg_y = [], [], [], []
        if cap_model == "single":
            chg_off = 0.0
            dchg_off = 0.0
            cur_seg = None
            cur_seg_end = 0.0
            prev_cap = None
            for r in rlist:
                cap = abs(r["cap_mAh"])
                seg_key = (r["kind"], r["step"])
                new_seg = False
                if cur_seg is None:
                    new_seg = True
                elif seg_key != cur_seg:
                    new_seg = True
                elif prev_cap is not None and cap < prev_cap - 1e-9:
                    new_seg = True  # 单列每工步归零，容量回退即新工步
                if new_seg:
                    if cur_seg is not None and cur_seg[0] == "charge":
                        chg_off += cur_seg_end
                    elif cur_seg is not None and cur_seg[0] == "discharge":
                        dchg_off += cur_seg_end
                    cur_seg = seg_key
                    cur_seg_end = 0.0
                cur_seg_end = max(cur_seg_end, cap)
                if r["kind"] == "charge":
                    chg_x.append(chg_off + cap)
                    chg_y.append(r["volt"])
                elif r["kind"] == "discharge":
                    dchg_x.append(dchg_off + cap)
                    dchg_y.append(r["volt"])
                prev_cap = cap
            if cur_seg is not None and cur_seg[0] == "charge":
                chg_off += cur_seg_end
            elif cur_seg is not None and cur_seg[0] == "discharge":
                dchg_off += cur_seg_end
            totals[cyc] = {"charge_mAh": chg_off if chg_x else None,
                           "discharge_mAh": dchg_off if dchg_x else None}
        else:
            chg_cap = dchg_cap = None
            for r in rlist:
                if r["kind"] == "charge":
                    x = abs(r["cap_chg_mAh"])
                    chg_x.append(x)
                    chg_y.append(r["volt"])
                    chg_cap = x if chg_cap is None or x > chg_cap else chg_cap
                elif r["kind"] == "discharge":
                    x = abs(r["cap_dchg_mAh"])
                    dchg_x.append(x)
                    dchg_y.append(r["volt"])
                    dchg_cap = x if dchg_cap is None or x > dchg_cap else dchg_cap
            totals[cyc] = {"charge_mAh": chg_cap, "discharge_mAh": dchg_cap}
        profiles[cyc] = {"charge": (chg_x, chg_y), "discharge": (dchg_x, dchg_y)}

    # 目标圈：数据存在且至少一个半圈可画（>=2 点）才绘制；否则跳过
    requested, skipped, warnings = [], [], []
    for n in cycles:
        n = int(n)
        p = profiles.get(n)
        if p and (len(p["charge"][0]) >= 2 or len(p["discharge"][0]) >= 2):
            requested.append(n)
        else:
            skipped.append(n)
    if retention_base not in totals:
        warnings.append(f"retention_base_cycle={retention_base} 不在数据中，容量保持率无法计算")
        base_cap = None
    else:
        base_cap = totals[retention_base].get("charge_mAh" if retention_of == "charge" else "discharge_mAh")

    ret_x, ret_y, ce_x, ce_y = [], [], [], []
    for cyc in sorted(by_cycle.keys()):
        t = totals[cyc]
        cap = t.get("charge_mAh" if retention_of == "charge" else "discharge_mAh")
        if base_cap is not None and cap is not None and base_cap > 0:
            ret_x.append(cyc)
            ret_y.append(100.0 * cap / base_cap)
        cc = t["charge_mAh"]
        dc = t["discharge_mAh"]
        if cc is not None and dc is not None and cc > 0 and dc > 0:
            ce = 100.0 * (cc / dc) if ce_def == "charge/discharge" else 100.0 * (dc / cc)
            ce_x.append(cyc)
            ce_y.append(ce)

    # --------------------------- 绘图 ---------------------------
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["Arial", "Liberation Sans", "DejaVu Sans"]
    plt.rcParams["font.size"] = 6.5
    plt.rcParams["axes.labelsize"] = 7
    plt.rcParams["xtick.labelsize"] = 6
    plt.rcParams["ytick.labelsize"] = 6
    plt.rcParams["axes.linewidth"] = 0.6
    plt.rcParams["lines.linewidth"] = 0.8

    fig_w = width_cm / 2.54
    if width_cm <= 9.0:
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(fig_w, fig_w * 0.95), dpi=300)
    else:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(fig_w, fig_w * 0.5), dpi=300)

    cmap = matplotlib.colormaps["viridis"]
    colors = {n: cmap(k / max(1, len(requested) - 1)) for k, n in enumerate(requested)}

    handles, labels = [], []
    for n in requested:
        col = colors[n]
        cx, cy = profiles[n]["charge"]
        dx, dy = profiles[n]["discharge"]
        if len(cx) >= 2:
            xs = np.asarray(cx, dtype=float) / mass_g
            ln = ax1.plot(xs, cy, color=col, lw=1.0)[0]
            ln.set_gid(f"chg-{n}")
        if len(dx) >= 2:
            xs = np.asarray(dx, dtype=float) / mass_g
            ln = ax1.plot(xs, dy, color=col, lw=1.0)[0]
            ln.set_gid(f"dchg-{n}")
        handles.append(plt.Line2D([0], [0], color=col, lw=1.5))
        labels.append(str(n))
    if handles:
        leg = ax1.legend(handles, labels, loc="best", fontsize=6, frameon=False,
                         handlelength=1.2, borderaxespad=0.2, labelspacing=0.35)
        for txt, n in zip(leg.get_texts(), requested):
            txt.set_gid(f"cyclabel-{n}")

    ax1.set_xlabel(r"Specific capacity (mAh g$^{-1}$)")
    ax1.set_ylabel("Voltage (V)")
    ax1.tick_params(direction="in", top=True, right=True)

    ax2.set_xlabel("Cycle number")
    ax2.set_ylabel("Capacity retention (%)", color="#1f77b4")
    ax2.tick_params(direction="in", top=True, right=True)
    if ret_x:
        ln = ax2.plot(ret_x, ret_y, marker="o", ms=2.5, ls="-", lw=0.8, color="#1f77b4")[0]
        ln.set_gid("retention")
        lo, hi = min(min(ret_y), 0.0), max(max(ret_y), 100.0)
        pad = (hi - lo) * 0.08 + 0.5
        ax2.set_ylim(lo - pad, hi + pad)

    ax2b = ax2.twinx()
    ax2b.set_ylabel("Coulombic efficiency (%)", color="#d62728")
    ax2b.tick_params(direction="in", top=True, right=True)
    if ce_x:
        ln = ax2b.plot(ce_x, ce_y, marker="s", ms=2.5, ls="-", lw=0.8, color="#d62728")[0]
        ln.set_gid("ce")
        lo, hi = min(min(ce_y), 0.0), max(max(ce_y), 100.0)
        pad = (hi - lo) * 0.08 + 0.5
        ax2b.set_ylim(lo - pad, hi + pad)

    fig.tight_layout()
    os.makedirs(out_dir, exist_ok=True)
    out_svg = os.path.join(out_dir, "figure.svg")
    out_png = os.path.join(out_dir, "figure.png")
    fig.savefig(out_svg, format="svg")
    fig.savefig(out_png, dpi=300)
    plt.close(fig)

    summary = {
        "figure": "figure.svg",
        "preview": "figure.png",
        "plotted_cycles": requested,
        "skipped_cycles": skipped,
        "metrics": {
            "specific_capacity_unit": "mAh/g",
            "retention_base_cycle": retention_base,
            "retention_of": retention_of,
            "coulombic_efficiency": ce_def,
            "n_retention_points": len(ret_x),
            "n_ce_points": len(ce_x),
        },
        "warnings": warnings,
    }
    print(json.dumps(summary, ensure_ascii=False))
    log(f"OK: {out_svg}  plotted={requested} skipped={skipped}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except SystemExit:
        raise
    except Exception as exc:  # 失败写 stderr，不崩溃
        import traceback
        traceback.print_exc()
        log("FAILED: " + repr(exc))
        sys.exit(1)
