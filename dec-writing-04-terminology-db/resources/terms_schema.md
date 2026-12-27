# 术语库数据契约（随包模板，非正式案例结果）

本文件定义 `terms.json / pending.json / sources.json / evidence.json / changes.json / run-log.json` 的字段与状态词表；`summary.md` 为人读摘要，无固定结构。字段名与题面「输出」表一一对应。

## 1. terms.json（正式术语表，仅 `status=collected` 条目）
```json
{
  "version": "1",
  "domain": "多孔材料的气体吸附与孔结构表征",
  "terms": [
    {
      "id": "T001",
      "zh": "比表面积",
      "en": "specific surface area",
      "subfield": "孔结构表征",
      "definition": "单位质量样品具有的表面积（含外表面与孔内表面）",
      "usage_boundary": "数值依赖测试气体与模型（如 BET/N2），不可跨方法直接比较",
      "aliases": ["SSA", "BET 比表面积"],
      "evidence_ids": ["E001"],
      "status": "collected",
      "review": "confirmed"
    }
  ]
}
```
字段：`id` 稳定 ID；`zh/en` 中英文规范表达；`subfield` 子方向；`definition` 简要定义；`usage_boundary` 使用边界；`aliases` 同义词/变体（归一后指向本条目）；`evidence_ids` 证据关联；`status` 收录状态；`review` 评审状态（单独记录，结构检查通过≠学术核验通过）。

## 2. pending.json（待补证表，可为空）
```json
{
  "pending": [
    {
      "id": "P001",
      "zh": "待核对中文候选",
      "en": "candidate_en",
      "subfield": "孔结构表征",
      "reason": "缺全文，无法确认中英概念对应",
      "material_status": "access_failed",
      "evidence_ids": []
    }
  ]
}
```
`reason` 必填；`material_status` 取值见 §7。

## 3. sources.json（来源清单）
```json
{
  "sources": [
    {
      "id": "S001",
      "type": "paper",
      "title": "原文题名",
      "authors": "作者",
      "year": 2026,
      "locator": "来源卡/文件路径",
      "read_scope": "摘要+引言",
      "status": "read",
      "sha256": ""
    }
  ]
}
```
来源卡与 `sources.json` 是同一材料的阅读版与结构化版，不重复计数；`sha256` 有则填，无则留空。

## 4. evidence.json（逐条文献证据）
```json
{
  "evidence": [
    {
      "id": "E001",
      "source_id": "S001",
      "quote": "真实原文短引文（不改写）",
      "locator": "第 2 段 / 表 1",
      "read_scope": "摘要+引言",
      "term_ids": ["T001"]
    }
  ]
}
```
`quote` 必须是真实短摘录，不得编造；`term_ids` 回连正式表条目。

## 5. changes.json（修改记录）
```json
{
  "changes": [
    {
      "id": "C001",
      "term_id": "T002",
      "field": "en",
      "before": "pore volume",
      "after": "total pore volume",
      "reason": "按变更请求统一到规范译名",
      "merged_from": ["T003"]
    }
  ]
}
```
`merged_from` 记录合并去向（被合并条目的旧稳定 ID）；维护场景保留原始版本与稳定 ID。

## 6. run-log.json（运行与维护记录）
```json
{
  "run_log": {
    "case_id": "",
    "input": {"task": "", "files": []},
    "raw_output": [],
    "changes": [],
    "conditions": {"network": "offline", "budget": "", "model": ""},
    "tools": [],
    "unfinished": []
  }
}
```
`unfinished` 记录未完成部分（如未读材料、未取全文）；`raw_output` 保留原始输出，人工修订另记入 `changes`。

## 7. 状态词表
- 收录状态 `status`：`collected`（整理者收录，正式表）/ `pending`（待补证表）。
- 评审状态 `review`：`confirmed` / `needs_review` / `conflict`（译名冲突时用，附双方依据）。
- 材料状态 `material_status`：`missing`（未提供）/ `unread`（已有未读）/ `access_failed`（访问失败）/ `concept_mismatch`（概念确实不对应）。
