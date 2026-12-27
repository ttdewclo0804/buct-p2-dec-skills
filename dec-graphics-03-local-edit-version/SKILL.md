---
name: graphics-local-edit-version
description: 科研图稿局部修改与连续版本保护：先锁定本轮底图版本并解析目标对象、修改要求与保护范围，只对指定元素做颜色/材质/形状/素材替换的局部编辑，未指定内容与科学信息原样保留，连续多轮修改继承已确认结果，交付修改后图稿、前后对照与版本记录。
---

# 科研图稿局部修改与连续版本保护

## 用途与适用条件
对**已有科研图稿**做局部修改：只改输入指定的对象/区域（颜色、材质、形状、替换素材），其余内容原样保留；支持连续多轮修改并保留版本历史与已确认结果。
**不适用（边界）**：不做整图从头重绘；成组文字与语言版本排版归 G04；不凭空捏造或恢复原图中不存在的真实实验细节。

## 输入契约（运行时固定）
- `/input/case.json`（`case_id`、`output_contract`）、`/input/task.md`；材料为原图/底图版本 + 目标对象或区域 + 具体修改说明 + 保护范围 + 本轮应使用的底图版本，必要时附替换素材。
- 先 `ls /input` 并实际读取材料与图片；每轮基于哪一版底图、改哪里、怎么改、哪些不能动，均由输入明确指定。

## 五条硬规则（违反即失败）
1. **只改指定元素**：颜色/材质/形状/替换素材精确落实在目标对象或区域上；不擅自改其他对象、背景、文字、图例、数值。
2. **底图版本锁对**：每轮用输入指定的底图版本（原始图或上一轮已确认输出），不选错版本、不整图重画导致已确认修改丢失。
3. **保护范围不越界**：输入列出的保护区域与非目标内容保持原样；局部编辑只作用于目标边界，不扩散。
4. **不捏造科学内容**：不新增/恢复原图没有的真实实验细节、标签、数值或单位。
5. **可追溯交付**：每轮产出修改后图稿 + 前后对照 + 简明版本记录；`result.json` 记录 base_version、change_records 与 checks。

## 六阶段工作流（按序执行）

### Phase 0：读取输入
`ls /input`；读 `case.json`（取 `case_id`、`output_contract`）与 `task.md`；定位并实际读取原图/底图版本/替换素材等材料文件。

### Phase 1：建立修改清单
从 task 解析本轮 `edit_plan`：base_version、目标对象/区域、修改要求（颜色/材质/形状/素材替换）、保护范围；写成「只改 X、保持 Y」的明确条目。

### Phase 2：锁定底图
按 base_version 选图（首轮=原图；后续轮=对应版本文件），核对文件名/版本号与 task 一致；多轮时确认本轮底图已包含此前全部已确认修改。

### Phase 3：执行局部编辑
调用生图模型做局部编辑（局部重绘/inpainting，给定底图 + 目标区域/元素描述）；提示词写明「只修改 X：…；以下保持原样：背景、坐标轴、图例、其他对象、文字、数值」，必要时用输入随附替换素材。

### Phase 4：核对与融合
对照底图逐项检查：目标是否改对、保护区是否原样、边缘融合是否自然；不符则只对目标区域重做，不动保护区。

### Phase 5：版本与交付
保存本轮修改图（文件名按 output_contract，未指定用 `modified_v<N>.png`）；生成 `before_after_v<N>.png`（左右/上下对照 + 一句说明）与 `version_log.md`（追加本轮记录）；写 `result.json`。

## 输出契约（`/app/output/result.json`）
```json
{
  "case_id": "<原样保留>",
  "status": "success|partial|failed",
  "task_type": "graphics-local-edit-version",
  "result": {
    "base_version": "<本轮底图版本 id/路径>",
    "edited_images": [{"path": "modified_v2.png", "version": "v2", "base_of": "v1"}],
    "before_after": [{"path": "before_after_v2.png", "base": "v1", "edited": "v2"}]
  },
  "sources": [{"location": "<原图/底图/素材文件位置>", "quote": "", "confidence": "high|medium|low"}],
  "uncertainty": ["<保护范围不明/底图版本不明/素材缺失/需人工确认项>"],
  "change_records": [{"round": 1, "base_version": "", "target": "", "before": "", "after": "", "protected_kept": true}],
  "checks": {"target_edited": true, "protected_unchanged": true, "prior_versions_carried": true, "deliverables_complete": true}
}
```
保留 `case_id` 与 `output_contract` 全部字段；`edited_images` 路径与实际产出文件一一对应。

## 异常处理
- 底图版本不明/文件缺失：按 task 指定版本定位；仍不明则用原始图并在 `uncertainty` 说明，不擅自换版。
- 修改溢出保护区：回退，缩小目标区域/加严「保持项」重做局部编辑，不动已确认内容。
- 替换素材缺失：用输入随附素材；缺失则标 `uncertainty`，不自行补造素材。
- 生图/导出失败：`status=partial|failed`，保留现场与已产出文件，记录原因。

## 最小调用示例（示例，非正式案例结果）
```text
输入：case_id="demo"，原图=细胞示意图，task=把左上红色球体改成蓝色立方体、保护=其余细胞器与背景不变，base=原图。
执行：读输入→edit_plan（只改左上球体、保持其余）→锁定原图→局部编辑→核对（球体改蓝立方体、背景与其余细胞器原样）→modified_v1.png + before_after_v1.png + version_log.md + result.json。
示意输出：仅左上球体变为蓝色立方体，其余内容与底图一致；下一轮基于 modified_v1.png 继续修改并追加记录。
```
