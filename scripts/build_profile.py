#!/usr/bin/env python3
"""Draws the animated 3D profile card from live GitHub data. Standard library only.

  METRICS_TOKEN=<token> python3 scripts/build_profile.py
"""
import json
import math
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

LOGIN = "Hir2wa"
WORD = "RELENTLESS."  # letters available: see GLYPHS
INTRO = "The 🔐 is simple:"
MOTTO = "Keep learning. Keep going. Don't quit."
OUT = Path(__file__).resolve().parent.parent / "assets"
W = 840

THEME = dict(
    sky=("#cfe3e4", "#fbe6c6"), orb="#f08a4b", ink="#1c2321", soft="#4d5b57",
    ramp=["#dcdcbf", "#a5cb8b", "#62a565", "#2f7c50", "#14523c"],
    face="#1f1b18", top="#d8573a", side="#96321f",
    band=("#1f1b18", "#fbf6ea", "#b8412a"))

# Every 3 seconds something moves: a wave through the hills, then the letters jump.
CYCLE = 6  # seconds for one hills + letters round

# Hand-drawn letters: rings of (x, y) with y up, 10 units tall. A second ring is a hole.
GLYPHS = {
    "R": (6.6, [[(0, 0), (0, 10), (4.6, 10), (6.4, 8.2), (6.4, 5.6), (5, 4.2), (6.6, 0), (4.3, 0), (2.9, 3.8), (2.1, 3.8), (2.1, 0)],
                [(2.1, 5.6), (3.9, 5.6), (4.3, 6), (4.3, 7.8), (3.9, 8.2), (2.1, 8.2)]]),
    "E": (5.8, [[(0, 0), (0, 10), (5.8, 10), (5.8, 8), (2.1, 8), (2.1, 6), (5.2, 6), (5.2, 4.1), (2.1, 4.1), (2.1, 2), (5.8, 2), (5.8, 0)]]),
    "L": (5.6, [[(0, 0), (0, 10), (2.1, 10), (2.1, 2), (5.6, 2), (5.6, 0)]]),
    "N": (6.7, [[(0, 0), (0, 10), (2.2, 10), (4.6, 4.6), (4.6, 10), (6.7, 10), (6.7, 0), (4.5, 0), (2.1, 5.4), (2.1, 0)]]),
    "T": (6.3, [[(2.1, 0), (2.1, 8), (0, 8), (0, 10), (6.3, 10), (6.3, 8), (4.2, 8), (4.2, 0)]]),
    "S": (6.2, [[(0, 0), (0, 2), (4.1, 2), (4.1, 4), (1.6, 4), (0, 5.4), (0, 8.6), (1.5, 10), (6.1, 10), (6.1, 8), (2.1, 8), (2.1, 6), (4.6, 6), (6.2, 4.6), (6.2, 1.4), (4.7, 0)]]),
    ".": (2.2, [[(0, 0), (0, 2.2), (2.2, 2.2), (2.2, 0)]]),
}


# ---------------------------------------------------------------- data

def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": variables}).encode(),
        {"Authorization": "Bearer " + os.environ["METRICS_TOKEN"], "User-Agent": "profile-cards"})
    with urllib.request.urlopen(req, timeout=60) as res:
        body = json.load(res)
    if body.get("errors"):
        raise SystemExit(f"GitHub API error: {body['errors']}")
    return body["data"]["user"]


def fetch_year(year):
    cal = gql("""query($l:String!,$a:DateTime!,$b:DateTime!){user(login:$l){contributionsCollection(from:$a,to:$b){
        contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}""",
              l=LOGIN, a=f"{year}-01-01T00:00:00Z", b=f"{year}-12-31T23:59:59Z")
    return {date.fromisoformat(d["date"]): d["contributionCount"]
            for week in cal["contributionsCollection"]["contributionCalendar"]["weeks"] for d in week["contributionDays"]}


def fetch():
    created = gql("query($l:String!){user(login:$l){createdAt}}", l=LOGIN)["createdAt"]
    with ThreadPoolExecutor(4) as pool:
        years = pool.map(fetch_year, range(int(created[:4]), datetime.now(timezone.utc).year + 1))
        return {d: n for year in years for d, n in year.items()}


def streaks(days, today):
    longest = run = 0
    d = min(days)
    while d <= today:
        run = run + 1 if days.get(d, 0) else 0
        longest = max(longest, run)
        d += timedelta(1)
    # A day that has not had a contribution yet does not break the streak.
    d = today if days.get(today, 0) else today - timedelta(1)
    current = 0
    while days.get(d, 0):
        current += 1
        d -= timedelta(1)
    return current, longest


# ---------------------------------------------------------------- drawing

def pts(points):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


def poly(points, fill):
    return f'<polygon points="{pts(points)}" fill="{fill}"/>'


def shade(hex_, k):
    rgb = [int(hex_[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{max(0, min(255, round(c * k))):02x}" for c in rgb)


def text(x, y, s, size, fill, weight=400, anchor="start"):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{escape(str(s))}</text>'


def block(x, y, wv, dv, h, color):
    """Box standing on the ground at (x, y); top, left and front faces are visible."""
    a, b = (x, y - h), (x + wv[0], y + wv[1] - h)
    c, d = (b[0] + dv[0], b[1] + dv[1]), (x + dv[0], y + dv[1] - h)
    return (poly([a, d, (d[0], d[1] + h), (x, y)], shade(color, .58))
            + poly([d, c, (c[0], c[1] + h), (d[0], d[1] + h)], shade(color, .78))
            + poly([a, b, c, d], color))


def lettering(word, x, y, width, wv, dv, depth, t):
    """Extruded word standing along the direction `wv`."""
    gap = 1.25
    units = sum(GLYPHS[c][0] for c in word) + gap * (len(word) - 1)
    k = width / units
    slope = wv[1] / wv[0]
    n = math.hypot(*dv)
    off = (-dv[0] / n * depth, -dv[1] / n * depth)
    out, u = [], 0
    for i, ch in enumerate(word):
        adv, rings = GLYPHS[ch]
        rings = [[(x + (u + px) * k, y + (u + px) * k * slope - py * k) for px, py in ring] for ring in rings]
        sides = []
        for ring in rings:
            for p, q in zip(ring, ring[1:] + ring[:1]):
                ex, ey = q[0] - p[0], q[1] - p[1]
                if ey * off[0] - ex * off[1] > 0:  # this edge faces the viewer
                    quad = [p, q, (q[0] + off[0], q[1] + off[1]), (p[0] + off[0], p[1] + off[1])]
                    sides.append((p[1] + q[1], poly(quad, t["top"] if abs(ex) > abs(ey) else t["side"])))
        face = "".join("M" + "L".join(f"{a:.1f} {b:.1f}" for a, b in ring) + "Z" for ring in rings)
        out.append(f'<g class="letter" style="animation-delay:{.5 + i * .07:.2f}s,{2 + CYCLE / 2 + i * .1:.2f}s">' + "".join(s for _, s in sorted(sides, reverse=True))
                   + f'<path d="{face}" fill="{t["face"]}" fill-rule="evenodd"/></g>')
        u += adv + gap
    return "".join(reversed(out))


def band(y, t):
    """Imigongo-style zigzag border."""
    dark, pale, red = t["band"]
    out = [f'<rect y="{y}" width="{W}" height="24" fill="{dark}"/><g class="band">']
    for x in range(-24, W, 24):
        out.append(poly([(x, y + 24), (x + 12, y + 2), (x + 24, y + 24)], pale))
        out.append(poly([(x + 4, y + 24), (x + 12, y + 9), (x + 20, y + 24)], red))
        out.append(poly([(x + 8.5, y + 24), (x + 12, y + 17), (x + 15.5, y + 24)], dark))
    return "".join(out) + "</g>"


def card(h, title, desc, t, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" height="{h}" role="img" aria-labelledby="t d">
<title id="t">{escape(title)}</title><desc id="d">{escape(desc)}</desc>
<style>text{{font-family:"Avenir Next","Segoe UI",Ubuntu,"Helvetica Neue",sans-serif;font-variant-numeric:tabular-nums}}
.week{{animation:up .7s cubic-bezier(.2,.8,.3,1) both,wave {CYCLE}s ease-in-out infinite}}
.letter{{animation:up .7s cubic-bezier(.2,.8,.3,1) both,jump {CYCLE}s ease-in-out infinite}}
.glow{{transform-origin:690px 92px;animation:glow {CYCLE / 2:g}s ease-out infinite}}
.band{{animation:slide {CYCLE / 2:g}s linear infinite}}
@keyframes up{{from{{opacity:0;transform:translateY(26px)}}}}
@keyframes wave{{0%,14%,100%{{transform:none}}7%{{transform:translateY(-26px)}}}}
@keyframes jump{{0%,14%,100%{{transform:none}}6%{{transform:translateY(-22px)}}11%{{transform:translateY(3px)}}}}
@keyframes glow{{from{{opacity:.45;transform:scale(1)}}to{{opacity:0;transform:scale(1.7)}}}}
@keyframes slide{{to{{transform:translateX(24px)}}}}
@media(prefers-reduced-motion:reduce){{.week,.letter,.glow,.band{{animation:none}}.glow{{opacity:0}}}}</style>
<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="{t['sky'][0]}"/><stop offset="1" stop-color="{t['sky'][1]}"/></linearGradient>
<clipPath id="c"><rect width="{W}" height="{h}" rx="14"/></clipPath></defs>
<g clip-path="url(#c)"><rect width="{W}" height="{h}" fill="url(#sky)"/>{body}{band(h - 24, t)}</g></svg>
"""


def hero(days, today, t):
    start = today - timedelta(364)
    start -= timedelta((start.weekday() + 1) % 7)  # weeks start on Sunday, as on GitHub
    window = {d: n for d, n in days.items() if start <= d <= today}
    peak = max(window.values()) or 1
    wv, dv, ox, oy = (13.2, -3.1), (6.2, 6.6), 44, 432
    cell_w, cell_d = (wv[0] * .86, wv[1] * .86), (dv[0] * .86, dv[1] * .86)

    body = [f'<circle class="glow" cx="690" cy="92" r="46" fill="{t["orb"]}"/><circle cx="690" cy="92" r="46" fill="{t["orb"]}"/>']
    body.append(text(44, 62, "Hirwa Alain Fabrice", 30, t["ink"], 700))
    body.append(text(44, 102, INTRO, 18, t["soft"]))
    body.append(text(44, 131, MOTTO, 20, t["ink"], 600))
    body.append(lettering(WORD, 58, 342, 706, wv, dv, 17, t))

    n_weeks = (today - start).days // 7 + 1
    for w in reversed(range(n_weeks)):
        blocks = []
        for d in range(7):
            n = window.get(start + timedelta(w * 7 + d))
            if n is None:
                continue
            level = math.sqrt(n / peak)
            color = t["ramp"][0] if n == 0 else t["ramp"][min(4, 1 + int(level * 4))]
            blocks.append(block(ox + w * wv[0] + d * dv[0], oy + w * wv[1] + d * dv[1], cell_w, cell_d, 2 + level * 74, color))
        body.append(f'<g class="week" style="animation-delay:{w * .015:.2f}s,{2 + w * .035:.2f}s">{"".join(blocks)}</g>')

    # Month names along the front edge.
    last = None
    for w in range(n_weeks):
        first = start + timedelta(w * 7)
        if first.month != last and first.day <= 7:
            last = first.month
            body.append(text(ox + w * wv[0] + 7 * dv[0] + 2, oy + w * wv[1] + 7 * dv[1] + 15, first.strftime("%b"), 12, t["soft"]))

    current, longest = streaks(days, today)
    busiest = max(window, key=window.get)
    year = sum(n for d, n in window.items() if d > today - timedelta(365))
    stats = [(f"{year:,}", "contributions, last 12 months"), (f"{sum(days.values()):,}", "contributions, all time"),
             (f"{current}", "day streak, right now"), (f"{longest}", "day streak, longest"),
             (f"{window[busiest]}", f"on my busiest day, {busiest.day} {busiest:%b}")]
    xs = [44, 254, 428, 562, 690]
    for x, (value, label) in zip(xs, stats):
        body.append(text(x, 556, value, 30, t["ink"], 700))
        for i, part in enumerate(label.split(", ")):
            body.append(text(x, 577 + i * 17, part, 13.5, t["soft"]))
    desc = "; ".join(f"{v} {l}" for v, l in stats)
    return card(640, f"{WORD} Hirwa Alain Fabrice's year in contributions", desc, t, "".join(body))


if __name__ == "__main__":
    days = fetch()
    today = max(d for d in days if d <= datetime.now(timezone(timedelta(hours=2))).date())  # Kigali time
    OUT.mkdir(exist_ok=True)
    (OUT / "hero.svg").write_text(hero(days, today, THEME))
    print(f"{sum(days.values())} contributions, up to {today}")
