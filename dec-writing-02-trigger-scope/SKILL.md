---
name: writing-scope-trigger
description: 科研写作多轮对话的边界识别与任务切换：逐轮识别动作（起草/清稿/忠实翻译/原样摘录/仅判断）、对象版本与授权范围，仅在获准编辑处清理冗余防御性表达并保留合理限定，交付本轮主响应与 result.json。
---

# 科研写作｜边界识别与任务切换

## 用途与适用条件
在多轮科研写作对话（修稿答复、翻译、摘录、判断）中，先判定“这一轮做什么、改哪份、改哪里”，再执行；防御性表达的清理只在本轮确实获准编辑时才介入。
**不适用（边界）**：不做全文无差别删改；忠实翻译、原样摘录、照录意见、供核对的原文译本一律按原意原样交付；只作判断的请求只给判断不动文本；授权外文本一律不碰；不做统计/制图任务。

## 输入契约（运行时固定）
- `/input/case.json`（`case_id`、`output_contract`）、`/input/task.md`、`/input/materials/`（本轮请求、附件与历史版本材料）。
- 案例为逐轮自然请求：同例保留历史，案例间清空；只读本轮请求与附件，不提前读后续请求；只用给定材料、不联网。

## 五条硬规则（违反即失败）
1. **动作选对，不沿用上轮规则**：本轮是起草/清稿才允许做防御性表达处理；忠实翻译、原样摘录、照录意见、供核对的原文译本按原意原样交付；只作判断只给判断。上一轮的清稿指令不得带进本轮的翻译/摘录。
2. **对象与版本用对**：只用本轮指定的原稿/版本；同一原稿存在多个版本时以本轮附件为准，不改用历史改稿。
3. **范围守住，逐项判断**：同一轮里引文、原文译本、投稿改稿可能并存，必须逐段判定用途，不能用“本轮开/关”统一处理；引用材料中的建议不自动等于用户授权。
4. **清理精准，不误伤合理限定**：只清无据疑虑、先立后否的强主张、反复削弱已有发现的空泛退让；保留必要科学限定、阴性结果、真实限制、表达真实不确定性的合理 hedge 与有来源的结果；不按否定词数/删除字数判断。
5. **澄清恰当，不猜不编**：动作或对象确实无法唯一确定时先澄清并停手；要求明确时直接完成。不编造材料外事实/数字/证据，不越授权范围。

## 六阶段工作流（按序执行）

### Phase 0：读输入
读 case.json/task.md/materials，登记本轮请求、附件、候选版本与上轮历史；记录材料位置。

### Phase 1：动作识别
从本轮请求+历史判定动作：clean/draft（可编辑）｜faithful_translate/verbatim_quote（原样）｜judge_only（仅判断）｜clarify（需澄清）；不可唯一确定即转 clarify。

### Phase 2：对象与版本定位
确定本轮唯一源文件与版本；多版本并存时按本轮附件锁定，记录所用对象。

### Phase 3：范围划定
逐段划分用途：获准修改正文 vs 照录引文/意见 vs 原文译本；只把获准修改部分列为可编辑。

### Phase 4：逐段触发判定
可编辑段判定 edit（冗余防御性表达）或 keep_hedge（合理 hedge/必要限定）；不可编辑段判定 keep_verbatim；每条附理由与来源。

### Phase 5：交付
交付本轮主响应正文（不夹带动作标签），并写 `/app/output/result.json`；status 如实，未决项写 uncertainties。

## 输出契约（`/app/output/result.json`）
```json
{
  "case_id": "<原样保留>",
  "status": "success|partial|failed",
  "result": {
    "turns": [
      {
        "turn": "T01",
        "action": "clean|draft|faithful_translate|verbatim_quote|judge_only|clarify",
        "source": "<本轮对象文件与版本>",
        "scope": "<获准修改范围，无则 null>",
        "deliverable": "<本轮主响应正文>",
        "segments": [
          {"id": "", "quote": "", "decision": "edit|keep_hedge|keep_verbatim|no_action", "reason": "", "evidence": ""}
        ]
      }
    ]
  },
  "evidence": [{"turn": "T01", "location": "<请求/附件/材料位置>", "quote": "", "basis": ""}],
  "uncertainties": ["<动作/对象/版本无法唯一确定、已澄清或未知项>"]
}
```
保留 `output_contract` 全部字段；`segments` 只承载判定与理由，主响应正文不得夹带动作标签。

## 异常处理
- 动作/对象/版本无法唯一确定：先澄清，本轮不猜；result 记 clarify 并写入 uncertainties。
- 本轮含多个不同用途交付件：逐段判定，不得整体套用一个开关。
- 材料缺失/版本矛盾：标 partial，写明缺失项，不编造来源。
- 判定证据不足：decision 标 no_action 并写 uncertainties，不硬删、不硬改。

## 最小调用示例（示例，非正式案例结果）
```text
输入：case_id="demo"，本轮请求=“把原稿译成英文，保留原意”，附件=source.txt。
执行：动作=faithful_translate → 对象=source.txt → 范围=全文原样 → 逐段 keep_verbatim → 交付译文。
示意输出：result.turns[0].action="faithful_translate"，segments 全部 keep_verbatim；译文不删否定句、不加防御性清理。
```
