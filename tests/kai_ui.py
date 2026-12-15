"""What Kai makes of a kai-ui block: a port of its tolerant parser (KaiUiNodeBuilders.kt, unchanged from
3.1.0 to 3.3.0) plus the renderer's defaults (KaiUiRenderer.kt).

hud.py prints the shortest spelling Kai understands. Tests read it back with this module, so they see
what the player sees. Two blocks with the same read() look the same on the phone.
"""
import json

LABEL_KEYS = ("value", "text", "label", "title", "name", "content")
STYLES = ("headline", "title", "body", "caption")
VARIANTS = ("filled", "outlined", "text", "tonal")
SEVERITIES = ("info", "success", "warning", "error")
COLORS = ("primary", "secondary", "error")
# node type -> fields read as they are (strings, numbers, booleans)
FIELDS = {
    "divider": (), "image": ("url", "alt", "height", "aspectRatio"), "quote": ("text", "source"),
    "text_input": ("label", "placeholder", "value", "multiline"), "select": ("label", "selected"),
    "slider": ("label", "value", "min", "max", "step"), "radio_group": ("label", "selected"),
    "avatar": ("name", "imageUrl", "size"), "chip_group": ("selection",),
}


def string(x):
    if isinstance(x, dict):
        return next((string(x[k]) for k in LABEL_KEYS if k in x and not isinstance(x[k], (dict, list))),
                    ", ".join(map(string, x.values())))
    if isinstance(x, list):
        return ", ".join(map(string, x))
    return "" if x is None else str(x).lower() if isinstance(x, bool) else str(x)


def nodes(obj, key):
    """readNodeList: objects become nodes, bare strings text; unknown types and everything else are dropped."""
    items = obj.get(key)
    found = [node(x) for x in items if isinstance(x, (dict, str))] if isinstance(items, list) else []
    return [x for x in found if x]


def text(obj, key, style=None):
    style = obj.get("style") if obj.get("style") in STYLES else style
    return {"type": "text", "value": string(obj.get(key, "")), "style": style or "body", "bold": obj.get("bold") is True,
            "color": obj.get("color") if obj.get("color") in COLORS else None}


def action(x):
    if x is None:
        return None
    if not isinstance(x, dict):
        return {"type": "callback", "event": string(x), "data": None, "collectFrom": None}
    kind = x.get("type")
    if kind not in ("callback", "toggle", "open_url", "copy_to_clipboard"):
        kind = "callback" if "event" in x else "toggle" if "targetId" in x else "open_url" if "url" in x else "callback"
    if kind == "callback":
        data = x.get("data")
        return {"type": kind, "event": string(x.get("event", "")),
                "data": {k: string(v) for k, v in data.items()} if isinstance(data, dict) else None,
                "collectFrom": [string(i) for i in x.get("collectFrom") or []] or None}
    key = {"toggle": "targetId", "open_url": "url", "copy_to_clipboard": "text"}[kind]
    return {"type": kind, key: string(x.get(key, ""))}


def node(x):
    if isinstance(x, str):
        return text({"value": x}, "value")
    kind = x.get("type")
    if kind is None:  # inferBareObject
        if "title" in x and "subtitle" in x:
            return {"type": "column", "children": [text({"value": x["title"]}, "value", "title"),
                                                   text({"value": x["subtitle"]}, "value", "caption")]}
        key = next((k for k in ("value", "content", "text", "title", "label") if k in x), None)
        if key:
            return text(x, key, "title" if key == "title" else None)
        if "children" not in x:
            return None
        kind = "column"
    if kind == "text":
        return text(x, "value")
    if kind in ("column", "row", "card"):
        return {"type": kind, "children": nodes(x, "children")}
    if kind == "box":
        return {"type": kind, "children": nodes(x, "children"), "contentAlignment": x.get("contentAlignment")}
    if kind == "list":
        return {"type": kind, "items": nodes(x, "items"), "ordered": x.get("ordered") is True}
    if kind == "button":
        return {"type": kind, "label": string(x.get("label", "")), "action": action(x.get("action")),
                "variant": x.get("variant") if x.get("variant") in VARIANTS else "filled", "enabled": x.get("enabled") is not False}
    if kind == "badge":
        return {"type": kind, "value": string(x.get("value", "")), "color": x.get("color") if x.get("color") in COLORS else "primary"}
    if kind == "alert":
        return {"type": kind, "message": string(x.get("message", "")), "title": x.get("title"),
                "severity": x.get("severity") if x.get("severity") in SEVERITIES else "info"}
    if kind == "table":
        return {"type": kind, "headers": [string(h) for h in x.get("headers") or []],
                "rows": [[string(c) for c in r] for r in x.get("rows") or []]}
    if kind == "tabs":
        return {"type": kind, "selectedIndex": x.get("selectedIndex") or 0,
                "tabs": [{"label": string(i.get("label", "")), "children": nodes(i, "children")} for i in x.get("tabs") or []]}
    if kind not in FIELDS:
        return None  # Kai silently drops it
    out = {"type": kind, **{f: x.get(f) for f in FIELDS[kind]}}
    if "id" in x:
        out["id"] = string(x["id"])
    if kind in ("select", "radio_group"):
        out["options"] = [string(o) for o in x.get("options") or []]
    if kind == "chip_group":
        out["chips"] = [string(c) for c in x.get("chips") or []]
    return out


def read(block):
    """A block as printed (with or without the fence), or the node tree, as Kai sees it."""
    if isinstance(block, str):
        lines = [ln for ln in block.strip().split("\n") if ln.startswith("{")]
        assert len(lines) == 1, f"one JSON line expected, got {len(lines)}"
        block = json.loads(lines[0])
    return node(block)


def count(x):
    """Nodes before and after reading must match: a typo in a type would silently lose a part of the HUD."""
    if isinstance(x, list):
        return sum(map(count, x))
    if isinstance(x, str):
        return 1
    return 1 + sum(count(x[k]) for k in ("children", "items") if k in x) + sum(count(i["children"]) for i in x.get("tabs") or [])


def each(x, kind=None):
    """Every node below x (of one type), top to bottom."""
    if isinstance(x, list):
        for i in x:
            yield from each(i, kind)
        return
    if kind is None or x["type"] == kind:
        yield x
    for k in ("children", "items"):
        yield from each(x.get(k) or [], kind)
    for tab in x.get("tabs") or []:
        yield from each(tab["children"], kind)


def pressed(button, **typed):
    """The message the model gets when the player presses a button (ChatViewModel.submitUiCallback)."""
    act = button["action"]
    data = dict(act["data"] or {}, **{k: typed[k] for k in act["collectFrom"] or [] if k in typed})
    return "Responded with: " + ", ".join(f"{k}: {v}" for k, v in data.items()) if data else "Pressed: " + act["event"]
