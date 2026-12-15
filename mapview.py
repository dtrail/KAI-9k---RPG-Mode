"""Fog-of-war map: SVG for the HUD image node (served by the WebUI) and an emoji
grid fallback that needs no server.

Map data lives in state.json:
    "map": {"nodes": [{"id", "name", "type", "x": 0-100, "y": 0-100, "danger", "discovered", "visited"}],
            "edges": [["id_a", "id_b"], ...]}
Undiscovered nodes are hidden. Undiscovered nodes next to a discovered one show
as "?" (you know there is *something* down that street). Kai renders SVG with
AndroidSVG: no filters, so the fog is done with radial-gradient "light" only.
"""

import hashlib
import json
from html import escape  # xml.sax would load the whole http and e-mail library: a third of every start
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import i18n  # noqa: E402

TYPE_STYLE = {  # type -> (emoji for the grid, svg colour, short svg glyph)
    "safehouse": ("🏠", "#4dd0e1", "H"), "bar": ("🍸", "#ce93d8", "B"), "shop": ("🛒", "#aed581", "S"),
    "ripperdoc": ("💉", "#ef9a9a", "R"), "market": ("💰", "#ffd54f", "M"), "transit": ("🚉", "#90caf9", "T"),
    "corp": ("🏢", "#b0bec5", "C"), "gang": ("☠️", "#ff8a65", "G"), "danger": ("⚠️", "#ff5252", "!"),
    "fixer": ("🤝", "#80cbc4", "F"), "clinic": ("🏥", "#ef9a9a", "+"), "club": ("🎶", "#f48fb1", "K"),
}
DEFAULT_STYLE = ("📌", "#e0e0e0", "•")
GRID_COLS, GRID_ROWS = 7, 6
W, H = 400, 300


def map_data(state):
    m = state.get("map") or {}
    nodes = [n for n in (m.get("nodes") or []) if isinstance(n, dict) and n.get("id")]
    edges = [e for e in (m.get("edges") or []) if isinstance(e, (list, tuple)) and len(e) == 2]
    loc = state.get("location")
    here = loc.get("node") if isinstance(loc, dict) else None
    if not here and nodes:
        name = loc.get("name") if isinstance(loc, dict) else loc
        here = next((n["id"] for n in nodes if n.get("name") == name), None)
    return nodes, edges, here


def has_map(state):
    return bool(map_data(state)[0])


def neighbours(edges, node_id):
    return [b if a == node_id else a for a, b in edges if node_id in (a, b)]


def route(state, start_ids, target_id):
    """Shortest path over DISCOVERED places: start_ids = [node] or the two ends of a road.
    -> [node ids] incl. start, or None."""
    nodes, edges, _ = map_data(state)
    known = {n["id"] for n in nodes if n.get("discovered")}
    if target_id not in known:
        return None
    prev = {s: None for s in start_ids if s in known}
    todo = list(prev)
    while todo:
        cur = todo.pop(0)
        if cur == target_id:
            path = []
            while cur is not None:
                path.append(cur)
                cur = prev[cur]
            return path[::-1]
        for nb in neighbours(edges, cur):
            if nb in known and nb not in prev:
                prev[nb] = cur
                todo.append(nb)
    return None


def position(state):
    """-> (node id | None, (a, b) | None): either at a place or on the road between two."""
    loc = state.get("location") if isinstance(state.get("location"), dict) else {}
    between = loc.get("between")
    if isinstance(between, list) and len(between) == 2:
        return None, tuple(between)
    return map_data(state)[2], None


def hinted(nodes, edges):
    """Undiscovered nodes adjacent to a discovered one (shown as '?')."""
    disc = {n["id"] for n in nodes if n.get("discovered")}
    return {n["id"] for n in nodes if not n.get("discovered") and any(x in disc for x in neighbours(edges, n["id"]))}


def version(state):
    nodes, edges, here = map_data(state)
    # everything the picture shows: names (language switch, new game), positions, roads, legend language
    raw = json.dumps([nodes, edges, position(state), i18n.current(state)], sort_keys=True, default=str)
    return hashlib.sha1(raw.encode()).hexdigest()[:5]  # the GM types it again in every HUD


def _xy(n):
    x = min(100, max(0, float(n.get("x", 50))))
    y = min(100, max(0, float(n.get("y", 50))))
    return 30 + x / 100 * (W - 60), 30 + y / 100 * (H - 70)


def svg(state):
    nodes, edges, here = map_data(state)
    by_id = {n["id"]: n for n in nodes}
    hint = hinted(nodes, edges)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W * 2}" height="{H * 2}">',
           '<defs><radialGradient id="light" cx="50%" cy="50%" r="50%">'
           '<stop offset="0%" stop-color="#1d3a4a" stop-opacity="0.95"/>'
           '<stop offset="100%" stop-color="#1d3a4a" stop-opacity="0"/></radialGradient></defs>',
           f'<rect width="{W}" height="{H}" fill="#070b12"/>']
    for gx in range(0, W, 25):
        out.append(f'<line x1="{gx}" y1="0" x2="{gx}" y2="{H}" stroke="#0f1724" stroke-width="1"/>')
    for gy in range(0, H, 25):
        out.append(f'<line x1="0" y1="{gy}" x2="{W}" y2="{gy}" stroke="#0f1724" stroke-width="1"/>')
    for n in nodes:  # light around known places = the fog lifts there
        if n.get("discovered"):
            x, y = _xy(n)
            out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{70 if n.get("visited") else 50}" fill="url(#light)"/>')
    for a, b in edges:
        na, nb = by_id.get(a), by_id.get(b)
        if not na or not nb:
            continue
        da, db = na.get("discovered"), nb.get("discovered")
        if not (da or db):
            continue
        (x1, y1), (x2, y2) = _xy(na), _xy(nb)
        style = 'stroke="#4dd0e1" stroke-opacity="0.55" stroke-width="2"' if da and db else \
                'stroke="#4dd0e1" stroke-opacity="0.25" stroke-width="2" stroke-dasharray="4,5"'
        out.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" {style}/>')
    for n in nodes:
        x, y = _xy(n)
        if n["id"] in hint:
            out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="9" fill="#0b1220" stroke="#37474f" stroke-dasharray="2,3"/>'
                       f'<text x="{x:.0f}" y="{y + 4:.0f}" font-size="11" fill="#546e7a" text-anchor="middle" '
                       f'font-family="sans-serif">?</text>')
            continue
        if not n.get("discovered"):
            continue
        _, colour, glyph = TYPE_STYLE.get(n.get("type"), DEFAULT_STYLE)
        filled = n.get("visited") or n["id"] == here
        if n["id"] == here:
            out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="16" fill="none" stroke="#ff2e88" stroke-width="2.5"/>')
        out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="10" fill="{colour if filled else "#0b1220"}" '
                   f'stroke="{colour}" stroke-width="2"/>')
        out.append(f'<text x="{x:.0f}" y="{y + 4:.0f}" font-size="10" font-weight="bold" text-anchor="middle" '
                   f'font-family="sans-serif" fill="{"#070b12" if filled else colour}">{escape(glyph)}</text>')
        label = escape(str(n.get("name", n["id"])).split(" – ")[0])
        out.append(f'<text x="{x:.0f}" y="{y + 26:.0f}" font-size="9.5" text-anchor="middle" font-family="sans-serif" '
                   f'fill="{"#ffffff" if n["id"] == here else "#b0bec5"}">{label}</text>')
    _, between = position(state)
    if between and between[0] in by_id and between[1] in by_id:
        (x1, y1), (x2, y2) = _xy(by_id[between[0]]), _xy(by_id[between[1]])
        out.append(f'<circle cx="{(x1 + x2) / 2:.0f}" cy="{(y1 + y2) / 2:.0f}" r="8" fill="none" '
                   f'stroke="#ff2e88" stroke-width="2.5" stroke-dasharray="3,3"/>')
    known = sum(1 for n in nodes if n.get("discovered"))
    out.append(f'<text x="10" y="{H - 10}" font-size="10" font-family="sans-serif" fill="#607d8b">'
               + escape(i18n.t('map_caption', i18n.current(state), known=known, total=len(nodes))) + '</text>')
    out.append("</svg>")
    return "\n".join(out)


def grid(state):
    """Emoji grid (rows of strings) for the kai-ui table fallback + legend lines."""
    nodes, edges, here = map_data(state)
    hint = hinted(nodes, edges)
    cells = [["⬛"] * GRID_COLS for _ in range(GRID_ROWS)]
    taken = {}
    shown = [n for n in nodes if n.get("discovered") or n["id"] in hint]
    shown.sort(key=lambda n: (n["id"] != here, not n.get("discovered")))  # current place wins collisions
    for n in shown:
        cx = min(GRID_COLS - 1, int(float(n.get("x", 50)) / 100 * GRID_COLS))
        cy = min(GRID_ROWS - 1, int(float(n.get("y", 50)) / 100 * GRID_ROWS))
        best = min(((abs(c - cx) + abs(r - cy), r, c) for r in range(GRID_ROWS) for c in range(GRID_COLS)
                    if (r, c) not in taken), default=None)
        if not best:
            break
        _, r, c = best
        taken[(r, c)] = n["id"]
        if n["id"] == here:
            cells[r][c] = "📍"
        elif n["id"] in hint:
            cells[r][c] = "❔"
        else:
            cells[r][c] = TYPE_STYLE.get(n.get("type"), DEFAULT_STYLE)[0]
    legend = []
    lang = i18n.current(state)
    for n in sorted(nodes, key=lambda n: n["id"] != here):  # where the player is comes first
        if n.get("discovered"):
            mark = "📍" if n["id"] == here else TYPE_STYLE.get(n.get("type"), DEFAULT_STYLE)[0]
            legend.append(f"{mark} {n.get('name')}" + ("" if n.get("visited") or n["id"] == here else i18n.t("legend_unvisited", lang)))
    hidden = sum(1 for n in nodes if not n.get("discovered"))
    if hidden:
        legend.append(i18n.t("legend_fog", lang, hints=len(hint), hidden=hidden))
    return cells, legend
