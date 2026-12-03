"""Render a theme-adaptive PageSpeed Insights SVG from Lighthouse JSON output."""

import json
import math
import sys

INPUT_JSON = sys.argv[1]
OUTPUT_SVG = sys.argv[2]
TARGET_URL = sys.argv[3]

with open(INPUT_JSON, "r", encoding="utf-8") as f:
    data = json.load(f)

categories = data.get("categories", {})
items = [
    ("performance", "Performance"),
    ("accessibility", "Accessibility"),
    ("best-practices", "Best Practices"),
    ("seo", "SEO"),
]

RADIUS = 24
CIRC = 2 * math.pi * RADIUS


def score_color(score: int) -> str:
    if score >= 90:
        return "#3fb950"
    if score >= 50:
        return "#d29922"
    return "#f85149"


gauges = []
centers = [60, 180, 300, 420]
for cx, (key, label) in zip(centers, items):
    raw = categories.get(key, {}).get("score")
    score = round(raw * 100) if isinstance(raw, (int, float)) else 0
    color = score_color(score)
    filled = round(CIRC * (score / 100.0), 2)
    gauges.append(f"""  <g>
    <circle cx="{cx}" cy="92" r="{RADIUS}" fill="none" stroke="#8b949e" stroke-opacity="0.22" stroke-width="4"/>
    <circle cx="{cx}" cy="92" r="{RADIUS}" fill="none" stroke="{color}" stroke-width="4" stroke-linecap="round" stroke-dasharray="{filled} {CIRC:.2f}" transform="rotate(-90 {cx} 92)"/>
    <text x="{cx}" y="97" text-anchor="middle" fill="{color}" font-size="14.5" font-weight="600" class="sans">{score}</text>
    <text x="{cx}" y="138" text-anchor="middle" fill="#8b949e" font-size="12.5" font-weight="500" class="sans">{label}</text>
  </g>""")

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="480" height="154" viewBox="0 0 480 154" fill="none">
  <style>
    .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }}
    .title {{ fill: #58a6ff; }}
    @media (prefers-color-scheme: light) {{
      .title {{ fill: #0969da; }}
    }}
  </style>

  <!-- Header: Rocket Icon + PageSpeed Insights -->
  <g transform="translate(8, 7)">
    <path fill="#8b949e" d="M14.064 0h.186C15.216 0 16 .784 16 1.75v.186a8.752 8.752 0 0 1-2.564 6.186l-.458.459c-.314.314-.641.616-.979.904v3.207c0 .608-.315 1.172-.833 1.49l-2.774 1.707a.749.749 0 0 1-1.11-.418l-.954-3.102a1.214 1.214 0 0 1-.145-.125L3.754 9.816a1.218 1.218 0 0 1-.124-.145L.528 8.717a.749.749 0 0 1-.418-1.11l1.71-2.774A1.748 1.748 0 0 1 3.31 4h3.204c.288-.338.59-.665.904-.979l.459-.458A8.749 8.749 0 0 1 14.064 0ZM8.938 3.623h-.002l-.458.458c-.76.76-1.437 1.598-2.02 2.5l-1.5 2.317 2.143 2.143 2.317-1.5c.902-.583 1.74-1.26 2.499-2.02l.459-.458a7.25 7.25 0 0 0 2.123-5.127V1.75a.25.25 0 0 0-.25-.25h-.186a7.249 7.249 0 0 0-5.125 2.123ZM3.56 14.56c-.732.732-2.334 1.045-3.005 1.148a.234.234 0 0 1-.201-.064.234.234 0 0 1-.064-.201c.103-.671.416-2.273 1.15-3.003a1.502 1.502 0 1 1 2.12 2.12Zm6.94-3.935c-.088.06-.177.118-.266.175l-2.35 1.521.548 1.783 1.949-1.2a.25.25 0 0 0 .119-.213ZM3.678 8.116 5.2 5.766c.058-.09.117-.178.176-.266H3.309a.25.25 0 0 0-.213.119l-1.2 1.95ZM12 5a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/>
  </g>
  <text x="32" y="20" font-size="15.5" font-weight="600" class="sans title">PageSpeed Insights</text>

  <!-- Subheader: Link Icon + Target URL -->
  <g transform="translate(8, 31)">
    <path fill="#8b949e" d="m7.775 3.275 1.25-1.25a3.5 3.5 0 1 1 4.95 4.95l-2.5 2.5a3.5 3.5 0 0 1-4.95 0 .751.751 0 0 1 .018-1.042.751.751 0 0 1 1.042-.018 1.998 1.998 0 0 0 2.83 0l2.5-2.5a2.002 2.002 0 0 0-2.83-2.83l-1.25 1.25a.751.751 0 0 1-1.042-.018.751.751 0 0 1-.018-1.042Zm-4.69 9.64a1.998 1.998 0 0 0 2.83 0l1.25-1.25a.751.751 0 0 1 1.042.018.751.751 0 0 1 .018 1.042l-1.25 1.25a3.5 3.5 0 1 1-4.95-4.95l2.5-2.5a3.5 3.5 0 0 1 4.95 0 .751.751 0 0 1-.018 1.042.751.751 0 0 1-1.042.018 1.998 1.998 0 0 0-2.83 0l-2.5 2.5a1.998 1.998 0 0 0 0 2.83Z"/>
  </g>
  <text x="32" y="44" fill="#8b949e" font-size="12.5" font-weight="500" class="sans">{TARGET_URL}</text>

  <!-- 4 Category Gauges -->
{chr(10).join(gauges)}
</svg>
"""

with open(OUTPUT_SVG, "w", encoding="utf-8") as f:
    f.write(svg)
