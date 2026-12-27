---
name: relationship-diagram-arrow-correction
description: 关系图箭头校正与版面重排：以输入给出的节点关系清单和正确箭头方向与含义为唯一基准，核对并修正原图连错或反向的箭头，再按目标横/竖版重排节点、标签与连线避免遮挡，交付实际修改后的关系图图片、修改说明与 result.json。
---

# 关系图的箭头校正与版面重排

## 用途与适用条件
对已有科研流程图/框架图/机制示意图做**改图**：输入原图图片 + 节点与关系清单 + 正确箭头方向与含义 + 目标版面要求，输出箭头与版面均修正、可直接使用的图稿。
**不适用（边界）**：不负责从图中发现新机制或判断科学结论；不做统计图、海报美化、论文排版；不得靠删除节点/标签/关系腾空间。

## 输入契约（运行时固定）
- `/input/case.json`（`case_id`、`output_contract`）、`/input/task.md`；材料为原图图片 + 节点与关系清单 + 正确箭头方向与含义 + 目标版面（横/竖）+ 允许修改范围。
- 正确关系由输入直接给出；待修正的错误连线位置、箭头方向类型、横竖版要求随案例变化。

## 五条硬规则（违反即失败）
1. **以输入清单为唯一正确基准**：节点、关系、箭头方向与含义只来自输入；不自行推断、不反向改清单。
2. **箭头端点与方向逐条正确**：每条关系 from→to、箭头指向与含义逐条对齐；修正连错对象与反向箭头，不留断头或错指箭头。
3. **内容完整、不删不改**：节点、标签、关系数量与文字完整保留；不许删节点/标签/关系腾空间。
4. **版面符合目标且清楚可读**：按横/竖版重排，节点、标签、连线无重叠遮挡、无杂乱交叉；标签清晰不截断。
5. **交付可直接使用**：输出实际修改后的图片（非建议稿/草图），附修改说明与 result.json。

## 六阶段工作流（按序执行）

### Phase 0：读输入
读 `/input/case.json`（取 `case_id`、`output_contract`）与 `/input/task.md`；实际读入原图、节点与关系清单、正确箭头方向与含义、目标版面、允许修改范围。

### Phase 1：建立正确关系基准
从输入清单抽取 `nodes`（id/标签）与 `relations`（id/from/to/方向/含义）作为唯一正确基准；记录允许修改范围。

### Phase 2：核对手稿
读原图识别节点、标签、每条连线及其箭头方向与端点；与基准逐条比对，列出连错、反向、遗漏、遮挡/交叉问题，形成 `change_list`。

### Phase 3：版面规划
按目标横/竖版规划节点排布与连线走向，保证不重叠、不遮挡、无交叉；改动范围外元素保持不动。

### Phase 4：生成修改图
基于原图用生图模型编辑：按 `change_list` 修正箭头端点/方向、重排节点与标签；逐处或分块改，逐步逼近，不新增不删除元素。

### Phase 5：验证与修正
重新读生成图，逐条核对节点/关系/箭头方向/含义/版面；未通过项继续局部修改，直至全部通过或标 partial。

### Phase 6：交付
输出 `/app/output/`：`relationship_diagram_corrected.png`（修改后图稿）、`modification_notes.md`（修改说明）、`result.json`。

## 输出契约（`/app/output/result.json`）
```json
{
  "case_id": "<原样保留>",
  "status": "success|partial|failed",
  "task_type": "relationship-diagram-arrow-correction",
  "result": {
    "image": {"output_file": "relationship_diagram_corrected.png", "width_px": 0, "height_px": 0},
    "notes_file": "modification_notes.md",
    "nodes": [{"id": "", "label": ""}],
    "relations": [{"id": "", "from": "", "to": "", "direction": "", "meaning": ""}],
    "layout": {"orientation": "horizontal|vertical"}
  },
  "change_records": [{"element": "", "before": "", "after": "", "reason": ""}],
  "uncertainty": ["<标签不可辨/清单歧义/需人工确认项>"],
  "checks": {"arrows_correct": true, "direction_correct": true, "labels_clear": true, "content_complete": true, "layout_compliant": true, "figure_usable": true}
}
```
保留 `output_contract` 全部字段；`result.image.output_file`、`modification_notes.md` 与磁盘文件逐一对应。

## 异常处理
- 原图标签模糊/不可辨：按清单文字回写标签并记入 `uncertainty`；不删节点。
- 输入清单与原图关系不一致：以清单为正确基准改图，不反向改清单。
- 单次生成未通过核对：回退上一版继续局部修改；多次失败标 `partial` 保留最优版。
- 生成图出现新增/丢失元素：按“不新增不删除”回改，直至与清单一致。

## 最小调用示例（示例，非正式案例结果）
```text
输入：case_id="demo"，原图=三节点横版关系图（B→A 箭头反向、C 连线错连），清单=A←B、B→C，目标=竖版。
执行：读输入→正确基准→核对手稿标出 2 处错误→竖版重排→生图修正→复读核对→交付。
示意输出：relationship_diagram_corrected.png 箭头端点/方向与清单一致、竖版无遮挡；modification_notes.md 记录 2 处修改。
```
