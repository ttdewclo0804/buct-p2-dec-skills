---
name: graphics-bilingual-typesetting
description: 科研图稿文字修正与中英双语排版：按输入给定的正确文字、中英对照表与字体要求逐标签核对替换，合理换行、字号、对齐与避让，只改文字不改图形与数据对象，交付修正后的图稿、标签核对/修改说明与合规 result.json。
---

# 科研图稿文字修正与中英双语排版

## 用途与适用条件
修正科研图稿中的文字标签：拼写错误、数字/单位/科学符号不规范、短标签换长标签，以及中文/英文/中英双语版本排版。
**不适用（边界）**：不自行翻译科学术语、不决定专业中英对照（均由输入给定）；不因版面紧张擅自删除科学限定语；不把要求保持英文的图稿改成中文；不做统计图数值计算与海报/封面美化。

## 输入契约（运行时固定）
- `/input/case.json`（`case_id`、`output_contract`）、`/input/task.md`；材料为原图 + 目标标签及其位置/对应对象说明 + 准确的替换文字或已确认中英对照表 + 字体要求。
- 替换文本、专业术语中英对照、目标语言版本（zh/en/bilingual）全部以输入为准；先实际读取原图与任务材料再动手。

## 五条硬规则（违反即失败）
1. **文字只来自输入给定**：拼写、数字、单位、上下标、希腊字母、化学式、科学符号逐字照抄；不自创翻译、不改写术语、不删限定语。
2. **语言版本严格符合要求**：只生成输入要求的 zh/en/bilingual 版本，不多做未要求的语言版本；不因任务提示语言擅自改语言。
3. **排版清楚易读**：字体按输入要求（中文/西文分开）；长标签在词、术语或单位处断行，不拆词不拆单位；字号层级与位置合理，不重叠、不拥挤、不遮挡关键图形。
4. **非文字内容保持不变**：图形结构、颜色、箭头/连线/指示关系、图例与数据对象原样保留，只改目标标签。
5. **交付真实且可核对**：输出实际修正后的图稿 + 标签核对/修改说明 + result.json；每处改动可回溯到输入来源。

## 六阶段工作流（按序执行）

### Phase 0：材料解析
读原图、任务说明、替换文字/中英对照表、字体要求；列出全部目标标签及其位置/对应对象；记录原图基线（只读不改）。

### Phase 1：标签核对清单
逐标签记：id、位置/对象、原文、目标文、语言版本、字体；重点核对数字、单位（大小写/上下标/空格）、希腊字母、化学式与特殊符号。

### Phase 2：排版方案
字体：中文用输入指定中文字体（缺省退回系统可用中文字体），西文/数字/单位用输入指定西文字体；换行：长标签在词边界、术语或单位处断行；对齐：双语版中英对照一致（并列或上下统一）；字号层级：标签/坐标轴/图例层级一致且最小字号可读；避让：标签不压图形、箭头与数据点。

### Phase 3：非文字基线
明确「不可改」范围（图形、颜色、连线、箭头、图例、数据对象），作为改后核对的对照基准。

### Phase 4：生成修正图稿
调用生图模型，仅按清单改文字，不重绘非文字内容；输出 `/app/output/figure_updated.png`（对应要求的语言版本）。

### Phase 5：自检与核对
对比原图与改后图：文字逐字核对、语言版本、排版（换行/对齐/无乱码/无遮挡）、非文字内容不变；不符则迭代修正，不靠删标签腾空间。

### Phase 6：交付
写 `/app/output/`：`figure_updated.png`（更新后图稿）、`label_check.md`（逐标签核对 + 修改说明 + 非文字保持不变核对）、`result.json`（见下）。

## 输出契约（`/app/output/result.json`）
```json
{
  "case_id": "<原样保留>",
  "status": "success|partial|failed",
  "task_type": "graphics-bilingual-typesetting",
  "result": {
    "target_language": ["<zh|en|bilingual>"],
    "labels": [{"id": "", "location": "", "before": "", "after": "", "language": "", "font": "", "wrap": "", "align": "", "status": "ok|uncertain"}],
    "figures": [{"source_file": "figure_updated.png", "format": "png", "dpi": 300}]
  },
  "sources": [{"location": "<task.md/中英对照表条目>", "quote": "", "confidence": "high|medium|low"}],
  "uncertainty": ["<字体不可用/位置重叠需人工确认项>"],
  "change_records": [{"label": "", "before": "", "after": "", "reason": ""}],
  "checks": {"text_exact": true, "language_matches": true, "layout_readable": true, "non_text_preserved": true, "figure_usable": true}
}
```
保留 `case_id` 与 `output_contract` 全部字段。

## 异常处理
- 字体缺失/中文乱码：改用系统可用中文字体并记入 `change_records`/`uncertainty`。
- 长标签拥挤或遮挡：缩小字号或换行/移位，不改文字内容、不删科学限定语。
- 输入中替换文字与中英对照表不一致：以输入给定口径为准，标 `uncertainty` 不猜。
- 某标签位置/对象无法定位：标 `partial` + `uncertainty`，不凭空放置、不误改其他标签。

## 最小调用示例（示例，非正式案例结果）
```text
输入：case_id="demo"，原图标签 "Temperatrue (k)"，任务=修正拼写并出中英双语。
执行：解析→清单→排版（Temperature (K) 大写、双语并列对齐）→基线→生成→自检→交付。
示意输出：figure_updated.png 中 "温度 Temperature (K)" 正确、双语对齐、曲线与图形不变；label_check.md 记录逐处修改；result.json checks 全 true。
```
