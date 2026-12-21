---
name: ui-callout
description: Locate UI controls and annotate screenshots with callouts.
version: 1.0.0
author: Ray (bigbitbox), Hermes Agent
license: MIT
platforms: [macos, linux, windows]
metadata:
  hermes:
    tags: [screenshot, annotate, ui-guide, callout, visual-help]
---

# UI 入口定位与截图框选标注（ui-callout）

帮用户在找不到某个应用或网页的入口、按钮、菜单时，自动截图并用高对比度的圆角框、箭头、步骤序号、Spotlight 聚光压暗和 CJK 标签标出准确位置，自检无误后直接发回对话。

## When to Use

- 用户说「找不到 XX 按钮 / 设置入口在哪 / 这个功能藏在哪」，希望直观看到位置。
- 用户发来一张截图，问「应该点哪里」「怎么操作」。用户说已配置却找不到时，先回答原图所在页面能看到什么，再用标注图指出实际显示位置；若界面只显示 ID，明确说明按名称搜不到的原因，不要把后台查到的名称当作屏幕上的文字。
- 用户只发 `uicall` 或 `ui call` 时，沿用上一轮的应用和操作目标，在当前界面截图上标出入口。若目标是实体键或组合键，优先在当前配置生成的布局图上标出按键，保留周围键位作参照。
- 用户要在榜单或表格上定位条目时，先给截图所在页面的直达链接，再内联标注原表。保留列名、单位和相邻行；标名次时保留原排序和筛选范围，不要单独搜出目标导致行号变化。
- 需要展示简短操作指引，或用户希望看图了解一组功能、玩法与适用场景。连续追问更多功能时沿用标注图，优先补上前图未讲的入口。
- 用户刚完成一组 UI 改动并要求用 `uicall` 出图说明改动内容时，按「主界面总览图（各改动区域分色编号）+ 交互特写裁切图（展开浮层/行内操作）」分层标注，并在图下表格里把对应控件背后的不可见机制一并说清。
- 用户同时要求代点和看图演示时，配合桌面或浏览器自动化工具实际走到目标页：点击前截下已展开的关键入口，点击后重新截图并核对选中对象与可辨认内容，分别标注入口与结果并保留目标页供用户接着看。仅要求代办时直接操作，无需额外制图。

## Core Rules

1. **精准坐标优先，禁止盲猜**：优先从系统无障碍树（AX）、网页 DOM `getBoundingClientRect()` 或源 SVG 取边界框，按对应坐标系交给 `scripts/annotate.py`。缺少几何信息时先叠 0–1000 网格图再用看图工具读坐标。
2. **后台截屏，不抢焦点**：默认后台截取目标窗口或标签页，不切桌面、不弹前景窗（仅在目标窗口不可见且必须前置时提前说明）。
3. **发图前必须视觉自检**：每次渲染后用当前客户端的看图工具打开成品（如 Hermes 的 `vision_analyze`、Codex 的 `view_image`、Claude Code 的 `Read` 图片），确认红框和箭头压在正确控件上、文字清晰无截断或遮挡；偏移即微调并从原图重绘。
4. **按用途组织图解**：找单个入口时优先展示在当前对象内完成操作的最短路径。用户觉得绕或追问是否还有入口时，先检查当前页标题、对象名旁的小箭头及行内菜单，展开核对选项再建议切换工作区；侧栏标签和页内菜单可以独立存在，不要凭标签缺失断言只有一条路。介绍多项功能时按区域或任务分图，图上编号用于查找功能，只有连续操作才标为步骤。

## Procedure

### Step 1 — 获取截图与目标坐标

将临时原始截图、网格图与输出标注图写入系统临时目录或当前 Agent 的 scratch 目录（如 `$TMPDIR`），避免污染项目工作区。

按界面类型选择取框路径（详细配方、边界陷阱与各工具示例见 `references/capture-adapters.md`）：

- **桌面原生应用**：优先通过当前可用的桌面无障碍/自动化工具同时截取窗口图与元素边界，标注时传 `coord_space: "window"` 和 `window_bounds: [wx, wy, ww, wh]`；对风控敏感的 IM 或金融应用严禁读取 AX 树，改用只读窗口截屏 + 网格定位法。
- **网页 / 后台系统**：在同一轮会话中执行 `el.getBoundingClientRect()`、读取 `[window.innerWidth, window.innerHeight]` 并截图，传 `coord_space: "css"` 和 `viewport`。本地 Web 改动展示优先用隔离的无头浏览器（`deviceScaleFactor: 2`）配夹具出图。
- **手机界面**：通过 ADB 或手机自动化工具获取截图与控件边界，使用 `coord_space: "px"` 或 `"norm1000"`。
- **键位图与 SVG 设备布局**：从当前配置渲染高分 PNG，解析 SVG 节点并施加完整祖先变换（旋转键先变换四角再求外接框）后按 `coord_space: "px"` 标注。
- **用户截图 / Canvas / 无 AX 边界（网格兜底）**：先运行 `--grid` 或 `render_grid()` 叠 0–1000 刻度网格，再用看图工具读出目标 `[x1, y1, x2, y2]`，最后传 `coord_space: "norm1000"` 渲染。

### Step 2 — 用 `scripts/annotate.py` 渲染标注图

标注前先把每个目标的所在行、可见图标、提示文字和动作核对清楚：
- 图标密集时先放大局部复核，结合悬停提示、可访问名称或菜单定义确认。
- 用户沿用英文名或旧版名称时，图上写当前界面的实际可见标签。
- 需要切换视图时，只在原图框出已核实的切换控件，另用切换后的截图标目标；没有后图时不要在空白处预画下一屏按钮。
- 筛选图标或行尾「…」只标已核实的入口名；要写具体菜单项时先展开核对。看不到下级内容时，图注和正文都停在入口。
- 同一截图可按区域生成多份 `spec`，每份从原图独立渲染。标签只写短动作，避免生僻符号渲染成方块；相邻控件说明按左右顺序用 `label_pos: [x, y]` 分开放，避免箭头穿字。

定位本技能目录下的 `scripts/annotate.py`（依赖 Pillow；本机 Python 无 Pillow 时可用 `uv run --with pillow`）：

**CLI 调用：**

```bash
python3 <skill_dir>/scripts/annotate.py "$TMPDIR/ui-raw.png" "$TMPDIR/ui-annotated.png" \
  --spec-json '{"coord_space":"norm1000","title":"打开网络代理设置","items":[{"type":"box","bbox":[780,120,860,165],"step":1,"label":"点这里打开设置","color":"red","label_pos":"auto","arrow":true}]}'

# 生成 0..1000 辅助网格图
python3 <skill_dir>/scripts/annotate.py "$TMPDIR/ui-raw.png" "$TMPDIR/ui-grid.png" --grid
```

**Python 调用：**

```python
import os
from pathlib import Path
from runpy import run_path

helpers = run_path(str(Path(skill_dir) / "scripts" / "annotate.py"))
annotate, render_grid = helpers["annotate"], helpers["render_grid"]

tmp = Path(os.environ.get("TMPDIR", "/tmp"))
# 缺少精确边界框时，先出网格图供看图工具读数：
# render_grid(tmp / "ui-raw.png", tmp / "ui-grid.png")

spec = {
    "coord_space": "norm1000",   # "px" | "norm1000" | "norm1" | "window" | "css"
    # "window_bounds": [wx, wy, ww, wh],  # coord_space == "window" 时必填
    # "viewport": [vw, vh],               # coord_space == "css" 时必填
    "spotlight": True,           # 柔暗周围区域，突出目标（有 box/circle 时默认 True）
    "title": "打开网络代理设置",  # 可选顶部标题胶囊
    "items": [
        {
            "type": "box",       # "box" | "circle" | "arrow" | "text"
            "bbox": [780, 120, 860, 165],  # 或 "rect": [x, y, w, h]
            "step": 1,
            "label": "点这里打开设置",
            "color": "red",      # red | orange | blue | green | purple | yellow | cyan | pink | #RRGGBB
            "label_pos": "auto", # auto | top | bottom | left | right | top-left | ... | [x, y]
            "arrow": True,
        }
    ],
}

result = annotate(tmp / "ui-raw.png", tmp / "ui-annotated.png", spec)
print(result)
```

### Step 3 — 视觉自检（不可跳过）

1. 用当前客户端的看图工具读取输出图片，逐项核查：红框/圆圈是否精准压在目标控件上，数字徽标不压图标，箭头不穿字，中文标签清晰完整且未遮挡其他关键控件。
2. 顶部控件密集时，若标题胶囊挤到徽标或遮住选中标签，缩短或移除可选 `title`。缩略图看不清时放大局部复核。
3. 发现任何偏移或遮挡，调整坐标、`label_pos` 或 `pad` 后**从原图重绘**，再次自检通过才交付。

### Step 4 — 内联发图与文字配合

- 按当前客户端支持的方式内联展示成品图（例如 Hermes 客户端单独一行输出 `MEDIA:<绝对路径>`，其他客户端按原生图片附件或文件路径展示）。
- **单入口定位**：图后用 1–3 行短句说明点哪里。
- **多功能导览**：图后紧跟紧凑表格 `编号与功能 | 怎么玩 | 适合什么场景`，每个编号对应一行，写清从哪里点、下一步选什么、能看到什么结果；必要前提写在对应行。
- **多步/二级菜单**：展开无副作用时拍下前后两张标注图一起交付；跨页面找配置时，可将原图入口、展开按钮、最终字段各自标注裁切后按操作顺序纵向拼成一张图，并复核合图在聊天宽度下仍可读。原页的空列表可用无编号蓝框说明，红色编号只给操作路径。先检查打开通知托盘等动作是否会自动清除未读状态；若展开会改变状态且用户只要求定位，标出首个入口并说明影响。

## Spec Quick Reference

| 字段 | 位置 | 说明 |
|---|---|---|
| `coord_space` | 顶层 | `"px"`（默认）、`"norm1000"`、`"norm1"`、`"window"`、`"css"` |
| `window_bounds` | 顶层 | `[wx, wy, ww, wh]`，`coord_space="window"` 时用于映射窗口坐标系 |
| `viewport` | 顶层 | `[vw, vh]`，`coord_space="css"` 时用于映射 DOM CSS 坐标 |
| `dpr` | 顶层 | 可选设备像素比；`coord_space="css"` 且未传 `viewport` 时默认 `2.0` |
| `spotlight` | 顶层 | 布尔值；存在 `box`/`circle` 时默认 `True`，柔暗背景凸显目标 |
| `spotlight_alpha` | 顶层 | 背景压暗透明度 `0–200`，默认 `96` |
| `crop` | 顶层 | `False`（默认全图保空间感）、`"auto"`（自动裁出含上下文区域）或 `[x, y, w, h]`（遵循顶层 `coord_space`） |
| `title` | 顶层 | 可选顶部标题胶囊文字（自动避开目标框） |
| `scale` | 顶层 | 可选视觉缩放倍率；默认按图片短边相对 850px 自动计算 |
| `items[].type` | 元素 | `"box"`（圆角框，默认）、`"circle"`（圆/椭圆）、`"arrow"`（纯箭头）、`"text"`（纯标签） |
| `items[].rect` / `bbox` | 元素 | `rect: [x, y, w, h]` 或 `bbox: [x1, y1, x2, y2]`；`circle` 也支持 `center` + `radius` |
| `items[].from` / `to` | 元素 | `type="arrow"` 时的起点 `[x, y]` 与终点 `[x, y]` |
| `items[].step` | 元素 | 可选序号（如 `1`、`2`），渲染为角标圆点 |
| `items[].label` | 元素 | 可选短标签，自动配白边高对比胶囊与指向箭头 |
| `items[].label_pos` | 元素 | `"auto"`（自动避让边缘与其他框）、八方位名或 `[x, y]` |
| `items[].color` | 元素 | `red` / `orange` / `blue` / `green` / `purple` / `yellow` / `cyan` / `pink` / `#RRGGBB` |
| `items[].pad` | 元素 | 框体相对目标边界的外扩像素，默认 `6` |
| `items[].arrow` | 元素 | 布尔值，默认 `True`；为 `False` 时只画标签胶囊不画引出箭头 |

## Pitfalls

- **Retina / 高分屏 2× 坐标偏移**：不要把 DOM CSS 坐标或系统屏幕点坐标当 `px` 直接画在 2× 截图上，务必传 `coord_space: "css"` + `viewport` 或 `coord_space: "window"` + `window_bounds`。
- **CJK 乱码或方块**：脚本自动探测 macOS / Linux / Windows 常见中文字体（HarmonyOS Sans SC / Noto Sans CJK / PingFang / Hiragino / 微软雅黑等）；无头 Linux 环境缺字时安装 `fonts-noto-cjk`。
- **密集表格与多行参数卡片遮挡**：自动布局不感知原文排布。密集表格用红框标整行、橙框标关键单元格，必要时蓝框标对照行，将短标签 `label_pos: [x, y]` 放在行内空白区并设 `arrow: False`、`pad: 1` 或 `2`。两行紧贴的多行卡片不要把两个胶囊都塞进卡片内部：将上行标签提至小节标题右侧空白处配 `arrow: True`，下行标签落在类型名与右侧标记之间的空档配 `arrow: False`。时间单位写全（如「分钟」），避免与评分混淆；空间实在不够时把说明移到图外。
- **`crop` 坐标系一致**：传数组 `crop: [x, y, w, h]` 时遵循顶层 `coord_space`（如 `norm1000` 下传 0–1000 值，误传原图像素会越界失效）。
- **多桌面 / 最小化窗口**：若截到空桌面或窗口不在当前桌面空间，直接告知用户把应用切出或由其发截图，不要反复盲试。
