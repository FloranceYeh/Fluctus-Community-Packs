# 动效包开发与使用指南（`.ffmpack`）

`format_version: 1` / `2` / `3` 将**动效定义**与**事件绑定 / 时长 / 用户参数覆盖**彻底解耦（`2` 新增声明式波形 `wave`、参数分组 `group` 与动效内 `presets`；`3` 新增伪 3D 倾角、分层叠加路径 `overlay_paths`、粒子发射器 `emitters`、坐标系 `space` 与统一播放生命周期 `playback`，并完全向下兼容 `1` / `2`），并与 `.ffcpack`（静态光标形状包）正交：所有形变均基于 `CursorRig` 局部坐标系（`hotspot` / `center` / `axis` / `perp_axis`），因此同一套动效包可适用于任意光标包。

## 1. 存放位置、导入与多包叠层

- **内置模板**：`assets/packs/fluctus-motion.ffmpack`（`Fluctus Motion` v1.0.0，编译时嵌入程序，作为默认动效包与缺失项回退源）。同目录下的 `assets/packs/fluctus-extra.ffmpack` 为随仓扩展/示例包（已包含 `author` 字段），亦同步至社区仓库供按需安装。
- **外部动效包目录**（与 `.ffcpack` 同级）：
  - **Windows**：`%LOCALAPPDATA%\FilideFluctusCursor\packs\`
  - **macOS**：`~/Library/Application Support/FilideFluctusCursor/packs/`
  - **Linux**：`~/.config/FilideFluctusCursor/packs/`（优先遵循 `XDG_CONFIG_HOME`）
- **导入方式**：
  - **拖放导入**：直接将 `.ffmpack` 文件拖入设置窗口即可校验并导入；也可通过 `--gui --import <包路径>` 导入。
  - **双击关联打开（Windows）**：默认启用 HKCU 免管理员 `.ffmpack` 文件关联（专属图标资源 `,2`），双击文件自动唤起主 GUI 并弹出确认框；可在「辅助与性能」页面开关。
  - **社区市场安装（Windows / macOS）**：前往 **「社区市场」** 浏览并一键安装或更新社区动效包。索引与 PNG 预览图缓存在配置目录下的 `cache/`（7 天 TTL），下载时强制校验 `sha256`、`size_bytes`（> 0 时）和包格式；仅在 `min_ffc_version` 高于当前客户端版本时提示要求版本，兼容时不显示。预览支持 PNG（`preview-light.png` / `preview-dark.png`，跳过 `.gif`）与点击灯箱放大，无 PNG 预览图时卡片会回退显示「动态示意」占位动画条。
  - **在 GUI 中管理**：前往 **「主题与拓展」** 的独立 **「动效包」** 卡片管理已安装的动效包，支持启用多个动效包**叠加生效**（`enabled_motion_packs`，后启用项覆盖前者）；在外部 `.ffmpack` 筹码（含无效包）上**右键**选择「删除此动效包」即可删除文件并自动重载。
- **独立槽位播放器（`SlotPlayer`）**：运行与 GUI 预览统一通过各事件槽位独立的 `SlotPlayer` 互斥调度，切换为外部动效时会自动抑制对应槽位的内置通道，不再依赖内置 ID 黑名单。
- **分包折叠标签盒**：在「移动动画」与「事件动画」各子页中，候选动效按来源动效包拆分为独立的虚线折叠标签盒展示。

## 2. 三层模型

1. **`MotionDef`（动效资产）**
   - 仅描述归一化时间 `u ∈ [0.0, 1.0]` 下的形变逻辑，不强绑定具体按键或固定时长。
   - 通过 `applies_to` 声明适用的事件大类（`move`、`switch`、`click`、`double_click`、`long_press`、`scroll`、`finder`、`context`），GUI 下拉菜单与标签盒按该字段自动过滤候选列表。
   - 可选 `operator` 字段指定引擎内置算子（如 `anchored_drag`、`elastic_bend`、`glide_tilt`、`follow_heading`、`path_morph`、`wing_tuck`、`scroll_spinner`、`magnify_focus`）。
   - 通过 `params` 声明可调参数（`float`、`bool`、`enum`、`curve`），GUI 按 `ParamSchema` 自动在独立行渲染滑条、开关、下拉框与曲线选择器。
2. **`EventBinding`（事件绑定）**
   - 由用户配置（`motion_bindings` 与 `motion_param_overrides`）或动效包 `presets` 决定哪个事件槽位使用哪条 `motion`、播放时长 `duration_ms` 以及参数覆盖映射 `params`。
   - 缺失的 `key` 自动回退到 `ParamSchema.default`，未知或过期 `key` 自动忽略。
3. **`MotionPack`（顶层文档）**
   - 包含 `format_version`、`name`、可选 `version`（默认 `"1.0.0"`）、可选 `author`、可选 `min_ffc_version`（本地导入低于该版本时仅警告不拦截）、`motions` 与可选 `presets`。

## 3. 内置事件大类（`MotionEventKind`）

| 值 | 对应设置页面 | 说明 |
| --- | --- | --- |
| `move` | 移动动画 | 移动过程中的拖拽、弯折、倾侧、转向等 |
| `switch` | 光标切换 | `transition.duration_ms` 控制形变（60–500 ms）。`center_mode` 三选一：`hotspot` 固定热点；`synchronized` 在形变期间用平滑插值同步移动视觉中心；`after-morph` 先在原中心完成形变，再用 `hotspot_return_ms` 归位（0–450 ms，默认 80 ms，0 表示立即归位）。旧配置 `morph_by_center` 的 `false`、`true` 分别映射为 `hotspot`、`after-morph`。 |
| `click` | 事件动画 → 左/中/右键点击 | 按键按下/回弹动效 |
| `double_click` | 事件动画 → 双击 | 双击触发动效（命中时取消同键正在播放的单击和长按） |
| `long_press` | 事件动画 → 长按 | 长按蓄力/保持动效（由动效自身的 `playback.hold` 与 `playback.release` 控制，不再提供旧版全局 `long_press_hold_*` 开关） |
| `scroll` | 事件动画 → 滚轮动画 | 滚轮滚动驱动的旋转或摆动 |
| `finder` | 事件动画 → 寻针动画 | 晃动鼠标触发的放大聚焦等动效（触发灵敏度由 `sensitivity` 控制） |
| `context` | 事件动画 → 状态动画 | 上下文状态循环动效，按 `busy` → `text-selecting` → `dragging` → `hover-link` → `idle` 优先级匹配；可通过浮点参数 `period_ms`（默认 `1200`，范围 `100..=60000`）控制周期 |

## 4. 参数类型（`ParamSchema`）与 `enabled_when` 依赖

| `type` | 必填字段 | 说明 |
| --- | --- | --- |
| `float` | `key`, `label`, `default`, `min`, `max` | 可选 `step`、`unit`；运行时自动钳制到 `[min, max]` |
| `bool` | `key`, `label`, `default` | 布尔开关 |
| `enum` | `key`, `label`, `default`, `options` | `options` 为 `{ value, label }[]`，`default` 必须位于选项内 |
| `curve` | `key`, `label`, `default` | 复用引擎 `MotionCurve` 枚举与曲线选择器 |

每个参数均可声明可选的 **`group: string`**（GUI 按分组渲染小标题）和 **`enabled_when: string[]`** 字段；每条 `MotionDef` 也可声明可选 **`presets: [{ name, values }]`** 用于一键应用推荐参数（GUI 在参数区底部提供统一的 `chip_button` 预设与单动效「恢复默认」按钮；`values` 中的键必须已在 `params` 中声明）：

`enabled_when` 控制可用状态：
- 列表内多项为 **AND**（全部满足才启用）语义。
- 以 `"!"` 开头的项表示逻辑**取反**（例如 `"!unlimited"` 表示 `unlimited == false` 时启用）。
- 校验规则：条件名不能为空、不能引用自身、且必须指向同一条 `MotionDef.params` 中已声明的 `bool` 参数。
- 示例（内置 `scroll-spinner`）：`max_deg` 使用 `["!unlimited"]`，`unwind_turns` 使用 `["unlimited", "auto_return"]`。

## 5. 通道列表（`MotionChannel`）

- `scale_along` / `scale_across`：沿主轴 / 垂直主轴缩放
- `scale_uniform`：整体等比缩放，可与两条轴向缩放叠加
- `translate_along` / `translate_across`：沿主轴 / 垂直主轴位移
- `translate_screen_x` / `translate_screen_y`：屏幕 X/Y 方向的固定像素位移
- `rotate_deg`：绕热点旋转（角度）
- `shear`：沿垂直轴的形变随主轴距离线性增加
- `twist_deg`：形变幅度随离枢轴距离增加的扭转角度
- `wave_amplitude` / `wave_frequency`：沿主轴传播的正弦侧向波，幅度为画布单位，频率按主轴单位计
- `bend_tail`：沿主轴正向逐渐增强的侧向弯折，在距热点 20 个画布单位处达到指定偏移量。滚轮方向会改变弯折方向。
- `opacity`：不透明度乘数
- `dot_morph`：主轮廓向以热点为圆心的圆点插值，取值 0–1。圆点使用种子色和对比描边。多个槽位同时变形时取进度最大的一路及其半径。轮廓变形（`PathMorph`）期间交叉淡入淡出保持底层不透明以避免描边闪烁，并保留光标包的反色掩码（`invert`）。
- `trail_opacity`：移动路径拖尾的不透明度，取值 0–1。拖尾可与任意移动形变组合，按历史坐标绘制，宽度和透明度随时间衰减。
- `stroke_scale`：描边粗细倍率，按槽相乘并限制在 `[0, 8]`。
- `hue_shift_deg`：色相偏移（角度），按槽相加（位图光标保留原图颜色）。
- `ripple_opacity` / `particle_opacity`：涟漪与粒子特效不透明度，取值 `0..=1`（V3 起放宽限制，任意声明式动效均可使用）。
- `rotate_x_deg` / `rotate_y_deg`（V3）：绕 X/Y 轴的伪 3D 倾角（余弦透视压缩，围绕 `pivot` 生效）。
- `overlay_progress` / `overlay_opacity`（V3）：控制 `overlay_paths` 与 `emitters` 的归一化进度（`0..=1`）和不透明度（`0..=1`）。

#### 叠加路径（`overlay_paths`）、粒子发射器（`emitters`）与播放生命周期（`playback`，v3）

每条动效最多包含 **`8` 条 `overlay_paths`**、**`4` 个 `emitters`**，单个动效的发射器粒子总数上限为 **`64`**。

- **公共定位与层级字段**：
  - `layer`：`behind` 或 `front`（默认 `front`）。
  - `space`：
    - `world`（默认）：固定在触发时刻的位置与角度。
    - `cursor`：跟随光标位置与旋转后的视觉中心，保持屏幕正立。
    - `local`：跟随光标并随 `rest_axis_angle + unified_angle + motion_rot` 旋转（`rest_axis_angle` 将 `-90°` 对齐到光标包 `rig.axis` 的反方向，径向光标保持 `0.0`）。
  - `anchor`：`hotspot`（默认）或 `visual-center`（**短横线**）。
  - `offset`：`[dx, dy]` 偏移量。
  - `transform`（可选 `LayerTransform`）：`{ translate: [x, y], rotate_deg, scale }`（`scale ∈ [0.05, 8.0]`）。
- **`OverlayPathSpec`（`overlay_paths[]`）**：
  - `shape: "arc"`：`radius`（`1.0..=160.0`）、`start_deg`、`sweep_deg`、`squash_y`（`0.05..=2.0`）、`tilt_deg`。
  - `shape: "line"`：`from`、`to`。
  - 通用属性：`stroke_width`（`0.1..=24.0`）、`track_opacity`（`0.0..=1.0`）、`cap`（`round` / `butt` / `square`）、`trim_start` / `trim_end`、可选 `wave`（`WaveSpec`）。
- **`EmitterSpec`（`emitters[]`）**：
  - `count`（`1..=64`）、`shape`（`circle` / `star` / `square` / `line`）、`angle_deg`、`spread_deg`、`speed_min` / `speed_max`（负值表示向中心内吸/吸积）、`size_start` / `size_end`、`gravity_y`、`seed`。
  - **持续粒子流（v2.4.0+）**：`life_stagger`（`0.0..=0.95`，默认 `0.0`），按粒子哈希错开出生时间，用于持续火花/光粒流。
- **图层级配色、混合模式、时间窗与动态轨道（v2.4.0+，同时适用于 `overlay_paths[]` 与 `emitters[]`）**：
  - `color`（可选）：`[r, g, b]` 固定 RGB 覆盖色（`0..=255`）。
  - `blend_mode`：`"normal"`（默认）/ `"screen"` / `"add"`。
  - `window`（可选）：`[start, end]` 归一化全局时间窗，需满足 `0.0 <= start < end <= 1.0`；窗内线性映射为局部进度 `local_u ∈ [0, 1]`。
  - `window_outside`：`"hidden"`（默认，窗外隐藏）/ `"hold"`（窗外分别钳制在 `local_u = 0.0` / `1.0` 保持首尾状态）。
  - `tracks`：按 `local_u` 采样的图层级动态轨道映射（复用 `ChannelTrack` 语法）：
    - `OverlayChannel`（25 个）：`progress`、`opacity`、`track_opacity`、`stroke_scale`、`trim_start`、`trim_end`、`translate_x`、`translate_y`、`rotate_deg`、`scale`、`hue_shift_deg`、`radius`、`start_deg`、`sweep_deg`、`squash_y`、`tilt_deg`、`from_x`、`from_y`、`to_x`、`to_y`、`wave_base`、`wave_amplitude`、`wave_frequency`、`wave_phase`、`wave_decay`。
    - `EmitterChannel`（11 个）：`opacity`、`hue_shift_deg`、`translate_x`、`translate_y`、`rotate_deg`、`scale`、`angle_deg`、`spread_deg`、`speed_scale`、`size_scale`、`gravity_y`。
- **`MotionDef.playback`（`PlaybackSpec`）**：
  - 结构：`{ duration_ms (40..=10000), direction ("normal"|"reverse"|"alternate"), repeat ("once"|"loop"), hold ("none"|"end"), hold_at (0.01..=0.99, 可选), release: { mode ("snap"|"rewind"|"rewind_timeline"|"finish"|"launch"), duration_ms (16..=5000) } }`。
  - 若动效在 `params` 中声明以下键，用户可在设置面板直接覆盖：`duration_ms`（`float`）、`playback_direction`（`enum`）、`playback_repeat`（`enum`）、`playback_hold`（`enum`: `"none"|"end"` 或 `bool`）、`hold_at`（`float`: `0.01..=0.99`）、`release_mode`（`enum`）、`release_ms`（`float`）。
  - **两段式蓄力与释放（v2.7.0+ / Motion v3.2）**：
    - 当 `hold: "end"`、`repeat: "once"` 且设置 `hold_at`（如 `0.55`）时，长按进度走到 `hold_at` 会暂停保持（`holding = true`）。
    - **`release.mode: "launch"`**：达到 `hold_at` 后松手才从 `hold_at` 正向播放 `[hold_at, 1.0]`（并将粒子/涟漪锚点更新到松手位置）；**未达 `hold_at` 提前松手**则倒放回 `0.0` 取消蓄力，不触发释放段。
    - **`release.mode: "finish"`**：保持中松手也会正向播完 `[hold_at, 1.0]`，但未达 `hold_at` 提前松手时同样会继续播完 `[cur_t, 1.0]`（不做取消倒放）。
    - **编写避坑**：① **不要**同时开启 `repeat: "loop"`，否则引擎会跳过 `hold_at` 直接循环播完整条 `[0, 1]`；② `[0, hold_at]` 内只放蓄力与停驻态，**不要**提前烘焙发射/淡出；③ 引擎 `window_progress_with_outside` 为左闭区间（`u < start` 才隐藏），停在 `u == hold_at` 时 `window: [hold_at, ...]` 会返回 `Some(0.0)`，因此松开段 `overlay_paths` / `emitters` 建议将 `window[0]` 错开到 `hold_at + 0.005`（如 `0.555`）或让首帧 `opacity` 为 `0`。
  - 完整 V3 示范见 [Neon Overdrive](../motion-packs/floranceyeh-neon-overdrive/neon-overdrive.ffmpack)（`charge-ring-wave`、`excalibur-slash`、`singularity-blackhole`）。

#### 物理输入映射（`input` / `range`）与声明式波形（`wave`，v2）

每条轨道可选择以下两种驱动方式之一（或与原有关键帧配合使用）：

- **物理输入映射**：`input` 与递增区间 `range: [min, max]` 成对出现。引擎把区间归一化到 `[0, 1]` 并截断端点，再按 `keys` 与 `interpolation` 采样。`input` 支持 `speed`（逻辑像素/秒）、`acceleration`（速度向量差的模 / 秒）、`angular_velocity`（最短有符号转角，顺时针为正，度/秒）。
- **声明式波形轨（`format_version: 2`）**：设置可选 `wave: { kind, base, amplitude, frequency, phase, decay }`（存在 `wave` 时可省略 `keys`）。`kind` 支持 `sine`、`triangle`、`damped_sine`、`pulse`；要求所有数值有限，且 `frequency >= 0`、`decay >= 0`。

每条轨道支持可选 `amount`（引用 `float` 参数控制幅度）和 `when`（引用 `bool` 参数控制启用条件）。

动效可在顶层设置 `pivot` 为 `hotspot` 或 `visual-center`，省略时使用 `hotspot`。枢轴作用于缩放、轴向位移、旋转、剪切、扭转、波形和弯折。屏幕位移、透明度、圆点变形与拖尾不使用枢轴。

轨道的 `interpolation` 默认为 `linear`。填写 `smoothstep` 可在每对关键帧之间平滑起停。若希望速度连续穿过中间节点，可直接用首尾两个关键帧描述一次加减速。

### 移动驱动与参数

声明式 `move` 动效省略 `operator`，使用 `move_driver` 选择进度来源。默认的 `speed` 把平滑后的速度从 `speed_min` 到 `speed_max` 映射到 0–1，并平滑进度。`threshold` 在超过触发速度时向 1 播放，低于恢复速度时从当前进度向 0 播放。两者都限制每帧进度变化，停稳后恢复原形。只对动效进度应用滤波，热点实时跟随鼠标。

以下键可按需在 `params` 中声明为 `float`，设置窗口会显示对应滑条。省略时使用引擎默认值。

| 键 | 默认值 | 用途 |
| --- | ---: | --- |
| `smoothing_ms` | 32 | 速度滤波时间常数，单位 ms，越大越平稳 |
| `attack_ms` / `release_ms` | 85 / 130 | 进度从 0 到 1 和从 1 到 0 的最短时长，单位 ms |
| `speed_min` / `speed_max` | 0 / 1200 | `speed` 的起始、上限速度，单位 px/s，建议两者的滑条范围错开 |
| `speed_threshold` / `release_ratio` | 720 / 0.72 | `threshold` 的触发速度（px/s）和恢复比例，恢复速度为两者之积 |
| `dot_radius` | 5 | 圆点半径，随光标尺寸缩放 |
| `trail_ms` / `trail_width` | 110 / 7 | 历史保留时长（ms）和起始宽度（随光标尺寸缩放） |

路径最多保留 128 个采样点，超出悬浮窗口的部分在边缘渐隐。暂停、让出系统光标、切换动效后会重置播放状态。当前引擎兼容原有格式 1 的动效包。包含新通道的包需要使用支持这些通道的程序版本。

以下示例可作为 `motions` 的一项，完整参数和开关写法见 [Fluctus Extra](../motion-packs/floranceyeh-fluctus-extra/fluctus-extra.ffmpack)。导入后在「移动动画」选择「彗星拖尾」，在「光标预览」框内按住左键快速拖动即可测试。

```json
{
  "id": "example-comet",
  "name": "圆点拖尾示例",
  "applies_to": ["move"],
  "move_driver": "threshold",
  "params": [
    { "key": "speed_threshold", "type": "float", "label": "触发速度", "default": 720, "min": 100, "max": 4000, "unit": " px/s" }
  ],
  "channels": {
    "dot_morph": { "interpolation": "smoothstep", "keys": [[0, 0], [1, 1]] },
    "trail_opacity": { "keys": [[0, 0], [1, 0.8]] }
  }
}
```

## 6. 最小示例

```json
{
  "format_version": 1,
  "name": "示例动效包",
  "version": "1.0.0",
  "motions": [
    {
      "id": "jelly-squash",
      "name": "果冻压扁",
      "applies_to": ["click", "switch"],
      "params": [
        { "key": "amplitude", "type": "float", "label": "压扁幅度", "default": 1.0, "min": 0.2, "max": 2.0, "step": 0.05, "unit": "×" },
        { "key": "preserve_area", "type": "bool", "label": "保持面积", "default": true },
        { "key": "extra_bounce", "type": "float", "label": "弹性增益", "default": 0.3, "min": 0.0, "max": 1.0, "step": 0.05, "enabled_when": ["preserve_area"] },
        { "key": "curve", "type": "curve", "label": "响应曲线", "default": "spring-snappy" }
      ],
      "channels": {
        "scale_along":  { "keys": [[0.0, 1.0], [0.35, 0.78], [0.72, 1.08], [1.0, 1.0]], "amount": "amplitude" },
        "scale_across": { "keys": [[0.0, 1.0], [0.35, 1.16], [0.72, 0.95], [1.0, 1.0]], "amount": "amplitude", "when": "preserve_area" }
      }
    }
  ],
  "presets": {
    "click_left": {
      "motion": "jelly-squash",
      "duration_ms": 160,
      "params": { "amplitude": 1.25 }
    }
  }
}
```

## 7. 内置 `Fluctus Motion` 预设一览

| 槽位 | 预设 ID | 说明 |
| --- | --- | --- |
| `move` | `anchored-drag` | 锚定拖拽（热点固定、尾部阻尼滞后） |
| `switch` | `path-morph` | 轮廓变形（均匀弧长重采样插值） |
| `click_left` | `primary-press` | 主键轴向按压 |
| `click_middle` | `squeeze` | 中键中心收缩 |
| `click_right` | `secondary-wing` | 右键侧翼内收 |
| `scroll` | `scroll-spinner` | 滚轮旋转（支持 `enabled_when` 控制 `max_deg` / `unwind_turns`） |
| `finder` | `magnify-focus` | 放大聚焦（`max_scale`: `2.0×–7.0×`，`sensitivity`: `0.5×–2.0×`） |

## 8. 多语言字段（可选 `i18n`）

`.ffmpack` 支持在顶层声明可选的 `i18n` 对象，按语言代码提供包名、动效名称、简介及参数标签的本地化文本，无需改动主仓库的 `assets/i18n/*.json`：

```json
{
  "format_version": 2,
  "name": "示例动效包",
  "version": "1.0.0",
  "i18n": {
    "en": {
      "name": "Example Motion Pack",
      "motions": {
        "jelly-squash": {
          "name": "Jelly Squash",
          "description": "Optional localized motion description.",
          "params": {
            "amplitude": "Amplitude",
            "preserve_area": "Preserve area"
          }
        }
      }
    }
  }
}
```

- **内联写法**：除顶层 `i18n.motions.<motion_id>` 外，也允许在单条 `MotionDef` 对象内直接写 `i18n`，客户端会与包级 `i18n` 合并（缺失字段回退到默认 `name` / `label`）。
- **向后兼容**：所有 `i18n` 字段均为可选（`#[serde(default)]`）；未提供的语言或留空字段自动回退到默认文本，未知语言代码会被忽略。
- **社区市场索引**：若需在社区市场卡片与搜索中展示多语言包名或简介，可在 `meta.json` 或包顶层 `i18n.<lang>` 中提供 `name` / `description`，`scripts/build_index.py` 会将其同步到 `index.json`。
