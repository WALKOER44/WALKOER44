#!/usr/bin/env python3
"""Generate the cartoon "Fun Stats" card (assets/stats.svg) from live GitHub data.

Data sources (all real, no hand-typed numbers):
  - REST  /users/<login>                     -> public repos, followers
  - REST  /users/<login>/repos               -> stars, languages (bytes per language)
  - GraphQL contributionsCollection          -> contributions, commits, streaks

Env:
  GH_LOGIN      GitHub username (default: WALKOER44)
  GITHUB_TOKEN  token used for API calls (optional but recommended)
"""
import datetime as dt
import html
import json
import os
import sys
import urllib.request

LOGIN = os.environ.get("GH_LOGIN", "WALKOER44")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
API = "https://api.github.com"
OUT = os.environ.get("STATS_OUT") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "stats.svg"
)

FONT = "'Fredoka','Baloo 2','Comic Sans MS','Chalkboard SE','Arial Rounded MT Bold',cursive"
INK = "#2B2B2B"


def req(url, data=None):
    headers = {
        "User-Agent": "walkoer44-profile-stats",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    r = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(r, timeout=30) as resp:
        return json.loads(resp.read().decode())


def graphql(query, variables):
    return req(f"{API}/graphql", {"query": query, "variables": variables})


def fetch():
    user = req(f"{API}/users/{LOGIN}")
    repos = []
    page = 1
    while True:
        chunk = req(f"{API}/users/{LOGIN}/repos?per_page=100&type=owner&page={page}")
        repos.extend(chunk)
        if len(chunk) < 100:
            break
        page += 1
    repos = [r for r in repos if not r.get("fork")]

    stars = sum(r.get("stargazers_count", 0) for r in repos)
    languages = {}
    for r in repos:
        lang_url = r.get("languages_url")
        if not lang_url:
            continue
        try:
            for name, size in req(lang_url).items():
                languages[name] = languages.get(name, 0) + size
        except Exception as e:  # keep going, partial data is better than none
            print(f"warn: languages for {r.get('name')}: {e}", file=sys.stderr)

    q = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount } }
          }
          totalCommitContributions
          totalPullRequestContributions
          totalIssueContributions
        }
      }
    }
    """
    g = graphql(q, {"login": LOGIN})
    if g.get("errors"):
        raise RuntimeError(f"GraphQL errors: {g['errors']}")
    cc = g["data"]["user"]["contributionsCollection"]
    days = [d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])

    # current streak: consecutive days with >0 ending today (or yesterday if today is 0)
    streak = 0
    idx = len(days) - 1
    if idx >= 0 and days[idx]["contributionCount"] == 0:
        idx -= 1
    while idx >= 0 and days[idx]["contributionCount"] > 0:
        streak += 1
        idx -= 1
    # longest streak
    longest = cur = 0
    for d in days:
        if d["contributionCount"] > 0:
            cur += 1
            longest = max(longest, cur)
        else:
            cur = 0

    langs = sorted(languages.items(), key=lambda kv: -kv[1])[:5]
    total_lang = sum(languages.values()) or 1
    lang_pct = [(n, s / total_lang * 100) for n, s in langs]

    return {
        "repos": user.get("public_repos", len(repos)),
        "followers": user.get("followers", 0),
        "stars": stars,
        "contributions": cc["contributionCalendar"]["totalContributions"],
        "commits": cc["totalCommitContributions"],
        "prs": cc["totalPullRequestContributions"],
        "issues": cc["totalIssueContributions"],
        "current_streak": streak,
        "longest_streak": longest,
        "languages": lang_pct,
        "updated": dt.datetime.now(dt.timezone.utc).strftime("%d %b %Y"),
    }


LANG_COLORS = {
    "TypeScript": "#3178C6", "JavaScript": "#F1E05A", "Python": "#3572A5",
    "Rust": "#DEA584", "HTML": "#E34C26", "CSS": "#563D7C", "Shell": "#89E051",
    "PHP": "#4F5D95", "C++": "#F34B7D", "C": "#555555", "C#": "#178600",
    "Java": "#B07219", "Go": "#00ADD8", "Lua": "#000080", "Vue": "#41B883",
    "Kotlin": "#A97BFF", "Ruby": "#701516", "Swift": "#F05138", "Dart": "#00B4AB",
    "Batchfile": "#C1F12E", "PowerShell": "#012456", "Makefile": "#427819",
    "Dockerfile": "#384D54", "Svelte": "#FF3E00", "SCSS": "#C6538C",
}


def spark(x, y, s=1.0, delay="0s"):
    return (
        f'<path class="sp" style="animation-delay:{delay}" transform="translate({x} {y}) scale({s})" '
        f'd="M0 -16 Q2 -2 16 0 Q2 2 0 16 Q-2 2 -16 0 Q-2 -2 0 -16 Z" '
        f'fill="#F1E3C2" stroke="#2B2B2B" stroke-width="4" stroke-linejoin="round"/>'
    )


def tile(x, y, w, h, value, label, color):
    return f'''<g>
      <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="22" fill="#FCF9F3" stroke="{INK}" stroke-width="6"/>
      <circle cx="{x + w - 30}" cy="{y + 32}" r="12" fill="{color}" stroke="{INK}" stroke-width="4"/>
      <text x="{x + 22}" y="{y + 58}" class="t val">{html.escape(str(value))}</text>
      <text x="{x + 22}" y="{y + 86}" class="t lbl">{html.escape(label)}</text>
    </g>'''


def build(s):
    tiles = [
        (s["commits"], "COMMITS · 1Y", "#D97B66"),
        (s["stars"], "STARS", "#E9C97E"),
        (s["repos"], "PUBLIC REPOS", "#9DB79B"),
        (s["followers"], "FOLLOWERS", "#8FB3C9"),
        (f'{s["current_streak"]}d', "CURRENT STREAK", "#B08D9B"),
        (f'{s["longest_streak"]}d', "LONGEST STREAK", "#C9A27D"),
    ]
    tx0, ty0, tw, th, gap = 436, 128, 224, 96, 18
    tiles_svg = "\n".join(
        tile(tx0 + (i % 3) * (tw + gap), ty0 + (i // 3) * (th + gap), tw, th, v, l, c)
        for i, (v, l, c) in enumerate(tiles)
    )

    # language bars
    max_w = 690
    rows = []
    ry = 404
    # keep at least 1 language
    for name, pct in s["languages"] or [("HTML", 100.0)]:
        col = ["#8FB3C9", "#E9C97E", "#D97B66", "#9DB79B", "#B08D9B", "#C9A27D"][len(rows) % 6]
        bw = max(14, int(max_w * pct / 100))
        pct_txt = f"{pct:.1f}%" if pct < 10 else f"{pct:.0f}%"
        rows.append(f'''<g>
      <text x="62" y="{ry + 16}" class="t lname">{html.escape(name)}</text>
      <rect x="272" y="{ry}" width="{max_w}" height="22" rx="11" fill="#EDE6DB" stroke="{INK}" stroke-width="5"/>
      <rect x="272" y="{ry}" width="{bw}" height="22" rx="11" fill="{col}" stroke="{INK}" stroke-width="5">
        <animate attributeName="width" from="24" to="{bw}" dur="1.1s" begin="0.2s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.2 1" keyTimes="0;1"/>
      </rect>
      <text x="984" y="{ry + 17}" class="t pct">{pct_txt}</text>
    </g>''')
        ry += 38

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630" width="1200" height="630" role="img" aria-label="Live GitHub stats for {LOGIN}">
  <defs>
    <linearGradient id="tg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#E9C97E"/>
      <stop offset="0.55" stop-color="#D9A373"/>
      <stop offset="1" stop-color="#D97B66"/>
    </linearGradient>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#DCE9EE"/>
      <stop offset="1" stop-color="#C9DCE4"/>
    </linearGradient>
    <style>
      .t {{ font-family: {FONT}; }}
      .title {{ font-size: 56px; font-weight: 900; letter-spacing: 4px; fill: #D97B66;
                stroke: {INK}; stroke-width: 12; paint-order: stroke fill; stroke-linejoin: round; }}
      .sub {{ font-size: 16px; font-weight: 700; letter-spacing: 1.5px; fill: #8A8175; }}
      .val {{ font-size: 40px; font-weight: 900; fill: {INK}; }}
      .lbl {{ font-size: 13px; font-weight: 800; letter-spacing: 1.6px; fill: #8A8175; }}
      .bignum {{ font-size: 104px; font-weight: 900; fill: {INK}; }}
      .biglbl {{ font-size: 14px; font-weight: 800; letter-spacing: 1.8px; fill: #6B6459; }}
      .lname {{ font-size: 21px; font-weight: 800; fill: {INK}; }}
      .pct {{ font-size: 20px; font-weight: 800; fill: {INK}; }}
      .sechead {{ font-size: 17px; font-weight: 800; letter-spacing: 2.5px; fill: #6B6459; }}
      @keyframes hop {{ 0%,100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-9px); }} }}
      .bob {{ animation: hop 2.1s ease-in-out infinite; }}
      @keyframes twinkle {{ 0%,100% {{ opacity: .2; transform: scale(.65); }} 50% {{ opacity: 1; transform: scale(1.15); }} }}
      .sp {{ transform-box: fill-box; transform-origin: center; animation: twinkle 1.8s ease-in-out infinite; }}
    </style>
  </defs>

  <!-- shadow + card -->
  <rect x="20" y="20" width="1160" height="596" rx="30" fill="{INK}"/>
  <rect x="10" y="10" width="1160" height="596" rx="30" fill="#F7F3EA" stroke="{INK}" stroke-width="8"/>

  <!-- title -->
  <g class="bob">
    <text x="60" y="82" class="t title">FUN STATS</text>
  </g>
  <text x="1148" y="70" text-anchor="end" class="t sub">LIVE FROM GITHUB · UPDATED {html.escape(s["updated"].upper())}</text>
  {spark(438, 54, 0.8, "0s")}
  {spark(1110, 100, 0.55, ".6s")}

  <!-- big contribution tile -->
  <rect x="52" y="128" width="356" height="210" rx="26" fill="url(#sky)" stroke="{INK}" stroke-width="7"/>
  <text x="230" y="170" text-anchor="middle" class="t biglbl">CONTRIBUTIONS · 1 YEAR</text>
  <text x="230" y="272" text-anchor="middle" class="t bignum">{s["contributions"]}</text>
  <text x="230" y="306" text-anchor="middle" class="t sub">in the last 12 months</text>
  <g transform="translate(378 150)">
    <g class="bob">
      <path d="M 0 -30 L 9 -10 L 31 -8 L 14 6 L 19 28 L 0 17 L -19 28 L -14 6 L -31 -8 L -9 -10 Z"
            fill="#E9C97E" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>
    </g>
  </g>

  <!-- metric tiles -->
  {tiles_svg}

  <!-- languages -->
  <line x1="52" y1="372" x2="1148" y2="372" stroke="{INK}" stroke-width="5" stroke-dasharray="2 14" stroke-linecap="round"/>
  <text x="62" y="392" class="t sechead">TOP LANGUAGES · BY REPO BYTES</text>
  {''.join(rows)}

  <!-- footer note -->
  <text x="600" y="600" text-anchor="middle" class="t sub" font-size="13">real data pulled from the GitHub API · no hand-typed numbers</text>
</svg>
'''


def main():
    try:
        data = fetch()
    except Exception as e:
        print(f"error: could not fetch GitHub stats: {e}", file=sys.stderr)
        sys.exit(1)
    svg = build(data)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    old = ""
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            old = f.read()
    if old != svg:
        with open(OUT, "w", encoding="utf-8") as f:
            f.write(svg)
        print("wrote", OUT)
    else:
        print("no change", OUT)
    print(json.dumps({k: v for k, v in data.items() if k != "languages"}))


if __name__ == "__main__":
    main()
