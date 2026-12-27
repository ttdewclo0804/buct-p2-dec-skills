---
name: bilingual-terminology-db
description: 专业领域中英术语库建设与维护：从给定领域材料提取候选术语，核对原文用法与中英概念对应、优先标准译名，归并同义词/变体，逐条绑定可回溯证据（文献标识、原文短引文、位置、阅读范围），产出正式术语表与待补证表及来源/修改/运行记录，交付 terms.json、pending.json、sources.json、evidence.json、changes.json、run-log.json、summary.md 与 result.json。
---

# 专业领域中英术语库建设

## 用途与适用条件
从给定领域材料（来源卡/旧术语表/建表说明/变更请求）提取、核验并维护**可回溯的中英术语表**：每条收录术语含规范中英译名、简要定义、使用边界、别名、证据 ID 与收录状态；证据不足或译名冲突的条目进待补证表并写原因。聚焦一个已申报领域或子方向，也可按已验证领域分别维护。
**不适用（边界）**：不做机器翻译系统或全学科覆盖；不把关键词出现直接当作定义；不编造术语、译名、来源或引文；无联网，只用随案例提供的离线材料。

## 输入契约（运行时固定）
- `/input/case.json`（`case_id`、`output_contract`）、`/input/task.md`；先 `ls /input` 定位并**实际读取**材料，不依据文件名臆测内容。
- 材料随案例变化：建表=`brief.json`+`sources.json`+`source-cards/`；核对=`existing-library.json`+`existing-evidence.json`+`sources.json`+`provenance.json`+`source-cards/`；维护=旧表+原证据+`change-requests.json`+来源索引+来源卡。以实际落盘文件为准。

## 五条硬规则（违反即失败）
1. **每条收录术语必须可回溯证据**：绑定证据 ID（文献标识 + 原文短引文 + 具体位置 + 实际阅读范围）；缺证据不收录，进待补证表。
2. **先核对概念、再定规范译名**：从原文用法确认中英概念对应，优先标准/权威译法；译名冲突时保留双方依据、如实标注，不武断取一。
3. **归并须有依据**：同义词/变体归一写入合并去向与理由；关键词出现≠定义，概念确实不对应才记 `concept_mismatch`。
4. **状态诚实**：材料未提供=`missing`、未读=`unread`、访问失败=`access_failed`；不因数量目标编造条目，不因访问受限编造引文或静默删除条目。
5. **保留版本与来源**：保留原始输出与修订记录；`changes.json` 记录修改前后值与合并去向；来源卡与 `sources.json` 是同一材料，不重复计数。

## 工作流（按序执行）

### Phase 0：读任务与材料
读 `case.json`（取 `case_id`、`output_contract`）与 `task.md`；`ls /input` 定位并读全部材料；记录每份来源的版本、SHA-256 与实际阅读范围。

### Phase 1：整理候选
从旧表/brief/change-requests 提取候选术语；标注子方向；去重并暂记来源位置；明确数量目标但不为达标凑数。

### Phase 2：读证据
逐条读来源卡/证据，摘真实短引文 + 位置 + 实际阅读范围；按 `missing/unread/access_failed` 标记状态。

### Phase 3：核对概念与译名
逐条核对中英概念对应、标准译名、简要定义与使用边界；同义词/变体归一并记录依据；译名冲突标注双方依据；无法确认→待补证表并写原因。

### Phase 4：落表
写 `terms.json`（稳定 ID、中英文、子方向、定义、使用边界、别名、`evidence_ids`、`status=collected`、`review`）、`pending.json`、`sources.json`、`evidence.json`、`changes.json`。

### Phase 5：检查关联
逐条回查 `term→evidence_ids→source→locator`；稳定 ID 不变；无孤儿证据/条目；字段齐全（结构检查通过≠学术核验通过）。

### Phase 6：保存与交付
写 `run-log.json`（公开输入、原始输出、修改记录、执行条件、实际工具、未完成项）、`summary.md`、`result.json`；保留原始输出与修订记录。

## 输出契约（`/app/output/result.json`）
```json
{
  "case_id": "<原样保留>",
  "status": "success|partial|failed",
  "task_type": "terminology-db",
  "result": {
    "terms_file": "terms.json",
    "pending_file": "pending.json",
    "sources_file": "sources.json",
    "evidence_file": "evidence.json",
    "changes_file": "changes.json",
    "run_log_file": "run-log.json",
    "summary_file": "summary.md"
  },
  "sources": [{"id": "", "locator": "", "quote": "", "read_scope": "", "confidence": "high|medium|low"}],
  "uncertainty": ["<缺证据/译名冲突/概念不对应/访问失败/需人工确认项>"],
  "change_records": [{"term_id": "", "field": "", "before": "", "after": "", "reason": ""}],
  "checks": {"terms_traced": true, "pending_reasoned": true, "ids_stable": true, "no_fabrication": true}
}
```
保留 `case_id` 与 `output_contract` 全部字段；各表字段定义与状态词表见 `resources/terms_schema.md`，不新增题目未要求的字段。

## 异常处理
- 来源缺失/访问失败：标 `missing/access_failed`，条目不收录，进待补证表写原因；不编造引文。
- 译名冲突：同时记录各方译法、依据与采用建议，`review=needs_review`；不静默取一。
- 概念不对应/证据不足：记 `concept_mismatch` 或 `evidence_insufficient`，不强行收录。
- 预算不足/材料未读：交付当前结果，`status=partial`，`run-log.json` 记录未完成项与未读材料（`unread`）。

## 最小调用示例（示例，非正式案例结果）
```text
输入：case_id="demo"，材料=source-cards/2 篇文献 + brief（6 个概念），任务=建“多孔材料气体吸附”术语 6 条。
执行：读材料→整理候选→摘引文+位置→核对中英概念/标准译名→归并同义词→落 terms.json/pending.json/evidence.json/sources.json→检查关联→run-log.json/summary.md/result.json。
示意输出：terms.json 6 条（每条含 evidence_ids 与原文短引文）；pending.json 记录 1 条缺全文待补证；无编造条目。
```
