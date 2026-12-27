---
name: fluorescence-microscopy-figure
description: 荧光显微组图与比例尺：读取多页 16 位灰度 TIFF 与 OME-XML/同名 JSON 元数据，按通道名对齐并按发射波长排布，统一灰度显示范围、伪彩合成并按物理像素尺寸绘制比例尺，交付 figure.svg/pdf/png、figure_info.json 与 result.json。
---

# 荧光显微组图与比例尺

## 用途与适用条件
把多样品、多通道 16 位灰度荧光显微 TIFF 排成一行一样品、一列一通道（通道数 ≥2 时末列加 Merge）的组图，并按元数据物理像素尺寸绘制比例尺。
**不适用（边界）**：不做细胞计数/分割/病理诊断等额外分析；不裁剪视野、不非等比拉伸；禁止用生图模型重绘或篡改真实显微结构。

## 输入契约（运行时固定）
- `/input/case.json`（`case_id`、`output_contract`）、`/input/task.md`；材料为 `figure.json`（`width_cm` 8.3/17.1、`samples[]`）+ 多页 16 位灰度 TIFF。
- 元数据二选一：OME-XML（TIFF `ImageDescription` tag 270，含 `Pixels` 的 `PhysicalSizeX`/`PhysicalSizeXUnit`(默认 µm，可能 `&#181;`)/`SignificantBits`(默认 16)，`Channel` 的 `Name`/`EmissionWavelength`，`TiffData` 的 `IFD→FirstC`）；或同名 `.json`（键大小写不敏感，`Channels[]`）。
- 像素尺寸范围 0.065–0.5 µm，单位 `nm/µm/μm/um`；页顺序可能随样品变化，须按通道名对齐。

## 五条硬规则（违反即失败）
1. **通道与伪色合并正确**：按通道名把页对齐到通道，按发射波长升序排布列；合成图伪色 `<490 蓝(0,0,1) / 490–560 绿(0,1,0) / 560–640 品红(1,0,1) / ≥640 灰白(1,1,1)`，通道相加、禁红绿配色。
2. **统一线性显示范围**：同通道全样品用同一 `[display_min, display_max]`，`display_min ≤ 合并中位数`、`display_max ≥ 合并 99 百分位`，灰度线性映射。
3. **比例尺准确**：每样品按各自 `PhysicalSizeX` 绘制，长度取 `1/2/5×10^n` 整数、占所在图宽 8%–40%，单位 `µm` 或 `nm`（禁 `um`），可见长度误差 <1%。
4. **排版与标注规范**：一行一样品、一列一通道；文字 6–8 pt；完整视野、原纵横比（误差 <1%），不裁剪/翻转/旋转。
5. **产物与记录一致**：`figure_info.json` 的 pixel_size/bit_depth/display 与图中实际映射、`figure.json` 样品顺序、图上列顺序一致；必填 `gid` 齐全。

## 六阶段工作流（按序执行）

### Phase 0：读输入
读 `/input/case.json`（取 `case_id`、`output_contract`）与 `/input/task.md`，定位 `figure.json`、各 TIFF/元数据；实际读文件后再动手。

### Phase 1：解析元数据
PIL 打开 TIFF 读 `tag_v2[270]` 的 OME-XML（用 `TiffData.IFD→FirstC` 建立页→通道映射），否则读同名 JSON（键大小写不敏感）；单位统一换算到 µm，位深取 `SignificantBits`。

### Phase 2：读页并对齐通道
`Image.open(...)`+`seek(i)` 逐页读 16 位灰度数组；按通道名对齐，按发射波长升序确定列序。

### Phase 3：统一显示范围
同通道全样品合并像素算 `display_max = 99 百分位(method=higher)`、`display_min = 0`（满足 ≤ 中位数）；全样品复用同一 LUT。

### Phase 4：伪色与排版
Merge = 各通道按各自 LUT 归一化后乘伪色求和（clip 0–1）；`aspect='auto'`+精确 rect 保证原纵横比，`interpolation='nearest'`；文字 6–8 pt。

### Phase 5：比例尺
每样品算图宽 µm，选 1/2/5×10^n 且占图宽 8%–40%，以 butt 线端绘制在该样品首幅图内，标 `值+µm/nm`。

### Phase 6：运行脚本与交付
运行 `python -X utf8 make_figure.py <输入目录> <输出目录>`（脚本与 SKILL.md 同目录）产出 `figure.svg`（`svg.fonttype='none'`，文字可编辑）、`figure.pdf`、`figure.png`（300 dpi）、`figure_info.json`；核对 gid/比例尺/LUT 一致后写 `result.json`。

## 输出契约（`/app/output/result.json`）
```json
{
  "case_id": "<原样保留>",
  "status": "success|partial|failed",
  "task_type": "fluorescence-microscopy-figure",
  "result": {
    "figures": {"svg": "figure.svg", "pdf": "figure.pdf", "png": "figure.png", "info": "figure_info.json"},
    "n_samples": 0, "n_channels": 0, "merge_rendered": true
  },
  "sources": [{"file": "<figure.json|*.tif|*.json>", "field": "PhysicalSizeX|EmissionWavelength"}],
  "uncertainty": ["<元数据缺失/单位不明/通道缺失需人工确认项>"],
  "change_records": [{"item": "", "before": "", "after": "", "reason": ""}],
  "checks": {"channel_color_merge_ok": true, "lut_consistent": true, "scalebar_ok": true, "layout_ok": true, "info_matches_figure": true}
}
```
保留 `case_id` 与 `output_contract` 全部字段，不新增无关字段。

## 异常处理
- 元数据缺失/单位不可辨：报错并标 `partial`，不猜像素尺寸、不画假比例尺。
- 样品缺通道/页数不符：按名对齐失败标 `partial` + `uncertainty`，不硬凑。
- 缺 `make_figure.py` 或运行失败：按本文件规则用 matplotlib/numpy/PIL 重写等价脚本，读 stderr 修复后重跑（环境无 tifffile/skimage，用 PIL seek 读页）。
- 自检不通过（比例尺长度、gid、LUT 一致性）：修脚本重跑，不改数据。

## 最小调用示例（示例，非正式案例结果）
```text
输入：case_id="demo"，figure.json 宽 17.1cm、2 样品 Control/siRNA，ctrl.ome.tif + sirna.tif(+sirna.json)。
执行：解析元数据→按名对齐通道→统一 LUT→伪彩 Merge→排版→比例尺→savefig→自检→result.json。
示意输出：figure.svg/pdf/png + figure_info.json；DAPI(蓝)/FITC(绿)/Cy3(品红)+Merge；比例尺 5 µm、10 µm；gid img-1-1…scalebar-2 齐全。
```
