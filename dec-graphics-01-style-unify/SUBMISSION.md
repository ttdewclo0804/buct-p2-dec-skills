# 系列图的素材与风格统一 Skill · 作品说明

## 一、好任务
一套论文/汇报里常有多张科研插图，同类对象画法不一、配色字体不一致，新增或替换一张图就得重调视觉细节。通用 Agent 常见失败：用“相似”素材顶替指定素材、每张图各画一套配色/字体、重绘时顺手改动节点数量或标签、只给文字建议不产出可复用配置。本 Skill 面向“系列图的素材与风格统一”：输入图模板 + 可用素材（图标/配色/字体）+ 参考样式，产出统一后的系列图 + 可复用素材对应关系与样式表 + result.json。不处理：自行创造科学内容/数值/结论、单张图全新内容设计、“顶刊风格/去 AI 味”评判；不改动输入给定的科学信息、节点数量与布局朝向。

## 二、好作品
入口 `SKILL.md`：六阶段（读输入→抽取受保护信息→建统一规则→逐张统一绘制→校验→交付），五条硬规则对应四项评分维度（素材用对、风格统一、科学信息不动、可复用、真实交付）。`resources/asset_map_template.yaml` 与 `resources/style_config_template.yaml` 给出对象→素材映射和配色/字体/图标规则的可复用骨架，Agent 按模板填充并写入 `/app/output/`。输出：`figure_{i}.svg`（分层可编辑）+ `figure_{i}.png`（预览）、`asset_map.yaml`、`style_config.yaml`、`result.json`（case_id + output_contract 全部字段 + 诚实 status/sources/uncertainty/change_records/checks，不塞 deliverables）。新增或替换图稿时先读 asset_map/style_config 沿用已确认规则，即可保持系列一致。

## 三、好效果
本 Skill 尚未在平台正式案例上运行，正式三/四案例运行与对照由平台统一执行，本文不自述评测分数。设计上已覆盖四类风险：素材用对（对象→素材一一绑定、数量核对）、风格统一（同一对象同一图标/颜色/字体）、科学信息不动（protected_content 抽取 + 逐图核对）、可复用（asset_map/style_config 外置为独立 YAML）。已知限制：位图模板的重绘精度受素材分辨率与对象复杂度影响；位图图标无法无损矢量化时按参考样式做等价矢量重绘并记 change_records；复杂案例需在 64 请求/900s 预算内取舍，先保每个案例产出基础交付物。
