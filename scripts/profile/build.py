"""Build every README graphic except the hero (scripts/hero/).

Data comes only from PUBLIC sources: the public contribution calendar page and
the public REST API. Nothing private is read, even when a token is available.

Fail closed, fail loudly: every SVG is parsed as XML and size-checked in
memory first; files are written only if *all* of them pass, otherwise the
process exits non-zero and the previous assets stay untouched.

Usage:
  python scripts/profile/build.py            # render from data/profile.json
  python scripts/profile/build.py --refresh  # fetch public data, then render
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/hero"))
from palettes import PALETTES  # noqa: E402  (stdlib only: no numpy/scipy needed here)
from svgkit import FAMILY, font_style, num, text_len, used_chars  # noqa: E402

USER = "cookiecodespy"
OUT = ROOT / "assets/profile"
DATA = ROOT / "data/profile.json"
MAX_BYTES = 900_000
MARKUP = {"HTML", "CSS", "SCSS"}
DATA_DRIVEN = ("conway-", "stats-")
SVG_NS = "http://www.w3.org/2000/svg"
MOTION = frozenset(f"{{{SVG_NS}}}{name}" for name in ("animate", "animateTransform", "animateMotion"))
STILL_GRAPHICS = ("hero", "typing", "card-agentos", "card-donna", "card-nlp", "card-lifeos",
                  "stage", "conway", "footer")
PAL = PALETTES["ferrari"]
UA = {"User-Agent": "profile-readme-builder", "Accept": "application/vnd.github+json"}


# --------------------------------------------------------------------------
# data (public only)
# --------------------------------------------------------------------------
def _get(url: str, token: str | None = None) -> bytes:
    req = urllib.request.Request(url, headers=dict(UA))
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def fetch(token: str | None) -> dict:
    html = _get(f"https://github.com/users/{USER}/contributions").decode()
    cells = re.findall(r'data-date="(\d{4}-\d\d-\d\d)" id="(contribution-day-component-\d+-\d+)" data-level="(\d)"', html)
    tips = dict(re.findall(r'for="(contribution-day-component-\d+-\d+)"[^>]*>(No|\d+) contributions?', html))
    if len(cells) < 360:
        raise SystemExit(f"FAIL: contribution calendar has {len(cells)} cells (expected ~371)")
    if len(tips) < len(cells):
        raise SystemExit(f"FAIL: {len(tips)} tooltips for {len(cells)} calendar cells (page format changed?)")
    days = []
    for date, cid, level in cells:
        n = tips.get(cid, "No")
        days.append({"date": date, "level": int(level), "count": 0 if n == "No" else int(n)})
        if days[-1]["level"] > 0 and days[-1]["count"] == 0:
            raise SystemExit(f"FAIL: {date} has level {level} but 0 contributions")
    days.sort(key=lambda d: d["date"])

    repos = json.loads(_get(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner", token))
    if len(repos) >= 100:
        raise SystemExit("FAIL: 100+ repos — add pagination before trusting language totals")
    public = [r for r in repos if not r.get("private") and not r.get("fork")]
    langs: dict[str, int] = {}
    for r in public:
        for k, v in json.loads(_get(r["languages_url"], token)).items():
            langs[k] = langs.get(k, 0) + v
    user = json.loads(_get(f"https://api.github.com/users/{USER}", token))
    data = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "public_repos": user["public_repos"],
        "since": user["created_at"][:7],
        "contributions": days,
        "contributions_total": sum(d["count"] for d in days),
        "languages": dict(sorted(langs.items(), key=lambda kv: -kv[1])),
        "source": "github.com/users/cookiecodespy/contributions + api.github.com (public endpoints only)",
    }
    if not data["languages"]:
        raise SystemExit("FAIL: no public language data")
    return data


# --------------------------------------------------------------------------
# svg helpers
# --------------------------------------------------------------------------
def T(x, y, s, size, fill, anchor="start", weight=400, extra=""):
    return (f'<text x="{num(x)}" y="{num(y)}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}" textLength="{num(text_len(s, size))}" lengthAdjust="spacing"{extra}>'
            f'{escape(s).replace("  ", chr(160) * 2)}</text>')


def frame(w, h, c, title, body, desc):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-labelledby="t d" font-family="{FAMILY}">'
            f'<title id="t">{escape(title)}</title><desc id="d">{escape(desc)}</desc>'
            f'<defs>{font_style(used_chars(body + title))}</defs>'
            f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="12" fill="{c["win"]}" stroke="{c["line"]}"/>'
            f'<circle cx="22" cy="20" r="5" fill="#FF5F57"/><circle cx="39" cy="20" r="5" fill="#FEBC2E"/>'
            f'<circle cx="56" cy="20" r="5" fill="#28C840"/>'
            f'{T(w/2, 24, title, 11.5, c["muted"], anchor="middle")}'
            f'<path d="M0 40H{w}" stroke="{c["line"]}"/>{body}</svg>')


def prompt(x, y, cmd, c, size=14):
    p = "tomas@omarchy"
    return (T(x, y, p, size, c["accent"], weight=700) + T(x + text_len(p, size), y, ":~$ ", size, c["muted"])
            + T(x + text_len(p + ":~$ ", size), y, cmd, size, c["text"]))


def blink(x, y, c, h=15):
    return (f'<rect x="{num(x)}" y="{num(y-h+3)}" width="8" height="{h}" fill="{c["accent"]}">'
            '<animate attributeName="opacity" values="1;1;0;0" keyTimes="0;.5;.5;1" dur="1.1s" repeatCount="indefinite"/></rect>')


# --------------------------------------------------------------------------
# pieces
# --------------------------------------------------------------------------
BUTTONS = [("linkedin", "LINKEDIN"), ("portfolio", "PORTFOLIO"), ("email", "EMAIL")]


def button(label, c):
    w, h = 190, 44
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{label}" font-family="{FAMILY}"><defs>{font_style(label + "▸", (700,))}</defs>'
            f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="6" fill="{c["win"]}" stroke="{c["accent"]}" stroke-width="1.5"/>'
            f'{T(20, 27.5, "▸", 14, c["accent"], weight=700)}'
            f'{T(w/2 + 8, 27.5, label, 13.5, c["text"], anchor="middle", weight=700)}</svg>')


PROJECTS = [
    dict(key="agentos", path="~/systems/agentos", name="AgentOS", tag="multi-agent orchestration kernel",
         ev=["v1 accepted on the 6th clean attempt", "14/14 checks verified on the running machine",
             "worker killed mid-task: detected in 2s, retried once"],
         stack="architecture · evidence · postmortems", foot="case study",
         art=["   [chief]   ", "    /  |  \\  ", " [m1] [m2] [m3]", "  |    |    | ", " [w]  [w]  [w]", "   \\  |  /   ", "  [auditor]  "]),
    dict(key="donna", path="~/systems/donna", name="DONNA", tag="local AI · fail-closed containment",
         ev=["personal assistant on local models", "workspace boundary that fails closed",
             "found a 'zero connections' claim that never worked"],
         stack="local LLMs · containment · audit", foot="case study  ·  timestamps included",
         art=["  #########  ", "  #  ___  #  ", "  # | D | #  ", "  # |___| #  ", "  #   |   #  ", "  ##  X  ##  ", "   DENY ->   "]),
    dict(key="nlp", path="~/systems/spanish-news-nlp-pipeline", name="NLP Pipeline", tag="reproducible Spanish NLP",
         ev=["RSS → weak supervision → leakage-safe splits", "end to end on a laptop in under a minute",
             "external content is data, never instructions"],
         stack="Python · CI · tests · MIT", foot="public repository",
         art=[" rss ──┐     ", "       ▼     ", "  [ label ]  ", "       ▼     ", "  [ split ]  ", "       ▼     ", "  macro-F1   "]),
    dict(key="lifeos", path="~/systems/lifeos", name="LifeOS", tag="offline-first planner · PWA",
         ev=["no backend · Spanish natural-language capture", "JSX precompiled → CSP without unsafe-eval",
             "boots verified headless, not by hand"],
         stack="JavaScript · PWA · offline-first", foot="public repository",
         art=[" L M M J V S D", " ■ ■ □ ■ ■ □ □", " ■ □ ■ ■ ■ ■ □", " ■ ■ ■ □ ■ ■ ■", " □ ■ ■ ■ ■ □ ■", "             ", "  offline ✓   "]),
]


def card(p, c):
    w, h = 590, 300
    body = []
    # left: character art with one live red cursor walking through it
    ax, ay = 26, 82
    for i, line in enumerate(p["art"]):
        body.append(T(ax, ay + i * 22, line, 13, c["dot"], weight=700))
    body.append(f'<rect x="{ax}" y="{ay-13}" width="196" height="2" fill="{c["accent"]}" opacity=".7">'
                f'<animate attributeName="y" values="{ay-13};{ay+6*22+4};{ay-13}" dur="4.5s" repeatCount="indefinite"/></rect>')
    body.append(f'<path d="M232 56V{h-46}" stroke="{c["line"]}"/>')
    x = 252
    body.append(T(x, 82, p["name"], 26, c["text"], weight=700))
    body.append(T(x, 106, p["tag"], 13, c["accent"], weight=700))
    for i, e in enumerate(p["ev"]):
        y = 140 + i * 40
        body.append(T(x, y, "▸", 13, c["accent"], weight=700))
        # wrap long lines at ~36 chars
        if len(e) > 40:
            cut = e.rfind(" ", 0, 40)
            cut = cut if cut > 0 else 40
            body.append(T(x + 16, y, e[:cut], 12.5, c["text"]))
            body.append(T(x + 16, y + 17, e[cut + 1:], 12.5, c["text"]))
        else:
            body.append(T(x + 16, y, e, 12.5, c["text"]))
    body.append(f'<path d="M0 {h-40}H{w}" stroke="{c["line"]}"/>')
    body.append(T(22, h - 15, p["stack"], 11.5, c["muted"]))
    body.append(T(w - 22, h - 15, p["foot"] + "  →", 11.5, c["accent"], anchor="end", weight=700))
    return frame(w, h, c, p["path"], "".join(body), f'{p["name"]}: {p["tag"]}. ' + " ".join(p["ev"]))


LOG = [
    ("cmd", "agentos run --project demo"),
    ("chief", "plan → managers → workers → auditor"),
    ("worker", "killed mid-task, deterministically"),
    ("kernel", "detected in 2s → retried exactly once"),
    ("auditor", "acceptance 14/14 ✓ on the running machine"),
    ("cmd", "donna"),
    ("donna", "workspace boundary → fail closed"),
    ("donna", "a silent guard is a guard you don't have"),
    ("cmd", "nlp-pipeline --end-to-end"),
    ("pipeline", "leakage-safe splits ✓ · honest macro metrics"),
]


def stage(c):
    w, h = 1200, 430
    b = []
    # ---- left: system map ----
    b.append(T(26, 66, "SYSTEM.MAP", 12, c["accent"], weight=700))
    nodes = {"human": (230, 105), "chief": (230, 170), "m1": (120, 240), "m2": (230, 240), "m3": (340, 240),
             "aud": (230, 330), "donna": (480, 200)}
    labels = {"human": "HUMAN", "chief": "CHIEF", "m1": "MANAGER", "m2": "MANAGER", "m3": "MANAGER",
              "aud": "AUDITOR", "donna": "DONNA"}
    edges = [("human", "chief"), ("chief", "m1"), ("chief", "m2"), ("chief", "m3"), ("m1", "aud"),
             ("m2", "aud"), ("m3", "aud")]
    for i, (a, z) in enumerate(edges):
        (x1, y1), (x2, y2) = nodes[a], nodes[z]
        d = f"M{x1} {y1+14}L{x2} {y2-14}"
        b.append(f'<path id="e{i}" d="{d}" stroke="{c["line"]}" stroke-width="1.5" fill="none"/>')
        b.append(f'<rect x="-3" y="-3" width="6" height="6" fill="{c["accent"]}">'
                 f'<animateMotion dur="{2.2 + (i % 3) * .5}s" begin="{i*.35:.2f}s" repeatCount="indefinite" path="{d}"/></rect>')
    for k, (x, y) in nodes.items():
        lab = labels[k]
        wd = text_len(lab, 12) + 22
        col = c["accent"] if k == "donna" else c["text"]
        b.append(f'<rect x="{num(x-wd/2)}" y="{y-14}" width="{num(wd)}" height="28" rx="4" fill="{c["panel"]}" stroke="{col}"/>')
        b.append(T(x, y + 4.5, lab, 12, col, anchor="middle", weight=700))
        if lab == "MANAGER":
            b.append(T(x, y + 30, "└ workers", 10.5, c["muted"], anchor="middle"))
    # DONNA containment boundary + blocked external call
    b.append(f'<rect x="418" y="150" width="124" height="100" rx="8" fill="none" stroke="{c["accent"]}" stroke-dasharray="5 4"/>')
    b.append(T(480, 272, "boundary: fail closed", 11, c["muted"], anchor="middle"))
    b.append(f'<path d="M545 200H600" stroke="{c["accent"]}" stroke-width="1.5"/>')
    b.append(T(606, 205, "✗ net", 13, c["accent"], weight=700))
    b.append(f'<g><rect x="545" y="197" width="6" height="6" fill="{c["accent"]}"><animate attributeName="x" values="490;560;560" keyTimes="0;.6;1" dur="2.4s" repeatCount="indefinite"/>'
             f'<animate attributeName="opacity" values="1;1;0;0" keyTimes="0;.6;.62;1" dur="2.4s" repeatCount="indefinite"/></rect></g>')
    b.append(f'<path d="M670 56V{h-46}" stroke="{c["line"]}"/>')
    # ---- right: live log (lines appear one by one, loop) ----
    x0, y0 = 692, 66
    b.append(T(x0, y0, "TRACE.REPLAY", 12, c["accent"], weight=700))
    L, CLEAR, per = 16.0, 9.0, .6
    for i, (who, msg) in enumerate(LOG):
        y = y0 + 30 + i * 28
        t_on = CLEAR + .4 + i * per  # visible at t=0 (static renderers), cleared, then replayed
        kt = f"0;{CLEAR/L:.4f};{t_on/L:.4f}"
        if who == "cmd":
            row = (T(x0, y, "$", 13, c["accent"], weight=700) + T(x0 + 18, y, msg, 13, c["text"], weight=700))
        else:
            tag = f"[{who}]"
            row = (T(x0, y, tag, 12.5, c["accent"]) + T(x0 + 112, y, msg, 12.5, c["text"]))
        b.append(f'<g opacity="1">{row}<animate attributeName="opacity" dur="{L}s" repeatCount="indefinite" '
                 f'calcMode="discrete" keyTimes="{kt}" values="1;0;1"/></g>')
    b.append(f'<path d="M0 {h-40}H{w}" stroke="{c["line"]}"/>')
    b.append(T(24, h - 15, "illustrative replay of behaviour documented in the case studies · not live telemetry", 11.5, c["muted"]))
    b.append(T(w - 24, h - 15, "● REPLAY", 11.5, c["accent"], anchor="end", weight=700))
    return frame(w, h, c, "~/systems --trace", "".join(b),
                 "System map of AgentOS (human, chief, managers with workers, auditor) and DONNA's fail-closed boundary, next to "
                 "an illustrative replay of documented behaviour: a worker killed mid-task, detected in 2 s and retried once; 14 of 14 acceptance checks; DONNA's boundary failing closed.")


GLYPH = {0: "·", 1: "5", 2: "S", 3: "G", 4: "$"}


def conway(data, c):
    days = data["contributions"]
    cols = (len(days) + 6) // 7
    grid = [[0] * cols for _ in range(7)]
    first = datetime.strptime(days[0]["date"], "%Y-%m-%d").weekday()  # Monday=0
    offset = (first + 1) % 7  # GitHub rows start on Sunday
    for i, d in enumerate(days):
        j = i + offset
        if j // 7 < cols:
            grid[j % 7][j // 7] = d["level"]
    w, h = 1200, 300
    cw, ch = 20.5, 22.5
    gx, gy = (w - cols * cw) / 2, 104
    # frames: real data, then generations on a torus (age decides glyph)
    alive = [[v > 0 for v in row] for row in grid]
    age = [[1 if v else 0 for v in row] for row in alive]
    gens = []
    for _ in range(26):
        nxt = [[False] * cols for _ in range(7)]
        for r in range(7):
            for k in range(cols):
                n = sum(alive[(r + dr) % 7][(k + dk) % cols] for dr in (-1, 0, 1) for dk in (-1, 0, 1)
                        if (dr or dk))
                nxt[r][k] = n == 3 or (alive[r][k] and n == 2)
        age = [[(age[r][k] + 1 if nxt[r][k] else 0) for k in range(cols)] for r in range(7)]
        alive = nxt
        gens.append([row[:] for row in age])
    HOLD, STEP = 5.0, .3
    L = HOLD + len(gens) * STEP + .6  # frame 0 returns exactly when the last generation ends

    def row_text(r, content):
        return (f'<text x="{num(gx)}" y="{num(gy + r*ch)}" textLength="{num(cols*cw)}" '
                f'lengthAdjust="spacing">{content}</text>')

    def rows_svg(cells_level):
        """Live cells only; empty cells are no-break spaces over the static dot grid.
        Runs of same-colour glyphs share one tspan (red = young cells / busiest days)."""
        out = []
        for r in range(7):
            if not any(cells_level[r]):
                continue
            parts, run, run_red = [], "", None
            for k in range(cols):
                lv = cells_level[r][k]
                ch_, red = (GLYPH[lv], lv >= 3) if lv else ("\u00a0", run_red)
                if red != run_red and run:
                    parts.append(f'<tspan fill="{c["accent"]}">{run}</tspan>' if run_red else run)
                    run = ""
                run_red = red
                run += ch_
            parts.append(f'<tspan fill="{c["accent"]}">{run}</tspan>' if run_red else run)
            out.append(row_text(r, "".join(parts)))
        return "".join(out)

    b = [prompt(26, 72, "./contrib --simulate=conway --rule=B3/S23 --torus", c),
         f'<g fill="{c["line"]}" font-size="17" font-weight="700">'
         + "".join(row_text(r, "·" * cols) for r in range(7)) + "</g>",
         f'<g fill="{c["dot"]}" font-size="17" font-weight="700">']
    frames = [(0.0, HOLD, grid)]
    for i, gen in enumerate(gens):
        lv = [[0 if a == 0 else (4 if a == 1 else 3 if a == 2 else 2 if a < 5 else 1) for a in row] for row in gen]
        frames.append((HOLD + i * STEP, HOLD + (i + 1) * STEP, lv))
    for i, (a, z, lv) in enumerate(frames):
        if i == 0:
            kt, vals = f"0;{z/L:.4f};{(L-.6)/L:.4f}", "1;0;1"
        else:
            kt, vals = f"0;{a/L:.4f};{z/L:.4f}", "0;1;0"
        b.append(f'<g opacity="{1 if i == 0 else 0}">{rows_svg(lv)}<animate attributeName="opacity" dur="{L}s" '
                 f'repeatCount="indefinite" calcMode="discrete" keyTimes="{kt}" values="{vals}"/></g>')
    b.append("</g>")
    b.append(f'<path d="M0 {h-40}H{w}" stroke="{c["line"]}"/>')
    tot = data["contributions_total"]
    b.append(T(24, h - 15, f"{tot} contributions · last 12 months · as shown on github.com/{USER}", 11.5, c["muted"]))
    b.append(T(w - 24, h - 15, f"refreshed {data['generated_at'][:10]}", 11.5, c["accent"], anchor="end", weight=700))
    return frame(w, h, c, "~/contrib --life", "".join(b),
                 f"Public contribution calendar ({tot} contributions in the last year) drawn with characters, then "
                 "evolved with Conway's Game of Life on the same grid.")


STACK = [
    ("languages", "Python · TypeScript · JavaScript · SQL · Bash"),
    ("apps", "Next.js · React · Node.js · Prisma · REST APIs"),
    ("data / ml", "PostgreSQL · SQLite · scikit-learn · pandas"),
    ("systems", "Linux (Omarchy / Arch / Hyprland) · Docker · GitHub Actions"),
    ("ai", "Claude Code · Codex · LLM APIs · local models via Ollama"),
]


def stats(data, c):
    w, h = 1200, 270
    b = [prompt(26, 72, "gh profile --public --honest", c)]
    rows = [("public repos", str(data["public_repos"])),
            ("calendar", f'{data["contributions_total"]} contributions · 12 mo'),
            ("on github since", data["since"]),
            ("private work", "BlueBox · AgentOS kernel · DONNA")]
    for i, (k, v) in enumerate(rows):
        y = 112 + i * 30
        b.append(T(26, y, k, 14, c["accent"], weight=700))
        b.append(T(200, y, v, 14, c["text"], weight=700 if i < 3 else 400))
    # languages bars (public code only)
    # markup (HTML/CSS) is excluded: one generated site would otherwise dominate
    langs = {k: v for k, v in data["languages"].items() if k not in MARKUP}
    total = sum(langs.values())
    if total <= 0:
        raise SystemExit("FAIL: no non-markup public code to chart")
    top = list(langs.items())[:6]
    x0 = 640
    b.append(T(x0, 72, "languages · bytes of public code · markup excluded", 12, c["muted"]))
    for i, (name, v) in enumerate(top):
        pct = 100 * v / total
        y = 106 + i * 30
        nbar = 26
        fill = round(nbar * pct / 100)
        b.append(T(x0, y, name, 13.5, c["text"], weight=700))
        if fill:
            b.append(T(x0 + 130, y, "█" * fill, 13.5, c["accent"] if i == 0 else c["dot"]))
        if nbar - fill:
            b.append(T(x0 + 130 + text_len("█" * fill, 13.5), y, "░" * (nbar - fill), 13.5, c["line"]))
        b.append(T(w - 26, y, f"{pct:4.1f}%" if pct >= .1 else "<0.1%", 13.5, c["muted"], anchor="end"))
    b.append(f'<path d="M0 {h-40}H{w}" stroke="{c["line"]}"/>')
    b.append(T(24, h - 15, "source: public GitHub API and contribution calendar · no stars, no streaks, no self-rated skills", 11.5, c["muted"]))
    b.append(T(w - 24, h - 15, f"refreshed {data['generated_at'][:10]}", 11.5, c["accent"], anchor="end", weight=700))
    return frame(w, h, c, "~/stats", "".join(b),
                 f'{data["public_repos"]} public repositories; {data["contributions_total"]} public contributions in the last year; '
                 "languages by bytes of public code (markup excluded): "
                 + ", ".join(f"{k} {100*v/total:.0f}%" if 100 * v / total >= .5 else f"{k} <0.5%" for k, v in top))


def stack_card(c):
    w, h = 1200, 214
    b = [prompt(26, 72, "cat ~/.stack", c)]
    for i, (k, v) in enumerate(STACK):
        y = 104 + i * 21
        b.append(T(26, y, k, 14, c["accent"], weight=700))
        b.append(T(160, y, v, 14, c["text"]))
    return frame(w, h, c, "~/.stack", "".join(b), "Stack: " + "; ".join(f"{k}: {v}" for k, v in STACK))


def footer(c):
    w, h = 1200, 150
    b = [prompt(26, 74, "exit", c)]
    b.append(T(26, 104, "connection closed.  fail closed, fail loudly.", 14, c["text"], weight=700))
    b.append(blink(26 + text_len("connection closed.  fail closed, fail loudly.", 14) + 8, 104, c))
    b.append(T(26, 130, "every graphic on this page is generated by scripts in this repository · no third-party stats services", 11.5, c["muted"]))
    return frame(w, h, c, "logout", "".join(b), "Footer: connection closed. Fail closed, fail loudly.")


# --------------------------------------------------------------------------
def still_svg(svg: str) -> str:
    """Keep the authored base frame and omit animated-only decorations."""
    ET.register_namespace("", SVG_NS)
    root = ET.fromstring(svg)
    for parent in root.iter():
        for child in list(parent):
            if (child.tag in MOTION or child.get("opacity") == "0"
                    or child.find(f"{{{SVG_NS}}}animateMotion") is not None):
                parent.remove(child)
    return ET.tostring(root, encoding="unicode") + "\n"


def render(data: dict) -> dict[str, str]:
    files = {}
    for theme in ("dark", "light"):
        c = PAL[theme]
        for key, label in BUTTONS:
            files[f"btn-{key}-{theme}.svg"] = button(label, c)
        for p in PROJECTS:
            files[f"card-{p['key']}-{theme}.svg"] = card(p, c)
        files[f"stage-{theme}.svg"] = stage(c)
        files[f"conway-{theme}.svg"] = conway(data, c)
        files[f"stats-{theme}.svg"] = stats(data, c)
        files[f"stack-{theme}.svg"] = stack_card(c)
        files[f"footer-{theme}.svg"] = footer(c)
        for graphic in STILL_GRAPHICS:
            name = f"{graphic}-{theme}.svg"
            animated = files.get(name)
            if animated is None:
                animated = (OUT / name).read_text(encoding="utf-8")
            files[f"{graphic}-still-{theme}.svg"] = still_svg(animated)
    return files


def lang_summary(data) -> str:
    langs = {k: v for k, v in data["languages"].items() if k not in MARKUP}
    tot = sum(langs.values())
    if tot <= 0:
        raise SystemExit("FAIL: no non-markup public code to summarise")
    return ", ".join(f"{k} {100*v/tot:.0f}%" for k, v in list(langs.items())[:4] if 100 * v / tot >= .5)


def sync_readme_alts(md: str, data) -> str:
    """Keep the README alt texts carrying the same numbers as the graphics."""
    stats_alt = (f'Public GitHub facts: {data["public_repos"]} public repositories, {data["contributions_total"]} '
                 f'contributions in the last 12 months, on GitHub since {data["since"]}. Languages by bytes of public '
                 f'code (markup excluded): {lang_summary(data)}. Refreshed {data["generated_at"][:10]}.')
    conway_alt = (f'Contribution calendar for the last 12 months ({data["contributions_total"]} contributions) drawn '
                  "with characters, then evolved with Conway's Game of Life on the same grid")
    out, n1 = re.subn(r'(<img src="\./assets/profile/stats-dark\.svg" width="100%" alt=")[^"]*(")',
                      lambda m: m.group(1) + escape(stats_alt, {'"': "&quot;"}) + m.group(2), md)
    out, n2 = re.subn(r'(<img src="\./assets/profile/conway-dark\.svg" width="100%" alt=")[^"]*(")',
                      lambda m: m.group(1) + escape(conway_alt, {'"': "&quot;"}) + m.group(2), out)
    if n1 != 1 or n2 != 1:
        raise SystemExit(f"FAIL: README alt markers not found (stats={n1}, conway={n2})")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()

    data = fetch(os.environ.get("GITHUB_TOKEN")) if a.refresh else json.loads(DATA.read_text(encoding="utf-8"))
    files = render(data)
    readme = sync_readme_alts((ROOT / "README.md").read_text(encoding="utf-8"), data)
    problems = []
    for name, svg in files.items():
        try:
            ET.fromstring(svg)
        except ET.ParseError as e:
            problems.append(f"{name}: invalid XML ({e})")
        if len(svg.encode()) > MAX_BYTES:
            problems.append(f"{name}: {len(svg.encode())} bytes > {MAX_BYTES}")
    if problems:
        print("FAIL — nothing written:\n  " + "\n  ".join(problems), file=sys.stderr)
        raise SystemExit(1)
    # Without fontTools (e.g. the stdlib-only CI job) fonts can't be subset per SVG,
    # so only the data-driven graphics are rewritten; static ones keep their lean fonts.
    try:
        import fontTools  # noqa: F401
        lean = True
    except ImportError:
        lean = False
        files = {n: svg for n, svg in files.items() if n.startswith(DATA_DRIVEN)}
        print(f"note: fontTools not installed — refreshing only {sorted(files)}")
    # everything validated: write to temporaries, then swap them in
    OUT.mkdir(parents=True, exist_ok=True)
    staged = {OUT / n: svg for n, svg in files.items()}
    staged[ROOT / "README.md"] = readme
    if a.refresh:
        DATA.parent.mkdir(parents=True, exist_ok=True)
        staged[DATA] = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    for path, text in staged.items():
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
    for path in staged:
        os.replace(path.with_suffix(path.suffix + ".tmp"), path)
    print(f"ok: {len(files)} SVGs{'' if lean else ' (data-driven only)'} → {OUT.relative_to(ROOT)} "
          f"({sum(len(s.encode()) for s in files.values())/1024:.0f} KiB total)")


if __name__ == "__main__":
    main()
