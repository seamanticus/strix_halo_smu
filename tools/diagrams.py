#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generates the manual's SVG diagrams into docs/assets/diagrams/.

Each SVG embeds a subset of JetBrains Mono (SIL OFL 1.1) as WOFF, because an
SVG shown through <img> may not load external fonts. Every text run is checked
against its block: the font is monospaced (advance 0.6 em), so widths are exact.
Run from the repository root: python3 tools/diagrams.py
"""
import base64
import io
import os
import sys
import urllib.request

from fontTools import subset
from fontTools.ttLib import TTFont

OUT = "docs/assets/diagrams"
FONT_DIR = "build/fonts"
FONT_URL = "https://github.com/JetBrains/JetBrainsMono/raw/master/fonts/ttf/"
ADV = 0.6

C = {
    "panel": "#0e131b", "box": "#171d29", "pill": "#1d2433",
    "text": "#d4dbe8", "dim": "#929db0", "wire": "#7f8aa1",
    "user": "#7aa2f7", "kernel": "#9ece6a", "bios": "#e0af68",
    "soc": "#bb9af7", "ram": "#7dcfff", "err": "#f7768e", "smn": "#a9b1c6",
}


class Svg:
    def __init__(self, w, h, title):
        self.w, self.h, self.title = w, h, title
        self.parts, self.chars = [], set()

    def _fit(self, s, size, room, where):
        need = len(s) * ADV * size
        if need > room + 0.01:
            sys.exit(f"{self.title}: '{s}' needs {need:.0f}px, {where} has {room:.0f}px")

    def text(self, x, y, s, size=12, fill=None, bold=False, anchor="start", room=None, where=""):
        if room is not None:
            self._fit(s, size, room, where or s)
        self.chars.update(s)
        esc = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        w = ' font-weight="700"' if bold else ""
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        self.parts.append(f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{fill or C["text"]}"{w}{a}>{esc}</text>')

    def rect(self, x, y, w, h, fill, stroke=None, rx=10, sop=0.55, dash=None, sw=1.25):
        st = f' stroke="{stroke}" stroke-opacity="{sop}" stroke-width="{sw}"' if stroke else ""
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx}" fill="{fill}"{st}{d}/>')

    def panel(self, x, y, w, h, accent, label):
        self.rect(x, y, w, h, C["panel"], accent, rx=14, sop=0.35, sw=1)
        self.text(x + 16, y + 22, label, 11, accent, True, room=w - 32)

    def box(self, x, y, w, h, accent, title, lines=(), lead=18, size=12):
        self.rect(x, y, w, h, C["box"], accent)
        self.parts.append(f'<rect x="{x + 1:g}" y="{y + 10:g}" width="3" height="{h - 20:g}" rx="1.5" fill="{accent}"/>')
        room = w - 30
        self.text(x + 16, y + 24, title, 13, accent, True, room=room, where=title)
        for i, s in enumerate(lines):
            self.text(x + 16, y + 46 + i * lead, s, size, C["text"], room=room, where=title)
        need = 46 + (len(lines) - 1) * lead + 10 if lines else 36
        if need > h:
            sys.exit(f"{self.title}: box '{title}' needs height {need}, has {h}")

    def pill(self, cx, cy, s, color=None, size=11):
        w = len(s) * ADV * size + 16
        self.rect(cx - w / 2, cy - 11, w, 22, C["pill"], color or C["wire"], rx=11, sop=0.6, sw=1)
        self.text(cx, cy + 4, s, size, color or C["text"], anchor="middle")
        return w

    def path(self, d, color=None, arrow=True, dash=None, width=1.6):
        c = color or C["wire"]
        m = f' marker-end="url(#a{c[1:]})"' if arrow else ""
        ds = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"{ds}{m}/>')

    def line(self, x1, y1, x2, y2, **kw):
        self.path(f"M{x1:g} {y1:g} L{x2:g} {y2:g}", **kw)

    def lock(self, cx, cy, color):
        self.parts.append(
            f'<g fill="none" stroke="{color}" stroke-width="1.6"><path d="M{cx - 5:g} {cy - 2:g} v-4 a5 5 0 0 1 10 0 v4"/></g>'
            f'<rect x="{cx - 8:g}" y="{cy - 2:g}" width="16" height="12" rx="3" fill="{C["pill"]}" stroke="{color}" stroke-width="1.6"/>'
            f'<circle cx="{cx:g}" cy="{cy + 4:g}" r="1.8" fill="{color}"/>')

    def render(self, fonts):
        colors = sorted({p.split('url(#a')[1][:6] for p in self.parts if "url(#a" in p})
        markers = "".join(
            f'<marker id="a{c}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0 1 L9 5 L0 9 z" fill="#{c}"/></marker>' for c in colors)
        face = "".join(
            f"@font-face{{font-family:'JetBrains Mono';font-weight:{wt};src:url(data:font/woff;base64,{b64}) format('woff')}}"
            for wt, b64 in fonts)
        style = f"<style>{face}text{{font-family:'JetBrains Mono',ui-monospace,monospace;font-variant-ligatures:none}}</style>"
        body = "\n".join(self.parts)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" '
                f'role="img" aria-label="{self.title}">\n<title>{self.title}</title>\n<defs>{markers}{style}</defs>\n{body}\n</svg>\n')


def overview():
    s = Svg(1144, 1016, "strix_halo_smu overview: from a user program to the SMU and back")
    # left column: firmware that drives MP1 on its own
    s.panel(20, 20, 230, 112, C["bios"], "FIRMWARE EVENTS")
    s.text(36, 64, "profile change,", 12, room=200)
    s.text(36, 82, "AC plug, EC query,", 12, room=200)
    s.text(36, 100, "PCIe power state", 12, room=200)
    s.line(135, 132, 135, 370)
    s.pill(135, 250, "ALIB call", C["bios"])
    s.box(20, 372, 230, 118, C["bios"], "BIOS  ALIB (AML)",
          ["A018 sends MP1", "0x14-0x56, holds", "\\_SB.AM00, no idle", "check, no timeout"])

    # user space
    s.panel(300, 20, 800, 112, C["user"], "USER SPACE")
    s.box(316, 42, 180, 76, C["user"], "shsctl", ["table, watch,", "co-all, limits"])
    s.box(516, 42, 174, 76, C["user"], "your program", ["libshs or ioctl"])
    s.box(720, 42, 364, 76, C["user"], "any user", ["read sysfs pm_table"])
    s.line(406, 118, 470, 152, arrow=False)
    s.line(603, 118, 540, 152, arrow=False)
    s.pill(505, 163, "/dev/strix_halo_smu  ioctl", C["user"])
    s.line(505, 174, 505, 224)
    s.line(902, 118, 902, 152, arrow=False)
    s.pill(902, 163, "sysfs pm_table  read", C["user"])
    s.line(902, 174, 902, 224)

    # kernel module
    s.panel(300, 192, 800, 314, C["kernel"], "KERNEL  strix_halo_smu.ko")
    s.box(316, 226, 374, 130, C["kernel"], "gate", [
        "catalogue class: read / set / safeguard",
        "set: writable fd, LOCKDOWN_MSR",
        "safeguard: allow_safeguard_writes=1",
        "budget: 16 burst, then 1 per second",
        "state change: logged, taints S"])
    s.line(503, 356, 503, 370)
    s.box(316, 372, 374, 118, C["kernel"], "transaction", [
        "mailbox mutex; MP1 also \\_SB.AM00",
        "refuse if a message is in flight",
        "50 ms answer timeout, then wedge",
        "see: one transaction, step by step"], size=12)
    s.box(720, 226, 364, 104, C["ram"], "refresh", [
        "at most once per 55 ms",
        "RSMU 0x65 arg 3, retry on 0xFD",
        "one snapshot shared by all readers"])
    s.line(902, 330, 902, 348)
    s.box(720, 350, 364, 140, C["ram"], "snapshot + canary", [
        "memcpy_fromio from the uncached map",
        "Tctl 0xB38 vs SMN 0x59800, 3 C",
        "mismatch: table disabled, EIO",
        "readers get copy + timestamp"])
    s.line(250, 431, 316, 431, color=C["bios"], arrow=False, dash="4 4")
    s.lock(283, 428, C["bios"])

    # SMN access
    s.rect(300, 524, 800, 40, C["box"], C["smn"], rx=10)
    s.text(700, 549, "SMN  amd_smn_read / amd_smn_write  (kernel index/data pair)", 12, C["smn"], anchor="middle", room=770)
    s.line(503, 490, 503, 522)
    s.line(1060, 490, 1060, 522)
    s.line(135, 490, 135, 618)
    s.pill(135, 545, "own SMN window", C["bios"])

    # SoC
    s.panel(20, 588, 1080, 272, C["soc"], "STRIX HALO SoC")
    regs = [("MSG", "message number"), ("RSP", "0 = busy, 0x01 = OK"), ("ARG", "6 x u32, in and out")]
    s.box(36, 620, 464, 122, C["soc"], "MP1 mailbox", [
        f"{regs[0][0]}  0x3B10928   {regs[0][1]}",
        f"{regs[1][0]}  0x3B10978   {regs[1][1]}",
        f"{regs[2][0]}  0x3B10998   {regs[2][1]}",
        "senders: this module and the BIOS"])
    s.box(620, 620, 464, 122, C["soc"], "RSMU mailbox", [
        f"{regs[0][0]}  0x3B10A20   {regs[0][1]}",
        f"{regs[1][0]}  0x3B10A80   {regs[1][1]}",
        f"{regs[2][0]}  0x3B10A88   {regs[2][1]}",
        "senders: this module only"])
    s.line(420, 564, 420, 618)
    s.pill(420, 590, "MP1, AM00 held", C["kernel"])
    s.line(852, 564, 852, 618)
    s.pill(852, 590, "RSMU", C["kernel"])
    s.line(268, 742, 268, 766)
    s.line(852, 742, 852, 766)
    s.box(36, 768, 1048, 76, C["soc"], "SMU firmware  (PMFW 10.100.2.0)", [
        "runs each message and answers in RSP; on RSMU 0x65 it copies the PM table to DRAM by DMA"])

    # DRAM
    s.panel(20, 880, 1080, 120, C["ram"], "DRAM")
    s.text(36, 924, "RAM buffer", 12, C["dim"], room=230)
    s.text(36, 942, "0x205E0C0000 -", 12, C["dim"], room=230)
    s.text(36, 960, "0x205F0FFFFF", 12, C["dim"], room=230)
    s.box(300, 906, 390, 80, C["smn"], "amd_pmc s0i3 statistics", ["page 0x205E0C1000, uncached"])
    s.box(720, 906, 364, 80, C["ram"], "PM table  0x205E0C0000", ["0x1028 B, 2 pages, uncached"])
    s.line(990, 844, 990, 904)
    s.pill(990, 874, "DMA", C["soc"])
    s.path("M1084 946 H1108 Q1116 946 1116 938 V428 Q1116 420 1108 420 H1086", color=C["ram"])
    s.pill(1116, 700, "read", C["ram"])
    s.line(690, 946, 720, 946, color=C["smn"], arrow=False, dash="3 4")
    return s


def flow(title, w, steps, exits, top=24, left_rail=None, extra=None):
    """Vertical steps with exits on the right; returns the Svg."""
    bh, gap, x0, bw, ex = 52, 22, 110, 430, 640
    h = top + len(steps) * (bh + gap) + 20
    s = Svg(w, h, title)
    ys = []
    for i, (accent, t, note) in enumerate(steps):
        y = top + i * (bh + gap)
        ys.append(y)
        s.rect(x0, y, bw, bh, C["box"], accent)
        s.parts.append(f'<circle cx="{x0 + 24}" cy="{y + bh / 2}" r="12" fill="{C["pill"]}" stroke="{accent}" stroke-width="1.4"/>')
        s.text(x0 + 24, y + bh / 2 + 4, str(i + 1), 11, accent, True, "middle")
        s.text(x0 + 48, y + 22, t, 13, accent, True, room=bw - 60, where=t)
        s.text(x0 + 48, y + 40, note, 11, C["dim"], room=bw - 60, where=t)
        if i + 1 < len(steps):
            s.line(x0 + bw / 2, y + bh, x0 + bw / 2, y + bh + gap - 2)
    for i, (label, color, head, lines) in exits.items():
        y = ys[i] + bh / 2
        eh = 30 + 16 * len(lines)
        s.line(x0 + bw, y, ex - 2, y, color=color)
        s.pill((x0 + bw + ex) / 2, y, label, color)
        s.rect(ex, y - eh / 2, w - ex - 20, eh, C["box"], color)
        s.text(ex + 14, y - eh / 2 + 22, head, 13, color, True, room=w - ex - 48, where=head)
        for k, ln in enumerate(lines):
            s.text(ex + 14, y - eh / 2 + 40 + 16 * k, ln, 11, C["text"], room=w - ex - 48, where=head)
    for (a, b, color, label) in left_rail or []:
        xr = 74 if color == C["bios"] else 34
        inset = 16 if color == C["bios"] else 6
        y1, y2 = ys[a] + inset, ys[b] + bh - inset
        s.parts.append(f'<rect x="{xr - 2}" y="{y1}" width="4" height="{y2 - y1}" rx="2" fill="{color}" fill-opacity="0.8"/>')
        for yy in (y1, y2):
            s.line(xr, yy, x0 - 2, yy, color=color, arrow=False, width=1.2)
        cy = (y1 + y2) / 2
        tw = len(label) * ADV * 11 + 16
        s.parts.append(f'<g transform="rotate(-90 {xr} {cy})">')
        s.rect(xr - tw / 2, cy - 11, tw, 22, C["pill"], color, rx=11, sop=0.6, sw=1)
        s.text(xr, cy + 4, label, 11, color, anchor="middle")
        s.parts.append("</g>")
    if extra:
        extra(s, ys, bh, x0, bw, ex)
    return s


def transaction():
    K, B, S, E = C["kernel"], C["bios"], C["soc"], C["err"]
    steps = [
        (K, "take the mailbox mutex", "one caller of the module at a time"),
        (K, "wedged?", "set by an earlier timeout"),
        (B, "MP1 only: take \\_SB.AM00", "the BIOS's own AML lock, wait <= 50 ms"),
        (K, "read RSP", "0 means a message is still running"),
        (K, "write RSP = 0", "armed: the SMU sets it when it is done"),
        (K, "write ARG0 .. ARG5", "six 32-bit arguments"),
        (S, "write MSG", "the SMU starts the message now"),
        (S, "poll RSP every 10-20 us", "until it is not 0, at most 50 ms"),
        (K, "read ARG0 .. ARG5", "results, e.g. the firmware version"),
        (K, "release \\_SB.AM00, then the mutex", "return RSP: 0x01 OK, 0xFC-0xFF refused"),
    ]
    exits = {
        1: ("yes", E, "EIO", ["nothing sent; reload the module"]),
        2: ("> 50 ms", E, "EBUSY", ["the BIOS holds the lock;", "nothing sent, retry"]),
        3: ("RSP == 0", E, "EBUSY", ["a sender outside both locks;", "nothing sent, retry"]),
        7: ("> 50 ms", E, "drain, then wedge", ["wait <= 100 ms more, locks", "still held, so the BIOS cannot", "overwrite; later sends get EIO"]),
    }
    rails = [(0, 9, K, "mailbox mutex"), (2, 9, B, "\\_SB.AM00 held")]
    return flow("One mailbox transaction, step by step", 960, steps, exits, left_rail=rails)


def refresh():
    R, K, S, E = C["ram"], C["kernel"], C["soc"], C["err"]
    steps = [
        (R, "a reader asks for the table", "SHS_IOC_TABLE or sysfs pm_table"),
        (R, "last refresh < 55 ms ago?", "refreshes are keyed to the request time"),
        (S, "RSMU 0x65, arg 3", "a transaction, as in the diagram above"),
        (S, "answer 0xFD?", "seen on the first transfer after boot"),
        (R, "memcpy_fromio 0x1028 bytes", "uncached copy into the snapshot + time"),
        (R, "previous transfer <= 110 ms ago?", "values average since the last transfer"),
        (K, "canary: table 0xB38 vs SMN 0x59800", "both are Tctl; they must agree"),
        (R, "serve the snapshot", "copy, size, version, CLOCK_MONOTONIC time"),
    ]
    exits = {
        1: ("yes", R, "reuse", ["serve the last snapshot,", "or its error"]),
        3: ("yes", S, "retry", ["sleep 10 ms, then 100 ms;", "back to step 3, twice at most"]),
        5: ("no", R, "skip the canary", ["the window is too long to", "compare; serve the snapshot"]),
        6: ("> 3 C", E, "table disabled", ["layout no longer trusted;", "EIO until reload"]),
    }

    def loop(s, ys, bh, x0, bw, ex):
        y_retry, y_step = ys[3] + bh / 2, ys[2] + bh / 2
        s.path(f"M{s.w - 20} {y_retry} H{s.w - 10} V{y_step} H{x0 + bw + 2}", color=S, dash="4 4")

    return flow("PM table refresh and the Tctl canary", 960, steps, exits, extra=loop)


def handshake():
    s = Svg(1000, 356, "Mailbox registers during one message")
    cols = ["idle", "arm", "arguments", "go", "running", "done"]
    rows = [
        ("RSP", ["0x01", "0", "0", "0", "0", "0x01"], ["", "m", "", "", "", "s"]),
        ("ARG0-5", ["old", "old", "a0 .. a5", "a0 .. a5", "a0 .. a5", "results"], ["", "", "m", "", "", "s"]),
        ("MSG", ["old", "old", "old", "0x4C", "0x4C", "0x4C"], ["", "", "", "m", "", ""]),
    ]
    x0, cw, top, rh = 150, 140, 40, 56
    for j, c in enumerate(cols):
        s.text(x0 + j * cw + cw / 2, top + 4, c, 12, C["dim"], True, "middle")
    for i, (name, vals, who) in enumerate(rows):
        y = top + 20 + i * (rh + 10)
        s.rect(20, y, 116, rh, C["box"], C["soc"])
        s.text(36, y + rh / 2 + 5, name, 13, C["soc"], True, room=90)
        for j, v in enumerate(vals):
            acc = {"m": C["kernel"], "s": C["soc"]}.get(who[j])
            s.rect(x0 + j * cw + 4, y, cw - 8, rh, C["box"], acc or C["wire"], sop=0.85 if acc else 0.25)
            s.text(x0 + j * cw + cw / 2, y + rh / 2 + 5, v, 13, acc or C["dim"], bool(acc), "middle", room=cw - 24)
    y = top + 20 + 3 * (rh + 10) + 6
    s.rect(20, y, 960, 76, C["panel"], C["wire"], rx=12, sop=0.3, sw=1)
    s.rect(40, y + 18, 14, 14, C["box"], C["kernel"], rx=3, sop=0.9)
    s.text(64, y + 30, "written by the module", 12, room=260)
    s.rect(340, y + 18, 14, 14, C["box"], C["soc"], rx=3, sop=0.9)
    s.text(364, y + 30, "written by the SMU", 12, room=200)
    s.text(40, y + 56, "RSP is the handshake: not 0 means idle. The module refuses to post while it reads 0.", 12, C["dim"], room=920)
    return s


def main():
    os.makedirs(FONT_DIR, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    diagrams = {"overview": overview(), "transaction": transaction(), "refresh": refresh(), "handshake": handshake()}
    chars = set().union(*(d.chars for d in diagrams.values()))
    fonts = []
    for wt, name in ((400, "JetBrainsMono-Regular.ttf"), (700, "JetBrainsMono-Bold.ttf")):
        path = os.path.join(FONT_DIR, name)
        if not os.path.exists(path):
            urllib.request.urlretrieve(FONT_URL + name, path)
        opts = subset.Options()
        opts.flavor, opts.layout_features, opts.name_IDs = "woff", [], ["*"]
        font = TTFont(path)
        sub = subset.Subsetter(opts)
        sub.populate(text="".join(sorted(chars)))
        sub.subset(font)
        buf = io.BytesIO()
        font.flavor = "woff"
        font.save(buf)
        fonts.append((wt, base64.b64encode(buf.getvalue()).decode()))
    for name, d in diagrams.items():
        with open(os.path.join(OUT, f"{name}.svg"), "w") as f:
            f.write(d.render(fonts))
        print(f"{OUT}/{name}.svg {d.w}x{d.h}")


if __name__ == "__main__":
    main()
