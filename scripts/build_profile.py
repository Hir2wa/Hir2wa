#!/usr/bin/env python3
"""Draws the 3D profile cards from live GitHub data. Standard library only.

  METRICS_TOKEN=<token> python3 scripts/build_profile.py

Counts the repos I own plus team repos I have commits in, forks excluded, and only
my own commits. Private and team repos are never named.
"""
import json
import math
import os
import urllib.request
from collections import Counter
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

THEMES = {
    "dark": dict(
        sky=("#0b1626", "#17323a"), orb="#f3e3bd", ink="#f4ecdc", soft="#a9bdb9", line="#35504f",
        ramp=["#1d3b3b", "#1f5a45", "#2c8255", "#57ad63", "#a8d977"],
        face="#f7eedb", top="#d8573a", side="#8e2f20", surface="#10201f",
        lang=["#338ced", "#d28e05", "#00a888", "#e24d8b", "#0aac23", "#eb6263", "#e76624", "#9887ef"], grey="#7f918e", none="#4d615f",
        band=("#0a1212", "#f4ecdc", "#b8412a")),
    "light": dict(
        sky=("#cfe3e4", "#fbe6c6"), orb="#f08a4b", ink="#1c2321", soft="#4d5b57", line="#c9c2ae",
        ramp=["#dcdcbf", "#a5cb8b", "#62a565", "#2f7c50", "#14523c"],
        face="#1f1b18", top="#d8573a", side="#96321f", surface="#fbf6ea",
        lang=["#257de0", "#f2a600", "#00b894", "#ee7fac", "#008a17", "#ec4647", "#f47230", "#6a4ce2"], grey="#8b938f", none="#bcbfb2",
        band=("#1f1b18", "#fbf6ea", "#b8412a")),
}

# A language keeps its colour whatever its rank; anything else is drawn as "Other".
LANGS = ["Java", "JavaScript", "HTML", "TypeScript", "Python", "CSS", "Rust", "C#"]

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


def fetch_repos(uid, affiliations):
    repos, cursor = [], None
    while True:
        page = gql("""query($l:String!,$c:String,$u:ID!,$a:[RepositoryAffiliation]){user(login:$l){
            repositories(first:20,after:$c,ownerAffiliations:$a,isFork:false){
            pageInfo{hasNextPage endCursor} nodes{isPrivate owner{login}
              languages(first:50,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}
              defaultBranchRef{target{... on Commit{history(author:{id:$u}){totalCount}}}}}}}}""",
                   l=LOGIN, c=cursor, u=uid, a=affiliations)["repositories"]
        for r in page["nodes"]:
            langs = {e["node"]["name"]: e["size"] for e in r["languages"]["edges"]}
            ref = r["defaultBranchRef"]
            repos.append(dict(private=r["isPrivate"], team=r["owner"]["login"] != LOGIN, langs=langs,
                              main=next(iter(langs), None), commits=ref["target"]["history"]["totalCount"] if ref else 0))
        if not page["pageInfo"]["hasNextPage"]:
            return [r for r in repos if r["commits"] or not r["team"]]
        cursor = page["pageInfo"]["endCursor"]


def fetch():
    me = gql("query($l:String!){user(login:$l){id createdAt}}", l=LOGIN)
    with ThreadPoolExecutor(4) as pool:
        own = pool.submit(fetch_repos, me["id"], ["OWNER"])
        team = pool.submit(fetch_repos, me["id"], ["COLLABORATOR", "ORGANIZATION_MEMBER"])
        years = pool.map(fetch_year, range(int(me["createdAt"][:4]), datetime.now(timezone.utc).year + 1))
        days = {d: n for year in years for d, n in year.items()}
        return days, own.result() + team.result()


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
        out.append(f'<g class="up" style="animation-delay:{.5 + i * .07:.2f}s">' + "".join(s for _, s in sorted(sides, reverse=True))
                   + f'<path d="{face}" fill="{t["face"]}" fill-rule="evenodd"/></g>')
        u += adv + gap
    return "".join(reversed(out))


def band(y, t):
    """Imigongo-style zigzag border."""
    dark, pale, red = t["band"]
    out = [f'<rect y="{y}" width="{W}" height="24" fill="{dark}"/>']
    for x in range(0, W, 24):
        out.append(poly([(x, y + 24), (x + 12, y + 2), (x + 24, y + 24)], pale))
        out.append(poly([(x + 4, y + 24), (x + 12, y + 9), (x + 20, y + 24)], red))
        out.append(poly([(x + 8.5, y + 24), (x + 12, y + 17), (x + 15.5, y + 24)], dark))
    return "".join(out)


def card(h, title, desc, t, body, bg):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" height="{h}" role="img" aria-labelledby="t d">
<title id="t">{escape(title)}</title><desc id="d">{escape(desc)}</desc>
<style>text{{font-family:"Avenir Next","Segoe UI",Ubuntu,"Helvetica Neue",sans-serif;font-variant-numeric:tabular-nums}}
.up{{animation:up .7s cubic-bezier(.2,.8,.3,1) both}}@keyframes up{{from{{opacity:0;transform:translateY(26px)}}}}
@media(prefers-reduced-motion:reduce){{.up{{animation:none}}}}</style>
<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="{t['sky'][0]}"/><stop offset="1" stop-color="{t['sky'][1]}"/></linearGradient>
<clipPath id="c"><rect width="{W}" height="{h}" rx="14"/></clipPath></defs>
<g clip-path="url(#c)"><rect width="{W}" height="{h}" fill="{bg}"/>{body}{band(h - 24, t)}</g></svg>
"""


def hero(days, repos, today, t):
    start = today - timedelta(364)
    start -= timedelta((start.weekday() + 1) % 7)  # weeks start on Sunday, as on GitHub
    window = {d: n for d, n in days.items() if start <= d <= today}
    peak = max(window.values()) or 1
    wv, dv, ox, oy = (13.2, -3.1), (6.2, 6.6), 44, 432
    cell_w, cell_d = (wv[0] * .86, wv[1] * .86), (dv[0] * .86, dv[1] * .86)

    body = [f'<circle cx="690" cy="92" r="46" fill="{t["orb"]}"/>']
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
        body.append(f'<g class="up" style="animation-delay:{w * .015:.2f}s">{"".join(blocks)}</g>')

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
    return card(640, f"{WORD} Hirwa Alain Fabrice's year in contributions", desc, t, "".join(body), "url(#sky)")


def repo_card(repos, t):
    counts = Counter(r["main"] for r in repos if r["main"])
    size = Counter()
    for r in repos:
        size.update(r["langs"])
    color = dict(zip(LANGS, t["lang"]))
    top = sorted((n for n in LANGS if counts[n]), key=lambda n: (-counts[n], -size[n]))[:7]
    rows = [(n, color[n], [r for r in repos if r["main"] == n]) for n in top]
    rows.append(("Other", t["grey"], [r for r in repos if r["main"] and r["main"] not in top]))
    rows.append(("No code", t["none"], [r for r in repos if not r["main"]]))
    rows = [r for r in rows if r[2]]

    widest = max(len(r[2]) for r in rows)
    peak = max(r["commits"] for r in repos) or 1
    step = min(34, 540 / widest)
    wv, dv = (step, -step * .235), (20, 26)
    cell_w, cell_d = (wv[0] * .78, wv[1] * .78), (dv[0] * .55, dv[1] * .55)
    ox, oy = 128, 330
    body = [text(44, 62, f"{len(repos)} repos, one block each", 30, t["ink"], 700),
            text(44, 90, "Rows are the main language.", 16, t["soft"]),
            text(44, 111, "Taller means more commits by me.", 16, t["soft"])]
    for i, (name, col, items) in enumerate(rows):
        x0, y0 = ox + i * dv[0], oy + i * dv[1]
        body.append(text(x0 - 8, y0 + 14, f"{name}  {len(items)}", 14, t["ink"], 600, "end"))
        items = sorted(items, key=lambda r: r["commits"])
        for j in reversed(range(len(items))):
            h = 4 + math.sqrt(items[j]["commits"] / peak) * 72
            body.append(f'<g class="up" style="animation-delay:{i * .08 + j * .02:.2f}s">'
                        + block(x0 + j * wv[0], y0 + j * wv[1], cell_w, cell_d, h, col) + "</g>")

    facts = [(f"{sum(r['commits'] for r in repos):,}", "my commits"), (f"{len(size)}", "languages"),
             (f"{sum(r['team'] for r in repos)}", "team repos"),
             (f"{sum(r['private'] for r in repos)}", "private repos")]
    for x, (value, label) in zip((530, 612, 700, 796), facts):
        body.append(text(x, 62, value, 30, t["ink"], 700, "end"))
        body.append(text(x, 84, label, 13.5, t["soft"], 400, "end"))

    # Share of all code, by size.
    total = sum(size.values()) or 1
    share = [(n, color[n], size[n] / total) for n in sorted(LANGS, key=lambda n: -size[n])[:7]]
    share.append(("Other", t["grey"], 1 - sum(s for *_, s in share)))
    body.append(text(44, 604, "Languages in these repos, by code size", 16, t["ink"], 600))
    x, usable = 44, 752 - 2 * (len(share) - 1)
    for name, col, s in share:
        body.append(f'<rect x="{x:.1f}" y="618" width="{max(1, s * usable):.1f}" height="16" fill="{col}"/>')
        x += s * usable + 2
    slot = 752 / len(share)
    for i, (name, col, s) in enumerate(share):
        body.append(f'<rect x="{44 + i * slot:.1f}" y="651" width="10" height="10" fill="{col}"/>')
        body.append(text(59 + i * slot, 661, name, 13.5, t["ink"], 600))
        body.append(text(59 + i * slot, 679, f"{s:.0%}" if s >= .005 else "<1%", 13.5, t["soft"]))
    desc = "; ".join(f"{n}: {len(items)} repos" for n, _, items in rows)
    return card(722, f"All {len(repos)} repositories by main language", desc, t, "".join(body), t["surface"])


if __name__ == "__main__":
    days, repos = fetch()
    today = max(d for d in days if d <= datetime.now(timezone(timedelta(hours=2))).date())  # Kigali time
    OUT.mkdir(exist_ok=True)
    for name, theme in THEMES.items():
        (OUT / f"hero-{name}.svg").write_text(hero(days, repos, today, theme))
        (OUT / f"repos-{name}.svg").write_text(repo_card(repos, theme))
    print(f"{len(repos)} repos, {sum(days.values())} contributions, up to {today}")
