# Ionia-inspired 3D Scene · AI × Blender

> 受艾欧尼亚启发的原创 3D 场景：Blender 零基础，用 AI agent 从白模做到成品。
> An original 3D scene inspired by Ionia — built from a gray blockout to a finished render by AI agents driving Blender, with zero prior Blender experience.

![Before / After](renders/before_after.jpg)

*左：第 1 版白模　右：最终版 ｜ Left: first blockout · Right: final*

---

## 中文

### 这是什么
一个用 AI agent 操作 Blender 搭出来的东方奇幻场景：山崖岛上的粉色灵树和神龛、通向它的石拱桥与月洞门，远处是世界树、云海、寺院、灵瀑和悬浮岛。整个过程我没有手动建模，只负责给方向、看图、提意见。前后大约 60 个版本。

### 工具分工
| 工具 | 负责 |
|---|---|
| **Gemini（Nano Banana）** | 生成效果图，确定方向 |
| **Antigravity + Blender MCP** | agent 直接操作本机的 Blender：建模、材质、打光、渲染、截图检查 |
| **Claude** | 美术总监：读渲染图挑问题、写下一轮的指令、剪过程视频 |

### 工作流程
1. **效果图**：先用 AI 生成一张目标图，统一方向
2. **白模**：用脚本搭出构图、比例和相机（`scripts/build_scene.py`）
3. **精修**：每轮只改几件事，agent 改完自己截图检查
4. **交叉审核**：换一个没参与制作的 AI 来审图，严格挑问题
5. **光与氛围 → 前景收尾 → 定稿出图**
6. **镜头与剪辑**：先出首尾两帧确认构图，再正式渲染，最后按音乐节拍剪成过程视频

### 踩过的坑
- **AI 自己检查自己，只会看到“我做了什么”**：最严重的问题往往要靠另一个 AI（或人）来发现
- **远景（远山、巨树）用 3D 建模总像玻璃和白模**：改成 AI 画一张图贴在远处（绘景），一次就成
- **人脸、雕像 agent 用代码雕不好**：要先画设定图，再用图生 3D（混元3D / Tripo / Hyper3D）
- **同一个元素连续三轮做不好，就换做法或删掉**，不要继续堆要求
- **场景不够震撼，往往不是东西少，而是缺比例参照**：加一个小小的人影，世界一下就大了
- **指令要写清楚边界**：“背光偏冷紫”这种描述很容易被执行过头，要写成“前景不能是全图最暗的区域”
- **中间检查用低画质快速渲染**，只有成品才开高画质；每一版都另存，改坏了随时回退

### 文件说明
| 路径 | 内容 |
|---|---|
| `scene/ionia_final.blend` | 定稿场景（Blender 5.3） |
| `scripts/build_scene.py` | 生成最早白模的脚本 |
| `renders/` | 白模 → 第一版 → 扩建 → 最终版 的关键节点 |
| `docs/prompts.md` | 各阶段给 agent 的指令模板 |
| `SKILL.md` | 整套流程整理成的 Claude skill，可以直接拿去用 |

### 声明
纯粉丝致敬作品，非商用。场景为原创设计，受《英雄联盟》中艾欧尼亚地区的整体气质启发，不包含任何官方美术资源、角色或标志。League of Legends 及相关名称归 Riot Games 所有。

---

## English

### What it is
An Eastern-fantasy scene built entirely by AI agents driving Blender: a pink spirit tree and shrine on a cliff island, a stone bridge and moon gate leading to it, and a distant world tree, sea of clouds, temples, a glowing waterfall and floating islands. I didn't model anything by hand — I gave direction, looked at renders and gave feedback. About 60 versions from start to finish.

### Roles
| Tool | Job |
|---|---|
| **Gemini (Nano Banana)** | Concept images to set the direction |
| **Antigravity + Blender MCP** | An agent controlling Blender on my machine: modeling, materials, lighting, rendering, screenshot self-checks |
| **Claude** | Art director: reviews renders, writes the next round of instructions, edits the process video |

### Workflow
1. **Concept** — generate a target image first
2. **Blockout** — composition, scale and camera from a script (`scripts/build_scene.py`)
3. **Refine** — a few changes per round; the agent screenshots and checks its own work
4. **Cross-review** — a second AI that didn't build the scene reviews it strictly
5. **Light & atmosphere → foreground polish → final render**
6. **Camera & edit** — confirm first/last frames before the full render, then cut a beat-synced process video

### Lessons learned
- **An AI reviewing its own work sees what it did, not how it looks.** The biggest problems were caught by a separate reviewer.
- **Distant mountains and giant trees modeled in 3D kept looking like glass or gray blockouts.** A painted backdrop (matte painting) on a far plane worked on the first try.
- **Agents can't sculpt faces or statues in code.** Draw a concept sheet first, then use image-to-3D (Hunyuan3D / Tripo / Hyper3D).
- **If an element fails three rounds in a row, change the approach or cut it.**
- **"Not epic enough" usually means no scale reference, not too few objects.** One tiny human silhouette made the world feel huge.
- **Write explicit limits in prompts.** "Cool purple shadows" got overdone until it became "the foreground must never be the darkest area."
- **Preview at low quality, render high only at the end; save every version.**

### Disclaimer
Non-commercial fan tribute. The scene is an original design inspired by the general feel of Ionia from *League of Legends*; it contains no official art, characters or logos. League of Legends and related names belong to Riot Games.
