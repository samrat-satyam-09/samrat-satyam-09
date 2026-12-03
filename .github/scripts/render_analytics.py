"""Fetch real-time GitHub GraphQL metrics and render theme-adaptive SVGs."""

import html
import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

USERNAME = sys.argv[1]
OUT_DIR = sys.argv[2]
TOKEN = os.environ.get("GITHUB_TOKEN", "")
TEST_JSON = sys.argv[3] if len(sys.argv) > 3 else ""

GRAPHQL_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestContributions
      totalIssueContributions
      totalPullRequestReviewContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
    pullRequests { totalCount }
    issues { totalCount }
    repositoriesContributedTo(contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) {
      totalCount
    }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, isFork: false) {
      totalCount
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        isPrivate
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
"""


def _post_graphql(variables):
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "github-profile-metrics",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL errors: {data['errors']}")
    return data["data"]["user"]


def fetch_data():
    if TEST_JSON:
        with open(TEST_JSON, "r", encoding="utf-8") as f:
            return json.load(f)
    if not TOKEN:
        raise RuntimeError("GITHUB_TOKEN is required for live GitHub GraphQL queries.")

    user = _post_graphql({"login": USERNAME, "after": None})
    all_nodes = list(user["repositories"].get("nodes", []))
    page_info = user["repositories"].get("pageInfo", {})
    while page_info.get("hasNextPage"):
        next_user = _post_graphql({"login": USERNAME, "after": page_info.get("endCursor")})
        repo_page = next_user["repositories"]
        all_nodes.extend(repo_page.get("nodes", []))
        page_info = repo_page.get("pageInfo", {})

    user["repositories"]["nodes"] = all_nodes
    return user


COMMON_CSS = """
    .sans { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }
    .mono { font-family: 'SF Mono', 'Fira Code', Consolas, monospace; }
    .card-bg { fill: #0d1116; stroke: #30363d; }
    .title { fill: #58a6ff; }
    .text { fill: #c9d1d9; }
    .muted { fill: #8b949e; }
    .accent { fill: #3fb950; }
    .accent-stroke { stroke: #3fb950; }
    .orange { fill: #f97316; }
    .orange-stroke { stroke: #f97316; }
    .grid-line { stroke: #21262d; }
    .ring-track { stroke: #21262d; }
    .point { fill: #c9d1d9; stroke: #3fb950; }
    .peak-point { fill: #f97316; stroke: #ffffff; }
    .area-top { stop-color: #3fb950; stop-opacity: 0.35; }
    .area-bot { stop-color: #3fb950; stop-opacity: 0.02; }
    @media (prefers-color-scheme: light) {
      .card-bg { fill: #ffffff; stroke: #d0d7de; }
      .title { fill: #0969da; }
      .text { fill: #1f2328; }
      .muted { fill: #57606a; }
      .accent { fill: #1a7f37; }
      .accent-stroke { stroke: #1a7f37; }
      .orange { fill: #ea580c; }
      .orange-stroke { stroke: #ea580c; }
      .grid-line { stroke: #eaeef2; }
      .ring-track { stroke: #eaeef2; }
      .point { fill: #1f2328; stroke: #1a7f37; }
      .peak-point { fill: #ea580c; stroke: #ffffff; }
      .area-top { stop-color: #1a7f37; stop-opacity: 0.28; }
      .area-bot { stop-color: #1a7f37; stop-opacity: 0.02; }
    }
"""


def _sync_stamp():
    ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    return ist_now.strftime("%d %b %H:%M IST")


def _compute_rank(commits, prs, issues, reviews, stars, followers):
    def exp_cdf(val):
        return 1.0 - (2.0 ** (-val))

    def log_cdf(val):
        return val / (1.0 + val)

    ratio = (
        2.0 * exp_cdf(commits / 250.0)
        + 3.0 * exp_cdf(prs / 50.0)
        + 1.0 * exp_cdf(issues / 25.0)
        + 1.0 * exp_cdf(reviews / 2.0)
        + 4.0 * log_cdf(stars / 50.0)
        + 1.0 * log_cdf(followers / 10.0)
    ) / 12.0
    pct = max(0.0, min(100.0, ratio * 100.0))
    if pct >= 85:
        grade = "S"
    elif pct >= 65:
        grade = "A+"
    elif pct >= 45:
        grade = "A"
    elif pct >= 30:
        grade = "A-"
    elif pct >= 18:
        grade = "B+"
    elif pct >= 8:
        grade = "B"
    else:
        grade = "C"
    return grade, pct


def render_stats_svg(user):
    cc = user["contributionsCollection"]
    repos = user["repositories"]
    nodes = repos.get("nodes", [])

    stars = sum(n.get("stargazerCount", 0) for n in nodes)
    commits = cc.get("totalCommitContributions", 0) + cc.get("restrictedContributionsCount", 0)
    prs = user.get("pullRequests", {}).get("totalCount", 0)
    issues = user.get("issues", {}).get("totalCount", 0)
    reviews = cc.get("totalPullRequestReviewContributions", 0)
    contributed_to = user.get("repositoriesContributedTo", {}).get("totalCount", 0)
    followers = user.get("followers", {}).get("totalCount", 0)
    total_contribs = cc.get("contributionCalendar", {}).get("totalContributions", commits)

    if any("isPrivate" in n for n in nodes):
        public_repos = sum(1 for n in nodes if not n.get("isPrivate", False))
    else:
        public_repos = repos.get("totalCount", len(nodes))

    grade, pct = _compute_rank(commits, prs, issues, reviews, stars, followers)
    r = 33
    circ = 2 * math.pi * r
    filled = round(circ * (pct / 100.0), 2)

    rows = [
        ("Total Stars Earned", stars, "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"),
        ("Commits (Last 1Y)", commits, "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z"),
        ("Total PRs", prs, "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354Z"),
        ("Total Issues", issues, "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Z M8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z"),
        ("Contributed to (1Y)", contributed_to, "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z"),
        ("Public Repositories", public_repos, "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z"),
    ]

    row_svg = []
    for i, (label, val, d) in enumerate(rows):
        y = 54 + i * 20
        row_svg.append(
            f'  <g transform="translate(24, {y - 11})"><path class="accent" d="{d}"/></g>\n'
            f'  <text x="46" y="{y}" font-size="12.5" font-weight="500" class="sans text">{label}:</text>\n'
            f'  <text x="276" y="{y}" text-anchor="end" font-size="12.5" font-weight="700" class="mono text">{val}</text>'
        )

    stamp = html.escape(_sync_stamp())
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="440" height="175" viewBox="0 0 440 175" fill="none">
  <style>{COMMON_CSS}
    @keyframes ringFill {{ from {{ stroke-dasharray: 0 {circ:.2f}; }} to {{ stroke-dasharray: {filled} {circ:.2f}; }} }}
    .ring-val {{ animation: ringFill 1.2s ease-out forwards; }}
  </style>
  <rect x="0.75" y="0.75" width="438.5" height="173.5" rx="6" stroke-width="1.2" class="card-bg"/>
  <text x="24" y="30" font-size="15.5" font-weight="700" class="sans title">SAMRAT's GitHub Stats</text>
  <text x="416" y="29" text-anchor="end" font-size="10" font-weight="600" class="mono muted">LIVE · {stamp}</text>
{chr(10).join(row_svg)}
  <circle cx="362" cy="92" r="{r}" fill="none" stroke-width="6" class="ring-track"/>
  <circle cx="362" cy="92" r="{r}" fill="none" stroke-width="6" stroke-linecap="round" stroke-dasharray="{filled} {circ:.2f}" transform="rotate(-90 362 92)" class="orange-stroke ring-val"/>
  <text x="362" y="99" text-anchor="middle" font-size="21" font-weight="700" class="sans text">{grade}</text>
  <text x="362" y="145" text-anchor="middle" font-size="10.5" font-weight="600" class="mono muted">{total_contribs} Contribs (1Y)</text>
</svg>
"""


def render_langs_svg(user):
    nodes = user["repositories"].get("nodes", [])
    totals = {}
    colors = {}
    for node in nodes:
        for edge in node.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            totals[name] = totals.get(name, 0) + edge["size"]
            colors[name] = edge["node"].get("color") or "#8b949e"

    sorted_langs = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:8]
    repo_count = len(nodes)

    if not sorted_langs:
        body = '  <text x="24" y="96" font-size="12.5" class="sans muted">No repository language bytes detected yet.</text>'
    else:
        grand = max(1, sum(sz for _, sz in sorted_langs))
        bar_w = 332.0
        x_cur = 24.0
        bar_rects = []
        for name, sz in sorted_langs:
            w = bar_w * (sz / grand)
            color = html.escape(colors[name])
            bar_rects.append(f'    <rect x="{x_cur:.2f}" y="48" width="{max(w, 1.5):.2f}" height="8" fill="{color}"/>')
            x_cur += w

        legend = []
        for i, (name, sz) in enumerate(sorted_langs):
            col = i % 2
            row = i // 2
            lx = 24 + col * 172
            ly = 80 + row * 22
            pct = (sz / grand) * 100.0
            safe_name = html.escape(name)
            color = html.escape(colors[name])
            legend.append(
                f'  <circle cx="{lx + 5}" cy="{ly - 4}" r="4.5" fill="{color}"/>\n'
                f'  <text x="{lx + 15}" y="{ly}" font-size="12" font-weight="500" class="sans text">{safe_name} <tspan class="muted">{pct:.1f}%</tspan></text>'
            )

        body = (
            '  <g clip-path="url(#langBarClip)">\n'
            + "\n".join(bar_rects)
            + "\n  </g>\n"
            + "\n".join(legend)
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="380" height="175" viewBox="0 0 380 175" fill="none">
  <defs>
    <clipPath id="langBarClip"><rect x="24" y="48" width="332" height="8" rx="4"/></clipPath>
  </defs>
  <style>{COMMON_CSS}</style>
  <rect x="0.75" y="0.75" width="378.5" height="173.5" rx="6" stroke-width="1.2" class="card-bg"/>
  <text x="24" y="30" font-size="15.5" font-weight="700" class="sans title">Most Used Languages</text>
  <text x="356" y="29" text-anchor="end" font-size="10" font-weight="600" class="mono muted">{repo_count} Repos</text>
{body}
</svg>
"""


def render_activity_svg(user):
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]][-31:]
    counts = [d["contributionCount"] for d in days]
    total_31d = sum(counts)
    active_days = sum(1 for c in counts if c > 0)
    peak = max(counts) if counts else 0

    max_c = max(counts + [4])
    y_max = max(4, int(math.ceil(max_c / 4.0) * 4))

    x0, x1 = 54.0, 804.0
    y0, y1 = 58.0, 222.0
    n = max(2, len(days))
    dx = (x1 - x0) / (n - 1)

    pts = []
    dots = []
    x_labels = []
    for i, d in enumerate(days):
        cnt = d["contributionCount"]
        px = x0 + i * dx
        py = y1 - (cnt / y_max) * (y1 - y0)
        pts.append((px, py))
        is_peak = peak > 0 and cnt == peak
        cls = "peak-point" if is_peak else "point"
        rad = "4.2" if is_peak else "3.1"
        dots.append(f'  <circle cx="{px:.1f}" cy="{py:.1f}" r="{rad}" stroke-width="1.6" class="{cls}"/>')
        if i % 5 == 0 or i == n - 1:
            dt = datetime.strptime(d["date"], "%Y-%m-%d").strftime("%b %d").replace(" 0", " ")
            x_labels.append(f'  <text x="{px:.1f}" y="246" text-anchor="middle" font-size="10.5" class="mono muted">{dt}</text>')

    line_d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    area_d = f"{line_d} L {pts[-1][0]:.1f} {y1:.1f} L {pts[0][0]:.1f} {y1:.1f} Z"

    y_grid = []
    for step in range(5):
        val = int(y_max * step / 4)
        gy = y1 - (step / 4.0) * (y1 - y0)
        y_grid.append(f'  <line x1="{x0}" y1="{gy:.1f}" x2="{x1}" y2="{gy:.1f}" stroke-width="1" class="grid-line"/>')
        y_grid.append(f'  <text x="42" y="{gy + 4:.1f}" text-anchor="end" font-size="10.5" class="mono muted">{val}</text>')

    summary = f"31d Total: {total_31d} · Active: {active_days}/{len(days)}d · Peak: {peak}/d"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="840" height="268" viewBox="0 0 840 268" fill="none">
  <defs>
    <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" class="area-top"/>
      <stop offset="100%" class="area-bot"/>
    </linearGradient>
  </defs>
  <style>{COMMON_CSS}</style>
  <rect x="0.75" y="0.75" width="838.5" height="266.5" rx="6" stroke-width="1.2" class="card-bg"/>
  <text x="24" y="31" font-size="15.5" font-weight="700" class="sans title">Contribution Activity Graph (Last 31 Days)</text>
  <text x="814" y="30" text-anchor="end" font-size="10.5" font-weight="600" class="mono muted">{summary}</text>
{chr(10).join(y_grid)}
  <path d="{area_d}" fill="url(#areaGrad)"/>
  <path d="{line_d}" fill="none" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" class="accent-stroke"/>
{chr(10).join(dots)}
{chr(10).join(x_labels)}
</svg>
"""


def main():
    user = fetch_data()
    os.makedirs(OUT_DIR, exist_ok=True)
    outputs = {
        os.path.join(OUT_DIR, "github-stats.svg"): render_stats_svg(user),
        os.path.join(OUT_DIR, "top-langs.svg"): render_langs_svg(user),
        os.path.join(OUT_DIR, "activity-graph.svg"): render_activity_svg(user),
    }
    for path, content in outputs.items():
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print("Wrote:", path)


if __name__ == "__main__":
    main()
