# lewis-storyboard · 中文短视频分镜技能

把一份**已经定稿**的中文口播稿，拆成竖屏短视频的**逐镜分镜表**：镜号、时间码、台词、画面、景别/运镜、花字、素材来源、转场、音效、叙事作用。

可以作为 AI 智能体的 skill 使用，也可以只用附带的小脚本先出一版草稿。

## 它做什么

- **不改稿，只拆镜头。** 分镜阶段口播一字不改，只在逗号、句号等子句边界切镜。
- **估时间码。** 没有配音时按 4.2 字/秒估算；第 1 镜从 `00:00.0` 开始。
- **两种模式。** 知识模式（知识 / 工具介绍口播）和叙事模式（叙事短片）。
- **一套固定的规矩。**
  - 第 1 镜是完整封面，第 0 帧钩子标题和主视觉就已就位；3 秒内出钩子。
  - 画面只用真实截图、录屏、实拍或代码动效，不用 AI 生图。
  - 结尾自然收束，不写关注、点赞、评论区扣字之类的号召。
  - 事实和数字只来自你提供的背景资料。

## 适合谁

- 做中文竖屏口播短视频（视频号、抖音等）的创作者
- 给 AI 智能体写流程的人：把 [SKILL.md](SKILL.md) 交给智能体，让它按同一套规矩出分镜
- 需要让配音、找素材、剪辑的人对着同一张表开工的小团队

## 目录

```
lewis-storyboard/
├── README.md
├── SKILL.md                     # 给 AI 智能体的分镜规则和步骤
├── LICENSE                      # MIT
├── scripts/
│   └── storyboard.py            # 规则版脚本：切镜、估时间码、导出 Markdown + CSV
└── examples/
    ├── 示例_口播稿.txt            # 示例口播稿（原创）
    ├── 示例_分镜表.md             # 示例：补全画面后的分镜表
    └── 规则版输出/                # 示例：脚本直接生成的草稿（storyboard.md / .csv）
```

## 用法一：作为 AI 智能体的 skill

1. 把这个仓库放进你的智能体能读取 skill 的目录（不同智能体的目录不一样，见各自文档）。
2. 把定稿口播稿交给智能体，说「出分镜」。
3. 智能体按 [SKILL.md](SKILL.md) 切子句、组镜、估时间码、填画面，并跑一遍交付前自检。
4. 你只需要审分镜表和回答「待确认」里的问题。

## 用法二：只用规则脚本

只需要 Python 3.8+，不需要安装依赖，也不需要任何 API key。

```bash
python scripts/storyboard.py examples/示例_口播稿.txt -o storyboard_out
```

常用参数：

| 参数 | 说明 |
|---|---|
| `-o` | 输出目录，默认 `storyboard_out` |
| `--mode knowledge\|narrative` | 知识口播（默认）或叙事短片 |
| `--cps 4.2` | 估算语速，字/秒 |
| `--title 片名` | 分镜表标题 |
| `--facts 背景资料.md` | 事实和数字的来源；不给时自检会提醒 |

输出 `storyboard.md` 和 `storyboard.csv`（UTF-8 带 BOM，Excel 可直接打开）。

脚本只做机械的部分：切子句、组镜、估时间码、给花字候选、跑能自动判断的自检。画面、景别、转场等创作栏是占位，需要你或智能体按 SKILL.md 补全。花字候选是按标点切出来的短语，常常不理想，要人工挑选。

## 示例

**示例口播稿**（节选）：

```
写稿子的时候，我总想把画面也一起想好。
结果常常是：稿子改了三遍，画面还是一片空白。
后来我换了个顺序：先把口播稿定下来，再出分镜。
……
先把话说清楚，再决定怎么拍。
```

**示例分镜表**（节选，完整版见 [examples/示例_分镜表.md](examples/示例_分镜表.md)）：

| 镜号 | 时间码 | 台词 | 画面 | 景别/运镜 | 花字 | 素材来源 | 转场 | 音效 | 叙事作用 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 00:00.0–00:04.0 | 写稿子的时候，我总想把画面也一起想好。 | 【完整封面】第 0 帧即就位：顶部大标题「先定稿，再分镜」；下方左右两张卡片，左「口播稿」，右「分镜表」（只有表头） | 封面构图，固定 | 先定稿，再分镜 | 代码动效：两张卡片 | — | 音乐起，第一个重拍对齐标题 | hook |
| 3 | 00:08.9–00:13.7 | 后来我换了个顺序：先把口播稿定下来，再出分镜。 | 两张卡片改成上下排列的流程：上「① 口播稿定稿」→ 下「② 出分镜」，箭头从上往下生长 | 流程连线，轻微下移 | ① 定稿 → ② 分镜 | 代码动效：流程箭头 | 推入 | 箭头到位配一声轻点击 | 用例 |
| 8 | 00:35.8–00:38.6 | 先把话说清楚，再决定怎么拍。 | 深色底，金句「先把话说清楚，再决定怎么拍。」居中升起后静止 | 居中定格 | 先把话说清楚 | 代码动效：金句 | 遮罩升起 | 金句落在拍点，音乐淡出 | 收尾 |

## 限制

- 时间码是按 4.2 字/秒估的，配音后请按实际音频校正。
- 脚本不做创作判断，也不会检查画面是否和口播对得上，这一步靠人或智能体。
- 只输出分镜表，不配音、不渲染视频、不发布。

## English summary

**lewis-storyboard** turns a *finished* Chinese voiceover script (口播稿) into a shot-by-shot storyboard (分镜表) for vertical short videos. It never rewrites the script: shots are split only at clause boundaries (commas, periods, etc.). Timing is estimated at about 4.2 Chinese characters per second, and the first shot starts at 00:00.0 as a complete cover frame. Two modes: knowledge (explainer) and narrative. Visuals are limited to real screenshots, screen recordings, live footage, or code-based motion graphics — no AI-generated imagery. There is no hard call-to-action at the end.

Use `SKILL.md` as instructions for an AI agent, or run the small rule-based script (`scripts/storyboard.py`, Python standard library only, no API key) to get a draft Markdown + CSV table that you or an agent then completes.

## 许可证

[MIT](LICENSE) © 2026 刘易斯 Lewis

## 作者

刘易斯 Lewis

- X：[@LiuLiuchn](https://x.com/LiuLiuchn)
- GitHub：[@lewisliu620](https://github.com/lewisliu620)
- 抖音：刘易斯探 Agent（抖音号 893795350），[主页](https://www.douyin.com/user/MS4wLjABAAAABJUANhk8RyrJCqQmEc2pYUYI_6uYcLhdSCw0hN6PHaM)
- 视频号：刘易斯探Agent（视频号 ID：`sph4eC4oIRoexdt`）。视频号没有可以在浏览器里直接打开的公开主页链接，在微信里搜这个名字或这个 ID 就能找到。
