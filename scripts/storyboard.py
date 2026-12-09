#!/usr/bin/env python3
"""口播稿 → 分镜表（规则版，不调用任何模型，不需要 API key）

用法：
    python scripts/storyboard.py 口播稿.txt -o storyboard_out [--mode knowledge|narrative]
                                 [--cps 4.2] [--min-shot 1.5] [--max-shot 6] [--title 片名] [--facts 背景资料.md]

输入：一行一句的口播稿（也接受整段文字，会按句末标点分句）。
      `显示文字|朗读文字` 写法只取显示部分；以 # 开头的行会被忽略。
输出（写到 -o 目录）：
    storyboard.md   分镜表（Markdown），含导演意图占位、口播原文、自检
    storyboard.csv  同一张表（UTF-8 带 BOM，Excel 直接打开）

只做机械的事：按子句切镜、估算时间码、抽取花字候选、跑规则自检。
画面、景别、转场等创作判断只给占位提示，需要人或 AI 智能体按 SKILL.md 补全。
口播文字永远原样保留。
"""
import argparse
import csv
import math
import os
import re
import sys

CPS = 4.2            # 估算语速：每秒多少个“发音单位”
LEAD_IN = 0.0        # 第 1 镜从 t=0 开始（第 0 帧就是完整封面）
SENT_GAP = 0.18      # 句与句之间的停顿（秒）
MIN_SHOT = 1.5
MAX_SHOT = 6.0
END_HOLD_MAX = 8.0   # 末镜允许含结尾定格，放宽到 8s

PUNCT = '，。！？；：、,.!?;:…—“”"\'‘’（）()《》〈〉【】[] '
CLAUSE_END = '，。！？；：,!?;:'
SENT_END = '。！？!?'
COLUMNS = ['镜号', '时间码', '台词', '画面', '景别/运镜', '花字', '素材来源', '转场', '音效', '叙事作用']

CTA_RE = re.compile(r'评论区|扣\s*\d|扣个|关注我|关注一下|点个?赞|点赞|收藏|私信|领取|链接在|主页|三连|转发给|转发一下')
AI_RE = re.compile(r'AI\s*(生成|生图|绘图|画)|文生图|图生视频|示意图|示意', re.I)
ROLES = ['hook', '铺垫', '用例', '转折', '收尾']
STOP = set('它 这 那 我们 你们 你 我 他 她 就是 也 还 都 的 了 吗 呢 吧 要不要 能 把 给 一个 这个 那个 '
           '就 是 叫 当 在 和 与 及 或者 还是 已经 可以 会 都在 一下 不过 但是 而且 所以 如果 要是 '
           '也有 一套 自己 什么 怎么 不是 没有 这样 那样'.split())


# ---------------- 读取与切分 ----------------
def read_script(path):
    raw = sys.stdin.read() if path == '-' else open(path, encoding='utf-8').read()
    lines = [l.split('|')[0].strip() for l in raw.splitlines()
             if l.strip() and not l.strip().startswith('#')]
    if len(lines) <= 1:  # 整段文字 → 按句末标点分句
        txt = ''.join(lines)
        lines = [s.strip() for s in re.findall(r'[^。！？!?]+[。！？!?]*', txt) if s.strip()]
    return lines


def norm(s):
    return re.sub(r'[\s' + re.escape(PUNCT) + r']', '', s).lower()


def wlen(s):
    """发音单位：一个汉字 = 1，一个英文单词或数字串 = 1.5。"""
    return len(re.findall(r'[\u4e00-\u9fff]', s)) + 1.5 * len(re.findall(r'[A-Za-z0-9]+(?:[.\-][A-Za-z0-9]+)*', s))


def split_sentences(line):
    """一行里若有多个句子，按句末标点再分（句末的右引号跟在前面）。"""
    parts = re.findall(r'[^。！？!?]+[。！？!?]+[”」』）)]*|[^。！？!?]+$', line)
    return [p.strip() for p in parts if p.strip()] or [line]


def split_clauses(sent):
    parts = [p for p in re.findall(r'[^' + CLAUSE_END + r']+[' + CLAUSE_END + r']*[”」』）)]*', sent) if p.strip()] or [sent]
    out = []
    for p in parts:  # 太短的子句（<3 个发音单位）并进前一个
        if out and wlen(p) < 3:
            out[-1] += p
        else:
            out.append(p)
    if len(out) > 1 and wlen(out[0]) < 3:
        out[1] = out[0] + out[1]
        out.pop(0)
    return out


def build_units(lines, cps):
    """把稿子切成子句，并估算每个子句的起止秒。"""
    sents = []
    for line in lines:
        sents.extend(split_sentences(line))
    units, t = [], LEAD_IN
    for k, s in enumerate(sents):
        dur = max(0.8, wlen(s) / cps)
        clauses = split_clauses(s)
        tot = sum(max(wlen(c), 0.5) for c in clauses) or 1
        ct = t
        for c, text in enumerate(clauses):
            d = dur * max(wlen(text), 0.5) / tot
            units.append({'id': f'{k}.{c}', 'k': k, 'c': c, 'text': text,
                          's': round(ct, 2), 'e': round(ct + d, 2)})
            ct += d
        t = ct + SENT_GAP
    return sents, units


# ---------------- 组镜 ----------------
def group_sentence(us, max_shot):
    """把一句里的子句切成连续段：用尽量少的段，每段 ≤ max_shot；段数相同取最均衡的一种。
    动态规划，复杂度约为 子句数² × 段数，长稿也很快。"""
    n = len(us)
    # dp[j][i] = (score, 最后一段起点 m, 各段时长)；score = (超出 max_shot 的总秒数, 最长段-最短段)
    dp = [[None] * (n + 1) for _ in range(n + 1)]
    dp[0][0] = ((0.0, 0.0), None, [])
    for j in range(1, n + 1):
        for i in range(j, n + 1):
            for m in range(j - 1, i):
                prev = dp[j - 1][m]
                if prev is None:
                    continue
                d = us[i - 1]['e'] - us[m]['s']
                durs = prev[2] + [d]
                score = (round(prev[0][0] + max(0.0, d - max_shot), 3), round(max(durs) - min(durs), 3))
                if dp[j][i] is None or score < dp[j][i][0]:
                    dp[j][i] = (score, m, durs)
    best_k = min(range(1, n + 1), key=lambda k: (dp[k][n][0][0] > 0, k, dp[k][n][0][1]))
    cuts, i, j = [], n, best_k
    while j > 0:
        m = dp[j][i][1]
        cuts.append((m, i))
        i, j = m, j - 1
    return [us[a_:b_] for a_, b_ in reversed(cuts)]


def shot_dur(shot):
    return shot[-1]['e'] - shot[0]['s']


def make_shots(units, min_shot, max_shot):
    shots = []
    for k in sorted({u['k'] for u in units}):
        shots.extend(group_sentence([u for u in units if u['k'] == k], max_shot))
    # 同一句里不足 min_shot 的镜头并到相邻镜头；短句本身不跨句合并，保留一句一镜
    changed = True
    while changed and len(shots) > 1:
        changed = False
        for i, sh in enumerate(shots):
            if shot_dur(sh) >= min_shot:
                continue
            cands = []
            if i + 1 < len(shots):
                cands.append(i + 1)
            if i - 1 >= 0:
                cands.append(i - 1)
            cands = [j for j in cands if shots[j][0]['k'] == sh[0]['k']]  # 只在同一句里合并，不跨句
            cands.sort(key=lambda j: j < i)
            for j in cands:
                if shot_dur(sh) + shot_dur(shots[j]) <= max_shot + 0.5:
                    lo, hi = min(i, j), max(i, j)
                    shots[lo:hi + 1] = [shots[lo] + shots[hi]]
                    changed = True
                    break
            if changed:
                break
    return shots


# ---------------- 花字候选 ----------------
PUNCT_SPLIT = r'[，。！？；：、,!?;:\s“”「」]'
CONTENT_SPLIT = r'(?:交给|就是|还是|要是|或者|所以|但是|不过|然后|因为|如果|一定|的|和|与|也|就|还|都|把|给|要|在|又|更|这|那|它|你|我)'
LEADING_MEASURE = '个样种些位次遍条张件名'


def _tidy(p):
    p = re.sub(r'\s', '', p)
    while len(p) > 2 and p[0] in LEADING_MEASURE:
        p = p[1:]
    while len(p) > 2 and p[-1] in '是了的吗呢吧':
        p = p[:-1]
    return p


def keywords(text, n=3):
    """花字候选：引号里的词、英文词，以及每个子句里的一个短语（2–6 字）。只是候选，需人工挑选。"""
    out = []

    def push(k):
        k = k.strip()
        if k and k not in out and not any(k in o or o in k for o in out):
            out.append(k)

    for k in re.findall(r'[「“"]([^」”"]{1,8})[」”"]', text):
        push(k)
    for k in re.findall(r'[A-Za-z][A-Za-z0-9.+\- ]*[A-Za-z0-9]', text):
        if len(k.strip()) > 1:
            push(k)
    for clause in re.split(PUNCT_SPLIT, text):
        if not clause.strip():
            continue
        pieces = [_tidy(p) for p in re.split(CONTENT_SPLIT, clause)]
        pieces = [p for p in pieces if 2 <= len(p) <= 8 and p not in STOP]
        if pieces:
            push(max(pieces, key=lambda p: (len(p), -clause.find(p))))
    return out[:n]


# ---------------- 自检 ----------------
def checks(shots, sents, mode, facts, min_shot=MIN_SHOT, max_shot=MAX_SHOT):
    R = []

    def add(ok, name, detail=''):
        R.append(('✅' if ok else '⚠️', name, detail))

    def note(name, detail=''):
        R.append(('➖', name, detail))

    joined = norm(''.join(u['text'] for sh in shots for u in sh))
    add(joined == norm(''.join(sents)), '口播逐字未改、全部覆盖',
        f'{len(sents)} 句 / {sum(len(sh) for sh in shots)} 子句 / {len(shots)} 镜')

    first = shots[0]
    add(abs(first[0]['s'] - 0.0) < 1e-6, '第 1 镜从 t=0 开始（第 0 帧即完整封面）',
        f'首镜起点 {first[0]["s"]:.1f}s；封面是否完整需人工看第 0 帧')

    kws = keywords(''.join(u['text'] for u in first), 1)
    t_hook = first[0]['s']
    note('钩子 3 秒内出现',
         f'首镜从 {t_hook:.1f}s 开始；' +
         (f'花字候选「{kws[0]}」，' if kws else '首镜没有可抽取的关键词，') + '钩子是否成立需人工判断')

    bad = []
    for i, sh in enumerate(shots):
        d = shot_dur(sh)
        lim = END_HOLD_MAX if i == len(shots) - 1 else max_shot
        if d < min_shot - 1e-6 or d > lim + 1e-6:
            bad.append(f'#{i + 1} {d:.1f}s')
    add(not bad, f'每镜 {min_shot:g}–{max_shot:g}s（末镜含定格 ≤{END_HOLD_MAX:g}s）', '、'.join(bad) or '全部达标')

    last = sents[-1]
    hit = sorted({m.group(0) for s in sents for m in CTA_RE.finditer(s)})
    add(not hit, '结尾自然、无硬 CTA', ('出现：' + '、'.join(hit)) if hit else f'末句：{last}')

    ai = [f'#{i + 1}' for i, sh in enumerate(shots)
          if AI_RE.search(''.join(u['text'] for u in sh))]
    add(not ai, '口播未提到 AI 生图 / 「示意」', '、'.join(ai) or '未发现（画面栏为占位，需人工确认素材类型）')

    if mode == 'narrative':
        note('叙事模式：段落 4–15s', '规则版不自动分段，请按 SKILL.md 手工把相邻镜头编成段落')
    else:
        note('知识模式：中段真实截图/录屏 ≥50%', '规则版不判断画面，请人工确认')
    if facts and os.path.exists(facts):
        note('事实与数字有来源', f'背景资料：{os.path.basename(facts)}；画面、花字里的数字需逐条对照')
    else:
        add(False, '事实与数字有来源', '未提供背景资料：画面、花字里若出现数字或事实，请补来源或删掉')
    return R


# ---------------- 输出 ----------------
def tc(x):
    return f'{int(x // 60):02d}:{x % 60:04.1f}'


def cell(x):
    return str(x or '').replace('|', '／').replace('\n', ' ')


def rows_for(shots, mode):
    rows = []
    n = len(shots)
    for i, sh in enumerate(shots):
        text = ''.join(u['text'] for u in sh)
        kws = keywords(text, 3)
        if i == 0:
            role = 'hook'
            visual = '【完整封面】钩子标题 + 主视觉在第 0 帧已就位，不从空白淡入（待补具体画面）'
            framing = '封面构图 / 固定或轻微推近'
            trans = '—'
            audio = '音乐起，首个重拍对齐第一个花字'
        elif i == n - 1:
            role = '收尾'
            visual = '结尾金句静止 ≥2.5s（待补）'
            framing = '居中定格'
            trans = '遮罩升起'
            audio = '金句落在拍点，音乐淡出'
        else:
            role = '转折' if re.search(r'不过|但是|然而|可是|注意|小心|别', text) else '铺垫' if i == 1 else '用例'
            visual = '待补：听到什么就看到什么'
            framing = '待补'
            trans = '推入'
            audio = '口播下音乐压低；花字出现配轻点击音'
        source = '待补：真实截图 / 录屏 / 实拍 / 代码动效'
        rows.append([i + 1, f'{tc(sh[0]["s"])}–{tc(sh[-1]["e"])}', text, visual, framing,
                     ' / '.join(kws), source, trans, audio, role])
    return rows


def write_outputs(rows, checks_r, sents, units, outdir, args):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, 'storyboard.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        w.writerows(rows)
    title = args.title or os.path.splitext(os.path.basename(args.script))[0]
    total = units[-1]['e']
    md = [f'# 分镜表 · {title}', '',
          f'模式：{"叙事短片" if args.mode == "narrative" else "知识口播"} · 口播约 {total:.1f}s · '
          f'时间码：按 {args.cps:g} 字/秒估算（配音后请按实际音频校正） · 规则版草稿，画面栏需人工或智能体补全', '',
          '## 导演意图', '',
          '- **目标观众**：（待补）',
          '- **落点**：（待补：看完能得到什么 / 最后记住的点）',
          '- **钩子**：（待补：开场 3 秒怎么抓人）',
          '- **节奏**：一句一镜，长句按子句拆，每镜 1.5–6s', '',
          '## 分镜', '',
          '| ' + ' | '.join(COLUMNS) + ' |', '|' + '---|' * len(COLUMNS)]
    md += ['| ' + ' | '.join(cell(x) for x in r) + ' |' for r in rows]
    md += ['', '## 口播原文（核对用）', ''] + [f'{i + 1}. {s}' for i, s in enumerate(sents)]
    md += ['', '## 自检', '', '> ✅ 通过 · ⚠️ 需要处理 · ➖ 规则版无法自动判断，需人工确认', ''] + \
          [f'- {mark} {name}：{detail}' for mark, name, detail in checks_r]
    open(os.path.join(outdir, 'storyboard.md'), 'w', encoding='utf-8').write('\n'.join(md) + '\n')


def main():
    ap = argparse.ArgumentParser(description='口播稿 → 分镜表（规则版，不需要 API key）')
    ap.add_argument('script', help='口播稿文本（- 表示从标准输入读取）')
    ap.add_argument('-o', '--out', default='storyboard_out', help='输出目录（默认 storyboard_out）')
    ap.add_argument('--mode', choices=['knowledge', 'narrative'], default='knowledge')
    ap.add_argument('--cps', type=float, default=CPS, help='估算语速，字/秒（默认 4.2）')
    ap.add_argument('--min-shot', type=float, default=MIN_SHOT)
    ap.add_argument('--max-shot', type=float, default=MAX_SHOT)
    ap.add_argument('--title', default='')
    ap.add_argument('--facts', default='', help='背景资料文件；没有就不写数字和事实')
    a = ap.parse_args()

    lines = read_script(a.script)
    if not lines:
        sys.exit('口播稿为空')
    sents, units = build_units(lines, a.cps)
    shots = make_shots(units, a.min_shot, a.max_shot)
    rows = rows_for(shots, a.mode)
    R = checks(shots, sents, a.mode, a.facts, a.min_shot, a.max_shot)
    write_outputs(rows, R, sents, units, a.out, a)
    print(f'{len(sents)} 句 → {len(shots)} 镜，口播约 {units[-1]["e"]:.1f}s')
    print(f'已写出 {os.path.join(a.out, "storyboard.md")} 和 {os.path.join(a.out, "storyboard.csv")}')
    for mark, name, detail in R:
        print(f'  {mark} {name}：{detail}')


if __name__ == '__main__':
    main()
