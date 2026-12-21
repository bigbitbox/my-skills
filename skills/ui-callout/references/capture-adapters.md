# Capture & Coordinate Adapters

本参考汇总不同界面环境下「截取原图 + 获取精准边界框」的实操配方与避坑规则，配合主流程中的 `scripts/annotate.py` 使用。

---

## A. 桌面原生应用（优先后台无扰 + AX 坐标系）

- **标准路径**：使用当前可用的桌面无障碍/自动化工具（如 macOS Accessibility / `computer_use` / `cua-driver`）同时抓取窗口截图、窗口边界 `window_bounds: [wx, wy, ww, wh]` 和目标元素边界 `rect: [ex, ey, ew, eh]`。
  - 标注时直接传 `coord_space: "window"` 和 `window_bounds`，脚本会自动映射到截图像素，避免 Retina 缩放或分辨率压缩导致错位。
  - 若无障碍摘要被截断，先在导出的完整元素文件里按标签检索。
  - 面板仍在扫描或加载时，等结果行出现再重新采集截图和坐标，避免把占位行当作目标。
  - 若按钮可见但 AX 边界全为零，按标签和所在行确认控件；代点仍可操作并核对后图，但标注时把零尺寸框视为缺失，转走下方 E 节网格定位法。
- **风控敏感应用（微信、QQ、网银等）**：严禁读取其无障碍树，改用只读窗口截屏再走 E 节网格定位法。
  - macOS 示例：查询目标窗口 ID 后执行 `screencapture -l <window_id> -x "$TMPDIR/ui-raw.png"`。

---

## B. 网页 / 后台管理系统（`coord_space: "css"`）

### 1. 一次会话同时拿 DOM 边界与视口截图

使用 Playwright、CDP 或浏览器自动化 CLI（如 Ardia `ardia repl` / `playwright-cli`）在同一个页面状态里拿到 `getBoundingClientRect()`、视口宽高与截图：

```js
const info = await page.evaluate(() => {
  const el = document.querySelector('<selector>'); // 或按可见文本查找
  const r = el.getBoundingClientRect();
  return {
    viewport: [window.innerWidth, window.innerHeight],
    rect: [r.x, r.y, r.width, r.height],
  };
});
await page.screenshot({ path: process.env.TMPDIR + '/ui-raw.png' });
```

标注完整视口截图时传 `coord_space: "css"` 和 `viewport`。

### 2. 手动预裁切 + 补留白时的坐标平移

若在调用 `annotate.py` 前先对原图做了手动裁切与四周补白，先将 DOM 框换算到原图像素，再统一平移所有框和标签坐标并传 `coord_space: "px"`：

```text
x' = x - crop_left + pad_left
y' = y - crop_top + pad_top
```

使用脚本内置 `crop` 参数时无需手动平移。

### 3. 表单与已配置对象核对

- 定位已配置的对象时，先展开对应面板，按可见字段标签定位输入框。
- 分别检查页面可见文字与 `input.value`（`innerText` 不包含输入框当前值）。
- 只在页面内把非空值与已核实的完整 ID 比较，确认字段在视口内后再把字段名与值一起框住，并裁掉相邻的密钥/敏感区。

### 4. 表格定位

- 按名称、版本或档位精确匹配 `tbody tr`，同时取整行和关注列单元格的边界。
- 对照表头确认列义；正文、脚本和隐藏行也可能包含同名文本，须过滤可见行。
- 滚动后重新核对视口位置，避免固定顶部导航栏挡住表头。

### 5. 嵌套可滚 SPA 文档页（如接口文档定位参数行）

- 滚动右侧详情容器时，先以小节标题（如 `Body 参数`）为锚点，将字段查询限定在该标题 `top` 之下；不要在整块容器上凭 `innerText.includes(fieldName)` 提前停滚——顶部「接口说明」常重复提及字段名导致停在 `scrollTop = 0`。
- 沿字段名向上回溯参数行容器时，不要仅凭「文本中未出现其他字段名」排除祖先（字段说明常互相引用相邻字段），应对照同组相邻行的宽度/高度或显式行容器边界核准。

### 6. 本地已构建 Web 应用的改动展示图

- 不需要现有登录态、或要稳定呈现组合状态（如新旧标签对照、展开浮层）时，起本地构建产物并用隔离的无头 Chromium/Playwright 拦截 API 返回可控夹具，以 `deviceScaleFactor: 2` 截图并同轮提取 `getBoundingClientRect()` 传 `coord_space: "css"`，避免打扰日常浏览器或污染测试数据。
- 启动临时本地服务必须包在 `try/finally` 中确保退出释放端口，防止选择器超时残留进程阻塞下次重跑。
- 写选择器前先读模板确认真实 DOM 结构（扁平 `<nav>` 分组无外层容器时，在 `page.evaluate()` 内对标题按钮到末尾同级项求并集外接框）。
- 夹具字段名（尤其是时间戳、身份对象）须对照真实接口核对，避免截出 `Invalid Date` 或误跳登录页。

---

## C. 手机界面

- 通过 ADB（`adb exec-out screencap -p` + `uiautomator dump`）或手机自动化工具获取屏幕截图与元素坐标，使用 `coord_space: "px"` 或 `"norm1000"` 标注。

---

## D. 键位图与 SVG 设备布局

1. 从当前配置生成 SVG 布局图。多层键盘先在功能层定位动作，再用相同的物理位置编号（如 `keypos-N`）回查基础层并画在基础层图上；核对长按/副标签，同名的轻点键可能有多个。
2. 用 `rsvg-convert -b white -w 1600 "$svg" -o "$TMPDIR/layout.png"` 渲染高分 PNG。用 `xml.etree.ElementTree` 按完整 class 词匹配目标键位，取键帽 `rect` 四角并应用本组及所有祖先的 SVG `transform`（旋转键必须先变换四角再取外接框，单加平移量会框偏），再按 `viewBox` 原点、渲染比例及留白偏移换算到 PNG 像素，传 `coord_space: "px"`。若变换复杂，也可在同尺寸无头浏览器里渲染 SVG 并直接取 `getBoundingClientRect()`。
3. 组合键推荐用蓝框 ① 标「按住不松」、红框 ② 标「按一下」，动作说明放在相邻空白处；拇指排下方有留白时优先试 `label_pos: "bottom"`。自检时确认左右手、按键先后和邻键位置，不要用未经核对的上下对齐关系描述错列键盘。

---

## E. 用户发来的截图 / Canvas / AX 降级画面（0–1000 网格定位法）

不要凭直觉手估像素坐标：

1. 先生成带 0–1000 刻度线的临时网格图：
   ```bash
   python3 <skill_dir>/scripts/annotate.py "$TMPDIR/ui-raw.png" "$TMPDIR/ui-grid.png" --grid
   ```
2. 用看图工具查看 `ui-grid.png`，读出目标控件精确的 `[x1, y1, x2, y2]`（0–1000 归一化坐标）。
3. 传入 `coord_space: "norm1000"` 渲染最终标注图，再走主流程 Step 3 视觉自检。
