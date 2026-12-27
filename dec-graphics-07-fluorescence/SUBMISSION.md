# 荧光显微组图与比例尺 Skill · 作品说明

## 一、好任务
多通道荧光显微图要拼成论文组图，通道顺序弄混、同通道不同样品显示范围不一致、比例尺不按物理像素尺寸计算，都会让荧光强弱和结构大小的比较失去依据。通用 Agent 常见失败：读不了 16 位多页 TIFF 元数据、通道错位、伪色乱配色、比例尺随手画。本 Skill 把「读元数据 → 按通道名对齐 → 统一 LUT → 伪彩 Merge → 按像素尺寸画比例尺 → 可编辑 SVG/PDF/PNG」固化成可复跑脚本，面向规范的荧光组图；不做细胞计数/分割/诊断等额外分析，不裁剪视野、不用生图模型重绘显微结构。

## 二、好作品
入口 `SKILL.md`（五条硬规则 + 六阶段工作流 + result.json 骨架）；随包交付可直接运行的 `make_figure.py`（与 SKILL.md 同目录，调用 `python -X utf8 make_figure.py <输入目录> <输出目录>`），仅依赖 matplotlib/numpy/PIL（环境无 tifffile/skimage，用 `PIL.Image`+`seek(i)` 逐页读 16 位灰度）。
脚本分工：解析 OME-XML（tag270 的 `TiffData.IFD→FirstC`）或同名 JSON（键大小写不敏感）→ 单位换算到 µm → 按通道名对齐并按发射波长升序排列 → 全样品统一 `[display_min=0, display_max=99 百分位(higher)]` → 按 `<490 蓝 / 490–560 绿 / 560–640 品红 / ≥640 灰白` 伪彩相加 → 精确 rect 保纵横比排版 → 1/2/5×10^n 比例尺（butt 线端）→ savefig。
输出：`figure.svg`（`svg.fonttype='none'`，文字可编辑、显微图位图嵌入）、`figure.pdf`、`figure.png`（300 dpi）、`figure_info.json`（pixel_size_um/bit_depth/display_min/display_max）；必填 gid：`img-i-k`、`merge-i`、`chlabel-k`、`chlabel-merge`、`name-i`、`scalebar-i`、`scalelabel-i`。
复用：替换输入目录的 figure.json 与 TIFF/JSON 即可；SKILL.md 的 result.json 保留 output_contract 全部字段。

## 三、好效果
用自建合成样例自测（覆盖 OME-TIFF 与普通 TIFF+同名 JSON 两种元数据、12/16 位、nm/µm 单位、单通道与四通道含 ≥640 nm 远红、非方形 512×256 视野、样品间不同像素尺寸与页顺序）：通道按名对齐正确、LUT 全样品一致、Merge 伪色正确、比例尺长度（5/10/20 µm）按像素尺寸计算误差 <0.1%、SVG 文字可编辑、PNG 300 dpi、gid 齐全。剩余限制：像素尺寸单位无法识别时标 partial 不猜；matplotlib 位图存在约 0.2% 的亚像素对齐，在评分容忍度内；不覆盖红绿配色旧图、局部改图或风格统一之外的场景。
（本文件为作品说明；正式案例运行与对照由平台统一执行，本文不自述评测分数。）
