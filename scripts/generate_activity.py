#!/usr/bin/env python3
"""Generate dual-theme editorial GitHub activity SVG cards for a profile README."""

from __future__ import annotations

import html
import os
import re
import urllib.request
from collections import defaultdict
from datetime import datetime
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "david188888")
STATS_URL = f"https://github-stats-extended-vercel.vercel.app/api?username={USERNAME}&count_private=true"
LANGS_URL = f"https://github-stats-extended-vercel.vercel.app/api/top-langs?username={USERNAME}&layout=compact&langs_count=6"
CONTRIB_URL = f"https://github.com/users/{USERNAME}/contributions"

THEMES = {
    "light": {
        "bg": "#ffffff",
        "border": "#e2e8f0",
        "divider": "#e2e8f0",
        "accent": "#00356b",
        "text": "#0f172a",
        "text_secondary": "#334155",
        "muted": "#64748b",
        "grid": "#e2e8f0",
        "lang_colors": ["#00356b", "#2b6cb0", "#b45309", "#0f766e", "#94a3b8"],
    },
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "divider": "#21262d",
        "accent": "#58a6ff",
        "text": "#e6edf3",
        "text_secondary": "#c9d1d9",
        "muted": "#8b949e",
        "grid": "#21262d",
        "lang_colors": ["#58a6ff", "#79c0ff", "#e3b341", "#3fb950", "#6e7681"],
    },
}

LANG_DISPLAY_NAMES = {
    "Jupyter Notebook": "Jupyter",
}


def fetch_text(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "github-profile-activity-generator/1.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8")


def parse_stats(svg: str) -> dict[str, int]:
    pairs = re.findall(r'data-testid="([^"]+)"[^>]*>\s*([^<]+?)\s*<', svg)
    parsed: dict[str, int] = {}
    for key, raw in pairs:
        cleaned = raw.replace(",", "").strip()
        if cleaned.isdigit():
            parsed[key] = int(cleaned)
    if "commits" not in parsed or "prs" not in parsed:
        raise RuntimeError("Failed to parse required GitHub stats from stats SVG")
    return {
        "commits": parsed["commits"],
        "prs": parsed["prs"],
        "stars": parsed.get("stars", 0),
        "contribs": parsed.get("contribs", 0),
    }


def parse_languages(svg: str) -> list[tuple[str, float]]:
    matches = re.findall(r'class=["\']lang-name["\'][^>]*>\s*([^<\n]+?)\s+([0-9.]+)%', svg)
    if not matches:
        raise RuntimeError("Failed to parse languages from top-langs SVG")
    items: list[tuple[str, float]] = []
    for name, pct in matches:
        display = LANG_DISPLAY_NAMES.get(name.strip(), name.strip())
        items.append((display, float(pct)))
    if len(items) <= 4:
        return items
    top = items[:4]
    other_pct = round(max(0.0, 100.0 - sum(p for _, p in top)), 2)
    if other_pct > 0:
        top.append(("Other", other_pct))
    return top


def parse_contributions(page_html: str) -> tuple[list[int], list[str], str]:
    days: dict[str, str] = {}
    for m in re.finditer(r"<td[^>]+>", page_html):
        tag = m.group(0)
        id_m = re.search(r'id="(contribution-day-component-\d+-\d+)"', tag)
        date_m = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', tag)
        if id_m and date_m:
            days[id_m.group(1)] = date_m.group(1)

    tips = re.findall(
        r'for="(contribution-day-component-\d+-\d+)"[^>]*>(No|\d+)\s+contribution',
        page_html,
    )
    if not days or not tips:
        raise RuntimeError("Failed to parse GitHub contribution calendar")

    daily: dict[str, int] = {}
    for cid, val in tips:
        if cid in days:
            daily[days[cid]] = 0 if val == "No" else int(val)

    weeks: dict[tuple[int, int], int] = defaultdict(int)
    week_dates: dict[tuple[int, int], datetime] = {}
    for date_str, count in sorted(daily.items()):
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        iso = dt.isocalendar()
        key = (iso[0], iso[1])
        weeks[key] += count
        week_dates.setdefault(key, dt)

    sorted_keys = sorted(weeks)[-52:]
    series = [weeks[k] for k in sorted_keys]
    dates = [week_dates[k] for k in sorted_keys]

    date_range = f"{dates[0].strftime('%b %Y')} - {dates[-1].strftime('%b %Y')}"
    tick_indices = [4, 17, 30, 43]
    ticks = [dates[i].strftime("%b") for i in tick_indices if i < len(dates)]
    return series, ticks, date_range


def smooth_sparkline_paths(
    values: list[int], x0: float, y0: float, width: float, height: float
) -> tuple[str, str, tuple[float, float, int]]:
    max_val = max(max(values), 1)
    n = len(values)
    step = width / max(n - 1, 1)
    y_base = y0 + height

    pts: list[tuple[float, float]] = []
    for idx, val in enumerate(values):
        x = x0 + idx * step
        y = y_base - (val / max_val) * (height - 8)
        pts.append((x, y))

    line_cmds = [f"M {pts[0][0]:.2f} {pts[0][1]:.2f}"]
    for i in range(len(pts) - 1):
        p0 = pts[max(i - 1, 0)]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[min(i + 2, len(pts) - 1)]

        c1x = p1[0] + (p2[0] - p0[0]) / 6.0
        c1y = min(y_base, max(y0, p1[1] + (p2[1] - p0[1]) / 6.0))
        c2x = p2[0] - (p3[0] - p1[0]) / 6.0
        c2y = min(y_base, max(y0, p2[1] - (p3[1] - p1[1]) / 6.0))
        line_cmds.append(
            f"C {c1x:.2f} {c1y:.2f}, {c2x:.2f} {c2y:.2f}, {p2[0]:.2f} {p2[1]:.2f}"
        )

    line_path = " ".join(line_cmds)
    area_path = f"{line_path} L {pts[-1][0]:.2f} {y_base:.2f} L {pts[0][0]:.2f} {y_base:.2f} Z"

    peak_idx = max(range(len(values)), key=lambda i: values[i])
    peak_pt = (pts[peak_idx][0], pts[peak_idx][1], values[peak_idx])
    return line_path, area_path, peak_pt


def render_svg(
    theme_name: str,
    stats: dict[str, int],
    langs: list[tuple[str, float]],
    weekly: list[int],
    ticks: list[str],
    date_range: str,
) -> str:
    t = THEMES[theme_name]
    sans = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
    mono = "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"

    commits = stats["commits"]
    prs = stats["prs"]
    stars = stats["stars"]
    contribs = stats["contribs"]
    active_weeks = sum(1 for v in weekly if v > 0)
    commits_unit_x = 28 + len(f"{commits:,}") * 17 + 8

    sx, sy, sw, sh = 294.0, 64.0, 266.0, 64.0
    line_path, area_path, (px, py, peak_val) = smooth_sparkline_paths(weekly, sx, sy, sw, sh)
    mid_y = sy + sh * 0.5
    base_y = sy + sh

    peak_anchor = "middle"
    peak_tx = px
    if px > sx + sw - 34:
        peak_anchor = "end"
        peak_tx = min(sx + sw, px + 4)
    elif px < sx + 34:
        peak_anchor = "start"
        peak_tx = max(sx, px - 4)
    peak_ty = py - 10.0

    tick_positions = [sx + sw * frac for frac in (0.08, 0.36, 0.64, 0.92)]
    tick_svg = "\n".join(
        f'  <text x="{x:.1f}" y="150" font-family="{mono}" font-size="9.5" fill="{t["muted"]}" text-anchor="middle">{html.escape(lbl)}</text>'
        for x, lbl in zip(tick_positions, ticks)
    )

    bar_x, bar_y, bar_w, bar_h = 608.0, 48.0, 204.0, 8.0
    cursor = bar_x
    bar_rects: list[str] = []
    legend_rows: list[str] = []
    total_pct = sum(p for _, p in langs) or 100.0

    for idx, (lang_name, pct) in enumerate(langs):
        color = t["lang_colors"][idx % len(t["lang_colors"])]
        seg_w = (pct / total_pct) * bar_w
        if idx == len(langs) - 1:
            seg_w = (bar_x + bar_w) - cursor
        bar_rects.append(
            f'    <rect x="{cursor:.2f}" y="{bar_y}" width="{max(seg_w, 0):.2f}" height="{bar_h}" fill="{color}" />'
        )
        cursor += seg_w

        row_y = 78 + idx * 17.5
        legend_rows.append(
            f'  <circle cx="612" cy="{row_y - 3.2:.1f}" r="3.2" fill="{color}" />\n'
            f'  <text x="622" y="{row_y:.1f}" font-family="{sans}" font-size="11.5" font-weight="500" fill="{t["text_secondary"]}">{html.escape(lang_name)}</text>\n'
            f'  <text x="812" y="{row_y:.1f}" font-family="{mono}" font-size="11" fill="{t["muted"]}" text-anchor="end">{pct:.1f}%</text>'
        )

    bar_svg = "\n".join(bar_rects)
    legend_svg = "\n".join(legend_rows)

    grad_id = f"cadenceFill-{theme_name}"
    clip_id = f"langBarClip-{theme_name}"

    return f'''<svg width="840" height="172" viewBox="0 0 840 172" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="GitHub Activity Summary">
  <defs>
    <linearGradient id="{grad_id}" x1="0" y1="{sy}" x2="0" y2="{base_y}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{t["accent"]}" stop-opacity="0.22" />
      <stop offset="100%" stop-color="{t["accent"]}" stop-opacity="0.01" />
    </linearGradient>
    <clipPath id="{clip_id}">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="4" />
    </clipPath>
  </defs>

  <rect x="0.5" y="0.5" width="839" height="171" rx="12" fill="{t["bg"]}" stroke="{t["border"]}" />

  <!-- Column 1: Overview -->
  <text x="28" y="30" font-family="{mono}" font-size="10" font-weight="600" letter-spacing="1.2" fill="{t["muted"]}">ACTIVITY · 1Y</text>
  <text x="28" y="68" font-family="{sans}" font-size="30" font-weight="700" letter-spacing="-0.6" fill="{t["text"]}">{commits:,}</text>
  <text x="{commits_unit_x}" y="67" font-family="{sans}" font-size="12" font-weight="500" fill="{t["muted"]}">commits</text>
  <line x1="28" y1="84" x2="244" y2="84" stroke="{t["divider"]}" stroke-width="1" />

  <text x="28" y="106" font-family="{sans}" font-size="11" fill="{t["muted"]}">Pull Requests</text>
  <text x="28" y="122" font-family="{sans}" font-size="14" font-weight="600" fill="{t["text"]}">{prs:,}</text>

  <text x="142" y="106" font-family="{sans}" font-size="11" fill="{t["muted"]}">Stars</text>
  <text x="142" y="122" font-family="{sans}" font-size="14" font-weight="600" fill="{t["text"]}">{stars:,}</text>

  <text x="28" y="139" font-family="{sans}" font-size="11" fill="{t["muted"]}">Active Weeks</text>
  <text x="28" y="153" font-family="{sans}" font-size="13" font-weight="600" fill="{t["text_secondary"]}">{active_weeks}/52</text>

  <text x="142" y="139" font-family="{sans}" font-size="11" fill="{t["muted"]}">Contributed</text>
  <text x="142" y="153" font-family="{sans}" font-size="13" font-weight="600" fill="{t["text_secondary"]}">{contribs} repos</text>

  <line x1="268" y1="22" x2="268" y2="150" stroke="{t["divider"]}" stroke-width="1" />

  <!-- Column 2: 52-Week Cadence -->
  <text x="294" y="30" font-family="{mono}" font-size="10" font-weight="600" letter-spacing="1.2" fill="{t["muted"]}">WEEKLY CADENCE</text>
  <text x="560" y="30" font-family="{mono}" font-size="9.5" fill="{t["muted"]}" text-anchor="end">{html.escape(date_range)}</text>

  <line x1="{sx}" y1="{mid_y:.1f}" x2="{sx + sw}" y2="{mid_y:.1f}" stroke="{t["grid"]}" stroke-width="1" stroke-dasharray="3 3" />
  <line x1="{sx}" y1="{base_y:.1f}" x2="{sx + sw}" y2="{base_y:.1f}" stroke="{t["grid"]}" stroke-width="1" />

  <path d="{area_path}" fill="url(#{grad_id})" />
  <path d="{line_path}" stroke="{t["accent"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" />
  <circle cx="{px:.2f}" cy="{py:.2f}" r="4.5" fill="{t["accent"]}" fill-opacity="0.2" />
  <circle cx="{px:.2f}" cy="{py:.2f}" r="2.5" fill="{t["accent"]}" />
  <text x="{peak_tx:.1f}" y="{peak_ty:.1f}" font-family="{mono}" font-size="9.5" font-weight="600" fill="{t["accent"]}" text-anchor="{peak_anchor}">peak {peak_val}/wk</text>

{tick_svg}

  <line x1="584" y1="22" x2="584" y2="150" stroke="{t["divider"]}" stroke-width="1" />

  <!-- Column 3: Language Mix -->
  <text x="608" y="30" font-family="{mono}" font-size="10" font-weight="600" letter-spacing="1.2" fill="{t["muted"]}">LANGUAGE MIX</text>
  <g clip-path="url(#{clip_id})">
{bar_svg}
  </g>
{legend_svg}
</svg>
'''


def main() -> None:
    out_dir = Path(os.environ.get("OUTPUT_DIR", "assets"))
    out_dir.mkdir(parents=True, exist_ok=True)

    stats = parse_stats(fetch_text(STATS_URL))
    langs = parse_languages(fetch_text(LANGS_URL))
    weekly, ticks, date_range = parse_contributions(fetch_text(CONTRIB_URL))

    for theme_name in ("light", "dark"):
        svg = render_svg(theme_name, stats, langs, weekly, ticks, date_range)
        (out_dir / f"github-activity-{theme_name}.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
