# 专业领域中英术语库建设 Skill · 作品说明

## 一、好任务
科研写作需要准确、符合领域习惯的中英表达，而人工逐条查文献、核概念、归并同义词耗时且易漏。本 Skill 面向「专业领域中英术语库建设」：输入为已申报领域/子方向的材料（来源卡、旧术语表、建表说明或变更请求），输出为可逐条回溯的结构化中英术语表（术语、标准译名、同义词/变体、子方向、简要定义、使用边界、证据 ID、收录状态）以及待补证表、来源清单、逐条证据、修改记录与运行记录。**明确不处理**：机器翻译系统、全学科覆盖、无来源的术语罗列；无联网，只用随案例提供的离线材料。这个任务值得做，因为它把「积累可靠术语 + 保留核验依据」固化成可复核、可增量维护的链路，直接服务论文写作与术语库长期维护。

## 二、好作品
入口 `SKILL.md` 定义六阶段工作流：读任务与材料 → 整理候选 → 读证据 → 核对概念与译名 → 落表 → 检查关联与保存运行记录。五条硬规则锚定评分重点：术语可回溯证据、先核对概念再定规范译名、归并有依据、材料状态诚实、保留版本与来源。`resources/terms_schema.md` 给出 7 个产物的字段契约与状态词表（`collected/pending`、`confirmed/needs_review/conflict`、`missing/unread/access_failed/concept_mismatch`），供 Agent 照抄并供评审核对。每个案例先读 `/input/case.json` 取 `case_id` 与 `output_contract`，产出 `/app/output/` 下的 `terms.json、pending.json、sources.json、evidence.json、changes.json、run-log.json、summary.md` 与 `result.json`。复用到新案例只需替换 `/input` 材料与领域范围，流程与字段契约不变。

## 三、好效果
本包未在本地跑通 C01–C03（案例材料随平台在运行期注入，工作区无 `environment/cases/` 文件），故不自述评测分数或基准对照。已做验证：① 逐条对照题面「输出」表核对字段契约（稳定 ID、中英文、子方向、定义、使用边界、别名、证据 ID、收录状态，及证据的文献标识/短引文/位置/阅读范围），确认无遗漏；② 按撰写规范核对 `result.json` 只含 `case_id`、`output_contract` 与诚实的状态/来源/不确定性/修改记录，未塞入 `deliverables` 等题外字段；③ 状态词表与题面 `missing/unread/access_failed/concept_mismatch` 及 `collected` 逐字一致。剩余限制：译名冲突与概念核对依赖离线材料质量，材料缺失或仅摘要时只能进待补证表；未做联网检索与全学科覆盖（属明确边界）。

（本文为作品说明；正式三案例运行与对照由平台统一执行。）
