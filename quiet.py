"""Three quiet, weather-first looks: tall serif numerals, small spaced labels, hairlines and engraved lines."""
import math
from datetime import timedelta
from PIL import Image, ImageChops, ImageDraw, ImageFilter
import render as r
from render import W, H, Screen, clock
from views import facts, nothing, today_rows, week_rows, wrap, fit

BIG, TXT, ITA, LAB = "InstrumentSerif_400Regular", "EBGaramond_500Medium", "EBGaramond_500Medium_Italic", "Jost_500Medium"
SOFT = 80


# ---------- small pieces ----------
def label(s, x, y, text, size=27, col=0, a="l", track=.16):
    """Small capitals with air between the letters."""
    f, text = s.font(LAB, size), text.upper()
    gap = size*track
    width = sum(f.getlength(ch) for ch in text) + gap*(len(text)-1)
    x -= {"l": 0, "m": width/2, "r": width}[a]
    for ch in text:
        s.d.text((x, y), ch, font=f, fill=col, anchor="ls")
        x += f.getlength(ch) + gap
    return width


def rule(s, x0, y, x1, col=0, w=2):
    s.d.rectangle((x0, y, x1, y+w-1), fill=col)


def star(s, cx, cy, z):
    """Slender eight-pointed star."""
    def draw(q, u):
        pts = []
        for i in range(16):
            rad = (48 if i % 4 == 0 else 26 if i % 2 == 0 else 5)
            g = i*math.pi/8
            pts.append(((50+rad*math.sin(g))*u, (50-rad*math.cos(g))*u))
        q.polygon(pts, fill=0)
    s.art(round(cx-z/2), round(cy-z/2), z, 100, draw)


def cake(s, x, y, z):
    """The birthday cake, in line."""
    def draw(q, u):
        w = int(5.5*u)
        q.rounded_rectangle((10*u, 48*u, 90*u, 90*u), 7*u, outline=0, width=w)
        q.line([((12+i)*u, (66+5*math.sin(i/6.1))*u) for i in range(77)], fill=0, width=w, joint="curve")
        q.line((2*u, 92*u, 98*u, 92*u), fill=0, width=w)
        q.line((50*u, 48*u, 50*u, 28*u), fill=0, width=w)
        q.ellipse((45*u, 6*u, 55*u, 23*u), fill=0)
    s.art(x, round(y - z*.88), z, 100, draw)


def sentence(c):
    w = facts(c)
    if not c["weather"]:
        return "No forecast this morning."
    if w["icon"] == "rain":
        return w["text"].split(" · ")[0] + ". Take a jacket."
    return w["head"] + ", " + w["text"][0].lower() + w["text"][1:] + "."


def uv_words(c):
    w = facts(c)
    if w["uv"] == "UV":
        return "UV –"
    strong = len(w["uv"].split()) > 2
    return w["uv"] + (". " + w["uv_tip"] + "." if strong else "")


def drawn_at(c):
    day = "" if c["drawn"].date() == c["now"].date() else c["drawn"].strftime("%a ")
    return day + clock(c["drawn"])


def listing(s, x, right, y, limit, rows, size, step, empty, days=True, dayw=150, timew=190):
    """Events in a calm list with a hairline above each new day."""
    if not rows:
        s.t(x, y, empty, ITA, size, SOFT, maxw=right-x)
        return y
    if not days:
        dayw = 0
    breaks = sum(f for _, f, _ in rows) - 1 if days else 0
    gap0 = round(step*.52) if days else 0
    for k in (1, .92, .84, .76):
        st, gap = round(step*k), round(gap0*(k-.6)/.4)
        if y + st*(len(rows)-1) + gap*breaks <= limit:
            break
    for n, (day, first, (_, when, name, bday)) in enumerate(rows):
        if n and first and days:
            rule(s, x, y - st + round((st+gap)/2) - round(size*.34), right, 165)
            y += gap
        left = len(rows) - n
        if y > limit or (left > 1 and y + st > limit):
            s.t(x+dayw, min(y, limit), f"and {left} more", ITA, size, SOFT)
            return y
        if first and days:
            s.t(x, y, day.strftime("%a ") + str(day.day), TXT, size)
        tx = x + dayw + timew
        s.t(x+dayw, y, when, TXT, size, SOFT, maxw=timew-10)
        if bday:
            cake(s, tx, y, round(size*1.0)); tx += round(size*1.35)
        s.t(tx, y, name, TXT, size, maxw=right-tx)
        y += st
    return y - st


# ---------- the engraving ----------
def engraving(kind, w, h, seed=0):
    """Hills and sky drawn only with fine lines, like an old plate."""
    k = 3
    im = Image.new("L", (w*k, h*k), 255)
    q = ImageDraw.Draw(im)
    ink = 5                                    # line weight at 3x: about 1.7 px
    cx, cy, rad = w*.62, h*.30, min(w, h)*.115
    if kind == "sun":
        for i in range(96):
            g = i*math.pi/48
            a, b = rad*1.22, rad*((3.4, 1.75, 2.4, 1.75)[i % 4])
            q.line([(int((cx+t*math.cos(g))*k), int((cy+t*math.sin(g))*k)) for t in (a, b)], fill=0, width=ink)
        q.ellipse(((cx-rad)*k, (cy-rad)*k, (cx+rad)*k, (cy+rad)*k), fill=255, outline=0, width=ink+3)
    else:
        def cloud(x, y, z, step):
            lobes = [(-1.25, .10, .52), (-.55, -.32, .72), (.30, -.18, .62), (1.05, .12, .48)]
            m = Image.new("L", im.size, 0); md = ImageDraw.Draw(m)
            for a, b, c in lobes:
                md.ellipse(((x+(a-c)*z)*k, (y+(b-c)*z)*k, (x+(a+c)*z)*k, (y+(b+c)*z)*k), fill=255)
            md.rounded_rectangle(((x-1.6*z)*k, (y+.05*z)*k, (x+1.38*z)*k, (y+.6*z)*k), .2*z*k, fill=255)
            md.rectangle((0, (y+.42*z)*k, w*k, h*k), fill=0)
            q.bitmap((0, 0), m, fill=255)
            shade = Image.new("L", im.size, 0); sd = ImageDraw.Draw(shade)
            yy, n = y - .30*z, 0
            while yy < y + .42*z:                 # lines gather, and lengthen, toward the base
                f = (yy - (y-.30*z))/(.72*z)
                for lobe, (a, b, c) in enumerate(lobes):
                    half, mx = c*z*(.25 + .80*f), x + (a + c*.22*(1-f))*z
                    sd.line([(px*k, (yy + 1.4*math.sin(px/19 + n))*k) for px in range(int(mx-half), int(mx+half)+6, 5)], fill=255, width=ink)
                yy += step*(1.45 - .75*f); n += 1
            q.bitmap((0, 0), ImageChops.multiply(shade, m), fill=0)
            q.bitmap((0, 0), ImageChops.subtract(m.filter(ImageFilter.MaxFilter(3)), m.filter(ImageFilter.MinFilter(5))), fill=0)
        z = min(w*.17, h*.20)
        if kind == "rain":
            for i in range(int(w/13)):
                x = i*13 + (i*37 % 11)
                y = h*.36 + (i*53 % 97)/97*h*.10
                n = 0
                while y < h*.82:
                    ln = 16 + (i*29 + n*17) % 30
                    if abs(x - w*.52) < w*(.40 + .05*math.sin(i)):
                        q.line((x*k, y*k, (x-ln*.22)*k, (y+ln)*k), fill=0, width=ink)
                    y += ln + 16 + (i*13 + n*31) % 26; n += 1
            cloud(w*.33, h*.30, z*.80, 6.5); cloud(w*.60, h*.29, z*1.15, 6)
        else:
            cloud(w*.30, h*.39, z*.70, 7); cloud(w*.62, h*.28, z*1.10, 7)
    # ridges, far to near: lines draw closer together as they approach
    ridges = ((.60, .055, 1.3, 15, 2.1), (.68, .060, 1.9, 11, 4.4), (.77, .050, 1.5, 8, 0.6), (.87, .045, 1.1, 5.6, 3.0))
    for base, amp, freq, gap, ph in ridges:
        def top(x):
            u = x/w*math.pi*2*freq + ph + seed
            return h*(base - amp*(math.sin(u) + .45*math.sin(2.3*u+1) + .18*math.sin(5.1*u+2) + .07*math.sin(11.7*u)))
        xs = range(-4, w+8, 4)
        line = [(x*k, top(x)*k) for x in xs]
        q.polygon(line + [((w+8)*k, h*k), (-4*k, h*k)], fill=255)
        q.line(line, fill=0, width=ink+3, joint="curve")
        off, n = gap, 1
        while off < h*.36:
            ease = min(1, off/(h*.30))
            pts = [(x*k, (top(x) + off + ease*(h*base + off - top(x) - off)*.55 + 1.2*math.sin(x/23+n*1.7))*k) for x in xs]
            q.line(pts, fill=0, width=ink, joint="curve")
            off += gap*(1 + .55*ease); n += 1
    return im.resize((w, h), Image.LANCZOS)


def degrees(s, x, y, value, size, col=0, a="l", unit=False):
    """A number with a small hanging degree sign, and C beneath it if asked. Returns its width."""
    num, f = str(value), s.font(BIG, size)
    if num == "–":
        s.t(x, y, "–", BIG, min(size, 200), 150, a+"s")
        return min(size, 200)*.6
    width = f.getbbox(num, anchor="ls")[2]
    ring, gap = size*.125, size*.045
    total = width + gap + ring
    x -= total if a == "r" else total/2 if a == "m" else 0
    s.d.text((x, y), num, font=f, fill=col, anchor="ls")
    z, th = round(ring), max(3, round(size*.017))
    ox, oy = round(x + width + gap), round(y - size*.70)
    s.art(ox, oy, z, 100, lambda q, u: q.ellipse((3, 3, z*6-4, z*6-4), outline=col, width=th*6))
    if unit:
        s.t(ox + z/2, oy + z + size*.15, "C", LAB, round(size*.10), col, "ms")
    return total


# ---------- 1. Almanac ----------
def almanac(c):
    s, now, w = Screen(bg=255), c["now"], facts(c)
    L, R, mid = 90, W-90, 1044
    label(s, L, 104, now.strftime("%A"), 32); label(s, mid-60, 104, f"{now.day} " + now.strftime("%B"), 32, a="r")
    rule(s, L, 136, mid-60)
    wd = degrees(s, L-14, 580, w["hi"], 560, unit=True)
    x = min(L + wd + 70, 700)
    label(s, x, 236, "Low", 27, SOFT); degrees(s, x-4, 390, w["lo"], 190, 60)
    label(s, x, 470, "UV", 27, SOFT); s.t(x, 576, w["uv"].split()[1] if len(w["uv"].split()) > 1 else "–", BIG, 128, 60)
    s.t(L, 700, sentence(c), TXT, fit(s, sentence(c), TXT, 62, mid-60-L))
    if len(w["uv"].split()) > 2:
        s.t(L, 764, w["uv"] + ". " + w["uv_tip"] + ".", ITA, 46, SOFT)
    s.im.paste(engraving(w["icon"], mid-60-L, 500), (L, 812))
    rule(s, L, 1312, mid-60)
    # calendar
    x = mid + 40
    label(s, x, 104, "Today", 32); star(s, R-14, 92, 34); rule(s, x, 136, R)
    y = listing(s, x, R, 206, 206+64*4, today_rows(c), 46, 64, nothing(c, "Nothing planned."), False, timew=200)
    y = max(y, 270) + 120
    label(s, x, y, "The week", 32); rule(s, x, y+32, R)
    listing(s, x, R, y+102, H-150, week_rows(c), 41, 62, nothing(c, "Nothing planned."), timew=186, dayw=146)
    label(s, R, H-64, "Drawn " + drawn_at(c), 21, 110, "r")
    if c["notes"]:
        s.t(L, H-34, " · ".join(c["notes"]), ITA, 30, SOFT)
    return s.im


# ---------- 2. Meridian ----------
def meridian(c):
    s, now, w = Screen(bg=255), c["now"], facts(c)
    L, R = 90, W-90
    label(s, L, 104, now.strftime("%A"), 32); label(s, W//2, 104, f"{now.day} " + now.strftime("%B"), 32, a="m"); label(s, R, 104, "Drawn " + drawn_at(c), 21, 110, "r")
    rule(s, L, 136, R)
    wd = degrees(s, L-10, 470, w["hi"], 420, unit=True)
    x = L + wd + 80
    s.t(x, 296, sentence(c), BIG, fit(s, sentence(c), BIG, 104, R-x))
    line = ("" if w["lo"] == "–" else f"Low {w['lo']}°C.   ") + uv_words(c)
    s.t(x, 392, line, TXT, 50, SOFT, maxw=R-x)
    # the day as one line
    top, bot, hours = 570, 850, (c["weather"] or {}).get("hours") or []
    X = lambda h: L + (R-L)*h/24
    if len(hours) > 20:
        temps = [t for _, t, _ in hours]
        lo, hi = min(temps), max(temps)
        Y = lambda t: bot - 30 - (t-lo)/max(1, hi-lo)*(bot-top-60)
        k = 3
        plate = Image.new("L", (W*k, (bot-top+80)*k), 255); q = ImageDraw.Draw(plate)
        at = lambda h, t: (X(h+.5)*k, (Y(t)-top+40)*k)
        pts = [at(h, t) for h, t, _ in hours]
        curve = []                                # smooth it
        for i in range(len(pts)-1):
            p0, p1, p2, p3 = pts[max(0, i-1)], pts[i], pts[i+1], pts[min(len(pts)-1, i+2)]
            for j in range(16):
                t = j/16
                curve.append(tuple(.5*(2*p1[a] + (p2[a]-p0[a])*t + (2*p0[a]-5*p1[a]+4*p2[a]-p3[a])*t*t + (3*p1[a]-p0[a]-3*p2[a]+p3[a])*t**3) for a in (0, 1)))
        curve.append(pts[-1])
        floor = (bot-top+40)*k
        for i, (h, _, p) in enumerate(hours):     # rain falls from the line
            for j in range(round(p/100*8)):
                xx = X(h + (j+.5)/max(1, round(p/100*8)))*k
                yy = min(curve, key=lambda v: abs(v[0]-xx))[1]
                q.line((xx, yy+12*k, xx, floor-6*k), fill=0, width=5)
        q.line(curve, fill=0, width=5*k, joint="curve")
        for want, up in ((hi, -1), (lo, 1)):
            h, t, _ = next(v for v in hours if v[1] == want)
            px, py = at(h, t)
            q.ellipse((px-9*k, py-9*k, px+9*k, py+9*k), fill=255, outline=0, width=4*k)
        s.im.paste(plate.resize((W, bot-top+80), Image.LANCZOS), (0, top-40))
        h, t, _ = next(v for v in hours if v[1] == hi)
        s.t(min(R-60, max(L+30, X(h+.5))), Y(t)-26, f"{round(t)}°", TXT, 42, a="ms")
        h, t, _ = next(v for v in hours if v[1] == lo)
        s.t(min(R-60, max(L+30, X(h+.5))), Y(t)-26, f"{round(t)}°", TXT, 42, SOFT, "ms")
    else:
        s.t(L, 720, "Hourly forecast unavailable.", ITA, 46, SOFT)
    rule(s, L, bot, R)
    for h in range(0, 25):
        s.d.rectangle((min(R-1, X(h)), bot, min(R-1, X(h))+1, bot+(16 if h % 6 == 0 else 8)), fill=0)
    for h, name, a in ((0, "Midnight", "l"), (6, "6 am", "m"), (12, "Noon", "m"), (18, "6 pm", "m"), (24, "Midnight", "r")):
        label(s, X(h), bot+50, name, 22, SOFT, a)
    # below: today, then seven columns
    y0, T = 996, 430
    label(s, L, y0, "Today", 28)
    rule(s, L, y0+22, L+T-40, w=3)
    y, rows = y0+78, today_rows(c)
    if not rows:
        s.t(L, y, nothing(c, "Nothing planned."), ITA, 42, SOFT)
    for n, (_, _, (_, when, name, bday)) in enumerate(rows):
        lines = wrap(s, name, TXT, 44, T-40-52*bday, 2)
        if y + 40 + 46*len(lines) > H-110 and n:
            s.t(L, y, f"and {len(rows)-n} more", ITA, 36, SOFT); break
        s.t(L, y, when, TXT, 34, SOFT); y += 44
        if bday: cake(s, L, y, 42)
        for ln in lines:
            s.t(L+52*bday, y, ln, TXT, 44, maxw=T-40-52*bday); y += 46
        y += 20
    cw, d0 = (R - L - T + 22)/7, now.date()
    for i in range(7):
        day, x = d0 + timedelta(days=i+1), L + T + i*cw
        cwid = cw - 22
        label(s, x, y0, day.strftime("%a"), 26); s.t(x+cwid, y0, str(day.day), TXT, 34, a="rs")
        rule(s, x, y0+22, x+cwid)
        y, evs = y0+72, sorted(c["days"].get(day, []))
        for n, (_, when, name, bday) in enumerate(evs):
            lines = wrap(s, name, TXT, 32, cwid, 3)
            if y + 32 + 36*len(lines) + (30 if n < len(evs)-1 else 0) > H-60:
                s.t(x, y, f"and {len(evs)-n} more", ITA, 30, SOFT); break
            if bday:
                cake(s, round(x), y, 32); s.t(x+40, y, "Birthday", TXT, 28, SOFT, maxw=cwid-40)
            else:
                s.t(x, y, when, TXT, 28, SOFT, maxw=cwid)
            y += 36
            for ln in lines:
                s.t(x, y, ln, TXT, 32, maxw=cwid); y += 36
            y += 18
    if c["notes"]:
        s.t(L, H-34, " · ".join(c["notes"]), ITA, 30, SOFT)
    return s.im


# ---------- 3. Vignette ----------
def vignette(c):
    s, now, w = Screen(bg=255), c["now"], facts(c)
    L, R, cx = 80, W-80, W//2
    ow, oh, oy = 560, 740, 70
    pic, k = engraving(w["icon"], ow, oh, 1.7), 3
    mask = Image.new("L", (ow*k, oh*k), 0); ImageDraw.Draw(mask).ellipse((0, 0, ow*k-1, oh*k-1), fill=255)
    s.im.paste(pic, (cx-ow//2, oy), mask.resize((ow, oh), Image.LANCZOS))
    ring = Image.new("L", ((ow+48)*k, (oh+48)*k), 0); q = ImageDraw.Draw(ring)
    q.ellipse((22*k, 22*k, (ow+26)*k, (oh+26)*k), outline=255, width=4*k); q.ellipse((3*k, 3*k, (ow+45)*k, (oh+45)*k), outline=255, width=2*k)
    s.im.paste(0, (cx-ow//2-24, oy-24), ring.resize((ow+48, oh+48), Image.LANCZOS))
    degrees(s, cx+12, 1080, w["hi"], 290, a="m", unit=True)
    label(s, cx, 1146, f"Low {w['lo']}°C   ·   {w['uv']}" if c["weather"] else "", 27, 60, "m")
    text = sentence(c)
    s.t(cx, 1222, text, TXT, fit(s, text, TXT, 50, 700), a="ms")
    if len(w["uv"].split()) > 2:
        s.t(cx, 1278, w["uv_tip"] + ".", ITA, 42, SOFT, "ms")
    # left: the date and today
    rr = cx - ow//2 - 80
    name = now.strftime("%A")
    s.t(L-4, 190, name, BIG, fit(s, name, BIG, 150, rr-L+30))
    label(s, L, 250, f"{now.day} " + now.strftime("%B"), 28, SOFT)
    label(s, L, 372, "Today", 28); rule(s, L, 396, rr)
    y, rows = 460, today_rows(c)
    if not rows:
        s.t(L, y, nothing(c, "Nothing planned."), ITA, 44, SOFT)
    for n, (_, _, (_, when, name, bday)) in enumerate(rows):
        lines = wrap(s, name, TXT, 46, rr-L-54*bday, 2)
        if y + 40 + 50*len(lines) > H-120 and n:
            s.t(L, y, f"and {len(rows)-n} more", ITA, 38, SOFT); break
        s.t(L, y, when, TXT, 35, SOFT); y += 48
        if bday: cake(s, L, y, 44)
        for ln in lines:
            s.t(L+54*bday, y, ln, TXT, 46, maxw=rr-L-54*bday); y += 50
        y += 28
    # right: the week
    x = cx + ow//2 + 80
    label(s, x, 104, "The week", 28); rule(s, x, 128, R)
    y, rows, lim = 192, week_rows(c), H-110
    if not rows:
        s.t(x, y, nothing(c, "Nothing planned."), ITA, 44, SOFT)
    tight = len(rows) > 9
    z, st = (34, 42) if tight else (42, 52)
    sm = round(z*.86)
    for n, (day, first, (_, when, name, bday)) in enumerate(rows):
        if y + st*(2 if first else 1) > lim and n < len(rows):
            s.t(x, y, f"and {len(rows)-n} more", ITA, z, SOFT); break
        when = "" if when == "All day" else when
        room = R - x
        if first:                                 # day and time above, name below
            if n:
                rule(s, x, y - round(st*.72), R, 165); y += round(st*.28)
            s.t(x, y, day.strftime("%a ") + str(day.day), TXT, sm, SOFT)
            s.t(R, y, when, TXT, sm, SOFT, "rs"); y += round(st*.94)
        elif when:                                # later events share one line with their time
            s.t(R, y, when, TXT, sm, SOFT, "rs"); room -= s.font(TXT, sm).getlength(when) + 16
        tx = x + (round(z*1.35) if bday else 0)
        if bday:
            cake(s, x, y, z)
        s.t(tx, y, name, TXT, z, maxw=x+room-tx); y += round(st*(1 if tight else 1.12))
    label(s, R, H-50, "Drawn " + drawn_at(c), 21, 110, "r")
    if c["notes"]:
        s.t(L, H-50, " · ".join(c["notes"]), ITA, 30, SOFT)
    return s.im


QUIET = dict(almanac=almanac, meridian=meridian, vignette=vignette)
