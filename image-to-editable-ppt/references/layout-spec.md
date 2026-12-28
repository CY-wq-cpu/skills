# Layout spec 格式

一份 `spec.json` 描述一页幻灯片。所有坐标用 **0–1000 网格**，相对原图宽高：原点在左上角，`x` 向右、`y` 向下，`x`/`y` 是元素左上角，`w`/`h` 是宽高。

## 顶层字段

```json
{
  "image": "input.png",
  "default_font": "Microsoft YaHei",
  "background": {"type": "solid", "color": "#F7F4EE"},
  "elements": []
}
```

- `image`：原图路径（相对 spec 文件所在目录，或绝对路径）。不写 `width_px` / `height_px` 时，脚本从它读尺寸。
- `width_px` / `height_px`：可选，原图像素尺寸（也可写成 `"canvas": {"width_px": 1920, "height_px": 1080}`）。
- `default_font`：可选，没写字体时的兜底字体，默认 `Microsoft YaHei`。
- `background`：背景。`{"type":"solid","color":"#FFFFFF"}` 纯色；或 `{"type":"image","path":"clean_bg.png"}` 整页铺一张图（去字底板）。
- `elements`：元素数组，**按数组顺序从下往上叠**，后写的盖住先写的。

## 坐标换算的直觉

- 画布宽 1920px 时，1000 格里的 1 格 ≈ 1.92px。目测时先在心里把图横竖各切 10 份（每份 100 格）再估。
- 矩形元素写 `x,y,w,h`；线写 `x1,y1,x2,y2`。

## 字号怎么定

**先用 `measure_text.py` 量**（推荐）：

```bash
# 深色字在白底上：默认用框边中位色当背景；也可 --bg "#FFFFFF"
python3 scripts/measure_text.py input.png --box "four:400,470,210,120" --text "FOUR" --bg "#FFFFFF" --tol 40

# 浅色字压在照片/复杂背景上：必须指定字色 --fg 并给小 --tol（8~20）
python3 scripts/measure_text.py input.png --box "part:420,250,180,120" --text "Part" --fg "#FFFFFF" --tol 12
```

- `--box 名字:x,y,w,h`：0–1000 网格，框要贴紧文字，别框进别的文字或大块元素。
- 输出 `suggested_pt` 就是建议字号（全英文按大写字母比例，含中文按汉字比例）；`ink_bbox_px` 是量到的墨迹范围，`ink_box_grid` 可直接当文字框的位置。
- 透明 PNG 里的透明像素会被当成背景，不会算进笔画。
- 量不出来（提示 `no ink found`）再退回老公式：**字号(pt) ≈ 字高(px) × 0.75**。宁可比估的大 1–2pt。写完渲染出来对照字高再微调。

行距 `line_spacing`：小于等于 4 的小数当**倍数**（如 1.2）；大于 4 当**磅值**（如 48）。

## 元素类型

### text 文本框

```json
{
  "type": "text", "name": "主标题",
  "x": 80, "y": 70, "w": 820, "h": 110,
  "text": "第一周学习汇报",
  "font": "SimSun", "size": 48, "bold": true, "color": "#1F2933",
  "align": "left", "valign": "middle", "line_spacing": 1.15,
  "letter_spacing": 0
}
```

- `text`：文字内容，`\n` 分段。**必须与图上一字不差**，不改写、不补充。
- `font`：字体名。Windows 常见：`Microsoft YaHei`（微软雅黑）、`SimSun`（宋体）、`SimHei`（黑体）、`KaiTi`（楷体）、`DengXian` / `DengXian Light`（等线）、`Arial`、`Calibri`、`Calibri Light`、`Times New Roman`。选最接近原图气质的。
- `size`：字号，按上面的公式估。
- `color`：`#RRGGBB`，用 `probe_image.py --at` 在文字笔画中心取样。
- `align`：`left` / `center` / `right`；`valign`：`top` / `middle` / `bottom`。
- `line_spacing`：倍数（≤4）或磅值（>4）。`letter_spacing`：字间距，磅。
- 混排样式用 `paragraphs` 替代 `text`（可省略）：

```json
"paragraphs": [
  {"align": "left", "runs": [
    {"text": "核心", "bold": true, "color": "#B4532A"},
    {"text": "：其余文字"}
  ]},
  {"text": "第二段"}
]
```

每个 run 可单独覆盖 `font` / `size` / `bold` / `italic` / `color` / `underline` / `letter_spacing`。

文本框默认无内边距、不自动缩放、自动换行。框给得比文字略宽一点，避免意外折行；多行文字把 `h` 给足。

### 形状：rect / round_rect / ellipse / triangle / diamond / chevron / pentagon

```json
{
  "type": "round_rect", "name": "浅色底块",
  "x": 90, "y": 300, "w": 420, "h": 560,
  "fill": "#EFE6D8", "fill_transparency": 0,
  "line": "#D9CBB5", "line_width": 1.5,
  "radius": 24, "rotation": 0
}
```

- `fill`：填充色；写 `null` 或省略 = 无填充。
- `fill_transparency`：0–100，0 不透明。半透明色块用得上。
- `line`：描边色，省略 = 无边框；也可写 `{"color":"#333333","width":1.5,"dash":"dash"}`。
- `radius`：仅 `round_rect`，圆角半径，按 0–1000 网格算（跟画布宽同一把尺）。
- `rotation`：旋转角度（度），任意元素都支持。
- 能拆成这些基本形状的都拆成形状，别留图片。

### line 直线

```json
{"type": "line", "x1": 100, "y1": 200, "x2": 520, "y2": 200,
 "color": "#C4704F", "width": 3, "dash": "dash", "arrow": true}
```

- `dash`：`dash` / `dot` / `long_dash`，省略为实线。
- `arrow`：`true` 给终点加箭头。

### picture 图片

复杂插画、照片、Logo、图表这类形状拼不出来的东西，从原图裁一块贴进来：

```json
{"type": "picture", "x": 560, "y": 640, "w": 360, "h": 220,
 "src": "input.png", "crop": [560, 640, 360, 220]}
```

- `crop`：在原图上的裁剪区域 `[x, y, w, h]`，同样是 0–1000 网格（相对原图整张）。`x,y,w` 和元素的 `x,y,w` 一样即可贴回原位。
- 或者用独立图片文件：`{"type": "picture", "x":0, "y":0, "w":1000, "h":1000, "path": "clean_bg.png"}`。
- 照片上的文字要先去干净（第 2 步）再裁；原图透明的地方在 PPT 里会显示成白底（如果底色不是白，用 `rect` 垫底画在下面）。

### polygon 自由多边形（半透明色块、三角形、不规则装饰）

内置形状拼不出来的直边图形（比如双面金字塔、斜切色块、折线装饰）用 `polygon`。顶点写 0–1000 网格绝对坐标，按顺序连起来自动闭合：

```json
{
  "type": "polygon", "name": "中间金字塔-左面",
  "points": [[498.1, 652.2], [351.5, 989.2], [558.3, 989.2]],
  "fill": "#9DC3E6", "fill_transparency": 0,
  "line": null, "rotation": 0
}
```

- `points`：`[[x,y], ...]`，至少 3 个点，0–1000 网格绝对坐标（不是相对元素的）。
- `fill` / `fill_transparency`（0–100，0 不透明）/ `line` / `line_width` / `line_dash` / `rotation` 跟基本形状同一套写法。
- **半透明叠层要按原图 z 序写**：先画在下面的、再画压在上面的半透明层；`build_pptx.py` 按 `elements` 数组顺序叠。被半透明层盖住的部分别抠图，让它自然透出来。
- 顶点从像素量：把原图放大到像素级，量出尖顶和三处底边的像素坐标，再除以宽高 ×1000。

### icon 透明小素材（图标 / 徽章 / Logo）

先用第 2.5 步 `slice_icons.py` 切成透明 PNG，再引用：

```json
{
  "type": "icon", "name": "徽章-01",
  "x": 120, "y": 300, "w": 80, "h": 80,
  "path": "assets/icon_01.png",
  "fit": "contain", "rotation": 0
}
```

- `path`：透明 PNG 路径（相对 spec 所在目录）。
- `x,y,w,h`：想占的位置框；`fit: "contain"`（默认）保持原比例居中放进框里，`"fill"` 直接拉满框（会变形，慎用）。
- 想保持原图像素比例，`w:h` 最好和图片宽高一致（`icons.json` 里有每个图标的 `w_px`/`h_px`/`box_grid`）。
- `rotation` 可选。

## 一个完整的最小例子

```json
{
  "image": "input.png",
  "default_font": "Microsoft YaHei",
  "background": {"type": "solid", "color": "#F7F4EE"},
  "elements": [
    {"type": "rect", "name": "强调条", "x": 95, "y": 200, "w": 140, "h": 6, "fill": "#C4704F"},
    {"type": "text", "name": "标题", "x": 95, "y": 60, "w": 800, "h": 120,
     "text": "第一周学习汇报", "font": "SimSun", "size": 45, "bold": true,
     "color": "#1F2933", "valign": "middle"},
    {"type": "text", "name": "页码", "x": 900, "y": 930, "w": 80, "h": 40,
     "text": "01", "size": 18, "color": "#8A8F98", "align": "right"}
  ]
}
```

## 命令行速查

```bash
# 看图：尺寸、主色、透明占比、取点取色（坐标为 0-1000 网格）
python3 scripts/probe_image.py input.png --at 120,95

# 量字：框内墨迹高度 → 建议字号（0-1000 网格框）
python3 scripts/measure_text.py input.png --box "标题:400,250,180,120" --text "Part" --fg "#FFFFFF" --tol 12

# 切图标：色键图 / 透明素材图 → 透明 PNG + icons.json + 拼图
python3 scripts/slice_icons.py icons_sheet.png --outdir assets --contact assets/contact.png
#   可选：--key "#00FF00"（指定底色）--tol 40 --min-area 40 --merge-gap 2 --pad 2

# 生成
python3 scripts/build_pptx.py spec.json -o out.pptx

# 渲染并与原图比对（Windows 无 LibreOffice 时自动用本机 PowerPoint）
python3 scripts/render_preview.py out.pptx --reference input.png --outdir preview
```

## 透明底原图怎么办

- 原图是 RGBA 透明底（比如直接从 PPT 导出的 PNG）：先 `probe_image.py` 看透明占比；PPT 里透明会显示成白底，所以 `background` 一般写 `{"type":"solid","color":"#FFFFFF"}`。
- `measure_text.py` 会把透明像素当背景；`render_preview.py` 的参考图会把透明合成到白底再算差异。
