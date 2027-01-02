# Fluctus Community Packs

[Filide Fluctus Cursor](https://github.com/FloranceYeh/Filide-Fluctus-Cursor) 社区拓展包仓库，同时收录 `.ffcpack` 光标包、`.ffmpack` 动效包与 `.ffapack` 挂件包。

> **Fluctus 交流群**　欢迎加入交流QQ群聊 **`1064359794`**，反馈问题、交流包制作与使用心得。

## 提交 Issue 投稿

[点击提交拓展包 Issue](../../issues/new?template=submit-pack.yml) 无需 Fork 或克隆仓库。请把一个 `.ffcpack`、`.ffmpack` 或 `.ffapack` 放进 zip 后拖入表单；预览图可选，光标包未附图时会在批准入库时按包内现有主题自动生成。已提交的预览图会优先保留。Bot 会先做只读预检，维护者确认预览图和协议后再入库。

## PR 备用入口

开发者可以 Fork 仓库，把光标包放入 `cursor-packs/<author>-<slug>/`，把动效包放入 `motion-packs/<author>-<slug>/`，把挂件包放入 `attachment-packs/<author>-<slug>/`，并附带可选的 `meta.json` 和预览图。PR 会自动运行 `scripts/build_index.py --check`。

## 包格式与市场元数据

包的核心元数据直接来自 `.ffcpack`、`.ffmpack` 或 `.ffapack` 顶层 JSON。`meta.json` 可选，用于补充 `description`、`license`、`homepage`、`min_ffc_version` 和外链 `download_url`。

主程序 `v2.0.3+` 的社区市场卡片支持展示以下可选元数据字段（`index.json` 尚未提供时，已安装的光标包会回退读取本地包内容）：

* `light_count` / `dark_count`：光标包亮色与暗色主题的具体光标数量（显示为 `亮色 30 + 暗色 30`）。
* `supports_seed` / `supports_path_invert`：光标包能力标签（显示为 `支持种子色`、`支持反色`；都不支持且 `supports_seed: false` 时显示 `固定配色`）。
* `min_ffc_version`：版本兼容时不再显示最低版本提示，仅在当前客户端版本低于要求时提示。

主程序 `v2.2.1+` 的社区市场卡片同时支持展示以下动效包能力字段（由 `scripts/build_index.py` 自动从 `.ffmpack` 推导）：

* `events`：去重后的事件覆盖列表（如 `move`、`switch`、`click`、`double_click`、`long_press`、`scroll`、`finder`、`context`），显示为 `覆盖：移动/切换/点击/…`。
* `uses_declarative_waves`：是否使用 `.ffmpack` v2 声明式波形（显示为 `声明式波形`）。
* `uses_physical_inputs`：是否使用物理输入映射（显示为 `物理输入`）。
* `uses_effects`：是否使用拖尾 / 涟漪 / 粒子特效通道（显示为 `特效通道`）。
* `uses_operators`：是否使用内置算子（显示为 `内置算子`）。

挂件包（`.ffapack`）由 `scripts/build_index.py` 自动推导以下字段：

* `attachment_count`：挂件条目数量。
* `uses_signals`：是否声明了系统信号（时间、电池、CPU/内存、输入法）。
* `attachment_names`：挂件名称列表。

## 开发说明

* [光标包开发与使用指南（.ffcpack）](docs/cursor-pack-guide.md)
* [动效包开发与使用指南（.ffmpack）](docs/motion-pack-guide.md)
* [挂件包开发与使用指南（.ffapack）](docs/attachment-pack-guide.md)
* [给 AI Agent 的光标包与动效包开发指南](docs/ai-agent-pack-guide.md)

## 开发工具

### VS Code 拓展开发工具

[Fluctus Pack Tools](https://github.com/FloranceYeh/Fluctus-Pack-Tools)：面向 VS Code 的扩展包开发工具，提供 `.ffcpack` / `.ffmpack` / `.ffapack` 的 Schema 校验、自动补全与语义化格式化，并支持 `.ffmpack` 静态检查和文件图标主题。

### 将 `.cur` / `.ani` 转换为 `.ffcpack`

内置纯 Python 3 标准库转换脚本（无需额外依赖），支持单个 `.cur` / `.ani` 文件或带 `install.inf` 的光标包文件夹：

```powershell
# 交互式模式（按提示填入名称、版本、作者、主题等）
python scripts\convert_cur_to_ffcpack.py

# 命令行模式
python scripts\convert_cur_to_ffcpack.py -i .\my-cursors -o .\my-cursors.ffcpack --name "My Cursors" --author "You" --theme both
```

生成的包使用可选的 `bitmap` 内嵌字段：静态位图或 `.ani` 逐帧动画可按 `hotspot` 直接渲染，**不兼容**矢量拖拽、形变、主题色重着色与路径级反色（`invert`）。更多说明见 [光标包指南](docs/cursor-pack-guide.md)。

### 生成光标预览图

安装一次预览图依赖后，可从 `.ffcpack` 直接生成 PNG；每行最多 10 个光标，默认输出到包文件所在目录。脚本只生成包内实际存在的浅色 / 深色主题，并使用对应主题的背景板。可用 `--output-dir` 指定输出目录。

```powershell
python -m pip install -r requirements-preview.txt
python scripts\render_cursor_preview.py .\cursor-packs\floranceyeh-filide-cursor\filide-cursor.ffcpack
```


## 已收录的光标包、动效包与挂件包

<!-- PACKS_TABLE_START -->
| 类型 | 名称 | 版本 | 作者 | 文件 | 预览 |
| --- | --- | --- | --- | --- | --- |
| 挂件 | System HUD | 1.3.0 | Filide-Fluctus-Cursor | [system-hud.ffapack](attachment-packs/floranceyeh-system-hud/system-hud.ffapack) | — |
| 挂件 | 星穹星盘 Astral Relics | 1.0.0 | linnin233 & Antigravity | [astral-relics.ffapack](attachment-packs/linnin233-astral-relics/astral-relics.ffapack) | [preview-light.png](attachment-packs/linnin233-astral-relics/preview-light.png)、[preview-dark.png](attachment-packs/linnin233-astral-relics/preview-dark.png) |
| 挂件 | 星露谷跟宠与状态栏 · Stardew HUD | 1.0.0 | Auspiow | [stardew-hud.ffapack](attachment-packs/auspiow-stardew-hud/stardew-hud.ffapack) | [preview-light.png](attachment-packs/auspiow-stardew-hud/preview-light.png)、[preview-dark.png](attachment-packs/auspiow-stardew-hud/preview-dark.png) |
| 挂件 | 泰拉瑞亚跟宠与状态栏 · Terraria HUD | 1.0.0 | Auspiow | [terraria-hud.ffapack](attachment-packs/auspiow-terraria-hud/terraria-hud.ffapack) | [preview-light.png](attachment-packs/auspiow-terraria-hud/preview-light.png)、[preview-dark.png](attachment-packs/auspiow-terraria-hud/preview-dark.png) |
| 挂件 | 灵宠饰匣 Cursor Familiars | 1.0.0 | linnin233 & Antigravity | [cursor-familiars.ffapack](attachment-packs/linnin233-cursor-familiars/cursor-familiars.ffapack) | [preview-light.png](attachment-packs/linnin233-cursor-familiars/preview-light.png)、[preview-dark.png](attachment-packs/linnin233-cursor-familiars/preview-dark.png) |
| 挂件 | 蔚蓝登山挂件 · Celeste HUD | 1.0.0 | Auspiow | [celeste-hud.ffapack](attachment-packs/auspiow-celeste-hud/celeste-hud.ffapack) | [preview-light.png](attachment-packs/auspiow-celeste-hud/preview-light.png)、[preview-dark.png](attachment-packs/auspiow-celeste-hud/preview-dark.png) |
| 挂件 | 赛博目镜 Cyber Optics | 1.0.0 | linnin233 & Antigravity | [cyber-optics.ffapack](attachment-packs/linnin233-cyber-optics/cyber-optics.ffapack) | [preview-light.png](attachment-packs/linnin233-cyber-optics/preview-light.png)、[preview-dark.png](attachment-packs/linnin233-cyber-optics/preview-dark.png) |
| 光标 | Filide Cursor | 1.0.0 | FloranceYeh | [filide-cursor.ffcpack](cursor-packs/floranceyeh-filide-cursor/filide-cursor.ffcpack) | [preview-light.png](cursor-packs/floranceyeh-filide-cursor/preview-light.png)、[preview-dark.png](cursor-packs/floranceyeh-filide-cursor/preview-dark.png) |
| 光标 | FIlide Cursor (Bitmap) | 1.0.1 | FloranceYeh | [filide-cursor-bitmap.ffcpack](cursor-packs/floranceyeh-filide-cursor-bitmap/filide-cursor-bitmap.ffcpack) | [preview-light.png](cursor-packs/floranceyeh-filide-cursor-bitmap/preview-light.png)、[preview-dark.png](cursor-packs/floranceyeh-filide-cursor-bitmap/preview-dark.png) |
| 光标 | Filide Halo | 1.0.0 | FloranceYeh | [filide-halo.ffcpack](cursor-packs/floranceyeh-filide-halo/filide-halo.ffcpack) | [preview-light.png](cursor-packs/floranceyeh-filide-halo/preview-light.png)、[preview-dark.png](cursor-packs/floranceyeh-filide-halo/preview-dark.png) |
| 光标 | Pingu · Noot Noot | 1.2.0 | linnin233 | [pingu.ffcpack](cursor-packs/linnin233-pingu-noot-noot/pingu.ffcpack) | [preview-light.png](cursor-packs/linnin233-pingu-noot-noot/preview-light.png)、[preview-dark.png](cursor-packs/linnin233-pingu-noot-noot/preview-dark.png) |
| 光标 | 像素天依动画 | 1.0.0 | Gong-Yie | [luotianyi-animated.ffcpack](cursor-packs/gong-yie-submission/luotianyi-animated.ffcpack) | [preview.png](cursor-packs/gong-yie-submission/preview.png) |
| 光标 | 大肥鱼 · DeepSeek 娘 | 1.3.0 | linnin233 | [deepseek.ffcpack](cursor-packs/linnin233-deepseek/deepseek.ffcpack) | [preview-light.png](cursor-packs/linnin233-deepseek/preview-light.png)、[preview-dark.png](cursor-packs/linnin233-deepseek/preview-dark.png) |
| 光标 | 奶蛙 · 放空中 | 1.0.1 | linnin233 | [naiwa.ffcpack](cursor-packs/linnin233-submission/naiwa.ffcpack) | [preview-light.png](cursor-packs/linnin233-submission/preview-light.png)、[preview-dark.png](cursor-packs/linnin233-submission/preview-dark.png) |
| 光标 | 星夜像素 · Star Byte | 1.0.0 | linnin233 · GPT | [star-byte.ffcpack](cursor-packs/linnin233-star-byte/star-byte.ffcpack) | [preview-light.png](cursor-packs/linnin233-star-byte/preview-light.png)、[preview-dark.png](cursor-packs/linnin233-star-byte/preview-dark.png) |
| 光标 | 星露谷像素 · Stardew Pixel | 1.0.0 | Auspiow | [stardew-pixel.ffcpack](cursor-packs/auspiow-stardew-pixel/stardew-pixel.ffcpack) | [preview-light.png](cursor-packs/auspiow-stardew-pixel/preview-light.png)、[preview-dark.png](cursor-packs/auspiow-stardew-pixel/preview-dark.png) |
| 光标 | 极光折翼 · Prism Wing | 1.0.0 | linnin233 · GPT | [prism-wing.ffcpack](cursor-packs/linnin233-prism-wing/prism-wing.ffcpack) | [preview-light.png](cursor-packs/linnin233-prism-wing/preview-light.png)、[preview-dark.png](cursor-packs/linnin233-prism-wing/preview-dark.png) |
| 光标 | 泰拉瑞亚像素 · Terraria Pixel | 1.0.0 | Auspiow | [terraria-pixel.ffcpack](cursor-packs/auspiow-terraria-pixel/terraria-pixel.ffcpack) | [preview-light.png](cursor-packs/auspiow-terraria-pixel/preview-light.png)、[preview-dark.png](cursor-packs/auspiow-terraria-pixel/preview-dark.png) |
| 光标 | 深海水母 · Jelly Drift | 1.0.0 | linnin233 · GPT | [jelly-drift.ffcpack](cursor-packs/linnin233-jelly-drift/jelly-drift.ffcpack) | [preview-light.png](cursor-packs/linnin233-jelly-drift/preview-light.png)、[preview-dark.png](cursor-packs/linnin233-jelly-drift/preview-dark.png) |
| 光标 | 肥嘟嘟 · Awoo | 1.1.0 | linnin233 | [awoo.ffcpack](cursor-packs/linnin233-awoo/awoo.ffcpack) | [preview-light.png](cursor-packs/linnin233-awoo/preview-light.png)、[preview-dark.png](cursor-packs/linnin233-awoo/preview-dark.png) |
| 光标 | 蔚蓝像素 · Celeste Pixel | 1.0.0 | Auspiow | [celeste-pixel.ffcpack](cursor-packs/auspiow-celeste-pixel/celeste-pixel.ffcpack) | [preview-light.png](cursor-packs/auspiow-celeste-pixel/preview-light.png)、[preview-dark.png](cursor-packs/auspiow-celeste-pixel/preview-dark.png) |
| 光标 | 蜜桃猫爪 · Peach Paws | 1.0.0 | linnin233 · GPT | [peach-paws.ffcpack](cursor-packs/linnin233-peach-paws/peach-paws.ffcpack) | [preview-light.png](cursor-packs/linnin233-peach-paws/preview-light.png)、[preview-dark.png](cursor-packs/linnin233-peach-paws/preview-dark.png) |
| 光标 | 赤焰引擎 · Redline | 1.0.0 | linnin233 · GPT | [redline.ffcpack](cursor-packs/linnin233-redline/redline.ffcpack) | [preview-light.png](cursor-packs/linnin233-redline/preview-light.png)、[preview-dark.png](cursor-packs/linnin233-redline/preview-dark.png) |
| 光标 | 青柠新芽 · Lime Sprout | 1.0.0 | linnin233 · GPT | [lime-sprout.ffcpack](cursor-packs/linnin233-lime-sprout/lime-sprout.ffcpack) | [preview-light.png](cursor-packs/linnin233-lime-sprout/preview-light.png)、[preview-dark.png](cursor-packs/linnin233-lime-sprout/preview-dark.png) |
| 动效 | Excalibur Faithful | 1.1.0 | Filide-Fluctus-Cursor | [fluctus-excalibur-faithful.ffmpack](motion-packs/floranceyeh-excalibur-faithful/fluctus-excalibur-faithful.ffmpack) | — |
| 动效 | Fluctus Extra | 1.1.0 | Filide-Fluctus-Cursor | [fluctus-extra.ffmpack](motion-packs/floranceyeh-fluctus-extra/fluctus-extra.ffmpack) | — |
| 动效 | Fluctus Motion | 1.0.0 | Filide-Fluctus-Cursor | [fluctus-motion.ffmpack](motion-packs/floranceyeh-fluctus-motion/fluctus-motion.ffmpack) | — |
| 动效 | 星穹器物志 Astral Grimoire | 4.0.1 | linnin233 & Antigravity | [astral-grimoire.ffmpack](motion-packs/linnin233-astral-grimoire/astral-grimoire.ffmpack) | [preview-light.png](motion-packs/linnin233-astral-grimoire/preview-light.png)、[preview-dark.png](motion-packs/linnin233-astral-grimoire/preview-dark.png)、[preview.gif](motion-packs/linnin233-astral-grimoire/preview.gif) |
| 动效 | 星露谷物语动效 · Stardew Motion | 1.0.0 | Auspiow | [stardew-motion.ffmpack](motion-packs/auspiow-stardew-motion/stardew-motion.ffmpack) | — |
| 动效 | 泰拉瑞亚动效 · Terraria Motion | 1.0.0 | Auspiow | [terraria-motion.ffmpack](motion-packs/auspiow-terraria-motion/terraria-motion.ffmpack) | — |
| 动效 | 蔚蓝冲刺 · Celeste Dash | 1.0.0 | Auspiow | [celeste-dash.ffmpack](motion-packs/auspiow-celeste-dash/celeste-dash.ffmpack) | — |
| 动效 | 霓虹过载 Neon Overdrive | 2.0.0 | Filide-Fluctus-Cursor | [neon-overdrive.ffmpack](motion-packs/floranceyeh-neon-overdrive/neon-overdrive.ffmpack) | — |
<!-- PACKS_TABLE_END -->
