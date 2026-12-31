# 挂件包开发与使用指南（`.ffapack`）

`schema_version: 1` 将可复用的**矢量挂件资产**、**挂点（mount）几何**与**声明式系统信号（signals）**解耦，并与 `.ffcpack`（静态光标形状包）和 `.ffmpack`（动效包）正交：同一个挂件包可以挂载到任意光标包和指纹映射上，并直接复用主程序的动效系统与主题种子色。

## 1. 存放位置、导入与多包叠层

- **外部挂件包目录**（与 `.ffcpack` / `.ffmpack` 同级）：
  - **Windows**：`%LOCALAPPDATA%\FilideFluctusCursor\packs\`
  - **macOS**：`~/Library/Application Support/FilideFluctusCursor/packs/`
  - **Linux**：`~/.config/FilideFluctusCursor/packs/`（优先遵循 `XDG_CONFIG_HOME`）
- **导入方式**：
  - **拖放导入**：直接将 `.ffapack` 文件拖入设置窗口即可校验并导入；也可通过 `--gui --import <包路径>` 导入。
  - **双击关联打开（Windows）**：默认启用 HKCU 免管理员 `.ffapack` 文件关联（可在「辅助与性能」页面开关）。
  - **社区市场安装**：前往 **「社区市场」→「挂件包」** 浏览并一键安装或更新。下载时强制校验 `sha256`、`size_bytes`（> 0 时）和包格式。
  - **在 GUI 中管理**：
    - 在 **「主题与拓展」→「挂件包」** 启用或管理 `.ffapack` 包（支持多包叠加，右键外部包可删除）。
    - 在 **「挂件设置」→「配置」** 中按包分组点击添加挂件条目，调整锚点、偏移、旋转、缩放、定位空间、层级以及各事件槽位动效。
    - 在 **「挂件设置」→「应用」** 中把挂件配置应用到当前光标包的任意光标角色或自定义指纹映射（每套配置可独立启用/禁用，切换过渡动画统一在此配置）。

> 官方示例挂件包：[`system-hud.ffapack`](../attachment-packs/floranceyeh-system-hud/system-hud.ffapack)（包含指针时钟、数字时钟、输入法角标、电量与波浪进度环、CPU 占用、内存占用 6 个开箱即用挂件）。

## 2. 顶层 JSON 结构

```json
{
  "schema_version": 1,
  "name": "System HUD",
  "version": "1.3.0",
  "author": "FloranceYeh",
  "canvas_size": 32.0,
  "palette": {
    "supports_seed": true,
    "default_seed": [5, 150, 105],
    "tokens": {
      "surface": { "mode": "neutral_tone", "tone": 96 },
      "accent": { "mode": "role", "role": "primary" }
    }
  },
  "attachments": [
    {
      "id": "my_widget",
      "display_name": "我的挂件",
      "mount": {
        "anchor": { "type": "hotspot" },
        "offset": [12.0, 12.0],
        "rotation_deg": 0.0,
        "scale": 1.0,
        "offset_space": "screen",
        "layer": "front",
        "follow_rotation": false
      },
      "cursor": {
        "hotspot": [16.0, 16.0],
        "shapes": []
      },
      "signals": {}
    }
  ]
}
```

| 顶层字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `schema_version` | `int` | 是 | 固定整数 `1` |
| `name` | `string` | 是 | 显示名称，非空 |
| `version` | `string` | 是 | 语义化版本，如 `"1.0.0"` |
| `author` | `string` | 否 | 作者名，建议填写 |
| `min_ffc_version` | `string` | 否 | 推荐的最低客户端版本 |
| `canvas_size` | `number` | 否 | 默认 `32.0`，矢量坐标基准 |
| `palette` | `object` | 否 | 与 `.ffcpack` 完全相同的 5 种色板令牌模式 |
| `attachments` | `array` | 是 | 挂件定义列表（`AttachmentDef`） |

## 3. 挂点（`mount`）与层级

| 字段 | 可选值 / 类型 | 说明 |
| --- | --- | --- |
| `anchor` | `hotspot` / `center` / `{ "type": "axis", "t": 0.0..1.0 }` | 相对主光标的锚点 |
| `offset` | `[x, y]` | 逻辑坐标偏移 |
| `rotation_deg` | `number` | 初始旋转角度 |
| `scale` | `number` | 初始缩放倍率 |
| `offset_space` | `cursor` / `screen` | 随光标局部空间或屏幕固定方向偏移 |
| `layer` | `behind` / `front` | 绘制在主光标后方或前方 |
| `follow_rotation` | `bool` | 是否随主光标一起旋转（文字角标建议 `false`） |

## 4. 系统信号（`signals`）

挂件可通过声明式 `signals` 区块响应系统状态，**按需懒轮询**：只有当前光标激活的挂件声明了某类信号，主程序才会以对应频率采样。

### 4.1 支持的 `SignalKey`

| 键名 | 类别 | 说明 |
| --- | --- | --- |
| `time.hour_12` | 时间 | 12 小时制小时（含小数用于平滑时针） |
| `time.minute` | 时间 | 分钟（含小数用于平滑分针） |
| `time.second` | 时间 | 整数秒 `0..59` |
| `time.second_smooth` | 时间 | 带毫秒小数的平滑秒 `0..60` |
| `battery.percent` | 电池 | 电量百分比 `0..100` |
| `battery.charging` | 电池 | 是否正在充电（布尔） |
| `battery.present` | 电池 | 是否存在电池（台式机无电池时可隐藏） |
| `perf.cpu` | 性能 | CPU 占用率 `0..100` |
| `perf.mem` | 性能 | 内存占用率 `0..100` |
| `ime.mode` | 输入法 | 当前输入模式（如 `en` / `zh`） |
| `ime.lang` | 输入法 | 当前语言标识 |
| `ime.caps_lock` | 输入法 | 大写锁定状态（布尔） |

### 4.2 连续映射绑定（`bindings`）

将数值信号线性映射到整个挂件或某个命名部件（`PackShape.part`）的通道：

```json
{
  "signal": "time.second_smooth",
  "target": "rotation_deg",
  "part": "second_hand",
  "in_range": [0.0, 60.0],
  "out_range": [0.0, 360.0],
  "clamp": false
}
```

支持的 `target` 通道包括：
`rotation_deg`、`scale`、`scale_x`、`scale_y`、`opacity`、`offset_x`、`offset_y`、`stroke_scale`、`hue_shift_deg`、`shear`、`twist_deg`、`wave_amplitude`、`wave_frequency`、`bend_tail`。

### 4.3 文字角标（`text`）

直接由主程序内置的 `FilideFontSC-Regular.ttf` / `FilideFontSC-SemiBold.ttf`（通过 `ab_glyph`）光栅化渲染，并按整数像素对齐避免模糊或边缘半像素错位。模板支持占位符如 `{time.HH:MM}`、`{battery.percent}%`、`C{perf.cpu}%`、`M{perf.mem}%`。

### 4.4 条件显隐、部件规则与多态变体

- `visible_when`：控制整个挂件在满足信号条件时显示。
- `part_rules`：按 `part` 名称分别控制单个部件的显隐（例如充电闪电 `charging_bolt`、低电提示点 `low_dot`）。
- `variants`：同一个挂件根据信号切换不同文本/外观（例如 `ime_badge` 在英文、中文、大写锁定间同步切换 `EN` / `中` / `A`）。

### 4.5 信号驱动的波浪/进度环（`overlay_paths`）

可在挂件内声明与 `.ffmpack` V3 相同的叠加路径，并将 `trim_end`、`hue_shift_deg` 等参数绑定到系统信号（如 `battery.percent` 驱动环形波浪电量进度环并随电量改变色相，`time.second_smooth` 驱动平滑秒环）。

## 5. 投稿到社区仓库

- **Issue 投稿（推荐）**：打开 [投稿 Issue 表单](../.github/ISSUE_TEMPLATE/submit-pack.yml)，选择 **「挂件包（.ffapack）」**，将一个 `.ffapack` 打成 `.zip` 拖入附件；可选附带预览图。
- **PR 投稿**：放入 `attachment-packs/<author>-<slug>/`，目录内**恰好包含 1 个 `.ffapack`**，可选附带 `meta.json` 和预览图，然后运行：

```bash
python scripts/build_index.py --check
```

`scripts/build_index.py` 会自动写入 `type: "attachment"`、`attachment_count`、`uses_signals`、`attachment_names` 等索引字段。
