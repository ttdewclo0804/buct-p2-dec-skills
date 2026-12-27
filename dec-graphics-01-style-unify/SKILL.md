---
name: figure-series-style-unify
description: 系列图素材复用与风格统一：先抽取每张图的受保护科学信息与对象清单，再建立对象→素材映射和统一配色/字体/图标样式表，逐张重绘为可编辑 SVG 与 PNG 预览，新增或替换图稿沿用已确认样式，交付素材对应关系、样式配置与 result.json。
---

# 系列图的素材与风格统一

## 用途与适用条件
把一组系列图稿按给定素材（图标/配色/字体）与参考样式统一对象画法与视觉规则，产出可复用素材对应关系与样式表，使新增/替换图稿沿用已确认规则。
**不适用（边界）**：不自行创造科学内容、数值或结论；不做单张图的全新内容设计；不以“顶刊风格/去 AI 味”为准；不擅改输入给定的科学信息、节点数量、布局朝向。

## 输入契约（运行时固定）
- `/input/case.json`（`case_id`、`output_contract`）、`/input/task.md`。
- 材料：图模板（系列图稿 + 对象科学含义）、可用素材（图标/配色/字体文件或定义）、参考样式要求、对象→素材对应关系；由 case.json/task.md 组织。

## 五条硬规则（违反即失败）
1. **素材用对**：严格按输入的对象→素材映射使用指定图标/配色/字体及数量；不换成“相似”素材，不增删对象。
2. **风格统一**：同一系列内，同一对象在每张图里画法一致、同一语义用同一颜色、字体族与字号层级一致；图标/配色/字体三要素逐图一致。
3. **科学信息不动**：对象数量、布局朝向、标签文字、箭头/连线关系原样保留；只改视觉样式，不改科学含义。
4. **可复用**：输出 `asset_map`（对象→素材）与 `style_config`（配色/字体/图标规则）；新增或替换图稿时先读样式表沿用，不重定规则。
5. **真实交付**：生成真实可编辑 SVG + PNG 预览（按 `output_contract`），不写文字建议冒充；result.json 如实反映状态与限制。

## 六阶段工作流（按序执行）

### Phase 0：读输入
`ls /input /app`；读 `/input/case.json`（取 `case_id`、`output_contract`）、`/input/task.md`；定位并实际读取图模板、素材、参考样式、对象说明。不按文件名臆测内容。

### Phase 1：抽取受保护信息
对每张图模板记录 `protected_content`：对象清单（id/科学名称/数量）、标签文字、布局朝向、箭头/连线关系；这些只做风格统一，不做内容改动。

### Phase 2：建立统一规则
从参考样式与素材提取 `asset_map`（对象 id→图标/素材文件、数量）与 `style_config`（语义色板、字体族/字号层级、线宽/箭头/图标样式），模板见 `resources/`；所有图共用同一套。

### Phase 3：逐张统一绘制
按 `asset_map`+`style_config` 重绘每张图为分层可编辑 SVG（命名图层、文字可编辑），同一对象复用同一素材/颜色/字体；渲染 PNG 预览；新增/替换图稿沿用已确认规则。位图模板按 `protected_content` 用矢量重绘，不把位图整体嵌入 SVG 冒充矢量。

### Phase 4：校验
逐图核对：对象数量/标签/关系与 `protected_content` 一致；图标/配色/字体与 `asset_map`/`style_config` 一致；无素材错配、遗漏或多余对象；不一致回 Phase 3 修正。

### Phase 5：交付
写 `/app/output/`：`figure_{i}.svg` + `figure_{i}.png`、`asset_map.yaml`、`style_config.yaml`、`result.json`；产物文件名以 `output_contract` 为准。

## 输出契约（`/app/output/result.json`）
```json
{
  "case_id": "<原样保留>",
  "status": "success|partial|failed",
  "task_type": "figure-series-style-unify",
  "result": {
    "figures": [{"file": "figure_01.svg", "preview": "figure_01.png", "objects": 0}],
    "asset_map": "asset_map.yaml",
    "style_config": "style_config.yaml"
  },
  "sources": [{"location": "", "quote": "", "confidence": "high|medium|low"}],
  "uncertainty": [],
  "change_records": [{"element": "", "before": "", "after": "", "reason": ""}],
  "checks": {"assets_correct": true, "style_unified": true, "content_preserved": true, "deliverables_ok": true}
}
```
保留 `output_contract` 全部字段；不新增 `deliverables` 等未要求字段；产物命名以 case.json 的 `output_contract` 为准。

## 异常处理
- 素材文件缺失/损坏：标 uncertainty，用参考样式已给定义的最小等价实现并记 change_records，不自行换素材。
- 对象→素材映射歧义/缺失：标 uncertainty 待确认，不猜。
- 字体缺失/中文乱码：改用系统可用字体并在 style_config 记录；导出失败标 partial 保留现场。
- 图模板与素材数量不符：以模板科学信息为准，不一致写 change_records，不删节点凑数量。

## 最小调用示例（示例，非正式案例结果）
```text
输入：case_id="demo"，材料=两张流程图模板 + 图标/色板/字体定义 + 参考样式。
执行：读输入→抽取受保护信息→建 asset_map/style_config→逐张 SVG 重绘+PNG→校验→交付。
示意输出：两张 figure_*.svg 同一图标/配色/字体，节点与关系原样保留；asset_map.yaml、style_config.yaml、result.json 可复用。
```
