---
name: curve-image-data-recovery
description: 曲线图片数据恢复与可编辑重绘：按 meta.json 完成线性/对数/比例轴像素标定、按颜色与图表类型分离系列，从 PNG/JPG 恢复可辨认数据并交付 data.csv（series,x,y）与文字可编辑、真实矢量的 figure.svg。
---

# 曲线图片的数据恢复与可编辑重绘

## 用途与适用条件
从只剩一张 PNG/JPG 的二维**折线图或竖棒图**中恢复视觉上可辨认的系列数据，并重绘成可继续编辑的矢量图（改坐标轴、配色、字体不需重画）。
纵轴三选一：**线性轴**（一次拟合）、**对数轴**（log10 拟合）、**按框高比例轴**（值正比于坐标框高度）；横轴恒为线性。
**不适用（边界）**：任意自然照片、概念插画、复杂工程图纸的矢量化重建；不恢复图中已不可辨认的数据（恢复只是对图片的估读，不等于找回原始测量记录）。

## 输入契约（运行时固定）
- `/input/case.json`（`case_id`、`output_contract`）、`/input/task.md`；材料为一张曲线图片 + 配套 `meta.json`。
- `meta.json` 提供：坐标刻度、轴类型、轴名、各系列的名称/颜色/图表类型（line / bar）。
- 脚本对字段命名容错，支持：嵌套 `x_axis/y_axis`、`axes.x/axes.y`、扁平键 `x_label/x_type/x_ticks/x_tick_positions`；刻度可为 `[{value,pixel}]`、`{value:position}` 或值/位置分列；颜色支持 hex、`rgb()`、常见色名与 `tab:blue` 等。
- 运行入口（已随包提交，评测器直接调用，不现写脚本）：
  `python -X utf8 digitize.py <图片> <meta.json> <输出目录>`

## 五条硬规则（违反即失败）
1. **严禁把原 PNG/JPG 位图整体嵌入 SVG 冒充矢量**：figure.svg 曲线用 `<path>`、竖棒用 `<rect>`、文字用 `<text>`，不得出现 `<image>` 或 base64 数据。
2. **标定严格来自 meta.json**：像素→数值按给定刻度/范围与轴类型完成；线性轴一次拟合、对数轴按 log10 拟合、比例轴按框高线性映射；横轴恒为线性，不得凭经验另猜刻度。
3. **系列按颜色+类型分离**：每系列按 meta 颜色做掩码，折线取连通主线、竖棒取贴底连通块；图例小块、坐标轴与网格线不得算作数据点。
4. **data.csv 表头固定 `series,x,y`**：series 用 meta 系列名，x/y 为恢复数值，按 series 再按 x 升序；不补造图中看不清的点。
5. **重绘与原图/meta 对应**：figure.svg 的坐标范围、刻度、轴名、系列颜色与图例逐项与 meta.json 及原图一致；识别失败写入 warnings 并如实降级 status。

## 六阶段工作流（按序执行）

### Phase 0：读取输入
读 `/input/case.json` 取 `case_id` 与 `output_contract`；定位图片与 `meta.json` 的实际路径（注意工作目录 `/app/work`，产物写 `/app/output`）。

### Phase 1：执行恢复脚本
运行 `python -X utf8 digitize.py <图片> <meta.json> <输出目录>`；捕获 stdout 的一行 JSON 摘要（系列、点数、轴类型与范围、warnings）。

### Phase 2：脚本内部处理（无需 AI 干预）
meta 归一化 → 检测坐标框（或取 meta 的 plot_box）→ 线性/对数/比例标定 → 按颜色算掩码并用 8 连通域分离系列 → 折线逐列加权中位（补小缺口）、竖棒贴底连通块 → 写 `data.csv` 与 `figure.svg`。

### Phase 3：交付校验
确认 `data.csv` 首行为 `series,x,y`；`figure.svg` 含 `<text>` 且含 `<path>`/`<rect>`，不含 `<image>`/base64；图例、轴名、颜色与 meta 一致。

### Phase 4：组装 result.json
用脚本 stdout 摘要 + `case_id` + `output_contract` 写 `/app/output/result.json`（见下），`status` 取 success/partial/failed。

### Phase 5：交付
`/app/output/` 下写出 `data.csv`、`figure.svg`、`result.json`。

## 输出契约（`/app/output/result.json`）
```json
{
  "case_id": "<原样保留>",
  "output_contract": {"<字段>": "<原样保留值>"},
  "status": "success|partial|failed",
  "task_type": "curve-image-data-recovery",
  "result": {
    "data_csv": "data.csv",
    "figure_svg": "figure.svg",
    "series": [{"name": "", "type": "line|bar", "color": "#rrggbb", "n_points": 0}],
    "x_axis": {"type": "linear", "range": [0, 0]},
    "y_axis": {"type": "linear|log|proportional", "range": [0, 0]}
  },
  "warnings": []
}
```
保留 `output_contract` 全部字段；不新增题目未要求的字段。

## 异常处理
- 图片/meta.json 缺失或 meta 非 JSON：脚本写 stderr 并以非零退出，不崩溃；status=failed，warnings 记原因。
- 轴标定失败（刻度/范围不足且图像检测不到）：退化为框内线性映射并标 partial；仍失败则 status=failed。
- 某系列颜色无法解析或识别不到足够像素：跳过该系列并写 warnings；全部失败标 failed，仍输出表头 data.csv。
- 图例位于绘图区内部造成误检：靠连通域宽度/贴底高度过滤剔除（极少数仍可能残留，标 partial）。

## 最小调用示例（示例，非正式案例结果）
```text
输入：line.png + meta.json（x 线性 0–10，y 对数 10–100000，两系列颜色 #d62728/#1f77b4）。
执行：python -X utf8 digitize.py line.png meta.json ./out
示意输出：out/data.csv 表头 series,x,y，两条曲线各数百点；out/figure.svg 含 <text>/<path>，无 <image>，图例与轴名正确。
```
