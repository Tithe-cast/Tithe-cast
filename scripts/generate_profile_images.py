#!/usr/bin/env python3
"""Generate profile SVGs (contribution graph, stats card, top languages card)
from the GitHub GraphQL API. No third-party dependencies.

Env vars:
  GH_TOKEN      token used for the GraphQL API (required unless --demo)
  GH_USER       GitHub username          (default: Tithe-cast)
  DISPLAY_NAME  name shown in the titles (default: Syeda Sima)
  OUT_DIR       output folder            (default: assets)

Run `python scripts/generate_profile_images.py --demo` to preview with fake data.
"""
import datetime as dt
import html
import json
import math
import os
import random
import sys
import urllib.request

USER = os.environ.get("GH_USER", "Tithe-cast")
NAME = os.environ.get("DISPLAY_NAME", "Syeda Sima")
TOKEN = os.environ.get("GH_TOKEN", "")
OUT_DIR = os.environ.get("OUT_DIR", "assets")
DAYS = 31
API = "https://api.github.com/graphql"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"


# ----------------------------------------------------------------- API ----
def gql(query, variables):
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "profile-images-action",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if data.get("errors"):
        raise RuntimeError(json.dumps(data["errors"]))
    return data["data"]


def fetch_contributions():
    today = dt.datetime.now(dt.timezone.utc).date()
    start = today - dt.timedelta(days=DAYS - 1)
    q = """
    query($login:String!,$from:DateTime!,$to:DateTime!){
      user(login:$login){
        contributionsCollection(from:$from,to:$to){
          contributionCalendar{ weeks{ contributionDays{ date contributionCount } } }
        }
      }
    }"""
    data = gql(q, {
        "login": USER,
        "from": f"{start.isoformat()}T00:00:00Z",
        "to": f"{today.isoformat()}T23:59:59Z",
    })
    days = {}
    weeks = data["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    for week in weeks:
        for d in week["contributionDays"]:
            date = dt.date.fromisoformat(d["date"])
            if start <= date <= today:
                days[date] = d["contributionCount"]
    # make sure every day exists
    return [(start + dt.timedelta(days=i), days.get(start + dt.timedelta(days=i), 0))
            for i in range(DAYS)]


def fetch_stats():
    q = """
    query($login:String!){
      user(login:$login){
        followers{ totalCount }
        pullRequests{ totalCount }
        issues{ totalCount }
        contributionsCollection{ totalCommitContributions }
        repositories(ownerAffiliations:OWNER, isFork:false, first:100){
          totalCount
          nodes{
            stargazerCount
            languages(first:10, orderBy:{field:SIZE, direction:DESC}){
              edges{ size node{ name color } }
            }
          }
        }
      }
    }"""
    u = gql(q, {"login": USER})["user"]
    repos = u["repositories"]["nodes"]
    langs = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            name = e["node"]["name"]
            entry = langs.setdefault(name, {"size": 0, "color": e["node"]["color"] or "#8b949e"})
            entry["size"] += e["size"]
    stats = {
        "Total Stars": sum(r["stargazerCount"] for r in repos),
        "Commits (last year)": u["contributionsCollection"]["totalCommitContributions"],
        "Pull Requests": u["pullRequests"]["totalCount"],
        "Issues": u["issues"]["totalCount"],
        "Public Repos": u["repositories"]["totalCount"],
        "Followers": u["followers"]["totalCount"],
    }
    return stats, langs


def demo_data():
    random.seed(7)
    today = dt.date.today()
    start = today - dt.timedelta(days=DAYS - 1)
    contribs = [(start + dt.timedelta(days=i), random.choice([0, 0, 1, 2, 3, 5, 8, 12, 4]))
                for i in range(DAYS)]
    stats = {"Total Stars": 12, "Commits (last year)": 375, "Pull Requests": 18,
             "Issues": 4, "Public Repos": 14, "Followers": 9}
    langs = {"JavaScript": {"size": 52000, "color": "#f1e05a"},
             "TypeScript": {"size": 41000, "color": "#3178c6"},
             "Solidity": {"size": 18000, "color": "#AA6746"},
             "CSS": {"size": 9000, "color": "#563d7c"},
             "HTML": {"size": 6000, "color": "#e34c26"}}
    return contribs, stats, langs


# ------------------------------------------------------------- helpers ----
def esc(s):
    return html.escape(str(s), quote=True)


def nice_axis(max_value):
    """Return (step, ymax) giving 4 even intervals."""
    if max_value <= 4:
        return 1, 4
    raw = max_value / 4
    mag = 10 ** math.floor(math.log10(raw))
    for mult in (1, 2, 2.5, 5, 10):
        step = mult * mag
        if step * 4 >= max_value:
            break
    step = max(1, math.ceil(step))
    return step, step * 4


# ----------------------------------------------------- contribution graph --
def contribution_graph(points):
    bg, fg, area, dot = "#DBEAFE", "#1D4ED8", "#93C5FD", "#1E293B"
    W, H = 900, 320
    L, R, T, B = 64, 32, 76, 62
    pw, ph = W - L - R, H - T - B
    step, ymax = nice_axis(max(c for _, c in points))
    n = len(points)

    def px(i):
        return L + i * pw / (n - 1)

    def py(v):
        return T + ph * (1 - v / ymax)

    base = T + ph
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'role="img" aria-label="{esc(NAME)} contribution graph, last {DAYS} days">',
           f'<rect width="{W}" height="{H}" rx="12" fill="{bg}"/>',
           f'<text x="{W/2}" y="40" text-anchor="middle" font-family="{FONT}" font-size="22" '
           f'font-weight="600" fill="{fg}">{esc(NAME)}&#8217;s Contribution Graph</text>']
    # grid + y labels
    for k in range(5):
        v = k * step
        y = py(v)
        out.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="{fg}" '
                   f'stroke-opacity=".22" stroke-dasharray="3 4"/>')
        out.append(f'<text x="{L-10}" y="{y+4:.1f}" text-anchor="end" font-family="{FONT}" '
                   f'font-size="12" fill="{fg}">{v}</text>')
    # x labels + vertical grid
    for i, (d, _) in enumerate(points):
        x = px(i)
        out.append(f'<line x1="{x:.1f}" y1="{T}" x2="{x:.1f}" y2="{base}" stroke="{fg}" '
                   f'stroke-opacity=".12" stroke-dasharray="3 4"/>')
        out.append(f'<text x="{x:.1f}" y="{base+18}" text-anchor="middle" font-family="{FONT}" '
                   f'font-size="11" fill="{fg}">{d.day}</text>')
    # smooth line + area (horizontal tangents -> no overshoot below zero)
    d_line = f"M{px(0):.1f},{py(points[0][1]):.1f}"
    for i in range(1, n):
        x0, y0 = px(i - 1), py(points[i - 1][1])
        x1, y1 = px(i), py(points[i][1])
        mx = (x0 + x1) / 2
        d_line += f" C{mx:.1f},{y0:.1f} {mx:.1f},{y1:.1f} {x1:.1f},{y1:.1f}"
    d_area = f"{d_line} L{px(n-1):.1f},{base:.1f} L{px(0):.1f},{base:.1f} Z"
    out.append(f'<path d="{d_area}" fill="{area}" fill-opacity=".75"/>')
    out.append(f'<path d="{d_line}" fill="none" stroke="{fg}" stroke-width="3" '
               f'stroke-linecap="round" stroke-linejoin="round"/>')
    for i, (_, c) in enumerate(points):
        out.append(f'<circle cx="{px(i):.1f}" cy="{py(c):.1f}" r="4" fill="{dot}"/>')
    # axis titles
    out.append(f'<text x="{L+pw/2}" y="{H-14}" text-anchor="middle" font-family="{FONT}" '
               f'font-size="12" fill="{fg}">Days (last {DAYS})</text>')
    out.append(f'<text transform="translate(18 {T+ph/2}) rotate(-90)" text-anchor="middle" '
               f'font-family="{FONT}" font-size="12" fill="{fg}">Contributions</text>')
    out.append("</svg>")
    return "\n".join(out)


# ------------------------------------------------------------ stats card --
def stats_card(stats):
    W, H = 420, 60 + 28 * len(stats) + 14
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'role="img" aria-label="{esc(NAME)} GitHub stats">',
           f'<rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="12" fill="#0f0f1a" stroke="#24283b"/>',
           f'<text x="28" y="38" font-family="{FONT}" font-size="18" font-weight="700" '
           f'fill="#bb9af7">{esc(NAME)}&#8217;s GitHub Stats</text>']
    y = 72
    for label, value in stats.items():
        out.append(f'<text x="28" y="{y}" font-family="{FONT}" font-size="14" fill="#7aa2f7">{esc(label)}</text>')
        out.append(f'<text x="{W-28}" y="{y}" text-anchor="end" font-family="{FONT}" font-size="14" '
                   f'font-weight="700" fill="#c0caf5">{esc(value)}</text>')
        y += 28
    out.append("</svg>")
    return "\n".join(out)


# --------------------------------------------------------- languages card --
def langs_card(langs, top=6):
    items = sorted(langs.items(), key=lambda kv: kv[1]["size"], reverse=True)[:top]
    total = sum(v["size"] for _, v in items) or 1
    W, bar_w = 420, 364
    rows = math.ceil(max(len(items), 1) / 2)
    H = 98 + rows * 26 + 14
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'role="img" aria-label="Most used languages">',
           f'<defs><clipPath id="bar"><rect x="28" y="56" width="{bar_w}" height="12" rx="6"/></clipPath></defs>',
           f'<rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="12" fill="#0f0f1a" stroke="#24283b"/>',
           f'<text x="28" y="38" font-family="{FONT}" font-size="18" font-weight="700" '
           f'fill="#bb9af7">Most Used Languages</text>',
           f'<g clip-path="url(#bar)">']
    x = 28.0
    for _, v in items:
        w = bar_w * v["size"] / total
        out.append(f'<rect x="{x:.1f}" y="56" width="{w:.1f}" height="12" fill="{esc(v["color"])}"/>')
        x += w
    out.append("</g>")
    for i, (name, v) in enumerate(items):
        cx = 28 + (i % 2) * 190
        cy = 98 + (i // 2) * 26
        pct = 100 * v["size"] / total
        out.append(f'<circle cx="{cx+5}" cy="{cy-4}" r="5" fill="{esc(v["color"])}"/>')
        out.append(f'<text x="{cx+16}" y="{cy}" font-family="{FONT}" font-size="13" '
                   f'fill="#c0caf5">{esc(name)} <tspan fill="#7aa2f7">{pct:.1f}%</tspan></text>')
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- main ----
def write(name, content):
    path = os.path.join(OUT_DIR, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print("wrote", path)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    if "--demo" in sys.argv:
        contribs, stats, langs = demo_data()
    else:
        if not TOKEN:
            sys.exit("GH_TOKEN is not set")
        contribs = fetch_contributions()
        stats, langs = fetch_stats()
    write("contribution-graph.svg", contribution_graph(contribs))
    write("stats.svg", stats_card(stats))
    write("top-langs.svg", langs_card(langs))


if __name__ == "__main__":
    main()
