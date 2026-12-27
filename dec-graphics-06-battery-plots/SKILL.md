---
name: battery-charge-discharge-cycling-plots
description: 电池充放电与循环性能作图：解析不同列名/单位的测试 CSV 与 JSON 配置，识别充放电工步、换算比容量、按配置计算容量保持率与库仑效率，合理跳过缺失圈，交付符合电化学规范的可编辑 figure.svg（chg/dchg/cyclabel/retention/ce 等 gid 齐全）与 result.json。
---

# 电池充放电与循环性能作图

## 用途与适用条件
把电池测试长表 CSV 按 JSON 作图配置，生成「充放电曲线（电压-比容量）+ 循环性能（容量保持率/库仑效率-循环圈数）」双图，交付可编辑 `figure.svg`（+ PNG 预览）与 `result.json`。
**不适用（边界）**：只收 UTF-8 逗号分隔 CSV，不做市售测试仪私有二进制原始格式；不补造缺失测量；不改换配置指定的指标口径；不做统计建模与期刊美化。

## 输入契约（运行时固定）
- `/input/case.json`（`case_id`、`output_contract`）、`/input/task.md`；材料为 CSV 测试记录 + JSON 作图配置。
- 配置字段：`active_mass`、`active_mass_unit`(mg|g)、`cycles[]`、`retention_base_cycle`、`retention_of`(discharge|charge)、`coulombic_efficiency`(discharge/charge|charge/discharge)、`width_cm`(8.3|17.1)。
- 脚本入口（评测器直接运行，不现写脚本）：`python -X utf8 plot_cycles.py <数据.csv> <要求.json> <输出目录>`；仅用 numpy/pandas/matplotlib，无外网，单案例 ≤120s。

## 五条硬规则（违反即失败）
1. **工步识别正确**：圈号列变体 Cycle ID / Cycle_Index / cycle number / Cycle / 循环号；工步列变体 Step Type / 工步状态，值 CC_Chg/CV_Chg/CC_DChg/Rest、Charge/Discharge/Rest、恒流充电/恒流放电/静置；工步列缺失时按电流符号判别（放电为负、静置为 0）。
2. **单位与比容量正确**：单位写在列名中（V/mV、A/mA、Ah/mAh 等），先换算再算；比容量 = 容量(mAh) ÷ 活性物质量(g)（mg→g 除 1000）；同一圈恒流+恒压充电拼接为一条从 0 比容量起的连续曲线，严格剔除静置段。
3. **指标严格按配置**：保持率基准圈、`retention_of`、容量类型、库仑效率定义逐条服从 JSON，不擅自改口径。
4. **缺失不补造**：缺圈跳过且不残留标注；缺圈或半圈缺失时不画该圈 CE 点、不画缺失半圈的保持率点。
5. **出图合规**：`plt.rcParams['svg.fonttype']='none'`、Arial、5–7 pt、线性轴；标注物理量与单位（mAh g⁻¹、V、Cycle number、Capacity retention (%)、Coulombic efficiency (%)）；必填 gid：`chg-<n>`、`dchg-<n>`、`cyclabel-<n>`、`retention`、`ce`。

## 六阶段工作流（按序执行）

### Phase 0：读输入
`ls /input /app`；读 `case.json`（取 `case_id`、`output_contract`）与 `task.md`；定位并实际读取 CSV 与 JSON 配置。

### Phase 1：列识别
按列名变体定位圈号/工步/电压/电流/容量列；解析列名内单位；判断容量为单列（每工步归零）或充/放双列（每圈累计）。

### Phase 2：工步与换算
逐行判 charge/discharge/rest（工步词表 → 电流符号回退）；V/mV、A/mA、Ah/mAh 统一换算；逐圈累计比容量与充/放容量。

### Phase 3：指标计算
按配置计算比容量、容量保持率（基准圈 = 100%）、库仑效率（discharge/charge 或 charge/discharge）；缺失按硬规则 4 跳过。

### Phase 4：出图
运行 `plot_cycles.py`，写 `figure.svg`（必填）+ `figure.png`（预览）；脚本 stdout 输出 `plotted_cycles / skipped_cycles / metrics / warnings` 摘要。

### Phase 5：交付
写 `/app/output/figure.svg`、`figure.png`、`result.json`（见下）；核对 gid 与文件实存。

## 输出契约（`/app/output/result.json`）
```json
{
  "case_id": "<原样保留>",
  "output_contract": { "<case.json 中原样保留的全部字段>": "" },
  "status": "success|partial|failed",
  "result": {
    "figure": "figure.svg",
    "plotted_cycles": [1, 2, 5, 10],
    "skipped_cycles": [],
    "metrics": {"specific_capacity_unit": "mAh/g", "retention_base_cycle": 1, "retention_of": "discharge", "coulombic_efficiency": "discharge/charge"}
  },
  "sources": [{"location": "", "quote": "", "confidence": "high|medium|low"}],
  "uncertainty": ["<缺失圈/半圈缺失/列名或单位无法识别>"],
  "change_records": [{"field": "", "before": "", "after": "", "reason": ""}]
}
```
保留 `output_contract` 全部字段；不新增额外字段。

## 异常处理
- 圈号/电压/容量列或 `active_mass` 缺失：`status=failed`，写清原因，不造数据。
- 列名/单位无法识别：保留原值 + `uncertainty`，工步用电流符号回退，不猜换算系数。
- 缺圈/半圈缺失：按硬规则 4 跳过并写入 `uncertainty`。
- 字体缺失/导出失败：`status=partial` 保留现场，stderr 记录原因。

## 最小调用示例（示例，非正式案例结果）
```text
输入：case_id="demo"，材料 data.csv（Cycle ID/Step Type/Voltage(V)/Current(mA)/Capacity(mAh)）+ req.json。
执行：python -X utf8 plot_cycles.py data.csv req.json out → out/figure.svg + figure.png + stdout 摘要。
示意输出：figure.svg 含 chg-1..、dchg-1..、cyclabel-1..、retention、ce 的 gid；比容量单位 mAh g⁻¹；缺圈 99 被跳过、不残留标注。
```
