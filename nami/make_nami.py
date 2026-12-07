#!/usr/bin/env python3
"""Draws nami.svg: a year of GitHub contributions as windows onto Hokusai's Great Wave.

Every day is a square cut out of the print. Days with contributions show it at full strength,
quiet days only as a faint ghost, so the busier the year, the more of the wave comes through.
The year is split into two stacked halves, which gives the grid nearly the print's own shape.
A brutalist frame with Japanese lettering: "草ではなく、波。" - not grass (as Japanese developers
call the contribution squares), but waves. It moves (CSS only, see CSS below): the print sweeps
in, and a band of colour washes across it every few seconds while the coloured days bob.

Runs every day in GitHub Actions (.github/workflows/nami.yml) with the standard library only.
The lettering (as outlines) and the print come from assets.json, so the SVG loads nothing.

    python3 nami/make_nami.py --user YvannukaOuch --out dist/nami.svg

Data: the GraphQL API when GITHUB_TOKEN is set (as in Actions), else the public contributions page.
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ---- layout: the print in assets.json is cut to exactly GRID_W x GRID_H ----
W, H = 1200, 660
CELL, GAP = 24, 4
PITCH = CELL + GAP
TOP_WEEKS = 27                        # the first half; the rest of the year goes below
GRID_X, GRID_Y = 64, 112              # the first cell of the top half
HALF_GAP = 40                         # room for the lower half's month names
GRID_W = TOP_WEEKS * PITCH - GAP
GRID_H = 7 * PITCH + HALF_GAP + 7 * PITCH - GAP
LOW_Y = GRID_Y + 7 * PITCH + HALF_GAP

PAPER, INK, GREY, INDIGO, VERMILION = '#efe6d2', '#141414', '#6b655a', '#1b3a5c', '#c8102e'
LEVEL_OPACITY = (0.34, 0.8, 0.9, 0.96, 1.0)  # quiet days are also drained of colour (the "grey" filter)

# Every string drawn, by font (make_nami_assets.py outlines exactly these characters).
KANJI_DIGITS = '〇一二三四五六七八九'
TEXT = {
    'zen': ['貢献記録', '年', '総貢献数', '最長連続', '現在の連続', '日', '少', '多', '毎日自動更新', '最終更新',
            '神奈川沖浪裏 ／ 葛飾北斎 ／ メトロポリタン美術館（CC0）', KANJI_DIGITS + '十'],
    'dela': ['草ではなく、', '波。', '0123456789'],
    'mincho': ['一二三四五六七八九十月', '月水金', '創', '葛飾北斎', '神奈川沖浪裏'],
    'mono': [''.join(chr(c) for c in range(32, 127))],
}


# ---------------------------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------------------------
QUERY = """query($login: String!) { user(login: $login) { contributionsCollection { contributionCalendar {
  weeks { contributionDays { date weekday contributionCount contributionLevel } } } } } }"""
LEVELS = {'NONE': 0, 'FIRST_QUARTILE': 1, 'SECOND_QUARTILE': 2, 'THIRD_QUARTILE': 3, 'FOURTH_QUARTILE': 4}


def fetch(user):
    """[[(date, weekday, count, level)]] per week, oldest first (the profile's last year)."""
    token = os.environ.get('GITHUB_TOKEN')
    if token:
        req = urllib.request.Request('https://api.github.com/graphql', method='POST',
                                     data=json.dumps({'query': QUERY, 'variables': {'login': user}}).encode(),
                                     headers={'Authorization': f'bearer {token}', 'User-Agent': 'nami'})
        data = json.load(urllib.request.urlopen(req, timeout=30))
        if data.get('errors'):
            sys.exit(f'GitHub said: {data["errors"]}')
        weeks = data['data']['user']['contributionsCollection']['contributionCalendar']['weeks']
        return [[(dt.date.fromisoformat(d['date']), d['weekday'], d['contributionCount'], LEVELS[d['contributionLevel']])
                 for d in w['contributionDays']] for w in weeks]
    req = urllib.request.Request(f'https://github.com/users/{user}/contributions', headers={'User-Agent': 'nami'})
    page = urllib.request.urlopen(req, timeout=30).read().decode('utf-8')
    counts = {m.group(1): int(m.group(2)) for m in
              re.finditer(r'<tool-tip[^>]*for="(contribution-day-component-\d+-\d+)"[^>]*>\s*(\d+) contributions?', page)}
    weeks = {}
    for m in re.finditer(r'<td[^>]*>', page):
        tag = m.group(0)
        date, cid, level = (re.search(rf'{k}="([^"]+)"', tag) for k in ('data-date', 'id', 'data-level'))
        if not (date and cid and level):
            continue
        wd, wk = map(int, cid.group(1).rsplit('-', 2)[1:])
        weeks.setdefault(wk, []).append((dt.date.fromisoformat(date.group(1)), wd, counts.get(cid.group(1), 0), int(level.group(1))))
    return [sorted(weeks[k], key=lambda d: d[1]) for k in sorted(weeks)]


def streaks(days):
    longest = run = 0
    for _, _, n, _ in days:
        run = run + 1 if n else 0
        longest = max(longest, run)
    current, tail = 0, days[:-1] if days and days[-1][2] == 0 else days  # today isn't over yet
    for _, _, n, _ in reversed(tail):
        if not n:
            break
        current += 1
    return longest, current


# ---------------------------------------------------------------------------------------------
# drawing
# ---------------------------------------------------------------------------------------------
class Lettering:
    """Text as <use> references to glyph outlines kept once in <defs>."""

    def __init__(self, fonts):
        self.fonts, self.used = fonts, {}

    def width(self, font, s, size, tracking=0.0):
        f = self.fonts[font]
        return sum(f['glyphs'][ch][0] for ch in s) * size / f['upm'] + tracking * max(0, len(s) - 1)

    def ref(self, font, ch):
        key = (font, ch)
        if key not in self.used:
            self.used[key] = f'g{len(self.used)}'
        return self.used[key]

    def text(self, font, s, size, x, y, fill=INK, anchor='start', tracking=0.0):
        f, w = self.fonts[font], self.width(font, s, size, tracking)
        x -= {'start': 0, 'middle': w / 2, 'end': w}[anchor]
        k, out = size / f['upm'], []
        for ch in s:
            adv, d = f['glyphs'][ch]
            if d:
                out.append(f'<use href="#{self.ref(font, ch)}" transform="translate({x:.1f} {y:.1f}) scale({k:.4f} {-k:.4f})"/>')
            x += adv * k + tracking
        return f'<g fill="{fill}">{"".join(out)}</g>'

    def vertical(self, font, s, size, x, y, fill=INK):
        """Top-to-bottom (縦書き): one character per em, centred on x, starting at y."""
        f, k, out = self.fonts[font], size / self.fonts[font]['upm'], []
        for ch in s:
            adv, d = f['glyphs'][ch]
            if d:
                out.append(f'<use href="#{self.ref(font, ch)}" transform="translate({x - adv * k / 2:.1f} {y + 0.88 * size:.1f}) '
                           f'scale({k:.4f} {-k:.4f})"/>')
            y += size
        return f'<g fill="{fill}">{"".join(out)}</g>'

    def defs(self):
        return ''.join(f'<path id="{gid}" d="{self.fonts[font]["glyphs"][ch][1]}"/>' for (font, ch), gid in self.used.items())


def kanji_number(n):
    return ''.join(KANJI_DIGITS[int(c)] for c in str(n))


def kanji_month(m):
    return ('十' + (KANJI_DIGITS[m - 10] if m > 10 else '') if m >= 10 else KANJI_DIGITS[m]) + '月'


def draw(user, weeks, assets, today):
    t = Lettering(assets['fonts'])
    days = [d for w in weeks for d in w]
    total = sum(d[2] for d in days)
    longest, current = streaks(days)
    b = []
    # the card: brutalist frame with a hard indigo shadow
    b.append(f'<rect x="17" y="17" width="1170" height="{H - 20}" fill="{INDIGO}"/>')
    b.append(f'<rect x="3" y="3" width="1170" height="{H - 20}" fill="{PAPER}" stroke="{INK}" stroke-width="6"/>')
    b.append(f'<path d="M3 58h1170M3 {H - 74}h1170M836 58v{H - 132}" stroke="{INK}" stroke-width="4"/>')
    b.append(t.text('mono', user.upper(), 18, 30, 38))
    b.append(t.text('zen', '貢献記録', 20, 600, 39, anchor='middle', tracking=6))
    b.append(t.text('zen', kanji_number(today.year) + '年', 20, 1146, 39, anchor='end', tracking=4))

    # the grid: one window per day onto the print. Columns line up across the two halves, so the
    # animation works column by column: the ghost sweeps in, then a band of colour washes through.
    cols, active, today_cell = {}, [], None
    for wi, week in enumerate(weeks):
        col = wi if wi < TOP_WEEKS else wi - TOP_WEEKS
        x0, y0 = GRID_X + col * PITCH, GRID_Y if wi < TOP_WEEKS else LOW_Y
        for date, wd, n, lvl in week:
            p = (x0, y0 + wd * PITCH)
            cols.setdefault(col, []).append(p)
            if lvl:
                active.append((p, lvl, col))
            if date == today:
                today_cell = p
    rects = lambda pts: ''.join(f'M{x} {y}h{CELL}v{CELL}h-{CELL}z' for x, y in pts)
    clips = ''.join(f'<clipPath id="c{c}"><path d="{rects(pts)}"/></clipPath>' for c, pts in cols.items())
    clips += ''.join(f'<clipPath id="a{i}"><rect x="{x}" y="{y}" width="{CELL}" height="{CELL}"/></clipPath>'
                     for i, ((x, y), _, _) in enumerate(active))
    for c, pts in sorted(cols.items()):  # quiet days: the print in grey, and the colour wash
        b.append(f'<g class="in" style="animation-delay:{intro_delay(c):.2f}s"><path fill="#fbf6ea" d="{rects(pts)}"/>'
                 f'<use href="#wave" clip-path="url(#c{c})" opacity="{LEVEL_OPACITY[0]}" filter="url(#grey)"/>'
                 f'<use class="wash" href="#wave" clip-path="url(#c{c})" opacity="0" style="animation-delay:{wash_delay(c):.2f}s"/></g>')
    for i, ((x, y), lvl, c) in enumerate(active):  # days with contributions: in colour; they pop in, then bob in the wash
        b.append(f'<g class="pop" style="animation-delay:{intro_delay(c) + 0.25:.2f}s">'
                 f'<g class="bob" style="animation-delay:{wash_delay(c):.2f}s">'
                 f'<g clip-path="url(#a{i})"><use href="#wave" opacity="{LEVEL_OPACITY[lvl]}"/></g>'
                 f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" fill="none" stroke="{INK}" stroke-width="1.5"/></g></g>')
    if today_cell:
        b.append(f'<rect class="beacon" x="{today_cell[0] - 2}" y="{today_cell[1] - 2}" width="{CELL + 4}" height="{CELL + 4}" '
                 f'fill="none" stroke="{VERMILION}" stroke-width="3"/>')
    # month names where a month begins, weekday names on the left
    last_x = {GRID_Y: -99, LOW_Y: -99}
    for wi, week in enumerate(weeks):
        first = week[0][0]
        if wi and first.month == weeks[wi - 1][0][0].month:
            continue
        half_y = GRID_Y if wi < TOP_WEEKS else LOW_Y
        x = GRID_X + (wi if wi < TOP_WEEKS else wi - TOP_WEEKS) * PITCH
        if x - last_x[half_y] >= 3 * PITCH and (wi < len(weeks) - 2):
            b.append(t.text('mincho', kanji_month(first.month), 15, x, half_y - 10))
            last_x[half_y] = x
    for half_y in (GRID_Y, LOW_Y):
        for wd, name in ((1, '月'), (3, '水'), (5, '金')):
            b.append(t.text('mincho', name, 15, GRID_X - 14, half_y + wd * PITCH + 18, fill=GREY, anchor='end'))

    # the right panel: the line, the numbers, the seal and the credit
    b.append(t.text('dela', '草ではなく、', 40, 862, 118))
    b.append(f'<g class="rock">{t.text("dela", "波。", 118, 858, 250, fill=VERMILION)}</g>')
    stats = [('総貢献数', str(total), ''), ('最長連続', str(longest), '日'), ('現在の連続', str(current), '日')]
    y = 302
    for label, value, unit in stats:
        b.append(t.text('zen', label, 17, 864, y, fill=GREY, tracking=3))
        b.append(t.text('dela', value, 46, 862, y + 52))
        if unit:
            b.append(t.text('zen', unit, 20, 870 + t.width('dela', value, 46), y + 50))
        y += 84
    b.append(f'<g class="stamp"><rect x="1066" y="{H - 168}" width="76" height="76" fill="{VERMILION}"/>'
             f'<rect x="1071" y="{H - 163}" width="66" height="66" fill="none" stroke="{PAPER}" stroke-width="2.5"/>'
             + t.text('mincho', '創', 50, 1104, H - 112, fill=PAPER, anchor='middle') + '</g>')
    b.append(t.vertical('mincho', '葛飾北斎', 17, 1150, 76, fill=GREY))
    b.append(t.vertical('mincho', '神奈川沖浪裏', 17, 1126, 76, fill=GREY))

    # the footer: the legend (windows of the print at each strength), the date and the credit
    fy = H - 37
    b.append(t.text('zen', '少', 15, 30, fy + 6))
    for lvl in range(5):  # each swatch shows a bit of the crest at that strength
        x, y = 56 + lvl * 26, fy - 13
        b.append(f'<clipPath id="k{lvl}"><rect x="{x}" y="{y}" width="20" height="20"/></clipPath>'
                 f'<rect x="{x}" y="{y}" width="20" height="20" fill="#fbf6ea"/>'
                 f'<g clip-path="url(#k{lvl})"><use href="#wave" opacity="{LEVEL_OPACITY[lvl]}"'
                 + (' filter="url(#grey)"' if lvl == 0 else '')
                 + f' transform="translate({x - GRID_X - 230 - 20 * lvl} {y - GRID_Y - 100})"/></g>'
                 f'<rect x="{x}" y="{y}" width="20" height="20" fill="none" stroke="{INK}" stroke-width="1.5"/>')
    b.append(t.text('zen', '多', 15, 192, fy + 6))
    b.append(t.text('zen', '毎日自動更新', 15, 240, fy + 6, fill=GREY, tracking=2))
    b.append(t.text('mono', today.isoformat(), 15, 352, fy + 6, fill=GREY))
    b.append(t.text('zen', '神奈川沖浪裏 ／ 葛飾北斎 ／ メトロポリタン美術館（CC0）', 14, 1146, fy + 6, fill=GREY, anchor='end'))

    label = html.escape(f"{user}'s contributions: {total} in the last year, longest streak {longest} days, current streak "
                        f"{current} days - drawn as windows onto Hokusai's Great Wave")
    wave = assets['wave']
    defs = (f'<defs><image id="wave" x="{GRID_X}" y="{GRID_Y}" width="{GRID_W}" height="{GRID_H}" '
            f'preserveAspectRatio="none" href="{wave}"/>'
            '<filter id="grey" color-interpolation-filters="sRGB"><feColorMatrix type="saturate" values="0"/></filter>'
            f'{clips}{t.defs()}</defs>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
            f'aria-label="{label}"><title>{label}</title><style>{CSS}</style>{defs}{"".join(b)}</svg>\n')


# The motion. On load the grey print sweeps in column by column, the days with contributions pop in
# and the seal is stamped. Then, every WASH_EVERY seconds, a band of the print's real colour washes
# across the grey and the coloured days bob as it passes, like boats on the swell. Today's square
# pulses and the big 波 rocks. Viewers who ask for reduced motion get the finished still.
WASH_EVERY = 8


def intro_delay(col):
    return 0.15 + col * 0.06


def wash_delay(col):
    return 2.6 + col * 0.08


CSS = ('.in{animation:in .5s ease-out both}@keyframes in{from{opacity:0}}'
       f'.wash{{animation:wash {WASH_EVERY}s ease-in-out infinite}}'
       '@keyframes wash{0%{opacity:0}3%{opacity:.92}11%{opacity:0}100%{opacity:0}}'
       '.pop{transform-box:fill-box;transform-origin:50% 50%;animation:pop .45s ease-out both}'
       '@keyframes pop{0%{transform:scale(0)}70%{transform:scale(1.18)}100%{transform:scale(1)}}'
       f'.bob{{animation:bob {WASH_EVERY}s ease-in-out infinite}}'
       '@keyframes bob{0%,9%,100%{transform:translateY(0)}3%{transform:translateY(-4px)}}'
       '.beacon{animation:beacon 1.4s ease-in-out infinite}@keyframes beacon{50%{opacity:.15}}'
       '.rock{transform-box:fill-box;transform-origin:20% 95%;animation:rock 4.2s ease-in-out infinite}'
       '@keyframes rock{0%,100%{transform:rotate(-2.5deg)}50%{transform:rotate(2.5deg)}}'
       '.stamp{transform-box:fill-box;transform-origin:50% 50%;animation:stamp .45s cubic-bezier(.2,1.6,.4,1) 2.2s both}'
       '@keyframes stamp{from{opacity:0;transform:scale(1.9) rotate(-14deg)}}'
       '@media (prefers-reduced-motion:reduce){*{animation:none!important}}')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--user', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    assets = json.loads((HERE / 'assets.json').read_text(encoding='utf-8'))
    weeks = fetch(args.user)
    today = max(d[0] for w in weeks for d in w)
    svg = draw(args.user, weeks, assets, today)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg, encoding='utf-8')
    print(f'wrote {out} ({len(svg.encode()) // 1024} KB, {sum(len(w) for w in weeks)} days)')


if __name__ == '__main__':
    main()
