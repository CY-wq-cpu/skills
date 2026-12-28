---
name: image-to-editable-ppt
description: "把任意图片（PPT 截图、海报、网页截图、信息图、手机拍的屏幕照片）还原成一份尽量一模一样的可编辑 PPTX：文字是真文本框、色块线条是原生形状、只有照片插画才保留为图片。用户说“图片转 PPT”“图转可编辑 PPT”“截图还原成 PPT”“照着这张图做一页 PPT”“把这张海报做成能改的幻灯片”时使用。"
---

# 图片转可编辑 PPT

输入一张图，输出一页 `.pptx`：**看着尽量像原图，里面每段字都能双击改**。

## 四条硬规矩

1. **文字一字不差照抄。** 不翻译、不改写、不润色、不补充原图没有的内容。图里看不清的字不要编，先在交付说明里标出来问用户。
2. **先归类，再写 spec。** 动手前先把图里的东西分进三个筐：背景 / 前景素材（照片、插画、图标）/ 原生元素（文字、形状、线）。每个素材怎么落地想清楚了，再写 `spec.json`。
3. **能做成原生元素的绝不贴图。** 文字一律用文本框，矩形/圆角/圆/线/箭头/多边形用 PPT 形状。只有照片、插画、小图标、复杂图表这类形状拼不出来的，才留成图片。
4. **生图只负责“干净”，不负责“重新设计”。** 改图的唯一用途是去字、修补背景、把图标单独画成素材图。不要让生图重画版面。

## 流程

### 第 0 步：建工作目录

在项目目录下建一个工作目录，例如 `img2ppt_<短名>/`，把原图存成 `input.png`。后续的 `spec.json`、中间图、`assets/`、`out.pptx`、`preview/` 都放这个目录。

### 第 1 步：看图

直接看图（用户消息里的图或本地文件都行），然后过一遍：

- 图是正的还是斜拍的？斜拍/带桌面背景的屏幕照片：先用图片编辑工具把画面拉正、裁掉屏幕以外的部分，再继续。一图拼了多页：先切分成单页，每页各走一遍。
- 列出图里**每一段文字**（标题、副标题、正文、数字、英文、页码、注释），全部记下来，确认不漏字、不错字。
- 跑一次 `probe_image.py` 看尺寸、主色，顺便对关键位置取色：

```bash
python3 <skill>/scripts/probe_image.py input.png --at 120,95 --at 500,480
```

（坐标是 0–1000 网格：把图横竖各想成 10 份，100 一份。图片是 RGBA 透明底的话，`probe_image.py` 会告诉你透明占比，透明在 PPT 里按什么底色显示要先定。）

### 第 1.5 步：填元素归类清单（inventory）

写 `inventory.json`（或先在笔记里列清楚），把图里每样东西分进三个筐，**先决定每个素材的来源，再开始写 spec**：

| 类别 | 放什么 | 怎么落地 |
|---|---|---|
| 背景 background | 纯色、色块、渐变、整张照片底 | 纯色/简单色块 → `solid` 或 `rect`；纯色透明底 → 选一个底色（多半是白）；照片/纹理 → 见第 2 步 |
| 前景素材 foreground_assets | 照片、插画、图标、Logo、徽章、装饰图形 | 照片/插画 → `picture` 从（去字后的）干净图裁一块；小图标/徽章 → 第 2.5 步切成透明 PNG 后当 `icon`；能拆成简单几何的（三角、圆、箭头、多边形）→ 原生形状或 `polygon` |
| 原生元素 native | 所有文字、简单形状、线、表格 | 文字 → `text`；形状 → `rect`/`round_rect`/`ellipse`/`triangle`/`polygon`；线 → `line` |

```json
{
  "background": {"kind": "solid", "color": "#FFFFFF", "note": "原图透明，按白底显示"},
  "foreground_assets": [
    {"id": "top_photo", "what": "顶部倒三角照片", "bbox": [0, 0, 1000, 435], "plan": "image_edit 去字 → picture 裁剪"}
  ],
  "native": {"text": ["Part", "FOUR"], "shapes": ["底部 3 座双面金字塔（6 个 polygon）"]}
}
```

判断口径：一块东西**用户会想单独改/挪吗**？会 → 尽量原生或切成独立图标；不会且形状拼不出来 → 就让它留在照片/底板里（比如照片上自带的半透明折角、光晕，别硬拆）。

### 第 2 步：决定背景和前景照片怎么做

- **纯色或简单色块背景**：`background` 用 `solid`，色块用 `rect`/`round_rect` 原生形状搭。不需要生图。
- **复杂背景**（照片、纹理、渐变、插画、大面积装饰压在文字下面）：用图片编辑工具（如 `image_edit`）把原图上的**所有文字抹掉、把背景补全**，生成干净底板 `clean_bg.png`，`background` 用 `{"type":"image","path":"clean_bg.png"}`。提示词照这个意思写：

  > 把这张图里的所有文字全部擦掉，用原来的背景补全文字遮住的部分（纯色填纯色，渐变延续渐变，图案接上图案）。其他图形、色块、排版、颜色保持原样，不要新增任何元素，不要改变尺寸和比例。

- **只有局部是照片**（其余是纯色底、文字、矢量形状）：不要让生图重画整页。只让它把照片上的字擦掉，拿回干净图后，用 `picture` + `crop` 只裁照片那一块放回去，其余全用原生元素搭。
- 工具返回 URL 就下载到工作目录（`curl -L '<url>' -o clean_bg.png`）。原图在本地、工具只收链接时，先上传拿 URL（`FileBatchUpload`）。底板**先看一眼**：字是不是真没了、补得自然不自然；不满意就重做一次。

### 第 2.5 步：图标/小素材 → 透明 PNG

图标、徽章、Logo 这种必须从背景上“抠出来”单独摆的小素材，不能整块贴图，按这个流程做：

1. **生图出色键素材图**。让图片编辑工具把图标原样画到一张**纯色底**上（色键色挑图里没有的高饱和色，比如 `#00FF00` 亮绿；深色图标也可以用白底）。提示词重点：
   > 只把这些图标按原样单独重画到一张纯绿色（#00FF00）背景的素材图上，同款样式、同款颜色、图标之间留出空隙，不要画文字、不要加阴影和边框，不要改变图标形状。
2. **切图**：
   ```bash
   python3 <skill>/scripts/slice_icons.py icons_sheet.png --outdir assets --contact assets/contact.png
   ```
   会按底色（自动选边框里出现最多的颜色）抠掉背景，按连通块切成 `assets/icon_01.png` … 透明 PNG，并输出 `assets/icons.json`（每个图标的像素尺寸和 `box_grid` 位置）和 `assets/contact.png`（拼图）。
3. **先看 `contact.png`**：有没有两个图标粘在一起、缺边、把文字或杂色带进来。不对就重做素材图（图标之间再拉开点、换色键色），别硬用。
4. spec 里放 `icon` 元素（见 `references/layout-spec.md`），`x/y/w/h` 用 `icons.json` 里的 `box_grid` 或你目测的网格位置；`icon` 会保持比例居中放进框里。
5. 图标本来就在纯色/白底上：直接从原图裁那块喂给 `slice_icons.py --key auto`，不用生图。

### 第 3 步：写 spec.json

完整字段说明看 `references/layout-spec.md`。要点：

- 坐标一律 **0–1000 网格**（相对原图），`x,y` 是左上角，`w,h` 是宽高。
- **顺序从下往上**：背景 → 大色块 → 更大的多边形/叠层 → 图片 → 小装饰 → 文字。后写的盖住先写的。
- **字号先量再写**：用 `measure_text.py` 量字高，别靠猜：

  ```bash
  python3 <skill>/scripts/measure_text.py input.png --box "four:400,470,210,120" --text "FOUR" --bg "#FFFFFF" --tol 40
  python3 <skill>/scripts/measure_text.py input.png --box "part:420,250,180,120" --text "Part" --fg "#FFFFFF" --tol 12
  ```

  `--box` 是 `名字:x,y,w,h`（0–1000 网格，框要贴紧文字、别框进别的元素）。深色字在白底上直接用 `--bg "#FFFFFF"` 或默认（自动取框边中位色当背景）；**浅色字压在照片/复杂背景上**必须用 `--fg "#FFFFFF"` 并给个小 `--tol`（8–20）。输出里的 `suggested_pt` 就是要填的 `size`（`--text` 全英文按大写字母比例算，含中文按汉字比例算）。
  量不出来时再退回老公式：**字号 ≈ 字高像素 × 0.75**，宁大 1–2pt。
- **行距** `line_spacing`（≤4 是倍数，>4 是磅值）；`letter_spacing` 字距，磅。
- **颜色取准**：用 `probe_image.py --at` 在文字笔画中心、色块内部取样。
- **字体选最像的**：中文宋体类 → `SimSun`；黑体/雅黑类 → `Microsoft YaHei` 或 `SimHei`；英文细体 → `Calibri Light` / `DengXian Light`；英文常规 → `Arial` / `Calibri` / `DengXian`（等线，中文 Office 模板的英文默认常常就是它）/ `Times New Roman`。拿不准就比字宽和笔画粗细：同一字号下渲染出来量一下 `ink_bbox_px`，宽高和笔画密度最接近的那个就是。
- **文字框留余量**：`w` 比文字略宽，`h` 给足，避免意外折行；`align: center` 时把框的中心对准文字中心。
- **半透明形状**：用 `polygon` / `rect` 的 `fill_transparency`（0–100，0 不透明）。原图里两个半透明面叠在一起，就按原图 z 序分别画，别把混出来的颜色当纯色填。
- 给每个元素起个 `name`（如“主标题”“左侧色块”），用户在 PPT 的选择窗格里能认出图层。

### 第 4 步：生成 PPTX

```bash
python3 <skill>/scripts/build_pptx.py spec.json -o out.pptx
```

`<skill>` 是本技能所在目录（`.user_skills/image-to-editable-ppt`）。命令会输出元素统计 JSON；报错就按提示改 spec。

### 第 5 步：渲染比对，改到像为止

```bash
python3 <skill>/scripts/render_preview.py out.pptx --reference input.png --outdir preview
```

会生成 `preview/preview.png`、`side_by_side.png`（左原图右复刻）、`overlay.png`（叠影）、`diff.png`（差异放大），并打印 `mean_abs_diff`（越低越像）。

- **有 LibreOffice 用 LibreOffice；没有（常见于 Windows 本机）自动改用本机 PowerPoint 导出**（`"engine": "powerpoint"`），Windows 上和用户实际看到的字体、排版一致。
- 每轮只改 spec，再跑第 4、5 步。重点查：文字漏/错/折行、字号大小和位置、颜色、形状/多边形位置、半透明叠色对不对、图片区域错位或拉伸。

| 问题 | 改法 |
|---|---|
| 字太大/太小 | `size` 调 ±1–2pt（先看 measure 给的值，渲染后按像素差微调） |
| 意外折行 | 加宽 `w`，或按原图用 `\n` 断行 |
| 文字位置偏 | 调 `x`/`y`，别动 `w`/`h` 太多 |
| 整行不居中 | `align: center` + 框中心对准中轴 |
| 颜色差 | 重新 `--at` 取色 |
| 圆角太大/太小 | 调 `radius` |
| 多边形边不对 | 顶点是从像素量出来的：把原图放大到像素级再核对顶点 |
| 整体缩放不对 | 检查 `w`/`h` 是不是按原图边缘量的 |

一般 2–3 轮。**某一轮 `mean_abs_diff` 变大、看着变差，就退回上一版 spec。**

### 第 6 步：交付

- 用 `present_files` 交付 `out.pptx`；可选附带 `preview/side_by_side.png`。
- 一句话说清：多少个文本元素、多少个形状、哪些区域保留成了图片（及原因）；有没有看不清的字或还原不准的地方。

## 容易踩的坑

- **上来就写 spec** → 先填第 1.5 步的归类清单，想清楚背景/前景/原生各归哪，再动手。
- **整张图当背景再叠字** → 原图字还在下面，会重影。要么纯色/形状搭背景，要么先把原图文字抹干净。
- **用图片编辑工具重画整张图** → 字会糊、位置漂移。它只用来去字、修背景、画图标素材图。
- **白字压在照片上直接量字高** → 亮云也被算成笔画，量出来偏大。用 `--fg "#FFFFFF" --tol 12~20`，框贴紧字；实在量不准就参考同页同字号文字。
- **透明 PNG 图没管透明区** → 透明在 PowerPoint 里默认显示成白色；`measure_text.py` 已把透明像素当背景排除。
- **半透明色块直接填“看到的混合色”** → 改不动、换底色就穿帮。按原图 z 序画半透明形状（`fill_transparency`）。
- **小图标直接裁图贴** → 四周带着原底色。走第 2.5 步色键图 → `slice_icons.py` 切透明 PNG。
- **文字框太小** → 开 PowerPoint 就折行。宁可框大点。
- **忘记原图比例** → 画布比例由原图决定（脚本自动按 `width_px`/`height_px` 设），不要擅自改 16:9。
- **PowerPoint 报“无法读取”** → 先看脚本有没有把 `<p:sldSz>` 上模板遗留的 `type="screen4x3"` 删掉（`build_pptx.py` 已处理，自定义画布时该属性和真实尺寸对不上）。

## 工具一览

| 工具 | 路径 | 作用 |
|---|---|---|
| 看图取色 | `scripts/probe_image.py` | 尺寸、主色、透明占比、按 0–1000 坐标取色 |
| 量字 | `scripts/measure_text.py` | 按框量字高 → `suggested_pt` 字号建议 |
| 切图标 | `scripts/slice_icons.py` | 色键素材图/透明素材图 → 每个图标一个透明 PNG + `icons.json` + 拼图 |
| 生成 PPTX | `scripts/build_pptx.py` | `spec.json` → `out.pptx`（含 `polygon` / `icon` 元素） |
| 渲染比对 | `scripts/render_preview.py` | pptx → png + 并排/叠影/差异图（LibreOffice 优先，Windows 走本机 PowerPoint） |
| 格式说明 | `references/layout-spec.md` | 所有字段和例子 |
