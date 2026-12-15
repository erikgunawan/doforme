"""Build the doforme brand artwork: animated README banner, animated flow, and icon.

Standard library only. The SVGs animate with CSS keyframes, so they play on GitHub
inside an <img>. Without animation support (or with reduced motion) each SVG shows
a complete still picture.

    python3 docs/media/build_brand.py                 # write the SVGs next to this file
    python3 docs/media/build_brand.py --frame 4.5 --out /tmp/frames   # still snapshots

The plugin icon (.claude-plugin/icon.png) is rasterized from doforme-icon.svg, for
example with: ffmpeg -i docs/media/doforme-icon.svg -vf scale=512:512 .claude-plugin/icon.png
"""
import argparse
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent

INK = '#0b1020'
INK_2 = '#141b34'
PANEL = '#111831'
LINE = '#2a3558'
TEXT = '#eef2fb'
MUTED = '#93a0bf'
ORANGE = '#ff8a4c'
PINK = '#ff4f8b'
VIOLET = '#8b5cf6'
GREEN = '#34d399'
AMBER = '#fbbf24'
SPACED = ' letter-spacing=".5"'
SPACED_1 = ' letter-spacing="1"'
SANS = "ui-sans-serif, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'DejaVu Sans Mono', monospace"


class Scene:
    """An SVG with timed tracks. Each track animates one property of one element."""

    def __init__(self, width, height, duration, title, desc):
        self.width, self.height, self.duration = width, height, duration
        self.title, self.desc = title, desc
        self.defs, self.body, self.tracks = [], [], []

    def track(self, prop, points):
        """Register (time, value) points; return the class name to put on an element."""
        name = 'a%d' % len(self.tracks)
        self.tracks.append((name, prop, sorted(points)))
        return name

    def show(self, start, end, fade=0.3):
        """Opacity 1 between start and end (seconds), 0 otherwise, within one loop."""
        points = [(0, 0), (max(start - fade, 0), 0), (start, 1), (end, 1)]
        if end < self.duration:
            points += [(min(end + fade, self.duration), 0), (self.duration, 0)]
        else:
            points += [(self.duration, 1)]
        return self.track('opacity', points)

    def value(self, points, t):
        for (t0, v0), (t1, v1) in zip(points, points[1:]):
            if t0 <= t <= t1:
                return v0 if t1 == t0 else v0 + (v1 - v0) * (t - t0) / (t1 - t0)
        return points[-1][1]

    def css(self, frame=None):
        rules = []
        for name, prop, points in self.tracks:
            if frame is not None:
                v = self.value(points, frame)
                rules.append(f'.{name}{{{declaration(prop, v)}}}')
                continue
            steps = []
            for t, v in points:
                steps.append(f'{100 * t / self.duration:.3f}%{{{declaration(prop, v)}}}')
            rules.append(f'@keyframes k{name}{{{"".join(steps)}}}')
            rules.append(f'.{name}{{animation:k{name} {self.duration}s linear infinite}}')
        if frame is None:
            rules.append('@media (prefers-reduced-motion: reduce){*{animation:none!important}}')
        return '\n'.join(rules)

    def render(self, frame=None):
        return '\n'.join([
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
            f'viewBox="0 0 {self.width} {self.height}" role="img" aria-labelledby="title desc">',
            f'<title id="title">{escape(self.title)}</title>',
            f'<desc id="desc">{escape(self.desc)}</desc>',
            '<defs>', *self.defs, '</defs>',
            f'<style>\n{self.css(frame)}\n</style>',
            *self.body, '</svg>', ''])


def declaration(prop, v):
    if prop == 'opacity':
        return f'opacity:{v:.3f}'
    if prop == 'x':
        return f'transform:translateX({v:.1f}px)'
    raise ValueError(prop)


def text(x, y, value, size, fill=TEXT, weight=400, family=SANS, anchor='start', cls=None, extra=''):
    c = f' class="{cls}"' if cls else ''
    return (f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{c}{extra}>{escape(value)}</text>')


def gradients():
    return [
        f'<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{INK}"/>'
        f'<stop offset="1" stop-color="{INK_2}"/></linearGradient>',
        f'<linearGradient id="brand" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{ORANGE}"/>'
        f'<stop offset=".55" stop-color="{PINK}"/><stop offset="1" stop-color="{VIOLET}"/></linearGradient>',
        f'<radialGradient id="glow" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="{PINK}" stop-opacity=".55"/>'
        f'<stop offset="1" stop-color="{PINK}" stop-opacity="0"/></radialGradient>',
        f'<radialGradient id="haze" cx=".85" cy=".1" r=".7"><stop offset="0" stop-color="{VIOLET}" stop-opacity=".28"/>'
        f'<stop offset="1" stop-color="{VIOLET}" stop-opacity="0"/></radialGradient>',
        f'<radialGradient id="haze2" cx=".05" cy=".95" r=".6"><stop offset="0" stop-color="{ORANGE}" stop-opacity=".18"/>'
        f'<stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/></radialGradient>',
    ]


def backdrop(s, radius=28):
    w, h = s.width, s.height
    s.body += [
        f'<rect width="{w}" height="{h}" rx="{radius}" fill="url(#bg)"/>',
        f'<rect width="{w}" height="{h}" rx="{radius}" fill="url(#haze)"/>',
        f'<rect width="{w}" height="{h}" rx="{radius}" fill="url(#haze2)"/>',
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="{radius - 1}" fill="none" stroke="{LINE}" stroke-width="2"/>',
    ]
    # A faint dot grid gives depth without competing with the text.
    s.defs.append(f'<pattern id="dots" width="28" height="28" patternUnits="userSpaceOnUse">'
                  f'<circle cx="2" cy="2" r="1.2" fill="{TEXT}" fill-opacity=".06"/></pattern>')
    s.body.append(f'<rect width="{w}" height="{h}" rx="{radius}" fill="url(#dots)"/>')


def typed(s, x, y, value, size, start, per_char, end, fill=TEXT, cover=PANEL):
    """Monospace text revealed one character at a time by a sliding cover."""
    char_w = size * 0.62
    width = len(value) * char_w + 4
    points = [(0, -width), (start, -width)]
    for i in range(1, len(value) + 1):
        t = start + i * per_char
        points += [(t - 0.001, -width + (i - 1) * char_w), (t, -width + i * char_w)]
    points += [(end, 0), (s.duration, 0)]
    cls = s.track('x', points)
    clip = 'clip%d' % len(s.defs)
    s.defs.append(f'<clipPath id="{clip}"><rect x="{x - 2}" y="{y - size}" width="{width + 4}" height="{size * 1.4}"/></clipPath>')
    s.body.append(text(x, y, value, size, fill, 500, MONO))
    # Base position (no animation) leaves the text uncovered.
    s.body.append(f'<g clip-path="url(#{clip})"><rect class="{cls}" x="{x + width}" y="{y - size}" '
                  f'width="{width + 4}" height="{size * 1.4}" fill="{cover}"/></g>')
    end_x = len(value) * char_w
    caret = s.track('x', [(0, -end_x), (start, -end_x)] + [p for i in range(1, len(value) + 1) for p in
                     ((start + i * per_char - .001, (i - 1) * char_w - end_x), (start + i * per_char, i * char_w - end_x))]
                    + [(s.duration, 0)])
    # Visible while typing; the command is entered at `end`.
    blink = s.track('opacity', [(0, 1), (end, 1), (end + .01, 0), (s.duration - .01, 0), (s.duration, 1)])
    s.body.append(f'<g class="{blink}"><rect class="{caret}" x="{x + 2 + end_x:.1f}" y="{y - size + 3}" '
                  f'width="{size * .55:.1f}" height="{size + 1}" rx="2" fill="{PINK}"/></g>')


def banner():
    T = 10.0
    s = Scene(1280, 440, T, '/doforme — bug report in, reviewable PR out',
              'The /doforme wordmark. A terminal types /doforme #42 and doforme analyzes, plans, waits for your '
              'approval, fixes, tests, reviews and prepares a PR draft. A track below lights up each stage.')
    s.defs += gradients()
    backdrop(s)
    # Left: product name and promise.
    s.body += [
        f'<rect x="72" y="58" width="388" height="34" rx="17" fill="{PANEL}" stroke="{LINE}"/>',
        f'<circle cx="94" cy="75" r="5" fill="{GREEN}"/>',
        text(108, 81, 'FOR CLAUDE CODE  ·  ANTIGRAVITY CLI', 14, MUTED, 600, SANS, extra=' letter-spacing="1.2"'),
        f'<text x="66" y="196" font-family="{MONO}" font-size="104" font-weight="700" fill="{TEXT}" letter-spacing="-3">'
        f'<tspan fill="url(#brand)">/</tspan>doforme</text>',
        text(72, 254, 'Bug report in. Reviewable PR out.', 36, TEXT, 700),
        text(72, 294, 'Evidence first, your approval before any edit, tests before the draft.', 19, MUTED),
    ]
    # Right: a small terminal session.
    x0, y0, w, h = 772, 52, 440, 262
    s.body += [
        f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" rx="16" fill="{PANEL}" stroke="{LINE}" stroke-width="1.5"/>',
        *[f'<circle cx="{x0 + 22 + i * 18}" cy="{y0 + 20}" r="5.5" fill="{c}"/>' for i, c in enumerate(('#ff5f57', '#febc2e', '#28c840'))],
        text(x0 + w / 2, y0 + 25, 'your-project — claude', 13, MUTED, 500, SANS, 'middle'),
        f'<line x1="{x0}" y1="{y0 + 40}" x2="{x0 + w}" y2="{y0 + 40}" stroke="{LINE}"/>',
        text(x0 + 22, y0 + 74, '>', 18, PINK, 700, MONO),
    ]
    typed(s, x0 + 44, y0 + 74, '/doforme #42', 18, 0.6, 0.11, 2.0)
    lines = [(2.2, '●', AMBER, 'Analyzing issue #42 …'),
             (3.3, '✓', GREEN, 'Root cause found, plan ready'),
             (4.4, '?', PINK, 'Approve 2 files + 1 test?  Yes'),
             (5.7, '✓', GREEN, 'Fixed · tested · reviewed'),
             (7.0, '✓', GREEN, 'PR draft ready for your review')]
    for i, (t, mark, color, value) in enumerate(lines):
        cls = s.show(t, T - 0.6)
        y = y0 + 112 + i * 32
        s.body.append(f'<g class="{cls}">{text(x0 + 22, y, mark, 17, color, 700, MONO)}'
                      f'{text(x0 + 46, y, value, 16, TEXT if mark != "●" else MUTED, 500, MONO)}</g>')
    # Bottom: the stage track with a travelling comet.
    stages = ['Issue', 'Analyze', 'Plan', 'You approve', 'Fix', 'Test', 'Review', 'PR draft']
    times = [2.0, 2.4, 3.3, 4.4, 5.2, 5.5, 5.8, 7.0]
    left, right, ty = 112, 1168, 360
    step = (right - left) / (len(stages) - 1)
    s.body.append(f'<line x1="{left}" y1="{ty}" x2="{right}" y2="{ty}" stroke="{LINE}" stroke-width="3" stroke-linecap="round"/>')
    fill = s.track('x', [(0, -(right - left)), (times[0], -(right - left))] +
                   [(t, -(right - left) + i * step) for i, t in enumerate(times)] + [(T - .6, 0), (T, 0)])
    clip = 'trackclip'
    s.defs.append(f'<clipPath id="{clip}"><rect x="{left}" y="{ty - 3}" width="{right - left}" height="6"/></clipPath>')
    s.body.append(f'<g clip-path="url(#{clip})"><rect class="{fill}" x="{left}" y="{ty - 2}" width="{right - left}" '
                  f'height="4" rx="2" fill="url(#brand)"/></g>')
    fade = s.track('opacity', [(0, 0), (times[0] - .3, 0), (times[0], 1), (T - .6, 1), (T, 0)])
    s.body.append(f'<g class="{fade}"><circle class="{fill}" cx="{right}" cy="{ty}" r="22" fill="url(#glow)"/>'
                  f'<circle class="{fill}" cx="{right}" cy="{ty}" r="7" fill="#fff"/></g>')
    for i, (label, t) in enumerate(zip(stages, times)):
        cx = left + i * step
        gate = label == 'You approve'
        on = s.show(t, T - .6)
        color = PINK if gate else GREEN if label == 'PR draft' else ORANGE
        shape = (f'<rect x="{cx - 9}" y="{ty - 9}" width="18" height="18" rx="3" transform="rotate(45 {cx} {ty})"'
                 if gate else f'<circle cx="{cx}" cy="{ty}" r="10"')
        s.body.append(f'{shape} fill="{INK}" stroke="{LINE}" stroke-width="3"/>')
        s.body.append(f'<g class="{on}">{shape} fill="{color}" stroke="{INK}" stroke-width="3"/></g>')
        s.body.append(text(cx, ty + 42, label, 16, MUTED, 600, SANS, 'middle'))
        s.body.append(f'<g class="{on}">{text(cx, ty + 42, label, 16, TEXT, 600, SANS, "middle")}</g>')
    return s


def icon(kind, cx, cy, color):
    """Small line icons drawn from primitives so they need no font."""
    a = f'fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"'
    if kind == 'issue':
        return f'<circle cx="{cx}" cy="{cy}" r="15" {a}/><circle cx="{cx}" cy="{cy}" r="4" fill="{color}"/>'
    if kind == 'analyze':
        return (f'<circle cx="{cx - 4}" cy="{cy - 4}" r="11" {a}/>'
                f'<path d="M{cx + 4} {cy + 4}L{cx + 15} {cy + 15}" {a}/>')
    if kind == 'plan':
        return (f'<rect x="{cx - 13}" y="{cy - 16}" width="26" height="32" rx="4" {a}/>'
                + ''.join(f'<path d="M{cx - 7} {cy - 7 + i * 7}H{cx + 7 - (i == 2) * 5}" {a}/>' for i in range(3)))
    if kind == 'approve':
        return (f'<path d="M{cx} {cy - 17}L{cx + 14} {cy - 11}V{cy + 1}C{cx + 14} {cy + 10} {cx + 7} {cy + 15} {cx} {cy + 18}'
                f'C{cx - 7} {cy + 15} {cx - 14} {cy + 10} {cx - 14} {cy + 1}V{cy - 11}Z" {a}/>'
                f'<path d="M{cx - 6} {cy}L{cx - 1} {cy + 5}L{cx + 7} {cy - 5}" {a}/>')
    if kind == 'fix':
        return (f'<path d="M{cx - 7} {cy - 11}L{cx - 17} {cy}L{cx - 7} {cy + 11}" {a}/>'
                f'<path d="M{cx + 7} {cy - 11}L{cx + 17} {cy}L{cx + 7} {cy + 11}" {a}/>'
                f'<path d="M{cx + 3} {cy - 15}L{cx - 3} {cy + 15}" {a}/>')
    if kind == 'test':
        return (f'<path d="M{cx - 6} {cy - 16}V{cy - 4}L{cx - 15} {cy + 12}C{cx - 16} {cy + 15} {cx - 14} {cy + 17} {cx - 11} {cy + 17}'
                f'H{cx + 11}C{cx + 14} {cy + 17} {cx + 16} {cy + 15} {cx + 15} {cy + 12}L{cx + 6} {cy - 4}V{cy - 16}" {a}/>'
                f'<path d="M{cx - 9} {cy - 16}H{cx + 9}" {a}/><path d="M{cx - 10} {cy + 6}H{cx + 10}" {a}/>')
    if kind == 'review':
        return (f'<path d="M{cx - 18} {cy}C{cx - 10} {cy - 12} {cx + 10} {cy - 12} {cx + 18} {cy}'
                f'C{cx + 10} {cy + 12} {cx - 10} {cy + 12} {cx - 18} {cy}Z" {a}/><circle cx="{cx}" cy="{cy}" r="5" {a}/>')
    if kind == 'pr':
        return (f'<circle cx="{cx - 9}" cy="{cy - 12}" r="4.5" {a}/><circle cx="{cx - 9}" cy="{cy + 12}" r="4.5" {a}/>'
                f'<circle cx="{cx + 10}" cy="{cy + 12}" r="4.5" {a}/><path d="M{cx - 9} {cy - 7}V{cy + 7}" {a}/>'
                f'<path d="M{cx + 10} {cy + 7}V{cy - 3}C{cx + 10} {cy - 8} {cx + 6} {cy - 11} {cx + 1} {cy - 11}H{cx - 2}" {a}/>'
                f'<path d="M{cx + 2} {cy - 15}L{cx - 2} {cy - 11}L{cx + 2} {cy - 7}" {a}/>')
    raise ValueError(kind)


FLOW = [
    ('issue', 'Issue', 'you', 'You type one command',
     'Type /doforme #42 with a GitHub issue number, an issue URL or a local ticket ID.'),
    ('analyze', 'Analyze', 'auto', 'Find the real cause, read-only',
     'Reads the issue, the code and your confirmed requirements. Facts and guesses stay apart.'),
    ('plan', 'Plan', 'auto', 'Propose a small, exact repair',
     'Names the files it wants to change and the tests it wants to run.'),
    ('approve', 'You approve', 'you', 'Nothing is edited before your yes',
     'You see the exact scope. Approve it, change it, or stop here.'),
    ('fix', 'Fix', 'auto', 'Change only what you approved',
     'Edits the approved files and shows the test failing first, then passing.'),
    ('test', 'Test', 'auto', 'Check it independently',
     'A separate stage runs the approved checks and maps them to acceptance criteria.'),
    ('review', 'Review', 'auto', 'Inspect the real diff',
     'Reviews the actual patch with fresh test evidence before any draft.'),
    ('pr', 'PR draft', 'auto', 'A draft your team can review',
     'Summary, tests and risks in a local PR draft. You decide when to publish.'),
]


def flow():
    scene_len, T = 2.6, 2.6 * len(FLOW) + 1.4
    s = Scene(1280, 640, T, 'How /doforme works',
              'One command takes an issue through Analyze, Plan, your approval, Fix, Test, Review and a PR draft. '
              'Each stage lights up in turn with a one-line explanation. Nothing is edited before you approve the scope.')
    s.defs += gradients()
    s.defs.append(f'<filter id="lift" x="-20%" y="-20%" width="140%" height="140%">'
                  f'<feDropShadow dx="0" dy="8" stdDeviation="10" flood-color="{PINK}" flood-opacity=".35"/></filter>')
    backdrop(s)
    s.body += [
        f'<text x="64" y="92" font-family="{SANS}" font-size="44" font-weight="800" fill="{TEXT}">How '
        f'<tspan font-family="{MONO}" fill="url(#brand)">/doforme</tspan> works</text>',
        text(64, 132, 'One command. Six checked stages. You stay in control of every change.', 21, MUTED),
    ]
    n = len(FLOW)
    card_w, gap, top, card_h = 128, 14, 196, 168
    left = (s.width - (n * card_w + (n - 1) * gap)) / 2
    for i, (kind, label, who, _, _) in enumerate(FLOW):
        x = left + i * (card_w + gap)
        cx, start, end = x + card_w / 2, i * scene_len, (i + 1) * scene_len
        you = who == 'you'
        accent = PINK if you else ORANGE
        last = i == n - 1
        active = s.show(start, T - .5 if last else end - .05, .25)
        # The last stage stays active until the loop restarts, so it never shows "done".
        done = s.track('opacity', [(0, 0), (T, 0)]) if last else s.show(end, T - .5, .25)
        if i:
            ax = x - gap
            s.body.append(f'<path d="M{ax + 2} {top + 70}H{x - 2}" stroke="{LINE}" stroke-width="3" stroke-linecap="round"/>')
        s.body += [
            f'<rect x="{x}" y="{top}" width="{card_w}" height="{card_h}" rx="18" fill="{PANEL}" stroke="{LINE}" stroke-width="2"/>',
            f'<g opacity=".55">{icon(kind, cx, top + 62, MUTED)}</g>',
            text(cx, top + 122, label, 18, MUTED, 700, SANS, 'middle'),
            text(cx, top + 147, 'you decide' if you else 'doforme', 13, MUTED, 600, SANS, 'middle', extra=SPACED),
            # Done state: a calm check. Base (static picture) shows every stage done.
            f'<g class="{done}"><rect x="{x}" y="{top}" width="{card_w}" height="{card_h}" rx="18" fill="{PANEL}" '
            f'stroke="{GREEN}" stroke-opacity=".7" stroke-width="2"/>{icon(kind, cx, top + 62, GREEN)}'
            f'{text(cx, top + 122, label, 18, TEXT, 700, SANS, "middle")}'
            f'{text(cx, top + 147, "you decided" if you else "done", 13, GREEN, 600, SANS, "middle", extra=SPACED)}'
            f'<circle cx="{x + card_w - 18}" cy="{top + 18}" r="9" fill="{GREEN}"/>'
            f'<path d="M{x + card_w - 22} {top + 18}l3 3l6 -6" fill="none" stroke="{INK}" stroke-width="2.4" '
            f'stroke-linecap="round" stroke-linejoin="round"/></g>',
        ]
        # Active state is not part of the still picture, so its base opacity is 0.
        s.body.append(
            f'<g class="{active}" opacity="0"><rect x="{x - 4}" y="{top - 10}" width="{card_w + 8}" height="{card_h + 8}" rx="20" '
            f'fill="{INK_2}" stroke="url(#brand)" stroke-width="3" filter="url(#lift)"/>{icon(kind, cx, top + 54, accent)}'
            f'{text(cx, top + 114, label, 18, TEXT, 800, SANS, "middle")}'
            f'{text(cx, top + 139, "your turn" if you else "working…", 13, accent, 700, SANS, "middle")}</g>')
    # Caption panel: one line per stage, plus a summary for the still picture.
    py = 424
    s.body.append(f'<rect x="{left}" y="{py}" width="{s.width - 2 * left}" height="132" rx="18" fill="{PANEL}" stroke="{LINE}" stroke-width="2"/>')
    for i, (kind, label, who, head, detail) in enumerate(FLOW):
        start, end = i * scene_len, (i + 1) * scene_len
        cls = s.show(start + .1, end - .15 if i < n - 1 else T - .5, .2)
        tag = 'YOU' if who == 'you' else 'DOFORME'
        color = PINK if who == 'you' else ORANGE
        s.body.append(
            f'<g class="{cls}" opacity="0">'
            f'<rect x="{left + 28}" y="{py + 30}" width="{len(tag) * 10 + 26}" height="28" rx="14" fill="{color}" fill-opacity=".16" stroke="{color}"/>'
            f'{text(left + 41, py + 49, tag, 13, color, 800, SANS, extra=SPACED_1)}'
            f'{text(left + len(tag) * 10 + 70, py + 52, head, 24, TEXT, 700)}'
            f'{text(left + 28, py + 98, detail, 19, MUTED)}</g>')
    summary = s.track('opacity', [(0, 0), (T, 0)])
    s.body.append(f'<g class="{summary}">'
                  f'{text(left + 28, py + 56, "Issue in, reviewable PR draft out.", 24, TEXT, 700)}'
                  f'{text(left + 28, py + 98, "doforme does the legwork. You approve the scope, and your team decides what ships.", 19, MUTED)}</g>')
    # Progress bar and legend.
    by = 590
    s.body.append(f'<rect x="{left}" y="{by}" width="{s.width - 2 * left}" height="6" rx="3" fill="{LINE}"/>')
    bar_w = s.width - 2 * left
    grow = s.track('x', [(0, -bar_w), (T - 1.4, 0), (T - .5, 0), (T, -bar_w)])
    s.defs.append(f'<clipPath id="barclip"><rect x="{left}" y="{by}" width="{bar_w}" height="6" rx="3"/></clipPath>')
    s.body.append(f'<g clip-path="url(#barclip)"><rect class="{grow}" x="{left}" y="{by}" width="{bar_w}" height="6" fill="url(#brand)"/></g>')
    lx = s.width - left - 330
    s.body += [f'<circle cx="{lx}" cy="{by - 22}" r="6" fill="{ORANGE}"/>', text(lx + 14, by - 16, 'doforme works', 15, MUTED, 600),
               f'<circle cx="{lx + 150}" cy="{by - 22}" r="6" fill="{PINK}"/>', text(lx + 164, by - 16, 'you decide', 15, MUTED, 600)]
    return s


def plugin_icon():
    s = Scene(512, 512, 1, 'doforme icon', 'A slash and a check mark on a warm gradient.')
    s.defs.append(f'<linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{ORANGE}"/>'
                  f'<stop offset=".55" stop-color="{PINK}"/><stop offset="1" stop-color="{VIOLET}"/></linearGradient>')
    a = 'fill="none" stroke="#fff" stroke-linecap="round" stroke-linejoin="round"'
    s.body += ['<rect width="512" height="512" rx="112" fill="url(#g)"/>',
               f'<path d="M206 112L130 400" {a} stroke-width="52"/>',
               f'<path d="M246 280L314 348L410 196" {a} stroke-width="52"/>']
    return s


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--frame', type=float, help='write still snapshots at this many seconds instead')
    p.add_argument('--out', type=Path, default=HERE)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    outputs = {'doforme-banner.svg': banner(), 'doforme-flow.svg': flow(), 'doforme-icon.svg': plugin_icon()}
    for name, scene in outputs.items():
        if args.frame is not None and scene.duration == 1:
            continue
        frame = None if args.frame is None else args.frame % scene.duration
        target = args.out / (name if frame is None else name.replace('.svg', f'-{args.frame:g}s.svg'))
        target.write_text(scene.render(frame), encoding='utf-8')
        print(target)


if __name__ == '__main__':
    main()
