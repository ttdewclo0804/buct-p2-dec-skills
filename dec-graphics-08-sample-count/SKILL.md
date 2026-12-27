---
name: sample-count-errorbar-plot
description: 生物实验样本计数与误差线：按 design.json 规则先聚合技术重复到独立个体层级、配对缺失个体整体剔除，再以线性算术均值或对数几何均值计算中心值与 SD/SEM/CI95 误差线，绘制个体散点+均值标记+误差线+样本量标注+配对连线的可编辑 SVG 与 600dpi PNG，并生成英文图注与 result.json。
---

# 生物实验样本计数与误差线

## 用途与适用条件
把生物实验计数/测量长表（各处理组、独立个体、可选技术重复、可配对）按给定实验设计汇总，生成「个体散点 + 均值/几何均值标记 + 误差线(SD/SEM/CI95) + 样本量标注 +（配对时）配对连线」的统计图与英文图注。
**不适用（边界）**：不额外做显著性检验（p 值/星号）、不自行选择统计方法、不推导新科学结论；不处理柱状/箱线等其它图型；所有统计口径一律以 `design.json` 为准。

## 输入契约（运行时固定）
- `/input/case.json`（`case_id`、`output_contract`）、`/input/task.md`；材料为 `raw.csv`（UTF-8，可能含 BOM、组名带空白、缺值为空/`NA`/`nan`、数值为科学计数法）+ `design.json`。
- `design.json` 字段：`columns{group,unit,technical(可 null),value}`、`groups[]`（作图顺序）、`paired`、`error_bar`(SD|SEM|CI95)、`scale`(linear|log)、`y_label`、`unit_name`（n 的生物学单位复数）、`width_cm`。
- 运行入口：`python -X utf8 make_plot.py <raw.csv> <design.json> <输出目录>`；脚本随包提交，评测器直接在包内查找运行，不在运行时现写脚本。

## 五条硬规则（违反即失败）
1. **技术重复先聚合到独立个体层级**：先按 `(group, unit)` 聚合技术重复（linear 取算术均值；log 先取 `log10` 再在该尺度取均值），n 为有效个体数，绝不可把重复检测次数当 n。
2. **配对缺失个体整体剔除**：`paired=true` 时，缺少任一目标组数据的个体全部剔除；配对连线连接同一个体在各组的点。
3. **均值/误差线按规则计算**：linear 用算术均值；log 先 `log10` 聚合与统计、再 `10^x` 换回原单位（几何均值）；SD=`std(ddof=1)`、SEM=`SD/√n`、CI95=`t(0.975, n-1)·SD/√n`。
4. **数据映射与图注一致**：组顺序按 `groups`、每组 n、中心值、误差线与 caption 完全一致；不额外增加显著性检验或新结论。
5. **规范出图**：`svg.fonttype='none'`、Arial、文字 6–8 pt、宽=`width_cm`（±0.05 cm）且高 ≤8 cm、PNG 600 dpi；必填 gid 前缀 `pts`（个体点）/`mean`（中心标记）/`err`（误差线）/`pair`（配对连线）；每组附近标 `n = <整数>`。

## 工作流（按序执行）

### Phase 0：读输入
读 `/input/case.json`（取 `case_id`、`output_contract`）与 `/input/task.md`，定位并实际读取 `raw.csv`、`design.json`。

### Phase 1：核对设计
核对 `design.json` 必填字段、`groups` 顺序、`error_bar`/`scale`/`paired` 取值；明确误差线口径与线性/对数处理方式。

### Phase 2：运行脚本
`python -X utf8 make_plot.py <raw.csv> <design.json> <输出目录>`，产出 `figure.svg`、`figure.png`(600 dpi)、`caption.txt`；stdout 打印各组 n/center/low/high 汇总。

### Phase 3：自检
按 stdout 汇总核对 n、中心值、误差线；确认 SVG 含 `pts/mean/err/pair` gid 且文字可编辑；PNG 为 600 dpi；caption 唯一写明中心度量、误差线类型与个体单位。

### Phase 4：交付
把产物放入 `/app/output/`，写 `result.json`（保留 `case_id` 与 `output_contract` 全部字段）。

## 输出契约（`/app/output/result.json`）
```json
{
  "case_id": "<原样保留>",
  "status": "success|partial|failed",
  "result": {
    "figure.svg": "figure.svg",
    "figure.png": "figure.png",
    "caption.txt": "caption.txt"
  }
}
```
保留 `output_contract` 全部字段；不新增题目未要求的字段。

## 异常处理
- raw.csv 缺列 / design.json 缺 `columns/groups/error_bar`：报错退出，不臆造列名与口径。
- log 口径出现非正值：丢弃并如实说明，不画 0/负值的 log。
- 单组有效个体 n<2：SD/SEM/CI95 无定义，只画个体点与均值、跳过误差线并说明。
- 脚本运行失败：读 stderr 定位（缺包/路径/编码）修复后重跑；不改成别的统计方法。

## 最小调用示例（示例，非正式案例结果）
```text
输入：raw.csv（treatment/mouse/well/value 长表，3 组各 5 只鼠、每鼠 3 孔）+ design.json（SEM/linear/非配对）。
执行：python -X utf8 make_plot.py raw.csv design.json out/ → 聚合孔→鼠 → n=5 → 算术均值±SEM → 散点+均值菱形+误差线+n=5 标注。
示意输出：out/figure.svg（可编辑文字）、figure.png（600 dpi）、caption.txt（arithmetic mean + SEM + mice）。
```
