---
name: xrd-figure-repair
description: XRD 双面板图稿自查与修复：以 data.json 为唯一依据逐项核对样品名、卡片编号、峰位标注、图例配色与坐标刻度，只改错误不动曲线，交付修复后的 figure.svg、figure.png 与逐项 issues.json。
---

# XRD 图稿自查与修复

## 用途与适用条件
对约定双面板模板（panel-a 全谱 + panel-b 局部放大）的 XRD 图稿包做**逐项自查与最小修复**，交付可直接进论文的图。
**不适用（边界）**：不做未知物相识别/晶体结构分析/新材料学结论；不扩展到任意科研图；严禁改实验曲线数据与正确的数据位置。

## 输入契约（运行时固定）
- `/input/case.json`（`case_id`、`output_contract`）、`/input/task.md`；图稿包含 `figure.svg`、`figure.png`、`data.json`、`tools/svg2png.py`。
- 运行入口（已随包提交，评测器直接执行，不现写脚本）：
  `python -X utf8 fix_figure.py <图稿包目录> <输出目录>`

## 五条硬规则（违反即失败）
1. **data.json 是唯一依据**：样品名/卡片名/峰位/刻度/单双栏（column、width_cm、panels.x_range）全部从 data.json 取；不凭 XRD 经验改峰位、猜卡片。
2. **只改错误、不动正确**：保留画布尺寸、全部元素 id、曲线 path/points、正确的文字与卡片竖线坐标；不增删文字元素。
3. **同一样品颜色一致**：以 curve-a{i} 颜色为基准，curve-b{i}、name-{i}、card-{i}、legend-{i}、leghandle-{i}、sticks-{i} 必须一致。
4. **标注与下标合规**：plabel-{i}-{j} 取 peaks[j] 保留一位小数；card-{i}=card.name（PDF# 不设下标）；化学式计量数设下标。
5. **PNG 从修复后 SVG 重导**：≥300 dpi、dpi 元数据正确、像素宽度=width_cm/2.54×dpi；SVG 与 PNG 内容一致；issues.json 只记真实改动，不漏报不误报。

## 六阶段工作流（按序执行）

### Phase 0：读取输入
读 data.json；定位 figure.svg、figure.png、tools/svg2png.py；运行 `python -X utf8 fix_figure.py <图稿包目录> <输出目录>` 生成三件套。

### Phase 1：解析 SVG
用 lxml 按 id 提取元素，记录文本内容、stroke/fill 颜色、坐标（xtick 的 x、sticks 竖线 x、曲线 path/points）。

### Phase 2：逐项自查（对照 data.json）
name/legend 对 samples[i].name；card 对 card.name；plabel 对 peaks[j]（1 位小数）；颜色对曲线基准；xtick 对 x_range；sticks 对 card.two_theta。

### Phase 3：最小修复
只改出错元素的文字/颜色/刻度/竖线 x；化学式重建下标；其余元素原样保留。

### Phase 4：导出与核对
从修复后 figure.svg 重导 figure.png（≥300 dpi + dpi 元数据）；回读 SVG/PNG 校验一致；生成 issues.json（element/problem/fix）。

### Phase 5：交付
输出目录写 `figure.svg`、`figure.png`、`issues.json`；AI 另生成 `result.json`（见下）。

## 输出契约
`issues.json`（JSON 数组，element 用 SVG id，PNG 问题固定写 "figure.png"）：
```json
[
  {"element": "name-2", "problem": "样品名与 data.json 不一致", "fix": "修正为 data.json 中的正确样品名"},
  {"element": "figure.png", "problem": "PNG 分辨率低于 300 dpi", "fix": "以 300 dpi 从修复后 figure.svg 重新导出"}
]
```
`result.json`：
```json
{
  "case_id": "<原样保留>",
  "output_contract": {"<字段>": "<原样保留值>"},
  "status": "success|partial|failed",
  "task_type": "xrd-figure-repair",
  "result": {"svg": "figure.svg", "png": "figure.png", "issues": "issues.json", "issues_found": 0, "issues_fixed": 0},
  "change_records": [{"element": "", "before": "", "after": "", "reason": ""}],
  "checks": {"peaks_correct": true, "names_correct": true, "cards_correct": true, "colors_consistent": true, "ticks_consistent": true, "curves_preserved": true, "png_consistent": true}
}
```
保留 `output_contract` 全部字段；`issues_found`/`issues_fixed` 与 issues.json 一致。

## 异常处理
- 元素/字段缺失：跳过该项并标 `partial`，不凭空补造元素。
- 颜色无法比较（继承/未声明/格式不明）：不改、不误报。
- svg2png.py 失败：依次回退 cairosvg / pymupdf 导出；仍失败在 issues.json 记 "figure.png" 问题并 `status=failed`。
- data.json 缺失/非法：写 issues.json 说明，`status=failed`，不臆造数据。

## 最小调用示例（示例，非正式案例结果）
```text
输入：图稿包含 figure.svg/figure.png/data.json/tools/svg2png.py；data.json 声明 single/8.3cm、两样品两面板。
执行：python -X utf8 fix_figure.py <图稿包目录> <输出目录>
示意输出：name-2 样品名改回 data.json；plabel-1-2 改回 "51.1"；legend-2 颜色改为曲线色；figure.png 300dpi；issues.json 3 条。
```
