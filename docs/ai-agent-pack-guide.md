# 给 AI Agent 的光标包与动效包开发指南

本文面向 AI coding agent 与自动化脚本，汇总 `Filide-Fluctus-Cursor` 扩展包（`.ffcpack` / `.ffmpack` / `.ffapack`）与 `Fluctus-Community-Packs` 入库预检的全部硬性规则、字段约束与常见踩坑点。完整人工阅读版见 [cursor-pack-guide.md](cursor-pack-guide.md) 与 [motion-pack-guide.md](motion-pack-guide.md) 与 [attachment-pack-guide.md](attachment-pack-guide.md)。

## 1. 任务路由

- **新建原创矢量光标包** → 生成 `.ffcpack`，使用 `palette.tokens` + `shapes[].cmds`（推荐，完整支持形变、动态配色、路径级反色 `invert` 与 `PathMorph`）。
- **迁移现有 Windows `.cur` / `.ani` 或像素画** → 直接运行 `scripts/convert_cur_to_ffcpack.py`，生成带 `bitmap` 字段的 `.ffcpack`。**不要**尝试把位图伪装成矢量，也不要期待位图支持拖拽、旋转、按压形变、种子色重着色或路径级反色。
- **新建自定义动效包** → 生成 `.ffmpack`，省略 `operator` 并使用声明式 `channels` + `params` + 可选 `presets`。
- **新建挂件 / 系统状态 HUD 包** → 生成 `.ffapack`，使用 `attachments[]` + 可选 `signals`（完整规范见 [attachment-pack-guide.md](attachment-pack-guide.md)）。

## 2. 仓库与预检硬性规则

以下规则由 `scripts/process_issue.py` 与 `scripts/build_index.py` 强制校验，任一不满足都会被拒绝：

| 规则 | `.ffcpack`（光标包） | `.ffmpack`（动效包） | `.ffapack`（挂件包） |
| --- | --- | --- | --- |
| 编码与格式 | UTF-8 JSON，顶层必须是 object | UTF-8 JSON，顶层必须是 object | UTF-8 JSON，顶层必须是 object |
| 版本字段（**必须是 JSON 整数，不能是字符串或布尔**） | `"schema_version": 1` | `"format_version": 1`、`2` 或 `3`（使用 `wave` 建议 `2`，使用 V3 叠加路径/发射器/伪 3D/`playback` 时填 `3`） | `"schema_version": 1` |
| 必填字符串 | `"name"`、`"version"` 非空 | `"name"`、`"version"` 非空 | `"name"`、`"version"` 非空 |
| 文件大小 | 单文件 ≤ `5 MiB`（`5 * 1024 * 1024` 字节） | 单文件 ≤ `5 MiB` | 单文件 ≤ `5 MiB` |
| 目录结构（PR 模式） | `cursor-packs/<author>-<slug>/` 下**恰好 1 个** `.ffcpack` | `motion-packs/<author>-<slug>/` 下**恰好 1 个** `.ffmpack` | `attachment-packs/<author>-<slug>/` 下**恰好 1 个** `.ffapack` |
| 推荐最低版本 | 可选 `"min_ffc_version": "x.y.z"`（低于要求时警告，兼容时不提示） | 同左 | 同左 |
| 可选元数据 | 同目录 `meta.json`（`description`、`license`、`homepage`、`min_ffc_version`、`download_url`） | 同左 | 同左 |
| 社区索引增强字段（可选） | `light_count`、`dark_count`、`supports_seed`、`supports_path_invert`（`v2.0.3+` 市场直接展示） | `events`、`uses_*` | `attachment_count`、`uses_signals`、`attachment_names` |
| 预览图 | `preview-light.png` / `preview-dark.png`，最长边建议 ≤ `1024px`（缺失时 bot 可按现有主题自动生成） | 可选 PNG，跳过 `.gif` | 可选 PNG |

> **关键约束**：`convert_cur_to_ffcpack.py` 已内置 `"schema_version": 1`。如果通过脚本二次合并两个主题包，务必显式保留 `"schema_version": 1`。

## 3. `.ffcpack` 光标包规范

### 3.1 顶层字段

| 字段 | 类型 | 必填 | 默认/说明 |
| --- | --- | --- | --- |
| `schema_version` | `int` | 是 | 固定 `1` |
| `name` | `string` | 是 | 显示名称，非空 |
| `version` | `string` | 是 | 语义化版本，如 `"1.0.0"` |
| `author` | `string` | 否 | 作者名，建议填写 |
| `min_ffc_version` | `string` | 否 | 建议的最低客户端版本 |
| `canvas_size` | `number` | 否 | 默认 `32.0`；所有坐标均基于此逻辑坐标系 |
| `palette` | `object` | 矢量必填 / 纯位图可选 | 色板配置；纯位图包可省略或写 `{"supports_seed": false, "default_seed": [5, 150, 105], "tokens": {}}` |
| `cursors` | `object` | 是 | `{ "light": { ... }, "dark": { ... } }`；至少一个主题非空 |

> 客户端 `PackCapabilities`（`supports_seed`、`supports_path_invert`）由 `palette.supports_seed` 和各非位图光标的 `shapes[].invert` 自动派生，**不要**在 `.ffcpack` 顶层自行编造额外能力字段。

### 3.2 `palette.tokens` 五种模式

- `{ "mode": "fixed", "color": [r, g, b] }`：固定 RGB，不随种子色变化。
- `{ "mode": "primary_tone", "tone": 0..100 }`：种子色 HCT `primary` 明度。
- `{ "mode": "secondary_tone", "tone": 0..100 }`：种子色 HCT `secondary` 明度。
- `{ "mode": "neutral_tone", "tone": 0..100 }`：种子色 HCT `neutral` 明度。
- `{ "mode": "role", "role": "..." }`：`primary`、`on_primary`、`primary_container`、`on_primary_container`、`secondary`、`outline`、`outline_variant`、`error`。

`supports_seed: true` 时响应用户种子色；设为 `false` 时固定使用 `default_seed`。

### 3.3 光标键名（30 个）

- **17 个 Windows 标准槽位**：`normal`, `text`, `wait`, `crosshair`, `alternate`, `nwse-resize`, `nesw-resize`, `ew-resize`, `ns-resize`, `move`, `not-allowed`, `pointer`, `progress`, `help`, `location`, `person`, `pen`。
- **13 个扩展槽位**：`grab`, `grabbing`, `copy`, `alias`, `col-resize`, `row-resize`, `vertical-text`, `cell`, `zoom-in`, `zoom-out`, `context-menu`, `all-scroll`, `right-ptr`。

缺失键名会在运行时自动回退到叠层前置包或内置 **Filide Cursor**。

### 3.4 `PackCursor` 矢量 vs 位图

每个光标条目必填 `hotspot: [x, y]`，并与以下两种二选一（同时存在时 `bitmap` 优先）：

- **矢量 `shapes[]`**：
  - 可选 `center: [x, y]`、`axis: [x, y]`、`radial: bool`。
  - 每条 `shape` 含 `cmds`、`fill`（令牌名或 `[r, g, b]` 或 `null`）、`stroke`、`stroke_width`、`opacity`（`0..1`）、`recolorable`（默认 `true`）、可选 `dash: { "on", "off", "period_sec" }`、可选 `invert: "none" | "fill" | "stroke" | "both"`（默认 `"none"`，路径级实时反色，目前在 Windows 运行时执行；轮廓变形期间也会保留掩码）。
  - `cmds` **仅支持绝对坐标大写指令**：
    - `{ "op": "M", "p": [x, y] }`
    - `{ "op": "L", "p": [x, y] }`
    - `{ "op": "Q", "c": [cx, cy], "p": [x, y] }`
    - `{ "op": "C", "c1": [x1, y1], "c2": [x2, y2], "p": [x, y] }`
    - `{ "op": "Z" }`
- **位图 `bitmap`**：
  - 静态：`{ "png_base64": "...", "size": [w, h], "pixelated": false }`
  - 多帧（`.ani`）：`{ "frames": [{ "png_base64": "...", "duration_ms": 80 }], "size": [w, h], "pixelated": false }`
  - 单图边长与编码体积均有限制（边长建议 ≤ `512px`，`size` 省略时默认 `[canvas_size, canvas_size]`）。
  - **边界**：渲染器直接按 `hotspot` 贴图或按 `duration_ms` 播帧，跳过拖拽、旋转、按压、形变、种子色换色与路径级反色。

### 3.5 `.ffcpack` 常见错误清单

- 不要把 `schema_version` 写成 `"1"` 或漏写。
- 不要使用小写/相对 SVG 指令（`m`/`l`/`c`/`z`）或直接塞 `<svg>` 字符串。
- 不要把 `invert` 写成布尔值或大写（必须为小写 `"none"` / `"fill"` / `"stroke"` / `"both"`）。
- 不要期待纯 `bitmap` 光标的 `shapes[].invert` 生效（存在 `bitmap` 时渲染器忽略 `shapes`）。
- 对于多形状光标（如 `crosshair`），仅在需要反色的子路径标注 `invert`（例如内层细线写 `"invert": "stroke"`），渲染器会用预乘 `Clear` 自动处理层间抗锯齿缝隙。
- 不要在 `fill`/`stroke` 里引用未在 `palette.tokens` 中声明的令牌名（否则 `render_cursor_preview.py` 会报错）。
- 对于 `col-resize`、`row-resize` 等复合形状，显式填写 `"axis": [1.0, 0.0]` 或 `[0.0, 1.0]`，避免 PCA 偏向分隔线。
- 尽量让主轮廓路径成为 `shapes` 中最长的一条，以便 `PathMorph` 选作主干。

## 4. `.ffmpack` 动效包规范

### 4.1 顶层结构

- `format_version`: 整数 `1`、`2` 或 `3`（必填；使用声明式 `wave` 时建议填 `2`，使用 V3 `overlay_paths` / `emitters` / `rotate_x_deg` / `rotate_y_deg` / `playback` 时填 `3`）。
- `name`、`version`: 非空字符串（必填）。
- `author`、`min_ffc_version`: 可选。
- `motions`: `MotionDef[]`（必填）。
- `presets`: `{ [slot]: { "motion": "<id>", "duration_ms": 160, "params": { ... } } }`（可选，键名如 `move`、`switch`、`click_left`、`click_middle`、`click_right`、`scroll`、`finder`）。

### 4.2 `MotionDef` 字段

- `id`: 唯一字符串（建议 kebab-case）。
- `name`: 显示名称。
- `applies_to`: 非空数组，元素仅限 `"move"`、`"switch"`、`"click"`、`"double_click"`、`"long_press"`、`"scroll"`、`"finder"`、`"context"`。
- `operator`: 可选。写自定义动效时**省略**，改用声明式 `channels`；内置算子仅包括 `anchored_drag`、`elastic_bend`、`glide_tilt`、`follow_heading`、`path_morph`、`wing_tuck`、`scroll_spinner`、`magnify_focus`。
- `pivot`: 可选，`"hotspot"`（默认）或 `"visual-center"`（**注意是短横线，不是下划线**）。
- `move_driver`: 声明式 `move` 动效专用，`"speed"`（默认）或 `"threshold"`。
- `params`: 可选 `ParamSchema[]`：
  - `float`: `key`, `label`, `default`, `min`, `max`（可选 `step`, `unit`）
  - `bool`: `key`, `label`, `default`
  - `enum`: `key`, `label`, `default`, `options: [{ "value", "label" }]`
  - `curve`: `key`, `label`, `default`（如 `"spring-snappy"`）
  - 任意参数可加 `group?: string` 与 `enabled_when: string[]`（AND 语义，`"!"` 前缀取反，**必须引用同一 `MotionDef.params` 中已声明的 `bool` 参数，禁止自引用**）。
- `presets`（`MotionDef` 内）: 可选 `[{ "name": "...", "values": { "<param_key>": <value> } }]`（键必须已在 `params` 中声明）。
- `playback`（V3 可选；`hold_at` 与 `launch` 需 v2.7.0+）: `{ "duration_ms": 40..10000, "direction": "normal"|"reverse"|"alternate", "repeat": "once"|"loop", "hold": "none"|"end", "hold_at"?: 0.01..0.99, "release": { "mode": "snap"|"rewind"|"rewind_timeline"|"finish"|"launch", "duration_ms": 16..5000 } }`；可在 `params` 中声明 `duration_ms`、`playback_direction`、`playback_repeat`、`playback_hold`、`hold_at`、`release_mode`、`release_ms` 供用户覆盖（旧版全局 `long_press_hold_*` 开关已移除）。
  - **两段式避坑**：使用 `hold_at` 时必须设 `repeat: "once"`、`hold: "end"`（`loop` 会跳过 `hold_at`）；`[0, hold_at]` 只写蓄力段，不要提前写入发射/淡出；因 `window_progress_with_outside` 为左闭区间，松开段 `overlay_paths` / `emitters` 的 `window[0]` 须严格大于 `hold_at`（如 `hold_at + 0.005`）或首帧 `opacity: 0`，否则按住停驻期间会定格露出第 0 帧。
- `overlay_paths`（V3 可选，最多 8 条）与 `emitters`（V3 可选，最多 4 个、总粒子数 ≤ 64）：均支持 `layer`（`"behind"|"front"`）、`space`（`"world"|"cursor"|"local"`，`local` 对齐 `rig.axis`）、`anchor`（`"hotspot"|"visual-center"`）、`offset` 与可选 `transform: { translate, rotate_deg, scale }`。
- `channels`: 对象，键名为下述合法通道，值为 `{ "keys"?: [[u, value], ...], "wave"?: { "kind": "sine"|"triangle"|"damped_sine"|"pulse", "base": f32, "amplitude": f32, "frequency": f32, "phase": f32, "decay": f32 }, "input"?: "speed"|"acceleration"|"angular_velocity", "range"?: [min, max], "interpolation"?: "linear"|"smoothstep", "amount"?: "<float_param_key>", "when"?: "<bool_param_key>" }`（存在 `wave` 时可省略 `keys`）。

### 4.3 合法 `MotionChannel`

`scale_along`、`scale_across`、`scale_uniform`、`translate_along`、`translate_across`、`translate_screen_x`、`translate_screen_y`、`rotate_deg`、`shear`、`twist_deg`、`wave_amplitude`、`wave_frequency`、`bend_tail`、`opacity`、`dot_morph`（`0..1`）、`trail_opacity`（`0..1`）、`stroke_scale`（`0..8`）、`hue_shift_deg`、`ripple_opacity`（`0..1`）、`particle_opacity`（`0..1`）、`rotate_x_deg`、`rotate_y_deg`、`overlay_progress`（`0..1`）、`overlay_opacity`（`0..1`）。

声明式 `move` 动效常用可声明参数（默认值）：`smoothing_ms`（`32`）、`attack_ms`/`release_ms`（`85`/`130`）、`speed_min`/`speed_max`（`0`/`1200`）、`speed_threshold`/`release_ratio`（`720`/`0.72`）、`dot_radius`（`5`）、`trail_ms`/`trail_width`（`110`/`7`）。

### 4.4 可选多语言字段（`i18n`）

所有扩展包（`.ffcpack` / `.ffmpack` / `.ffapack`）及社区市场 `index.json` 均支持可选的 `i18n` 字段（`#[serde(default)]`），无需改动主仓库的 `assets/i18n/*.json`：

- **`.ffcpack` 顶层**：`"i18n": { "<lang>": { "name": "...", "description": "..." } }`
- **`.ffmpack` 顶层**：`"i18n": { "<lang>": { "name": "...", "motions": { "<motion_id>": { "name": "...", "description": "...", "params": { "<param_key>": "..." } } } } }`（也兼容单条 `MotionDef` 内联 `i18n`）
- **`.ffapack` 顶层**：`"i18n": { "<lang>": { "name": "...", "attachments": { "<attachment_id>": { "label": "..." } } } }`
- **社区市场 `index.json` / `meta.json`**：`"i18n": { "<lang>": { "name": "...", "description": "..." } }`

规则：保留默认 `name` / `description` / `label` 以兼容旧版本客户端；缺失或空白的本地化值自动回退到默认值；未知语言代码会被忽略。

## 5. 最小可用模板

### 矢量 `.ffcpack`

```json
{
  "schema_version": 1,
  "name": "Agent Minimal Cursor",
  "version": "1.0.0",
  "author": "YourName",
  "canvas_size": 32.0,
  "palette": {
    "supports_seed": true,
    "default_seed": [5, 150, 105],
    "tokens": {
      "surface": { "mode": "fixed", "color": [255, 255, 255] },
      "outline": { "mode": "primary_tone", "tone": 18 }
    }
  },
  "cursors": {
    "light": {
      "normal": {
        "hotspot": [6.0, 4.0],
        "shapes": [
          {
            "cmds": [
              { "op": "M", "p": [6.0, 4.0] },
              { "op": "L", "p": [20.0, 16.0] },
              { "op": "L", "p": [12.0, 17.0] },
              { "op": "Z" }
            ],
            "fill": "surface",
            "stroke": "outline",
            "stroke_width": 1.6,
            "invert": "fill"
          }
        ]
      }
    },
    "dark": {}
  }
}
```

### 声明式 `.ffmpack`

```json
{
  "format_version": 1,
  "name": "Agent Minimal Motion",
  "version": "1.0.0",
  "author": "YourName",
  "motions": [
    {
      "id": "soft-press",
      "name": "柔和按压",
      "applies_to": ["click"],
      "params": [
        { "key": "amount", "type": "float", "label": "幅度", "default": 1.0, "min": 0.2, "max": 2.0, "step": 0.05, "unit": "×" }
      ],
      "channels": {
        "scale_uniform": { "interpolation": "smoothstep", "keys": [[0.0, 1.0], [0.4, 0.88], [1.0, 1.0]], "amount": "amount" }
      }
    }
  ],
  "presets": {
    "click_left": { "motion": "soft-press", "duration_ms": 140, "params": { "amount": 1.0 } }
  }
}
```

## 6. Agent 提交前自检命令

在 `Fluctus-Community-Packs` 仓库根目录依次执行：

```bash
# 1. 校验单文件 JSON 与版本字段（模拟 Issue Bot 预检）
python3 -c 'import sys; from pathlib import Path; sys.path.insert(0, "scripts"); import process_issue; p = Path("path/to/pack.ffcpack"); _, e = process_issue.validate_json(p, "cursor"); print("ERRORS:", e); raise SystemExit(1 if e else 0)'

# 2. 校验整个仓库索引（PR 提交前必跑）
python3 scripts/build_index.py --check

# 3. 光标包预览图渲染自检（需要 requirements-preview.txt；无 cairosvg 时可仅调用 make_svg 校验语法与令牌）
python3 scripts/render_cursor_preview.py path/to/pack.ffcpack
```
