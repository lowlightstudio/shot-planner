#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 LOWLIGHT STUDIO
"""Check a shot plan and turn it into one page with every shot and its prompt.

    python3 shot_list.py plan.json --out shot-list.html
    python3 shot_list.py plan.json --out shot-list.html --changed 3

Needs only Python 3. Works offline.
"""
import argparse
import html
import json
import math
import re
import sys
from pathlib import Path

INK = "#0b0c0e"
WHITE = "#ffffff"
ASPECTS = {
    "9:16": (90, 160, "vertical"),
    "16:9": (160, 90, "widescreen"),
    "1:1": (120, 120, "square"),
    "4:5": (104, 130, "portrait"),
}
# size name -> words the prompt has to use
SIZES = {
    "extreme wide": "extreme wide shot",
    "wide": "wide shot",
    "medium": "medium shot",
    "medium close-up": "medium close-up",
    "close-up": "close-up",
    "extreme close-up": "extreme close-up",
}
ANGLES = ["eye level", "low angle", "high angle", "overhead", "over the shoulder", "point of view"]
ANIMALS = ["dog", "cat", "animal"]
SUBJECTS = ["person", "people", "hand", "hand holding", *ANIMALS, "car", "bus", "bike", "wheel", "object",
            "place", "landscape"]
POSES = ["standing", "reaching", "leaning", "riding", "arms up", "turned away"]
ANIMAL_POSES = ["standing", "standing up"]
# what can stand beside a person: size in heads, reach in front, reach behind, how much a medium shot may cut
MATES = {
    "dog": (2.6, 1.04, .88, .35),
    "cat": (1.9, .88, .9, .35),
    "animal": (3.4, .98, .88, .35),
    "bike": (1.35, 2.4, 2.35, .9),
    "car": (5.4, 1.3, 1.3, 0),
    "bus": (8.5, 1.4, 1.4, 0),
}
# every fixed word on the page; the plan can translate them in "labels"
LABELS = {
    "lang": "en",
    "list": "shot list",
    "shot": "Shot {n}",
    "shots": "shots",
    "second": "second",
    "seconds": "seconds",
    "copy_one": "Copy prompt {n}",
    "copied_one": "Prompt {n} copied",
    "copy_all": "Copy all {n} prompts",
    "copied_all": "All prompts copied",
    "all_prompts": "All prompts",
    "selected": "Selected. Press {key}",
    "selected_touch": "Selected. Tap Copy",
    "rewritten": "Rewritten",
    "same": "What stays the same",
    "look": "Look",
    "framing": "Framing",
    **{name: name for _, _, name in ASPECTS.values()},
    **{name: name for name in SIZES},
    **{name: name for name in ANGLES},
}
BACKWARDS = re.compile(
    r"\b(same as|as before|(?:previous|last|earlier|next|first) shot|shot \d+)\b", re.I)
BLANKS = re.compile(r"[\[\]{}<>]|\bTODO\b|\bTBD\b")


def stop(message):
    print(message, file=sys.stderr)
    raise SystemExit(1)


# ---------- reading and checking ----------

def load(path):
    try:
        plan = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        stop(f"There is no plan at {path}. Write the plan first, then run this again.")
    except json.JSONDecodeError as e:
        stop(f"The plan is not valid JSON: look at line {e.lineno}, column {e.colno}.")
    except (UnicodeDecodeError, RecursionError):
        stop("The plan is not a readable text file. Save it as UTF-8 JSON.")
    except OSError:
        stop(f"The plan at {path} could not be opened.")
    if not isinstance(plan, dict):
        stop("The plan has to be one JSON object with a title, an idea and a list of shots.")
    return plan


def text(value):
    return value.strip() if isinstance(value, str) else ""


def norm(value):
    return re.sub(r"[\s\-]+", " ", value).strip().lower()


def words(value):
    return len(value.split())


def first_named(prompt, phrases):
    """The first of these phrases that the prompt says, longest phrase first."""
    options = sorted((norm(p) for p in phrases), key=len, reverse=True)
    found = re.search(r"\b(" + "|".join(map(re.escape, options)) + r")\b", norm(prompt))
    return found.group(1) if found else None


def luminance(color):
    total = 0
    for i, weight in ((1, .2126), (3, .7152), (5, .0722)):
        c = int(color[i:i + 2], 16) / 255
        total += weight * (c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4)
    return total


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + .05) / (low + .05)


def check_colors(plan, bad):
    colors = plan.get("colors")
    names = ("back", "ground", "subject")
    if not isinstance(colors, dict) or not all(
            re.fullmatch(r"#[0-9a-fA-F]{6}", text(colors.get(n))) for n in names):
        bad.append('"colors" needs back, ground and subject, each one like #1f7fd1.')
        return
    for other in ("back", "ground"):
        if contrast(text(colors["subject"]), text(colors[other])) < 1.6:
            bad.append(f"The subject color is too close to the {other} color. Make one of them lighter or darker.")


def check_labels(plan, bad):
    labels = plan.get("labels")
    if labels is None:
        return
    if not isinstance(labels, dict):
        bad.append('"labels" has to be an object with the words of the page, or be left out.')
        return
    for name, value in labels.items():
        if name not in LABELS:
            bad.append(f'"labels" has "{name}", which is not on the page. Use only: {", ".join(LABELS)}.')
        elif not text(value):
            bad.append(f'The label "{name}" is empty. Write it or leave it out.')
        elif name == "lang" and not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", text(value)):
            bad.append('The label "lang" has to be a language code, like en or es.')
        else:
            for mark in ("{n}", "{key}"):
                if mark in LABELS[name] and mark not in value:
                    bad.append(f'The label "{name}" has to keep {mark}, as in "{LABELS[name]}".')


def check_shot(n, shot, look, keep, bad):
    if not isinstance(shot, dict):
        bad.append(f"Shot {n} is not written as an object with its action, size, angle and prompt.")
        return
    action, prompt = text(shot.get("action")), text(shot.get("prompt"))
    if not action:
        bad.append(f"Shot {n} has no action. Say what happens in one sentence.")
    elif words(action) > 28:
        bad.append(f"Shot {n} has too much action ({words(action)} words). Keep one action, 28 words at most.")
    size, angle = text(shot.get("size")), text(shot.get("angle"))
    if size not in SIZES:
        bad.append(f"Shot {n} needs a size: {', '.join(SIZES)}.")
    if angle not in ANGLES:
        bad.append(f"Shot {n} needs an angle: {', '.join(ANGLES)}.")
    if not text(shot.get("move")):
        bad.append(f'Shot {n} does not say how the camera moves. Use "still camera" if it does not.')
    subject = text(shot.get("subject"))
    if subject not in SUBJECTS:
        bad.append(f"Shot {n} needs a subject: {', '.join(SUBJECTS)}.")
    poses = ANIMAL_POSES if subject in ANIMALS else POSES
    if shot.get("pose") not in (None, "") and text(shot.get("pose")) not in poses:
        bad.append(f"Shot {n} has a pose that cannot be drawn. Use one of these or leave it out: {', '.join(poses)}.")
    if shot.get("with") not in (None, ""):
        if text(shot.get("with")) not in MATES:
            bad.append(f'In shot {n}, "with" can only be one of these: {", ".join(MATES)}. Or leave it out.')
        elif subject != "person":
            bad.append(f'Shot {n} has "with", which only works when the subject is person.')
    seconds = shot.get("seconds")
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 1 <= seconds <= 30:
        bad.append(f"Shot {n} needs its seconds: a number from 1 to 30.")

    if not prompt:
        bad.append(f"Shot {n} has no prompt.")
        return
    if not 30 <= words(prompt) <= 130:
        bad.append(f"The prompt of shot {n} has {words(prompt)} words. Keep it between 30 and 130.")
    if BLANKS.search(prompt):
        bad.append(f"The prompt of shot {n} still has a blank or a bracket to fill in.")
    back = BACKWARDS.search(prompt)
    if back:
        bad.append(f'The prompt of shot {n} says "{back.group(0)}". Video tools cannot see the other shots: describe it again.')
    if size in SIZES:
        named = first_named(prompt, SIZES.values())
        if named != norm(SIZES[size]):
            says = f'opens as "{named}"' if named else "does not name its size"
            bad.append(f'Shot {n} is planned as "{SIZES[size]}", but its prompt {says}. Rewrite the prompt to match.')
    if angle in ANGLES:
        named = first_named(prompt, ANGLES + ["pov"])
        named = "point of view" if named == "pov" else named
        if named != angle:
            says = f'says "{named}" first' if named else "does not name its angle"
            bad.append(f'Shot {n} is planned as "{angle}", but its prompt {says}. Rewrite the prompt to match.')
    if look and norm(look) not in norm(prompt):
        bad.append(f'The prompt of shot {n} is missing the "look" sentence, word for word.')
    uses = shot.get("uses", [])
    if not isinstance(uses, list):
        bad.append(f'In shot {n}, "uses" has to be a list of names from "keep".')
        return
    for name in uses:
        if not isinstance(name, str) or name not in keep:
            bad.append(f'Shot {n} uses "{name}", which is not described in "keep".')
        elif norm(text(keep[name])) not in norm(prompt):
            bad.append(f'The prompt of shot {n} is missing the description of "{name}", word for word.')


def check(plan):
    bad = []
    title = text(plan.get("title"))
    if not title or len(title) > 60:
        bad.append("The plan needs a title of 60 characters at most.")
    if not text(plan.get("idea")):
        bad.append("The plan has no idea. Put the sentence the person wrote.")
    if plan.get("aspect") not in list(ASPECTS):
        bad.append(f"The plan needs an aspect: {', '.join(ASPECTS)}.")
    look = text(plan.get("look"))
    if not look:
        bad.append('The plan has no "look": one sentence with the light, the color and the finish.')
    keep = plan.get("keep", {})
    if not isinstance(keep, dict) or not all(text(v) for v in keep.values()):
        bad.append('"keep" has to give each person, thing or place a written description.')
        keep = {}
    check_colors(plan, bad)
    check_labels(plan, bad)
    shots = plan.get("shots")
    if not isinstance(shots, list) or len(shots) < 2:
        bad.append("The plan needs a list of at least two shots.")
        shots = []
    for n, shot in enumerate(shots, 1):
        check_shot(n, shot, look, keep, bad)
    if bad:
        stop("The page was not made. To fix in the plan:\n" + "\n".join("- " + b for b in bad))


def notes(shots):
    out = []
    for n in range(1, len(shots)):
        a, b = shots[n - 1], shots[n]
        if all(text(a[k]) == text(b[k]) for k in ("size", "angle", "subject")):
            out.append(f"Shots {n} and {n + 1} have the same size and angle, so the cut may look like a jump.")
    return out


# ---------- framing sketches ----------

def f(v):
    return f"{v:.1f}"


def path(spec, cx, top, s, fill, extra=""):
    """Draw a path written in units of s, placed at cx, top."""
    d = re.sub(r"(-?[\d.]+),(-?[\d.]+)",
               lambda m: f(cx + float(m.group(1)) * s) + " " + f(top + float(m.group(2)) * s), spec)
    return f'<path d="{d}" fill="{fill}" {extra}/>'


def rect(x, y, w, h, fill, r=0.0):
    return f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}" rx="{f(r)}" fill="{fill}"/>'


def oval(x, y, rx, ry, fill, extra=""):
    return f'<ellipse cx="{f(x)}" cy="{f(y)}" rx="{f(rx)}" ry="{f(ry)}" fill="{fill}" {extra}/>'


def line(spec, cx, top, s, color, width):
    """A thick rounded line, written in units of s like path()."""
    return path(spec, cx, top, s, "none",
                f'stroke="{color}" stroke-width="{f(width * s)}" stroke-linecap="round" stroke-linejoin="round"')


def mix(a, b, amount):
    """Color a with some of color b in it, always solid."""
    pairs = ((int(a[i:i + 2], 16), int(b[i:i + 2], 16)) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in pairs)


def mark_on(fill):
    """A color for eyes and noses that can be seen on this fill."""
    return INK if contrast(INK, fill) >= 3 else WHITE


def flip(art, cx):
    """The same drawing looking the other way."""
    return f'<g transform="translate({f(2 * cx)} 0) scale(-1 1)">{art}</g>'


BODY = ("M-.17,.88 L-.17,1.2 Q-.2,1.42 -.7,1.5 Q-1.0,1.58 -1.03,1.95 L-1.1,3.9 L-.8,3.9 L-.68,2.4 "
        "L-.6,4.2 L-.56,7.4 L-.12,7.4 L-.04,4.5 L.04,4.5 L.12,7.4 L.56,7.4 L.6,4.2 L.68,2.4 "
        "L.8,3.9 L1.1,3.9 L1.03,1.95 Q1.0,1.58 .7,1.5 Q.2,1.42 .17,1.2 L.17,.88 Z")
CAR = ("M-1.3,.95 L-1.3,.6 Q-1.28,.45 -1.0,.42 L-.78,.4 L-.45,.05 Q-.4,0 -.3,0 L.35,0 Q.45,0 .55,.08 "
       "L.9,.42 L1.15,.48 Q1.3,.52 1.3,.7 L1.3,.95 Z")
CAR_GLASS = "M-.58,.4 L-.34,.12 L-.02,.12 L-.02,.4 Z M.06,.4 L.06,.12 L.34,.12 L.66,.4 Z"


TORSO = ("M-.17,.88 L-.17,1.2 Q-.2,1.42 -.62,1.5 Q-.86,1.58 -.84,1.95 L-.64,2.9 L-.6,4.4 L.6,4.4 "
         "L.64,2.9 L.84,1.95 Q.86,1.58 .62,1.5 Q.2,1.42 .17,1.2 L.17,.88 Z")
# pose -> (move left, widest head) for medium, medium close-up and close-up, so the gesture stays in frame
POSE_FRAME = {
    "reaching": ((.3, 1), (.4, .36), (0, 1)),
    "leaning": ((.45, 1), (.6, .36), (0, 1)),
    "riding": ((.35, 1), (.4, .36), (.45, .6)),
    "arms up": ((0, 1), (0, 1), (0, .56)),
    "turned away": ((.3, 1), (.5, .34), (0, 1)),
}
# pose -> room it takes, in heads: to the left, to the right near the floor, to the right at arm height
PAIR_ROOM = {
    "standing": (1.15, .75, 1.15),
    "reaching": (1.35, .85, 1.6),
    "leaning": (1.55, .5, 1.7),
    "riding": (3.3, 3.35, 3.4),
    "arms up": (1.5, 1.1, 1.6),
    "turned away": (1.1, .8, 1.7),
}
HAND = (
    ("M0,.6 L0,30", .74),                                        # forearm
    ("M-.22,-.1 L.22,-.1 L.17,.42 L-.17,.42 Z", .62),            # palm
    ("M-.39,-.3 L-.52,-1.22", .23), ("M-.13,-.35 L-.17,-1.43", .23),
    ("M.13,-.35 L.2,-1.36", .23), ("M.38,-.25 L.56,-1.02", .21),
    ("M-.32,.42 L-.82,.02 L-1.0,-.42", .26),                     # thumb
)
# a closed hand: the arm and the back of the hand, then the fingers that go over what it holds
GRIP_ARM = (
    ("M0,.6 L0,30", .74),
    ("M-.2,.3 L.25,.3 L.2,.6 L-.15,.6 Z", .6),
    ("M.3,.35 L.7,-.1 L.74,-.9", .42),
)
GRIP_FINGERS = (
    ("M.78,-.98 L.02,-1.02", .24), ("M.84,-.67 L-.1,-.7", .24),
    ("M.82,-.36 L-.08,-.38", .24), ("M.72,-.06 L.02,-.07", .22),
    ("M-.3,.4 L-.72,-.05 L-.62,-.6", .27),                       # thumb
)
HAND_SIZES = (.04, .1, .17, .22, .27, .36)


def draw_person(cx, top, h, fill, pose="standing", ground=INK, step=0):
    def limb(spec, color, width):
        return line(spec, cx, top, h, color, width)

    if pose not in POSE_FRAME:
        return oval(cx, top + .5 * h, .36 * h, .47 * h, fill) + path(BODY, cx, top, h, fill)
    far = mix(fill, ground, .35)  # the arm and the leg on the other side
    if pose == "leaning" and step == 4:  # so close, only a tilted head and the shoulders are seen
        x, y = cx + .1 * h, top + .78 * h
        return (path(BODY, cx, top, h, fill) + limb("M0,1.35 L.07,.95", fill, .6)
                + oval(x, y, .36 * h, .47 * h, fill, f'transform="rotate(12 {f(x)} {f(y)})"'))
    if pose == "turned away":
        return (path(TORSO, cx, top, h, fill)
                + limb("M-.33,4.3 L-.34,7.18", fill, .44) + limb("M.33,4.3 L.34,7.18", fill, .44)
                + limb("M-.66,1.82 L-.92,2.8 L-.85,3.7", fill, .34)
                + limb("M.66,1.82 L1.02,2.7 L1.5,2.5", fill, .36) + limb("M1.5,2.5 L1.58,2.48", fill, .46)
                + limb("M0,1.75 L0,2.9", far, .06)
                + oval(cx - .36 * h, top + .56 * h, .08 * h, .12 * h, fill)
                + oval(cx + .36 * h, top + .56 * h, .08 * h, .12 * h, fill)
                + oval(cx, top + .5 * h, .36 * h, .47 * h, far))  # the hair, seen from behind
    if pose == "leaning":
        x, y = cx + .97 * h, top + .99 * h
        return (limb("M.55,2.1 L1.2,2.75 L1.8,2.7", far, .3)
                + limb("M-.6,4.0 L-.95,5.7 L-1.35,7.15 L-1.0,7.2", far, .42)
                + limb("M-.55,4.0 L-.05,5.65 L-.4,7.15 L-.05,7.2", fill, .44)
                + limb("M.4,2.15 L-.55,3.85", fill, 1.05) + limb("M.55,1.85 L.85,1.3", fill, .4)
                + oval(x, y, .36 * h, .47 * h, fill, f'transform="rotate(24 {f(x)} {f(y)})"')
                + limb("M.55,2.2 L.85,3.2 L1.6,3.3", fill, .34) + limb("M1.6,3.3 L1.7,3.3", fill, .42))
    if pose == "riding":
        return (limb("M-.55,3.7 L.6,4.2 L-.55,5.65 L-.25,5.7", far, .38)
                + draw_bike(cx, top + 6.05 * h, 1.35 * h, fill, ground)
                + limb("M.1,2.0 L-.65,3.45", fill, .95) + limb("M.2,1.7 L.42,1.0", fill, .34)
                + oval(cx + .5 * h, top + .55 * h, .37 * h, .47 * h, fill)
                + limb("M.2,2.05 L.7,3.05 L1.3,3.53", fill, .32) + limb("M1.3,3.53 L1.36,3.53", fill, .4)
                + limb("M-.05,4.15 L.55,4.7 L.05,6.35 L.4,6.45", ground, .58)
                + limb("M-.55,3.7 L.55,4.7 L.05,6.35 L.4,6.45", fill, .42))
    body = oval(cx, top + .5 * h, .36 * h, .47 * h, fill) + path(TORSO, cx, top, h, fill)
    if pose == "reaching":
        return (body + limb("M-.33,4.3 L-.34,7.18", fill, .44) + limb("M.33,4.3 L.5,7.18", fill, .44)
                + limb("M-.66,1.82 L-1.12,2.75 L-.62,3.5", fill, .34)
                + limb("M.66,1.82 L1.12,1.25 L1.45,.2", fill, .36) + limb("M1.45,.2 L1.48,.1", fill, .46))
    body += limb("M-.33,4.3 L-.72,7.18", fill, .44) + limb("M.33,4.3 L.72,7.18", fill, .44)
    arm = ((.68, 1.85), (1.02, 1.0), (.72, -.35)) if step >= 3 else ((.68, 1.85), (1.08, .85), (1.28, -.3))
    for side in (-1, 1):
        a, b, c = (f"{side * x:g},{y:g}" for x, y in arm)
        body += limb(f"M{a} L{b} L{c}", fill, .35) + limb(f"M{c} L{c}", fill, .44)
    return body


def draw_hand(cx, cy, s, fill, edge, turn, holding=False):
    """A hand, open or closed on something round, with its arm coming in from outside the frame."""
    def layer(parts):
        return "".join(line(spec, cx, cy, s, color, width + more)
                       for color, more in ((edge, .16), (fill, 0)) for spec, width in parts)

    if holding:
        art = (layer(GRIP_ARM)
               + oval(cx, cy - .55 * s, .72 * s, .72 * s, mix(fill, mark_on(fill), .4),
                      f'stroke="{edge}" stroke-width="{f(.08 * s)}"')
               + layer(GRIP_FINGERS))
    else:
        art = layer(HAND) + line("M-.3,.0 Q0,.2 .36,-.08", cx, cy, s, edge, .05)
    return f'<g transform="rotate({turn} {f(cx)} {f(cy)})">{art}</g>'


def place_hand(kind, x, y, s, fill, edge):
    """The hand of a hand shot, centered on x, y."""
    if kind == "hand holding":
        return draw_hand(x - .19 * s, y + .35 * s, s, fill, edge, 28, True)
    return draw_hand(x + .25 * s, y + .15 * s, s, fill, edge, -40)


def draw_wheel(cx, cy, r, fill, hub):
    turns = [math.pi * i / 6 for i in range(12)]
    spokes = " ".join(f"M0,0 L{.94 * math.cos(a):.3f},{.94 * math.sin(a):.3f}" for a in turns)
    return (oval(cx, cy, r, r, "none", f'stroke="{fill}" stroke-width="{f(.13 * r)}"')
            + line(spokes, cx, cy, r, fill, .03)
            + oval(cx, cy, .13 * r, .13 * r, fill) + oval(cx, cy, .05 * r, .05 * r, hub))


def draw_bike(cx, axle, r, fill, hub):
    """A bicycle from the side. r is the radius of a wheel, axle the height of its center."""
    def tube(spec, width):
        return line(spec, cx, axle, r, fill, width)

    return (draw_wheel(cx - 1.35 * r, axle, r, fill, hub) + draw_wheel(cx + 1.4 * r, axle, r, fill, hub)
            + tube("M-1.35,0 L-.2,.05 L1.0,-1.05 M-1.35,0 L-.49,-1.15 L.96,-1.2", .12)
            + tube("M-.2,.05 L-.6,-1.58", .12) + tube("M1.4,0 L1.0,-1.05 L.88,-1.6", .12)
            + tube("M.88,-1.6 L1.12,-1.82 L.95,-1.88", .1) + tube("M.98,-1.87 L.74,-1.9", .17)
            + tube("M-.84,-1.63 L-.4,-1.59", .18)
            + tube("M-.44,-.23 L.04,.33", .08) + tube("M-.53,-.23 L-.35,-.23 M-.05,.33 L.13,.33", .1)
            + oval(cx - .2 * r, axle + .05 * r, .2 * r, .2 * r, hub, f'stroke="{fill}" stroke-width="{f(.08 * r)}"'))


def draw_bike_above(cx, cy, k, fill):
    return (line("M0,-2.1 L0,-1.0 M0,1.0 L0,2.1", cx, cy, k, fill, .28)
            + line("M0,-1.0 L0,1.0", cx, cy, k, fill, .14)
            + line("M-.85,-.75 L-.5,-.95 L.5,-.95 L.85,-.75", cx, cy, k, fill, .18)
            + oval(cx, cy + .7 * k, .24 * k, .42 * k, fill))


def draw_eye(W, H, fill):
    cx, cy, s = W / 2, H * .55, min(W, H * 1.15)
    return (rect(0, 0, W, H, fill)
            + path("M-.4,0 Q0,-.32 .4,0 Q0,.28 -.4,0 Z", cx, cy, s, WHITE)
            + oval(cx, cy - .01 * s, .115 * s, .115 * s, INK)
            + oval(cx + .04 * s, cy - .05 * s, .025 * s, .025 * s, WHITE)
            + path("M-.4,-.17 Q0,-.42 .42,-.2", cx, cy, s, "none",
                   f'stroke="{INK}" stroke-width="{f(.04 * s)}" stroke-linecap="round"'))


def draw_animal_head(kind, x, y, s, fill):
    """A head from the side, looking right, centered on x, y."""
    if kind == "cat":
        return (oval(x, y, .21 * s, .21 * s, fill) + oval(x + .17 * s, y + .06 * s, .1 * s, .08 * s, fill)
                + path("M-.18,-.07 L-.14,-.35 L0,-.19 Z M.02,-.2 L.16,-.35 L.19,-.07 Z", x, y, s, fill))
    mark = mark_on(fill)
    if kind == "dog":  # long wide muzzle, big nose, ear hanging down
        ex, ey = x - .07 * s, y + .1 * s
        return (oval(x, y, .2 * s, .18 * s, fill)
                + rect(x + .02 * s, y - .05 * s, .4 * s, .19 * s, fill, .08 * s)
                + oval(x + .41 * s, y - .01 * s, .06 * s, .055 * s, mark)
                + oval(x + .1 * s, y - .07 * s, .025 * s, .025 * s, mark)
                + oval(ex, ey, .085 * s, .18 * s, mix(fill, mark, .3),
                       f'transform="rotate(14 {f(ex)} {f(ey)})"'))
    return (oval(x - .11 * s, y - .14 * s, .06 * s, .08 * s, fill)
            + oval(x + .03 * s, y - .16 * s, .06 * s, .08 * s, fill)
            + oval(x, y, .2 * s, .16 * s, fill) + oval(x + .2 * s, y + .05 * s, .17 * s, .11 * s, fill)
            + oval(x + .08 * s, y - .04 * s, .025 * s, .025 * s, mark)
            + oval(x + .31 * s, y + .02 * s, .02 * s, .02 * s, mark))


def draw_animal(kind, cx, top, s, fill, up=False):
    """An animal from the side, looking right. Its feet are at top + s, also when it stands up."""
    def limb(spec, width):
        return line(spec, cx, top, s, fill, width)

    if up:  # on its hind legs, with the front paws on something
        return (limb("M-.22,.62 Q-.5,.64 -.6,.4", .09)
                + limb("M-.2,.62 L-.36,.8 L-.24,.94 L-.1,.94", .12)
                + limb("M-.02,.64 L.02,.82 L-.04,.94 L.1,.94", .12)
                + limb("M-.12,.58 L.06,0", .38) + limb("M.08,-.02 L.2,-.24", .24)
                + limb("M.14,.04 L.4,.12 L.58,-.04", .12) + limb("M.1,.16 L.36,.26 L.55,.14", .12)
                + draw_animal_head(kind, cx + .24 * s, top - .3 * s, s, fill))
    legs = "".join(rect(cx + x * s, top + .55 * s, .11 * s, .45 * s, fill, .05 * s)
                   for x in (-.57, -.37, .25, .43))
    neck = "" if kind == "cat" else limb("M.4,.44 L.54,.25", .25)
    hx, hy = (.6, .27) if kind == "cat" else (.56, .2)
    return (limb("M-.54,.44 Q-.88,.38 -.8,.02", .09)
            + rect(cx - .6 * s, top + .34 * s, 1.15 * s, .36 * s, fill, .17 * s) + legs + neck
            + draw_animal_head(kind, cx + hx * s, top + hy * s, s, fill))


def draw_animal_face(kind, cx, top, s, fill, eye):
    if kind != "cat":
        mark, light = mark_on(fill), mix(fill, WHITE, .35)
        shade = mix(fill, mark, .3)
        body = oval(cx, top + 1.6 * s, .62 * s, .75 * s, fill)
        eyes = "".join(oval(cx + x * s, top + .42 * s, .055 * s, .07 * s, mark) for x in (-.19, .19))
        if kind == "dog":
            return (body + oval(cx, top + .55 * s, .46 * s, .48 * s, fill)
                    + path("M-.3,.14 Q-.62,.06 -.7,.5 Q-.74,.98 -.54,1.0 Q-.38,.98 -.38,.6 Q-.38,.36 -.3,.14 Z "
                           "M.3,.14 Q.62,.06 .7,.5 Q.74,.98 .54,1.0 Q.38,.98 .38,.6 Q.38,.36 .3,.14 Z",
                           cx, top, s, shade)
                    + eyes + oval(cx, top + .79 * s, .31 * s, .25 * s, light)
                    + oval(cx, top + .65 * s, .13 * s, .095 * s, mark)
                    + line("M0,.72 L0,.85 M-.16,.86 Q-.07,.96 0,.85 Q.07,.96 .16,.86", cx, top, s, mark, .035))
        ears = "".join(oval(cx + x * s, top + .16 * s, .14 * s, .14 * s, shade) for x in (-.36, .36))
        nose = "".join(oval(cx + x * s, top + .84 * s, .035 * s, .05 * s, mark) for x in (-.1, .1))
        return (body + ears + oval(cx, top + .52 * s, .43 * s, .45 * s, fill) + eyes
                + oval(cx, top + .86 * s, .3 * s, .25 * s, light) + nose)
    return (oval(cx, top + 1.6 * s, .62 * s, .75 * s, fill)
            + oval(cx, top + .55 * s, .5 * s, .46 * s, fill)
            + path("M-.48,.5 L-.44,-.1 L-.08,.12 Z M.48,.5 L.44,-.1 L.08,.12 Z", cx, top, s, fill)
            + oval(cx - .19 * s, top + .5 * s, .055 * s, .07 * s, eye)
            + oval(cx + .19 * s, top + .5 * s, .055 * s, .07 * s, eye)
            + path("M-.06,.68 L.06,.68 L0,.75 Z", cx, top, s, eye))


def draw_wheels(cx, top, s, xs, hub):
    return "".join(oval(cx + x * s, top + .95 * s, .21 * s, .21 * s, INK)
                   + oval(cx + x * s, top + .95 * s, .08 * s, .08 * s, hub) for x in xs)


def draw_car(cx, top, s, fill, glass, hub):
    return (path(CAR, cx, top, s, fill) + path(CAR_GLASS, cx, top, s, glass)
            + draw_wheels(cx, top, s, (-.75, .78), hub))


def draw_bus(cx, top, s, fill, glass, hub):
    panes = "".join(rect(cx + x * s, top + .16 * s, .36 * s, .28 * s, glass, .04 * s)
                    for x in (-1.24, -.8, -.36, .08, .52, .96))
    return (rect(cx - 1.4 * s, top, 2.8 * s, .95 * s, fill, .12 * s) + panes
            + rect(cx - 1.4 * s, top + .6 * s, 2.8 * s, .05 * s, INK)
            + draw_wheels(cx, top, s, (-.85, .85), hub))


# ---------- a person with something beside them ----------

def outlined(draw, fill, edge, width):
    """The drawing with a line around it, so it does not melt into what is behind."""
    return f'<g stroke="{edge}" stroke-width="{f(width)}">{draw(edge)}</g>' + draw(fill)


def draw_mate(kind, x, base, s, fill, glass, hub):
    """Whatever goes with the person, on the floor at base and looking left, towards them."""
    if kind in ANIMALS:
        art = draw_animal(kind, x, base - s, s, fill)
    elif kind == "bike":
        art = draw_bike(x, base - s, s, fill, hub)
    else:
        art = (draw_car if kind == "car" else draw_bus)(x, base - 1.16 * s, s, fill, glass, hub)
    return flip(art, x)


def draw_pair(mate, pose, step, W, H, S, base, room, fill, back, ground):
    """Both of them whole, side by side, to scale and on the same floor."""
    size, front, rear, crop = MATES[mate]
    left, low, high = PAIR_ROOM[pose]
    gap = low if mate in ANIMALS else high
    total = left + gap + size * (front + rear)
    start, end = W - room + .03 * W, .97 * W
    fit = (end - start) / (total - (size * crop if step == 2 else 0))
    h = min((.03, .083, .125)[step] * S, fit * (.55 if step == 0 else 1), (base - .04 * H) / 8)
    x = max(start, (start + end - total * h) / 2) + left * h
    s = size * h
    mate_x = x + gap * h + front * s

    def other(color):
        return draw_mate(mate, mate_x, base, s, color, back, ground)

    return (draw_person(x, base - 7.4 * h, h, fill, pose, ground, step)
            + (outlined(other, fill, ground, .16 * h) if mate in ANIMALS else other(fill)))


def draw_close_pair(mate, pose, step, W, H, S, lift, room, fill, back, ground):
    """The person and the face of the animal, when the floor is out of the frame."""
    h = min((.25, .42)[step - 3] * S, (.28, .33)[step - 3] * room)
    s = h * {"dog": 1, "cat": .8, "animal": 1.05}[mate]
    total = 2.1 * h + 1.44 * s
    x = W - room + min((room - total) / 2, .985 * room - total) + 1.1 * h
    top = (.26, .18)[step - 3] * H + lift
    if pose == "arms up":
        top = max(top, .75 * h + .02 * H)

    def face(color):
        return draw_animal_face(mate, x + h + .72 * s, H - (1.9, 1.6)[step - 3] * s, s, color, back)

    return draw_person(x, top, h, fill, pose, ground, step) + outlined(face, fill, ground, .14 * h)


def draw_behind(mate, step, W, H, base, h, fill, back, ground):
    """A car, a bus or a bike behind a person who fills the frame."""
    s, tone = MATES[mate][0] * h, mix(fill, back, .32)
    if mate == "bike":  # raised if needed, so the handlebar is seen
        return draw_mate(mate, .82 * W + .95 * s, min(base, .82 * H + 2.5 * s), s, tone, back, ground)
    x = W * (.4, .25, 0)[step - 2] + 1.4 * s if mate == "bus" else .5 * W + .65 * s
    return draw_mate(mate, x, base, s, tone, back, ground)


# seen from above: how big the person is, how big the other one is, and where each one goes
MATES_ABOVE = {
    "dog": (.8, .8, .3, .7), "cat": (.8, .55, .3, .7), "animal": (.8, 1, .3, .7),
    "bike": (.7, 1.1, .3, .72), "car": (.4, 1.6, .2, .66), "bus": (.35, 1.6, .18, .66),
}
ARMS_ABOVE = {
    "reaching": "M-.95,0 L-.95,-.8 L-.45,-1.5 M.95,0 L.95,-.8 L.45,-1.5",
    "leaning": "M-.95,0 L-.8,-.75 L-.2,-1.15 M.95,0 L1.0,-.8 L.7,-1.6",
    "riding": "M-.95,0 L-1.2,-.5 L-1.0,-1.0 M.95,0 L1.2,-.5 L1.0,-1.0",
    "arms up": "M-.95,0 L-1.55,-.35 L-1.9,-1.1 M.95,0 L1.55,-.35 L1.9,-1.1",
    "turned away": "M.95,0 L1.0,-.8 L.55,-1.45",
}


def draw_animal_above(kind, cx, cy, k, fill, ground):
    edge = f'stroke="{ground}" stroke-width="{f(.07 * k)}"'
    body = (path("M0,1.5 Q.5,2.1 .1,2.6", cx, cy - .4 * k, k, "none",
                 f'stroke="{fill}" stroke-width="{f(.2 * k)}" stroke-linecap="round"')
            + oval(cx, cy + .2 * k, .62 * k, 1.15 * k, fill))
    head = oval(cx, cy - 1.1 * k, .5 * k, .48 * k, fill, edge)
    if kind == "cat":
        return body + path("M-.5,-1.0 L-.46,-1.75 L-.05,-1.4 Z M.5,-1.0 L.46,-1.75 L.05,-1.4 Z", cx, cy, k, fill) + head
    mark = mark_on(fill)
    muzzle = oval(cx, cy - 1.58 * k, .27 * k, .33 * k, fill, edge)
    nose = oval(cx, cy - 1.82 * k, .12 * k, .09 * k, mark)
    rx, ry, x, y = (.17, .4, .5, -.98) if kind == "dog" else (.14, .14, .4, -1.42)
    ears = "".join(oval(cx + side * x * k, cy + y * k, rx * k, ry * k, mix(fill, mark, .3)) for side in (-1, 1))
    return body + head + muzzle + nose + ears


def from_above(kind, step, W, H, S, back, ground, fill, pose, mate="", at=None):
    """The same subject seen from straight above."""
    cx, cy = W / 2, H / 2
    k = (.05, .1, .19, .25, .34, .55)[step] * S
    if at:
        cx, k = at
    if mate:
        k = min(k, .2 * W)
        own, other, x, mate_x = MATES_ABOVE[mate]
        return (from_above(kind, step, W, H, S, back, ground, fill, pose, at=(x * W, own * k))
                + from_above(mate, step, W, H, S, back, ground, fill, "standing", at=(mate_x * W, other * k)))
    if kind == "place":
        out = ""
        for row in range(-3, 4):
            for col in range(-3, 4):
                wide = 1.5 if (row + col) % 3 else .95
                out += rect(cx + (col * 2 - .8) * k * 1.3, cy + (row * 2 - .8) * k * 1.3,
                            1.4 * k * wide, 1.9 * k, fill, .1 * k)
        return out
    if kind == "landscape":
        return "".join(oval(cx, cy, (3.4 - i * .8) * k, (2.5 - i * .6) * k, fill if i % 2 == 0 else ground)
                       for i in range(4))
    if kind in ("car", "bus"):
        long = 2.1 if kind == "car" else 2.9
        return (rect(cx - k, cy - long * k, 2 * k, 2 * long * k, fill, .4 * k)
                + rect(cx - .75 * k, cy - (long - .7) * k, 1.5 * k, .6 * k, back, .15 * k)
                + rect(cx - .75 * k, cy + (long - .8) * k, 1.5 * k, .4 * k, back, .12 * k))
    if kind in ("hand", "hand holding"):
        return place_hand(kind, cx, cy, HAND_SIZES[step] * S, fill, ground)
    if kind == "wheel":
        return draw_wheel(cx, cy, min(1.15 * k, .46 * max(W, H)), fill, ground)
    if kind == "bike":
        return draw_bike_above(cx, cy, 1.2 * k, fill)
    if kind == "object":
        return (oval(cx, cy, 1.15 * k, 1.15 * k, fill)
                + oval(cx, cy, .72 * k, .72 * k, "none", f'stroke="{ground}" stroke-width="{f(.09 * k)}"'))
    if kind in ANIMALS:
        return draw_animal_above(kind, cx, cy, k, fill, ground)
    spots = [(cx, cy, k)] if kind == "person" else [(W * .3, cy - .5 * k, k * .8), (W * .7, cy + .5 * k, k * .8)]
    return "".join((draw_bike_above(x, y, 1.25 * s, fill) if pose == "riding" else "")
                   + (line(ARMS_ABOVE[pose], x, y, s, fill, .36) if pose in ARMS_ABOVE else "")
                   + oval(x, y, 1.15 * s, .5 * s, fill)
                   + oval(x, y - .05 * s, .44 * s, .5 * s, fill, f'stroke="{ground}" stroke-width="{f(.09 * s)}"')
                   for x, y, s in spots)


def sketch(shot, colors, aspect, label=None):
    W, H, _ = ASPECTS[aspect]
    S = min(H, W * 1.5)
    back, ground, fill = colors["back"], colors["ground"], colors["subject"]
    kind, angle = text(shot["subject"]), text(shot["angle"])
    pose = text(shot.get("pose")) or "standing"
    mate = text(shot.get("with")) if kind == "person" else ""
    if mate == "bike" and pose == "riding":  # the bike is already in the drawing
        mate = ""
    step = list(SIZES).index(text(shot["size"]))  # 0 is the widest, 5 the closest
    horizon = H * {"low angle": .82, "high angle": .3}.get(angle, .62)
    lift = H * {"low angle": -.05, "high angle": .06}.get(angle, 0)
    shoulder = angle == "over the shoulder"
    cx = W * (.66 if shoulder else .5)

    art = rect(0, 0, W, H, back) + rect(0, horizon, W, H - horizon, ground)
    if angle == "overhead":
        art = rect(0, 0, W, H, ground) + from_above(kind, step, W, H, S, back, ground, fill, pose, mate)
    elif kind in ("person", "people", *ANIMALS) and step == 5:
        art = draw_eye(W, H, fill)
    elif mate in ANIMALS and step >= 3:
        room = W * (.6 if shoulder else 1)
        art += draw_close_pair(mate, pose, step, W, H, S, lift, room, fill, back, ground)
    elif mate and step < (2 if mate in ("car", "bus") else 3):
        room = W * (.6 if shoulder else 1)
        base = (horizon + .1 * H, .9 * H, .95 * H)[step]
        if step == 1 and mate in ("car", "bus"):
            base = min(horizon + .2 * H, .92 * H)
        art += draw_pair(mate, pose, step, W, H, S, base, room, fill, back, ground)
    elif kind in ("person", "people"):
        h = (.03, .083, .17, .25, .42)[step] * S
        if kind == "people":
            h = min(h, .5 * W) * (.7 if pose == "riding" and step < 2 else 1)
        shift = 0
        if pose in POSE_FRAME and step >= 2:
            shift, widest = POSE_FRAME[pose][step - 2]
            h = min(h, widest * W)
        if mate == "bike":  # leave room for the handlebar
            shift, h = max(shift, .35), min(h, (.3, .36)[step - 3] * W)
        top = (horizon + .1 * H - 7.4 * h, .9 * H - 7.4 * h, .2 * H + lift, .2 * H + lift, .18 * H + lift)[step]
        if pose == "arms up" and step >= 2:
            top = max(top, .75 * h + .02 * H)
        to_lens = pose == "reaching" and step == 4  # so close, the hand comes to the camera
        front = "standing" if to_lens else pose
        if mate:
            art += draw_behind(mate, step, W, H, top + 7.4 * h, h, fill, back, ground)
        if kind == "person":
            art += draw_person(cx - shift * h, top, h, fill, front, ground, step)
        else:
            both = pose in ("riding", "arms up")
            gap = min((1.6 if both else 1.2) * h, .26 * W)
            art += (draw_person(cx + gap, top - .1 * h, h * .92, mix(fill, back, .32),
                                pose if both else "standing", ground, step)
                    + draw_person(cx - gap, top + .25 * h, h * .92, fill, front, ground, step))
        if to_lens:
            art += draw_hand(cx + .4 * h, .74 * H, .17 * S, fill, ground, -12)
    elif kind in ("hand", "hand holding"):
        art += place_hand(kind, cx, .52 * H + lift, HAND_SIZES[step] * S, fill, ground)
    elif kind == "wheel":
        r = (.05, .13, .23, .28, .34, .72)[step] * S
        x, cy = cx, max(horizon + .06 * H - r, .5 * H) if step < 2 else .54 * H + lift
        if step == 5:  # the hub in a corner, so the rim still crosses the frame
            x, cy = .1 * W, .95 * H
        art += oval(x, cy + 1.06 * r, r * .8, r * .09, INK, 'opacity=".35"') + draw_wheel(x, cy, r, fill, ground)
    elif kind == "bike":
        r = min(W * .9 / 4.8, H * .3) * (.35, 1, 1.35, 1.8, 2.6, 4)[step]
        if step < 2:
            x, axle = cx, (horizon + .1 * H, max(.8 * H, horizon + .06 * H))[step] - r
        else:  # the closer it is, the more it looks at the handlebar
            fx, fy = ((0, -.5), (.6, -.8), (.95, -1.0), (.95, -1.45))[step - 2]
            x, axle = cx - fx * r, .54 * H + lift - fy * r
        art += oval(x, axle + 1.06 * r, 2.3 * r, .1 * r, INK, 'opacity=".35"') + draw_bike(x, axle, r, fill, ground)
    elif kind in ANIMALS:
        if step < 3:
            s = min((.14, .4, .62)[step] * S, (.5, .5, .72)[step] * W) * (1 if kind == "cat" else .92)
            base = (horizon + .1 * H, max(.8 * H, horizon + .06 * H), .88 * H)[step]
            up, reach = pose == "standing up", MATES[kind][1]
            if up:
                s, reach = min(1.05 * s, (base - .05 * H) / 1.65), .72
            art += draw_animal(kind, min(cx, .95 * W - reach * s), base - s, s, fill, up)
        else:
            s = (.36, .56)[step - 3] * S
            if kind == "dog":  # its ears need more room at the sides
                s = min(s, .7 * W)
            art += draw_animal_face(kind, cx, .24 * H + lift, s, fill, back)
    elif kind in ("car", "bus"):
        s = min(W * .88 / 2.8, H * .46) * (.32, 1, 1.6, 2, 2.7, 4)[step]
        top = horizon - .7 * s if step < 2 else .56 * H - .5 * s
        x = cx if step < 2 else cx - .55 * s
        art += (draw_car if kind == "car" else draw_bus)(x, top, s, fill, back, ground)
    elif kind == "object":
        r = (.05, .13, .23, .29, .36, .6)[step] * S
        cy = max(horizon + .06 * H - r, .5 * H) if step < 2 else .54 * H + lift
        art += (oval(cx, cy + r, r * .95, r * .13, INK, 'opacity=".35"') + oval(cx, cy, r, r, fill)
                + path("M-.66,-.1 Q-.6,-.6 -.12,-.68", cx, cy, r, "none",
                       f'stroke="{WHITE}" stroke-width="{f(.1 * r)}" stroke-linecap="round" opacity=".75"'))
    elif kind == "place":
        k = (.45, .75, 1.05, 1.3, 1.6, 2)[step]
        base = horizon + .05 * H
        for x, w, tall in ((.03, .17, .3), (.22, .13, .46), (.37, .2, .25), (.59, .14, .55), (.75, .22, .36)):
            art += rect(x * W, base - tall * k * H, w * W, tall * k * H, fill, 1)
    else:  # landscape
        k = (.7, 1, 1.3, 1.5, 1.8, 2.2)[step]
        art += oval(W * .76, max(horizon - .3 * H, .13 * H), .075 * S * k, .075 * S * k, fill)
        art += (f'<path d="M0 {f(horizon + .5)} Q{f(W * .27)} {f(horizon - .34 * k * H)} {f(W * .56)} {f(horizon + .5)} '
                f'Q{f(W * .78)} {f(horizon - .14 * k * H)} {W} {f(horizon + .5)} Z" fill="{fill}"/>')
    if shoulder:
        art += draw_person(W * .1, H * .34, S * .55, INK)
    named = f'role="img" aria-label="{html.escape(label)}"' if label else 'aria-hidden="true"'
    return f'<svg class="sketch" viewBox="0 0 {W} {H}" {named}>{art}</svg>'


# ---------- the page ----------

PAGE = """<!doctype html>
<html lang="__LANG__">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__: __LIST__</title>
<style>
:root{--film:__FILM__;--on:__ON__;--ink:#0b0c0e;--pad:clamp(20px,5vw,72px)}
*{box-sizing:border-box}
html{scroll-behavior:smooth;-webkit-text-size-adjust:100%}
body{margin:0;background:#fff;color:var(--ink);font:400 17px/1.55 "Avenir Next","Segoe UI Variable Text","Segoe UI",system-ui,sans-serif}
h1,h2,p{margin:0}
.wrap{max-width:1280px;margin:0 auto;padding:0 var(--pad)}
.top{background:var(--film);color:var(--on);padding:clamp(28px,4vw,56px) 0 clamp(28px,3.5vw,48px)}
h1{font-size:clamp(42px,7vw,96px);line-height:1.04;letter-spacing:-.035em;font-weight:800;max-width:15ch;text-wrap:balance;overflow-wrap:break-word}
.idea{font-size:clamp(18px,1.8vw,23px);line-height:1.4;max-width:48ch;margin-top:18px;overflow-wrap:break-word}
.row{display:flex;flex-wrap:wrap;gap:16px 28px;align-items:center;justify-content:space-between;margin-top:24px}
.facts{font-weight:700;font-size:18px}
button{font:inherit;font-weight:700;font-size:16px;line-height:1.2;border:2px solid var(--ink);background:var(--ink);color:#fff;border-radius:8px;padding:12px 18px;cursor:pointer;min-height:46px}
button.done{background:#fff;color:var(--ink)}
.top button{background:var(--on);border-color:var(--on);color:var(--film)}
.top button.done{background:transparent;color:var(--on)}
button:hover{opacity:.86}
:focus-visible{outline:3px solid #1769ff;outline-offset:3px}
.strip{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:16px 10px;margin:28px 0 0;padding:0;list-style:none}
.strip a{display:block;color:inherit;text-decoration:none;font-size:14px;line-height:1.3}
.strip span{display:block;margin-top:7px}
.strip b{font-weight:800}
.strip a:hover .sketch{transform:translateY(-4px)}
.sketch{display:block;width:100%;height:auto;overflow:hidden;border-radius:6px;transition:transform .18s}
#all{display:none;width:100%;height:220px;margin-top:20px;font:inherit;font-size:15px;padding:14px;border:0;border-radius:8px}
.shot{display:grid;grid-template-columns:__COL__px minmax(0,1fr);gap:clamp(24px,4vw,60px);align-items:start;padding:clamp(32px,4.5vw,60px) 0;border-bottom:1px solid #d9dbdd;scroll-margin-top:0}
.count{font-weight:700;font-size:16px;display:flex;flex-wrap:wrap;gap:4px 14px;align-items:center}
.new{background:var(--film);color:var(--on);border-radius:5px;padding:2px 9px}
h2{font-size:clamp(25px,2.7vw,36px);line-height:1.14;letter-spacing:-.02em;font-weight:750;margin-top:8px;max-width:26ch;text-wrap:balance;overflow-wrap:break-word}
.camera{margin-top:12px;font-size:18px;color:#3c4248}
.prompt{background:#f1f3f4;border-radius:8px;padding:20px 22px;margin:22px 0 14px;max-width:72ch;overflow-wrap:break-word}
.keep{padding:clamp(32px,4.5vw,60px) 0}
.keep h2{margin:0 0 18px}
.keep dl{margin:0;display:grid;grid-template-columns:minmax(90px,auto) minmax(0,1fr);gap:10px 28px;max-width:80ch}
.keep dt{font-weight:700}.keep dd{margin:0}
footer{padding:0 0 40px;font-size:14px;color:#5a6167}
@media(max-width:760px){
.strip{grid-template-columns:repeat(__ACROSS__,minmax(0,1fr))}
.shot{grid-template-columns:minmax(0,1fr)}
.shot>.sketch{max-width:__PHONE__px}
.keep dl{grid-template-columns:minmax(0,1fr);gap:2px}.keep dd{margin-bottom:12px}
.shot button,.top button{width:100%}
}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}.sketch{transition:none}}
</style>
</head>
<body>
<header class="top"><div class="wrap">
<h1>__TITLE__</h1>
<p class="idea">&ldquo;__IDEA__&rdquo;</p>
<div class="row"><p class="facts">__FACTS__</p><button id="copy-all" type="button">__COPYALL__</button></div>
<textarea id="all" readonly aria-label="__ALL__"></textarea>
<ol class="strip">__STRIP__</ol>
</div></header>
<main class="wrap">
__SHOTS__
<section class="keep"><h2>__SAME__</h2><dl>__KEEP__</dl></section>
</main>
<footer class="wrap">Shot Planner by LOWLIGHT STUDIO</footer>
<script>
(function(){
  var labels = __WORDS__;
  var mac = /Mac/.test(navigator.platform);
  var touch = /iPhone|iPad|iPod|Android/i.test(navigator.userAgent) || (mac && navigator.maxTouchPoints > 1);
  var selected = touch ? labels.selected_touch : labels.selected.replace("{key}", mac ? "Cmd+C" : "Ctrl+C");
  function copyOldWay(text){
    var box = document.createElement("textarea"), ok = false;
    box.value = text; box.style.position = "fixed"; box.style.top = "0"; box.style.opacity = "0";
    document.body.appendChild(box); box.select();
    try { ok = document.execCommand("copy"); } catch (e) {}
    box.remove();
    return ok ? Promise.resolve() : Promise.reject();
  }
  function copy(text){
    if (!navigator.clipboard || !navigator.clipboard.writeText) return copyOldWay(text);
    return navigator.clipboard.writeText(text).catch(function(){ return copyOldWay(text); });
  }
  function mark(button, words){ button.textContent = words; button.classList.add("done"); }
  var prompts = Array.prototype.slice.call(document.querySelectorAll(".prompt"));
  prompts.forEach(function(p, i){
    var n = i + 1, button = document.getElementById("copy-" + n);
    button.addEventListener("click", function(){
      copy(p.textContent).then(function(){ mark(button, labels.copied_one.replace("{n}", n)); }, function(){
        var range = document.createRange(), sel = window.getSelection();
        range.selectNodeContents(p); sel.removeAllRanges(); sel.addRange(range);
        mark(button, selected);
      });
    });
  });
  var all = document.getElementById("copy-all");
  all.addEventListener("click", function(){
    var text = prompts.map(function(p, i){ return labels.shot.replace("{n}", i + 1) + "\\n" + p.textContent; }).join("\\n\\n");
    copy(text).then(function(){ mark(all, labels.copied_all); }, function(){
      var box = document.getElementById("all");
      box.value = text; box.style.display = "block"; box.focus(); box.select();
      box.setSelectionRange(0, text.length);
      box.scrollTop = 0;
      requestAnimationFrame(function(){ box.scrollTop = 0; });
      mark(all, selected);
    });
  });
})();
</script>
</body>
</html>
"""


def cap(value):
    return value[:1].upper() + value[1:]


def render(plan, changed):
    esc = html.escape
    shots, aspect = plan["shots"], plan["aspect"]
    colors = {k: text(plan["colors"][k]) for k in ("back", "ground", "subject")}
    tall = ASPECTS[aspect][0] < ASPECTS[aspect][1]
    said = {**LABELS, **{k: text(v) for k, v in (plan.get("labels") or {}).items()}}

    def say(name, n=""):
        return esc(said[name].replace("{n}", str(n)))

    strip, blocks = [], []
    for n, shot in enumerate(shots, 1):
        size = said[text(shot["size"])]
        camera = cap(f'{size}, {said[text(shot["angle"])]}, {text(shot["move"])}')
        length = f'{shot["seconds"]:g} ' + say("second" if shot["seconds"] == 1 else "seconds")
        new = f'<span class="new">{say("rewritten")}</span>' if n in changed else ""
        strip.append(f'<li><a href="#shot-{n}">{sketch(shot, colors, aspect)}'
                     f'<span><b>{n}</b> {esc(cap(size))}</span></a></li>')
        framing = f'{said["framing"]}: {camera}'
        blocks.append(
            f'<article class="shot" id="shot-{n}">{sketch(shot, colors, aspect, framing)}<div>'
            f'<p class="count"><span>{say("shot", n)}</span><span>{length}</span>{new}</p>'
            f'<h2>{esc(text(shot["action"]))}</h2><p class="camera">{esc(camera)}</p>'
            f'<p class="prompt">{esc(text(shot["prompt"]))}</p>'
            f'<button id="copy-{n}" type="button">{say("copy_one", n)}</button></div></article>')
    keep = [(said["look"], plan["look"]), *plan.get("keep", {}).items()]
    in_script = {k: said[k] for k in ("shot", "copied_one", "copied_all", "selected", "selected_touch")}
    total = sum(s["seconds"] for s in shots)
    film = colors["subject"]
    values = {
        "TITLE": esc(text(plan["title"])),
        "IDEA": esc(text(plan["idea"]).strip('"\u201c\u201d')),
        "FILM": film,
        "ON": max((INK, WHITE), key=lambda c: contrast(c, film)),
        "FACTS": f'{len(shots)} {say("shots")}, {total:g} {say("seconds")}, {aspect} {say(ASPECTS[aspect][2])}',
        "LANG": say("lang"),
        "LIST": say("list"),
        "COPYALL": say("copy_all", len(shots)),
        "ALL": say("all_prompts"),
        "SAME": say("same"),
        "WORDS": json.dumps(in_script).replace("<", "\\u003c"),
        "STRIP": "".join(strip),
        "SHOTS": "\n".join(blocks),
        "KEEP": "".join(f"<dt>{esc(cap(k))}</dt><dd>{esc(text(v))}</dd>" for k, v in keep),
        "ACROSS": {"16:9": "2", "1:1": "3"}.get(aspect, "4"),
        "COL": "230" if tall else "400",
        "PHONE": "210" if tall else "600",
    }
    return re.sub(r"__([A-Z]+)__", lambda m: values.get(m.group(1), m.group(0)), PAGE)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Check a shot plan and make its shot list page.")
    ap.add_argument("plan", help="the plan, a JSON file like assets/example-plan.json")
    ap.add_argument("--out", help="the page to write (default: shot-list.html next to the plan)")
    ap.add_argument("--changed", default="", help="shots just rewritten, to mark them: 3 or 3,5")
    args = ap.parse_args()

    out = Path(args.out) if args.out else Path(args.plan).parent / "shot-list.html"
    if out.suffix.lower() not in (".html", ".htm"):
        stop("The page has to end in .html, for example shot-list.html.")
    plan = load(args.plan)
    check(plan)
    shots = plan["shots"]
    changed = set()
    for part in filter(None, re.split(r"[,\s]+", args.changed)):
        if not re.fullmatch(r"[0-9]{1,4}", part) or not 1 <= int(part) <= len(shots):
            stop(f"There is no shot {part}. This plan goes from 1 to {len(shots)}.")
        changed.add(int(part))
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render(plan, changed), encoding="utf-8", errors="replace")
    except OSError:
        stop(f"The page could not be saved at {out}. Choose another folder.")
    print(f"Shot list ready: {out} ({len(shots)} shots, {sum(s['seconds'] for s in shots):g} seconds)")
    for note in notes(shots):
        print("Worth a look: " + note)
    used = {ASPECTS[plan["aspect"]][2], *(text(s[k]) for s in shots for k in ("size", "angle"))}
    fixed = [k for k in LABELS if k not in SIZES and k not in ANGLES and k not in [a[2] for a in ASPECTS.values()]]
    missing = [k for k in LABELS if plan.get("labels") and k not in plan["labels"] and (k in fixed or k in used)]
    if missing:
        print("Still in English on the page, add them to labels: " + ", ".join(missing))


if __name__ == "__main__":
    main()
