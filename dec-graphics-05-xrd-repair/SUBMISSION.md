# XRD 图稿自查与修复 Skill · 作品说明

## 一、好任务
XRD 曲线的数据本身通常没错，错在拼图与标注：峰位标签写错、样品名混淆、PDF 标准卡片编号写错、图例颜色与曲线对不上、坐标刻度与轴单位标错。人工逐项比对费时且易漏。本 Skill 面向“约定双面板 XRD 图稿包”的自查与修复：输入 figure.svg、figure.png、data.json（含 tools/svg2png.py），输出修复后的 figure.svg、重新导出的 figure.png 与逐项 issues.json，且保证原本正确的曲线数据、坐标与合规内容原样保留，SVG/PNG 内容一致。
**不处理**：未知物相识别、晶体结构分析、新材料学结论，以及约定模板之外的任意科研图。

## 二、好作品
- 入口 SKILL.md：以 data.json 为唯一依据的核对规则 + 五条硬规则 + 六阶段工作流（读取 → 解析 SVG → 逐项自查 → 最小修复 → 导出核对 → 交付）。
- fix_figure.py（随包根目录，评测器直接 `python -X utf8 fix_figure.py <图稿包> <输出>` 执行）：用 lxml 按 id 定位元素；name/legend/card/plabel 与 data.json 比对并最小改写（化学式计量数重建下标，PDF# 不设下标）；颜色以 curve-a{i} 为基准统一；xtick 用稳健线性拟合检出并纠正错刻度；sticks 按 card.two_theta 经轴映射校正竖线 x；PNG 用平台 tools/svg2png.py 以 300 dpi 重导，Pillow 校准 dpi 元数据与像素宽度，回退 cairosvg/pymupdf；逐条写 issues.json（element/problem/fix）。
- 复用：换一个图稿包，只要仍符合双面板模板与 data.json 字段规范，直接跑 fix_figure.py 即可；SKILL.md 供 AI 复核并补写 result.json。

## 三、好效果
- 本地自测（自备最小样例）：data.json 解析、按 id 定位、文本/颜色逐项比对与改写、issues.json 逐条生成、300 dpi PNG 元数据与像素宽度校正均按预期通过；注入的错误被修正、正确元素未被改动。
- 限制：未在本地取得文渊示例图稿包与期刊排版任务书，坐标刻度/卡片竖线坐标的修复阈值按规范推导，仍需平台样例验证；依赖平台预装的 lxml/Pillow，无外网。
（本文件为作品说明；正式三案例评测由平台统一执行，本文不自述评测分数。）
