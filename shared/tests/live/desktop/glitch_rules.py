"""Where the glitch may run, read from the CSS (offline from desktop/css, live from the
stylesheets Steam loaded):

- the tear (`nier-glitch`) never on the element that holds :hover. It animates clip-path and
  translate; on the hovered element itself that moves its hit area, the pointer falls out of
  it, :hover drops and comes back, and the row flickers. The rule's subject (the last compound
  selector) must not carry :hover; a pseudo-element of it (::before, ::after) may run it, and
  so may the colour split (`nier-glitch-text`, a text-shadow that moves nothing).
- never on the mouse alone: a rule that starts the glitch on :hover also starts it on a
  keyboard or controller state (:focus-visible, :focus, Steam's .gpfocus, a Selected or
  Active class).
"""
import re

GLITCH_RX = re.compile(r"nier-glitch")
TEAR_RX = re.compile(r"nier-glitch(?![-\w])")
KEYBOARD_RX = re.compile(r":focus|gpfocus|Selected|Active|Focused|selected|active|focused")
PSEUDO_RX = re.compile(r"::?(before|after|marker|placeholder)$")


def split_top(text, seps):
    """Split at `seps` characters outside parentheses and brackets."""
    parts, depth, cur = [], 0, ""
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if depth == 0 and ch in seps:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [p.strip() for p in parts if p.strip()]


def subject(selector):
    """Last compound selector of a complex one (`.a:hover > .b .c` -> `.c`)."""
    flat = re.sub(r"\s*([>+~])\s*", " ", selector.strip())
    parts = split_top(flat, " ")
    return parts[-1] if parts else ""


def problems(rules, unhash=None):
    """Problems of the glitch rules `rules`: (selector list, runs the tear) pairs.
    `unhash(token)` maps a hashed class to its readable name (live stylesheets)."""
    out = []
    for text, tear in rules:
        readable = text
        if unhash:
            readable = re.sub(r"\.(-?[_a-zA-Z][_a-zA-Z0-9-]*)", lambda m: "." + unhash(m.group(1)), text)
        sels = split_top(readable, ",")
        for s in sels:
            subj = subject(s)
            if PSEUDO_RX.search(subj):
                continue
            if tear and ":hover" in subj:
                out.append(f"glitch sobre el elemento que tiene :hover: {s}")
        hovering = [s for s in sels if ":hover" in s]
        if hovering and not any(KEYBOARD_RX.search(s.replace(":hover", "")) for s in sels):
            out.append(f"glitch solo con el mouse, no con el teclado: {readable}")
    return out


def strip_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def style_rules(css):
    """(selector, body) of every style rule, inside @media/@supports too; @keyframes and
    @font-face bodies are skipped."""
    css = strip_comments(css)
    out = []

    def walk(text):
        i, n = 0, len(text)
        while i < n:
            j = text.find("{", i)
            if j < 0:
                return
            head = text[i:j].strip()
            depth, k = 1, j + 1
            while k < n and depth:
                if text[k] == "{":
                    depth += 1
                elif text[k] == "}":
                    depth -= 1
                k += 1
            body = text[j + 1:k - 1]
            # a statement such as @import ...; before the head belongs to nothing
            head = head.split(";")[-1].strip()
            if head.startswith("@media") or head.startswith("@supports") or head.startswith("@layer"):
                walk(body)
            elif head and not head.startswith("@"):
                out.append((head, body))
            i = k
    walk(css)
    return out


def glitch_selectors(css):
    """(selector list, runs the tear) of the style rules that run a glitch animation."""
    out = []
    for sel, body in style_rules(css):
        anim = " ".join(re.findall(r"animation(?:-name)?\s*:([^;]*)", body))
        if GLITCH_RX.search(anim):
            out.append((sel, bool(TEAR_RX.search(anim))))
    return out
