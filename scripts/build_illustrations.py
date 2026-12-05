"""Generates the SVG illustrations in app/static/img (run: python -m scripts.build_illustrations).

Hand-made vector art in the style of the dashboard inspiration image:
medina, barbécha in a green vest, robot assistant, collection cart, medal...
"""
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "app" / "static" / "img"

GREEN = "#0F6B3A"
GREEN2 = "#16884A"
LIME = "#8CC63F"
GOLD = "#F2B705"
SKIN = "#B07650"
SKIN_D = "#8F5A3A"

RECYCLE = (
    '<g fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M7 19H4.815a1.83 1.83 0 0 1-1.57-.881 1.785 1.785 0 0 1-.004-1.784L7.196 9.5"/>'
    '<path d="M11 19h8.203a1.83 1.83 0 0 0 1.556-.89 1.784 1.784 0 0 0 0-1.775l-1.226-2.12"/>'
    '<path d="m14 16-3 3 3 3"/><path d="M8.293 13.596 7.196 9.5 3.1 10.598"/>'
    '<path d="m9.344 5.811 1.093-1.892A1.83 1.83 0 0 1 11.985 3a1.784 1.784 0 0 1 1.546.888l3.943 6.843"/>'
    '<path d="m13.378 9.633 4.096 1.098 1.097-4.096"/></g>'
)


def recycle(x, y, size, color="#fff", width=2.2):
    s = size / 24
    return f'<g transform="translate({x - size / 2} {y - size / 2}) scale({s})">{RECYCLE.format(c=color, w=width)}</g>'


def svg(w, h, body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
            f'preserveAspectRatio="xMidYMid slice"><defs>{defs}</defs>{body}</svg>')


# ---------------------------------------------------------------- scene parts

def leaf(x, y, length, angle_deg, width, color):
    a = math.radians(angle_deg)
    ex, ey = x + length * math.cos(a), y + length * math.sin(a)
    mx, my = (x + ex) / 2, (y + ey) / 2
    px, py = -math.sin(a) * width, math.cos(a) * width
    # droop the frond a little
    dx, dy = 0, length * 0.18
    return (f'<path d="M{x:.1f} {y:.1f} Q{mx + px + dx:.1f} {my + py + dy:.1f} {ex:.1f} {ey + dy:.1f} '
            f'Q{mx - px * 0.2 + dx:.1f} {my - py * 0.2 + dy:.1f} {x:.1f} {y:.1f}Z" fill="{color}"/>')


def palm(x, y, h, s=1.0):
    top_x, top_y = x + 6 * s, y - h
    out = [f'<path d="M{x} {y} Q{x - 4 * s} {y - h / 2} {top_x} {top_y}" stroke="#8B6B43" '
           f'stroke-width="{5 * s}" fill="none" stroke-linecap="round"/>']
    for i, ang in enumerate([-170, -140, -110, -80, -50, -20, 10, 200]):
        col = "#2E8B47" if i % 2 else "#3FA35A"
        out.append(leaf(top_x, top_y, 34 * s, ang, 7 * s, col))
    out.append(f'<circle cx="{top_x}" cy="{top_y + 3 * s}" r="{3.5 * s}" fill="#7a5a2a"/>')
    return "".join(out)


def tree(x, y, r, c1="#4CAF50", c2="#3B8F45"):
    return (f'<rect x="{x - 2}" y="{y - 4}" width="4" height="{r + 4}" fill="#7d5a3a"/>'
            f'<circle cx="{x}" cy="{y - r * 0.6}" r="{r}" fill="{c2}"/>'
            f'<circle cx="{x - r * 0.5}" cy="{y - r * 0.4}" r="{r * 0.75}" fill="{c1}"/>'
            f'<circle cx="{x + r * 0.45}" cy="{y - r * 0.9}" r="{r * 0.6}" fill="{c1}"/>')


def arch(x, y, w, h, color):
    r = w / 2
    return f'<path d="M{x} {y + h}V{y + r}A{r} {r} 0 0 1 {x + w} {y + r}V{y + h}Z" fill="{color}"/>'


def house(x, ground, w, h, door=True, windows=2, tone="#FFFFFF", shade="#E9EEF0"):
    y = ground - h
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{tone}"/>',
           f'<rect x="{x + w - 6}" y="{y}" width="6" height="{h}" fill="{shade}"/>',
           f'<rect x="{x - 2}" y="{y - 3}" width="{w + 4}" height="4" fill="{shade}"/>']
    for i in range(windows):
        wx = x + (i + 1) * w / (windows + 1) - 4
        out.append(arch(wx, y + 10, 8, 12, "#2F6DB5"))
    if door and h > 34:
        out.append(arch(x + w / 2 - 7, ground - 22, 14, 22, "#2F6DB5"))
        out.append(f'<circle cx="{x + w / 2 + 3}" cy="{ground - 10}" r="1.2" fill="#F2B705"/>')
    return "".join(out)


def dome_building(x, ground, w, h):
    y = ground - h
    return (house(x, ground, w, h, windows=1)
            + f'<path d="M{x + 6} {y}A{w / 2 - 6} {w / 2 - 6} 0 0 1 {x + w - 6} {y}Z" fill="#FFFFFF"/>'
            + f'<path d="M{x + w / 2} {y}A{w / 2 - 6} {w / 2 - 6} 0 0 1 {x + w - 6} {y}Z" fill="#E9EEF0"/>'
            + f'<rect x="{x + w / 2 - 1}" y="{y - w / 2 + 2}" width="2" height="8" fill="{GOLD}"/>')


def minaret(x, ground, h):
    y = ground - h
    return (f'<rect x="{x}" y="{y}" width="22" height="{h}" fill="#E9D3A6"/>'
            f'<rect x="{x + 16}" y="{y}" width="6" height="{h}" fill="#D9BF8C"/>'
            f'<rect x="{x - 3}" y="{y + 18}" width="28" height="4" fill="#D9BF8C"/>'
            f'<rect x="{x + 3}" y="{y - 16}" width="16" height="16" fill="#E9D3A6"/>'
            f'<path d="M{x + 3} {y - 16}L{x + 11} {y - 28}L{x + 19} {y - 16}Z" fill="#2E8B47"/>'
            f'<circle cx="{x + 11}" cy="{y - 31}" r="2.5" fill="{GOLD}"/>'
            + "".join(arch(x + 7, y + 30 + i * 26, 8, 14, "#B8945A") for i in range(int((h - 40) // 26))))


def medina(width, ground, scale=1.0):
    """A row of medina buildings, palms and trees along the ground line."""
    parts = [f'<path d="M0 {ground - 60}Q{width * 0.25} {ground - 95} {width * 0.5} {ground - 70}'
             f'T{width} {ground - 80}V{ground}H0Z" fill="#DDEFD9"/>']
    x = -10
    i = 0
    pattern = [(52, 70), (40, 52), (60, 88), (44, 60), (36, 46), (56, 78), (48, 64)]
    while x < width:
        w, h = pattern[i % len(pattern)]
        w, h = w * scale, h * scale
        if i % 5 == 2:
            parts.append(dome_building(x, ground, w, h))
        else:
            parts.append(house(x, ground, w, h, windows=2 if w > 40 else 1))
        if i % 6 == 3:
            parts.append(minaret(x + w + 2, ground, 130 * scale))
            x += 26 * scale
        x += w + 2
        i += 1
    return "".join(parts)


def ground_and_greens(width, ground, height):
    return (f'<rect x="0" y="{ground}" width="{width}" height="{height - ground}" fill="#E8DCC2"/>'
            f'<path d="M0 {ground + 8}H{width}" stroke="#D8C9A8" stroke-width="2" stroke-dasharray="14 10"/>'
            + "".join(f'<ellipse cx="{x}" cy="{ground + 2}" rx="{18 + (x % 3) * 5}" ry="10" fill="#5DB05B"/>'
                      for x in range(10, width, 70)))


def collector_back(x, y, s=1.0):
    """Barbécha seen from behind: green vest with a recycle sign, big sack on the shoulder."""
    body = f'''
<g transform="translate({x} {y}) scale({s})">
  <ellipse cx="100" cy="298" rx="62" ry="8" fill="#000" opacity=".12"/>
  <!-- sack -->
  <path d="M118 112 C96 60 120 6 168 4 C214 2 226 52 214 92 C204 124 150 132 118 112Z" fill="#EFEAE0"/>
  <path d="M168 4 C200 8 222 44 214 92 C206 120 176 128 150 124 C186 110 204 70 190 30Z" fill="#DCD5C7"/>
  <path d="M140 40 Q150 70 140 100 M175 25 Q186 60 178 105" stroke="#CFC6B4" stroke-width="2" fill="none"/>
  <rect x="150" y="0" width="10" height="22" rx="4" fill="#3E8FD6" transform="rotate(18 155 11)"/>
  <rect x="166" y="-4" width="9" height="20" rx="4" fill="#79B8EA" transform="rotate(-10 170 6)"/>
  <!-- legs -->
  <path d="M66 200 L64 286 L90 286 L98 214Z" fill="#2E3B4E"/>
  <path d="M134 200 L138 286 L112 286 L104 214Z" fill="#263243"/>
  <path d="M58 284 h34 v10 h-38 q-2-6 4-10z" fill="#1d1d1d"/>
  <path d="M108 284 h34 q6 4 4 10 h-38z" fill="#1d1d1d"/>
  <!-- left arm hanging -->
  <path d="M56 104 Q38 150 46 196 L60 196 Q58 152 70 112Z" fill="#5B6573"/>
  <circle cx="53" cy="202" r="9" fill="{SKIN}"/>
  <!-- right arm up to the sack -->
  <path d="M138 106 Q164 96 168 70 L154 62 Q150 84 130 94Z" fill="#5B6573"/>
  <circle cx="162" cy="62" r="9" fill="{SKIN}"/>
  <!-- vest -->
  <path d="M54 104 Q100 84 146 104 L150 210 Q100 222 50 210Z" fill="#2E9D4F"/>
  <path d="M100 92 L100 214" stroke="#268844" stroke-width="2"/>
  <rect x="51" y="186" width="98" height="8" fill="#D7F0C9" opacity=".9"/>
  <circle cx="100" cy="146" r="25" fill="#fff"/>
  {recycle(100, 146, 34, "#2E9D4F", 2.4)}
  <!-- neck + head (back) -->
  <rect x="90" y="78" width="20" height="16" rx="6" fill="{SKIN_D}"/>
  <circle cx="100" cy="64" r="23" fill="#2B1D14"/>
  <path d="M77 66 Q100 82 123 66 L123 72 Q100 90 77 72Z" fill="{SKIN_D}"/>
  <circle cx="76" cy="66" r="5" fill="{SKIN}"/>
  <circle cx="124" cy="66" r="5" fill="{SKIN}"/>
  <!-- cap -->
  <path d="M76 58 Q78 34 100 34 Q122 34 124 58Z" fill="#1F5F3A"/>
  <path d="M84 56 Q100 62 116 56 L118 62 Q100 68 82 62Z" fill="#174A2D"/>
</g>'''
    return body


# ---------------------------------------------------------------- files

def banner():
    w, h, ground = 720, 260, 214
    defs = ('<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
            '<stop offset="0" stop-color="#DCEFFB"/><stop offset="1" stop-color="#FFF7E6"/></linearGradient>'
            '<linearGradient id="sun" x1="0" y1="0" x2="1" y2="1">'
            '<stop offset="0" stop-color="#FFE7A3"/><stop offset="1" stop-color="#FFD15C"/></linearGradient>')
    body = (f'<rect width="{w}" height="{h}" fill="url(#sky)"/>'
            f'<circle cx="610" cy="58" r="30" fill="url(#sun)" opacity=".7"/>'
            '<g fill="#fff" opacity=".9"><ellipse cx="120" cy="40" rx="40" ry="10"/>'
            '<ellipse cx="470" cy="30" rx="34" ry="8"/></g>'
            + medina(w, ground, 1.0)
            + palm(250, ground, 110) + palm(560, ground, 120, 1.1) + palm(690, ground, 95, .9)
            + tree(330, ground, 16) + tree(640, ground, 14) + tree(40, ground, 15)
            + ground_and_greens(w, ground, h)
            + collector_back(360, 22, 0.80))
    return svg(w, h, body, defs)


def hero_home():
    """Portrait version for the landing page hero."""
    w, h, ground = 520, 600, 470
    defs = ('<linearGradient id="sky2" x1="0" y1="0" x2="0" y2="1">'
            '<stop offset="0" stop-color="#CFE9F7"/><stop offset="1" stop-color="#FFF6E2"/></linearGradient>')
    body = (f'<rect width="{w}" height="{h}" fill="url(#sky2)"/>'
            '<circle cx="410" cy="110" r="46" fill="#FFE08A" opacity=".75"/>'
            '<g fill="#fff" opacity=".9"><ellipse cx="110" cy="80" rx="60" ry="14"/>'
            '<ellipse cx="330" cy="60" rx="44" ry="10"/></g>'
            f'<g transform="translate(0 {ground - ground / 1.6}) scale(1 1)">{medina(w, ground / 1.6 + 0, 1.6)}</g>'
            + palm(60, ground, 210, 1.7) + palm(470, ground, 230, 1.8)
            + tree(150, ground, 26) + tree(390, ground, 24)
            + ground_and_greens(w, ground, h)
            + collector_back(110, 150, 1.35))
    return svg(w, h, body, defs)


def avatar():
    body = f'''
<circle cx="60" cy="60" r="60" fill="#DDF2E4"/>
<clipPath id="av"><circle cx="60" cy="60" r="60"/></clipPath>
<g clip-path="url(#av)">
  <path d="M14 124 Q20 86 60 84 Q100 86 106 124Z" fill="#2E9D4F"/>
  <path d="M46 86 L60 104 L74 86Z" fill="#fff"/>
  <rect x="51" y="70" width="18" height="18" rx="6" fill="{SKIN_D}"/>
  <ellipse cx="60" cy="54" rx="24" ry="27" fill="{SKIN}"/>
  <ellipse cx="36" cy="56" rx="5" ry="7" fill="{SKIN}"/><ellipse cx="84" cy="56" rx="5" ry="7" fill="{SKIN}"/>
  <path d="M38 60 Q40 84 60 84 Q80 84 82 60 Q78 72 60 74 Q42 72 38 60Z" fill="#3a2a20" opacity=".55"/>
  <circle cx="51" cy="52" r="2.6" fill="#2b1d14"/><circle cx="69" cy="52" r="2.6" fill="#2b1d14"/>
  <path d="M46 45 q5-3 10 0 M64 45 q5-3 10 0" stroke="#2b1d14" stroke-width="2.2" fill="none" stroke-linecap="round"/>
  <path d="M50 66 Q60 75 70 66" stroke="#fff" stroke-width="3" fill="#7a2f2a" stroke-linecap="round"/>
  <path d="M34 42 Q36 22 60 22 Q84 22 86 42Z" fill="#1F5F3A"/>
  <path d="M34 40 Q60 34 86 40 L96 44 Q60 40 32 46Z" fill="#174A2D"/>
  {recycle(60, 32, 12, "#8CC63F", 2.6)}
</g>'''
    return svg(120, 120, body)


def robot():
    body = f'''
<ellipse cx="100" cy="186" rx="46" ry="7" fill="#0F6B3A" opacity=".12"/>
<rect x="62" y="112" width="76" height="64" rx="22" fill="#F4F8F6"/>
<rect x="62" y="112" width="76" height="64" rx="22" fill="none" stroke="#CFE3D6" stroke-width="2"/>
<circle cx="100" cy="142" r="12" fill="{LIME}"/>{recycle(100, 142, 14, "#fff", 2.6)}
<path d="M64 128 Q38 120 34 96" stroke="#F4F8F6" stroke-width="14" fill="none" stroke-linecap="round"/>
<circle cx="34" cy="90" r="10" fill="#F4F8F6" stroke="#CFE3D6" stroke-width="2"/>
<path d="M136 128 Q156 146 152 164" stroke="#F4F8F6" stroke-width="14" fill="none" stroke-linecap="round"/>
<rect x="92" y="98" width="16" height="16" fill="#DCE8E1"/>
<rect x="46" y="28" width="108" height="78" rx="34" fill="#FFFFFF" stroke="#CFE3D6" stroke-width="2"/>
<rect x="58" y="42" width="84" height="52" rx="24" fill="#123B2A"/>
<ellipse cx="82" cy="66" rx="8" ry="10" fill="#7CF2B0"/><ellipse cx="118" cy="66" rx="8" ry="10" fill="#7CF2B0"/>
<path d="M90 82 Q100 88 110 82" stroke="#7CF2B0" stroke-width="3" fill="none" stroke-linecap="round"/>
<path d="M40 70 Q40 18 100 16 Q160 18 160 70" stroke="{GREEN}" stroke-width="7" fill="none"/>
<rect x="30" y="56" width="18" height="30" rx="8" fill="{GREEN2}"/>
<rect x="152" y="56" width="18" height="30" rx="8" fill="{GREEN2}"/>
<path d="M40 84 Q46 104 70 104" stroke="{GREEN}" stroke-width="3" fill="none"/>
<circle cx="72" cy="104" r="4" fill="{GREEN}"/>
<line x1="100" y1="16" x2="100" y2="4" stroke="#CFE3D6" stroke-width="3"/><circle cx="100" cy="4" r="4" fill="{LIME}"/>'''
    return svg(200, 200, body)


def cart():
    bottles = []
    colors = ["#3E8FD6", "#79B8EA", "#2A75B9", "#A8D4F2", "#5BA6E2", "#8BC5EE"]
    k = 0
    for row, (y, n, x0) in enumerate([(70, 6, 52), (52, 5, 62), (36, 4, 74)]):
        for i in range(n):
            c = colors[(k := k + 1) % len(colors)]
            ang = (-14, 8, -6, 12, -10, 5)[(i + row) % 6]
            bx = x0 + i * 22
            bottles.append(f'<g transform="rotate({ang} {bx + 7} {y + 18})"><rect x="{bx}" y="{y}" width="14" '
                           f'height="34" rx="6" fill="{c}" opacity=".95"/><rect x="{bx + 4}" y="{y - 7}" width="6" '
                           f'height="8" rx="2" fill="#2E9D4F"/><rect x="{bx + 1}" y="{y + 12}" width="12" height="6" '
                           f'fill="#fff" opacity=".6"/></g>')
    body = f'''
<ellipse cx="110" cy="176" rx="90" ry="8" fill="#0F6B3A" opacity=".12"/>
{''.join(bottles)}
<path d="M34 92 H186 L172 150 H48Z" fill="{GREEN2}"/>
<path d="M34 92 H186 L182 108 H38Z" fill="#1E9B57"/>
<rect x="30" y="86" width="160" height="10" rx="5" fill="{GREEN}"/>
<circle cx="110" cy="124" r="15" fill="#fff"/>{recycle(110, 124, 20, GREEN2, 2.6)}
<path d="M186 92 L204 70 L214 70" stroke="#4b5563" stroke-width="6" fill="none" stroke-linecap="round"/>
<circle cx="72" cy="160" r="14" fill="#2b2f36"/><circle cx="72" cy="160" r="5" fill="#9aa3ad"/>
<circle cx="150" cy="160" r="14" fill="#2b2f36"/><circle cx="150" cy="160" r="5" fill="#9aa3ad"/>'''
    return svg(220, 190, body)


def referral():
    body = f'''
<ellipse cx="110" cy="170" rx="90" ry="8" fill="#0F6B3A" opacity=".1"/>
<!-- man -->
<path d="M30 172 Q32 118 72 114 Q104 118 108 172Z" fill="#2E9D4F"/>
<rect x="64" y="96" width="16" height="20" rx="6" fill="{SKIN_D}"/>
<ellipse cx="72" cy="80" rx="20" ry="23" fill="{SKIN}"/>
<path d="M52 72 Q54 52 72 52 Q90 52 92 72 Q84 62 72 64 Q60 62 52 72Z" fill="#2b1d14"/>
<circle cx="65" cy="80" r="2.2" fill="#2b1d14"/><circle cx="79" cy="80" r="2.2" fill="#2b1d14"/>
<path d="M64 90 Q72 97 80 90" stroke="#7a2f2a" stroke-width="2.6" fill="none" stroke-linecap="round"/>
<!-- woman -->
<path d="M112 172 Q114 120 150 116 Q186 120 190 172Z" fill="#F2B705"/>
<path d="M126 78 Q126 48 152 48 Q178 48 178 80 L182 124 Q152 132 122 124Z" fill="#3a2418"/>
<rect x="143" y="98" width="16" height="20" rx="6" fill="{SKIN_D}"/>
<ellipse cx="151" cy="84" rx="19" ry="22" fill="#C58A63"/>
<path d="M132 76 Q140 56 168 66 Q160 60 150 62 Q136 64 132 76Z" fill="#3a2418"/>
<circle cx="144" cy="84" r="2.2" fill="#2b1d14"/><circle cx="158" cy="84" r="2.2" fill="#2b1d14"/>
<path d="M143 94 Q151 100 159 94" stroke="#7a2f2a" stroke-width="2.6" fill="none" stroke-linecap="round"/>
<!-- phone held together -->
<path d="M96 140 Q104 128 112 140" stroke="{SKIN}" stroke-width="10" fill="none" stroke-linecap="round"/>
<rect x="96" y="104" width="26" height="44" rx="5" fill="#1f2937"/>
<rect x="99" y="109" width="20" height="32" rx="2" fill="#DDF2E4"/>
{recycle(109, 125, 14, GREEN2, 2.8)}
<g fill="{GOLD}"><path d="M30 40 l3 7 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z"/>
<path d="M190 30 l2 5 5 .6-3.6 3.4.8 5-4.2-2.4-4.2 2.4.8-5-3.6-3.4 5-.6z"/></g>'''
    return svg(220, 180, body)


def bank():
    body = f'''
<ellipse cx="100" cy="166" rx="76" ry="7" fill="#0F6B3A" opacity=".12"/>
<path d="M28 62 L100 22 L172 62Z" fill="{GREEN2}"/>
<rect x="28" y="60" width="144" height="12" fill="{GREEN}"/>
<circle cx="100" cy="46" r="10" fill="{GOLD}"/><text x="100" y="50" font-size="12" text-anchor="middle"
 font-family="Poppins,Arial" font-weight="700" fill="#fff">DT</text>
{''.join(f'<rect x="{x}" y="78" width="14" height="62" rx="3" fill="#F2FAF4" stroke="#CFE3D6"/>' for x in (40, 70, 116, 146))}
<rect x="86" y="96" width="28" height="44" rx="4" fill="#CFE3D6"/>
<rect x="34" y="140" width="132" height="10" fill="{GREEN}"/>
<rect x="24" y="150" width="152" height="10" rx="3" fill="{GREEN2}"/>
<g transform="translate(150 96)"><circle r="20" fill="{GOLD}"/><circle r="14" fill="#FFD54F"/>
<text y="5" font-size="14" text-anchor="middle" font-family="Poppins,Arial" font-weight="800" fill="#8a6500">DT</text></g>'''
    return svg(200, 180, body)


def eco_tree():
    body = f'''
<ellipse cx="110" cy="172" rx="86" ry="9" fill="#0F6B3A" opacity=".12"/>
<path d="M20 170 Q110 120 200 170Z" fill="#6DBE55"/>
<path d="M104 168 Q100 120 108 86 L116 86 Q120 128 118 168Z" fill="#8B6B43"/>
<path d="M108 120 Q88 110 80 96" stroke="#8B6B43" stroke-width="5" fill="none" stroke-linecap="round"/>
<circle cx="110" cy="62" r="44" fill="#2E8B47"/>
<circle cx="80" cy="76" r="30" fill="#3FA35A"/><circle cx="142" cy="74" r="30" fill="#3FA35A"/>
<circle cx="110" cy="44" r="28" fill="#55B866"/><circle cx="90" cy="54" r="12" fill="#6CC77A"/>
<circle cx="110" cy="70" r="16" fill="#fff" opacity=".95"/>{recycle(110, 70, 20, GREEN2, 2.6)}
<g fill="#8CC63F"><path d="M40 150 q8-18 22-12 q-6 16-22 12z"/><path d="M172 150 q-8-18-22-12 q6 16 22 12z"/></g>'''
    return svg(220, 185, body)


def medal():
    body = f'''
<path d="M70 10 L96 74 L80 80 L52 16Z" fill="{GREEN2}"/><path d="M130 10 L104 74 L120 80 L148 16Z" fill="{GREEN}"/>
<circle cx="100" cy="112" r="50" fill="#E3A008"/><circle cx="100" cy="112" r="42" fill="{GOLD}"/>
<circle cx="100" cy="112" r="34" fill="#FFD54F"/>
<path d="M100 88 l7.6 15.4 17 2.5-12.3 12 2.9 16.9L100 126.8l-15.2 8 2.9-16.9-12.3-12 17-2.5z" fill="#E3A008"/>
<g fill="#FFE9A8"><circle cx="40" cy="60" r="4"/><circle cx="166" cy="54" r="3"/><circle cx="160" cy="150" r="4"/>
<circle cx="34" cy="146" r="3"/></g>'''
    return svg(200, 175, body)


def side_eco():
    w, h, ground = 240, 190, 168
    body = (f'<circle cx="120" cy="78" r="58" fill="#3E8FD6"/>'
            '<path d="M80 50 q20-14 34 0 q10 14 -6 22 q-14 6 -10 22 q-14-4 -18-22 q-4-12 0-22z" fill="#5DB05B"/>'
            '<path d="M130 36 q24 4 34 26 q-14 -2 -22 8 q-10-6 -14-18 q-2-10 2-16z" fill="#5DB05B"/>'
            '<path d="M122 104 q24-4 36 10 q-10 18 -30 18 q-8-14 -6-28z" fill="#5DB05B"/>'
            '<circle cx="120" cy="78" r="58" fill="none" stroke="#fff" stroke-opacity=".35" stroke-width="3"/>'
            f'<path d="M120 20 Q114 0 96 -2 Q102 18 120 20Z" fill="{LIME}"/>'
            f'<path d="M120 20 Q130 2 146 4 Q140 20 120 20Z" fill="#5DB05B"/>'
            + f'<g transform="translate(0 0)">{house(4, ground, 40, 44, windows=1)}{dome_building(46, ground, 44, 52)}'
              f'{minaret(94, ground, 92)}{house(118, ground, 50, 40)}{house(170, ground, 40, 54, windows=1)}'
              f'{house(212, ground, 40, 38, windows=1)}</g>'
            + palm(28, ground, 70, .8) + palm(214, ground, 74, .8)
            + f'<rect x="0" y="{ground}" width="{w}" height="{h - ground}" fill="#0B5530"/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -10 {w} {h + 10}">{body}</svg>'


def logo():
    body = (f'<circle cx="32" cy="32" r="30" fill="#fff"/>'
            f'{recycle(32, 33, 38, GREEN2, 2.4)}'
            f'<path d="M44 10 Q58 8 60 22 Q46 24 44 10Z" fill="{LIME}"/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">{body}</svg>'


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    files = {
        "banner.svg": banner(), "hero-home.svg": hero_home(), "avatar-ahmed.svg": avatar(),
        "robot.svg": robot(), "cart.svg": cart(), "referral.svg": referral(), "bank.svg": bank(),
        "eco-tree.svg": eco_tree(), "medal.svg": medal(), "side-eco.svg": side_eco(), "logo.svg": logo(),
    }
    for name, content in files.items():
        (OUT / name).write_text(content, encoding="utf-8")
        print("wrote", name)


if __name__ == "__main__":
    main()
