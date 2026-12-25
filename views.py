"""The other looks. Each view takes today's facts and returns a finished 1872 x 1404 picture."""
import datetime as dt, math
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw
import render as r
from render import W, H, Screen, clock, updated

N6, N7, FR = "Nunito_600SemiBold", "Nunito_700Bold", "Fraunces_600SemiBold"
L5, L7, PF, UF = "Literata_500Medium", "Literata_700Bold", "Playfair_900Black", "Unifraktur_700Bold"
C6, C7, UB = "Caveat_600SemiBold", "Caveat_700Bold", "Unbounded_800ExtraBold"


# ---------- shared pieces ----------
def facts(c):
    """Weather words that are safe to print even when the forecast is missing."""
    w = c["weather"]
    return w or dict(hi="–", lo="–", icon="cloud", head="Weather", text="Unavailable today", uv="UV", uv_tip="Not available", pct=0)


def today_rows(c):
    d = c["now"].date()
    return [(d, True, e) for e in sorted(c["days"].get(d, []))]


def week_rows(c):
    d0 = c["now"].date()
    return [(d, i == 0, e) for d in sorted(k for k in c["days"] if k > d0) for i, e in enumerate(sorted(c["days"][d]))]


def nothing(c, words="Nothing planned"):
    return "Calendar unavailable" if any("calendar" in n for n in c["notes"]) else words


def wrap(s, text, font, size, width, lines):
    f, out, cur = s.font(font, size), [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if f.getlength(trial) <= width or not cur:
            cur = trial
        else:
            out.append(cur); cur = word
    out.append(cur)
    if len(out) > lines:
        out = out[:lines-1] + [" ".join(out[lines-1:])]
    return out


def agenda(s, x, y, right, limit, rows, fonts, size, step, gap, dayw, timew, empty,
           ink=0, grey=85, bg=255, between=None):
    """Event lines. Tightens up, then ends with '+3 more', rather than run off the edge."""
    fday, ftime, ftitle = fonts
    if not rows:
        s.t(x, y, empty, ftime, size, grey, maxw=right-x)
        return y + step
    breaks = sum(a for _, a, _ in rows) - 1 if dayw else 0
    for k in (1, .94, .88, .82):
        st, g = round(step*k), round(gap*(k-.7)/.3)
        if y + st*(len(rows)-1) + g*breaks <= limit:
            break
    for n, (day, first, (_, label, name, bday)) in enumerate(rows):
        if n and first and dayw:
            if between and g > 6:
                between(y - st + (st + g)//2 - size//3 + 2)
            y += g
        left = len(rows) - n
        if y > limit or (left > 1 and y + st > limit):
            s.t(x + dayw, min(y, limit), f"+{left} more", ftime, size, grey)
            return y + st
        if first and dayw:
            s.t(x, y, day.strftime("%a ") + str(day.day), fday, size, ink)
        s.t(x + dayw, y, label, ftime, size, grey, maxw=timew-8)
        tx = x + dayw + timew
        if bday:
            s.cake(tx, y, round(size*1.05), ink, bg)
            tx += round(size*1.4)
        s.t(tx, y, name, ftitle, size, ink, maxw=right-tx)
        y += st
    return y


def fit(s, text, font, size, width):
    """Largest size, up to the one asked for, at which the text fits."""
    while s.font(font, size).getlength(text) > width:
        size -= 2
    return size


def put_notes(s, c, x, y, font=N6, size=30, col=85):
    s.t(x, y, " · ".join(c["notes"]), font, size, col)


def smooth(w, h, draw, k=3, bg=0, mode="L"):
    im = Image.new(mode, (w*k, h*k), bg)
    draw(ImageDraw.Draw(im), k)
    return im.resize((w, h), Image.LANCZOS)


# ---------- 1. The Daily Page: a small-town newspaper ----------
def headline(c):
    w, rows = facts(c), today_rows(c)
    names = [e[2] for _, _, e in rows if e[3]]
    if names:
        return f"Happy Birthday, {names[0]}!"
    if c["weather"] and w["icon"] == "rain":
        return w["text"].split(" · ")[0].replace("this", "This") + ": Take a Jacket"
    if "High" in w["uv"] or "high" in w["uv"] or "Extreme" in w["uv"]:
        return "Strong Sun Today: Pack the Sunscreen"
    if not rows and "calendar" not in " ".join(c["notes"]):
        return "Nothing Planned; Town Rejoices"
    return {"sun": "Sunshine Expected All Day", "cloud": "Soft Grey Skies, Good for Tea"}.get(w["icon"], "A New Day Begins") if c["weather"] else "A New Day Begins"


def paper(c):
    s, now, w = Screen(bg=255), c["now"], facts(c)
    L, R, d = 80, W - 80, s.d
    s.t(L, 86, f"No. {now.timetuple().tm_yday}", L5, 34)
    s.t(R, 86, "Price: one cup of coffee", L5, 34, a="rs")
    s.t(W//2, 168, "The Daily Page", UF, 150, a="ms")
    d.rectangle((L, 206, R, 212), fill=0); d.rectangle((L, 218, R, 220), fill=0)
    s.t(L, 264, "Morning Edition", L5, 34)
    s.t(W//2, 264, now.strftime("%A, %B ") + f"{now.day}, {now.year}", L7, 36, a="ms")
    s.t(R, 264, updated(c), L5, 34, a="rs")
    d.rectangle((L, 286, R, 288), fill=0)
    head, z = headline(c), 104
    while s.font(PF, z).getlength(head) > R - L and z > 60:
        z -= 4
    s.t(W//2, 400, head, PF, z, a="ms", maxw=R-L)
    d.rectangle((L, 446, R, 448), fill=0)
    a, b, top, bot = 500, 1020, 480, H - 66          # column rules
    for x in (a, b):
        d.rectangle((x, top, x+1, bot), fill=0)
    # weather column
    cx = (L + a - 34)//2
    s.t(cx, 524, "The Weather", PF, 48, a="ms")
    s.icon(w["icon"], cx - 105, 548, 210)
    s.t(cx, 850, f"{w['hi']}°C", L7, 100, a="ms")
    s.t(cx, 906, f"Low {w['lo']}°C", L5, 44, 60, "ms")
    d.rectangle((cx-60, 938, cx+60, 940), fill=0)
    y = 1000
    for font, text in ((L7, w["head"]), (L5, w["text"])):
        s.t(cx, y, text, font, 38, a="ms", maxw=a-34-L); y += 52
    d.rectangle((cx-60, y-14, cx+60, y-12), fill=0); y += 48
    for font, text in ((L7, w["uv"]), (L5, w["uv_tip"])):
        s.t(cx, y, text, font, 38, a="ms", maxw=a-34-L); y += 52
    # today
    x, right = a + 36, b - 34
    s.t(x, 524, "Today", PF, 48)
    y = 594
    rows = today_rows(c)
    if not rows:
        for line in wrap(s, nothing(c, "Our reporters looked everywhere and found no plans at all. Residents are advised to enjoy it."), L5, 42, right-x, 9):
            s.t(x, y, line, L5, 42); y += 58
    for n, (_, _, (_, label, name, bday)) in enumerate(rows):
        lines = wrap(s, name, L7, 46, right - x - 64*bday, 2)
        if y + 56 + 54*len(lines) > bot and n < len(rows):
            s.t(x, y, f"+{len(rows)-n} more", L5, 38, 60); break
        s.t(x, y, label, L5, 36, 70); y += 54
        if bday:
            s.cake(x, y, 48)
        for i, line in enumerate(lines):
            s.t(x + 64*bday, y, line, L7, 46, maxw=right-x-64*bday); y += 54
        y += 34
    # week
    x = b + 36
    s.t(x, 524, "The Week Ahead", PF, 48)
    def hair(yy): d.rectangle((x, yy, R, yy), fill=120)
    agenda(s, x, 594, R, bot - 44*bool(c["notes"]), week_rows(c), (L7, L5, L7), 36, 66, 28, 146, 178, nothing(c), grey=70, between=hair)
    put_notes(s, c, x, bot, L5, 28)
    return s.im


# ---------- 2. Clothesline: the week hung out to dry ----------
def clothesline(c):
    now, w = c["now"], facts(c)
    s = Screen(bg={"sun": 246, "cloud": 230, "rain": 216}[w["icon"]])
    bg = s.im.getpixel((0, 0))
    # ground and posts
    ground = smooth(W, 260, lambda q, k: (q.ellipse((-300*k, 60*k, 1300*k, 700*k), fill=150), q.ellipse((700*k, 40*k, 2300*k, 700*k), fill=120)), bg=bg)
    s.im.paste(ground, (0, H-260))
    rope0, sag = 640, 58
    def rope(x): return rope0 + sag*(1 - ((x - W/2)/(W/2 - 40))**2)
    for x in (40, W-40):
        s.d.rectangle((x-9, rope0-60, x+9, H-120), fill=60); s.d.rectangle((x-34, rope0-40, x+34, rope0-26), fill=60)
    s.im.paste(0, (0, 0), smooth(W, H, lambda q, k: q.line([(x*k, rope(x)*k) for x in range(40, W-39, 8)], fill=255, width=4*k, joint="curve"), 2))
    # today, up in the sky
    s.t(90, 190, now.strftime("%A"), FR, fit(s, now.strftime("%A"), FR, 140, 640)); s.t(94, 276, now.strftime("%B ") + str(now.day), FR, 64, 60)
    s.icon(w["icon"], 84, 330, 170, bg)
    s.t(280, 440, f"{w['hi']}°C", FR, 92); s.t(284, 500, f"low {w['lo']}°C", N6, 42, 70)
    x = 800
    s.t(x, 130, "Today", FR, 58)
    agenda(s, x, 204, 1350, 520, today_rows(c), (FR, N6, N7), 42, 62, 0, 0, 220, nothing(c, "Nothing planned"), grey=70, bg=bg)
    for i, (art, a, b) in enumerate(((r.umbrella if w["icon"] == "rain" else r.pine, w["head"], w["text"]), (r.small_sun, w["uv"], w["uv_tip"]))):
        yy = 80 + 190*i
        s.art(1390, yy, 100, 100, art, bg)
        s.t(1508, yy+44, a, FR, 39, maxw=W-1508-30); s.t(1508, yy+90, b, N6, 31, 70, maxw=W-1508-30)
    # seven notes on the line
    k, cw, ch, d0 = 2, 230, 540, now.date()
    for i in range(7):
        day = d0 + dt.timedelta(days=i+1)
        n = Screen(cw*k, ch*k, 255)
        n.t(22*k, 94*k, day.strftime("%a"), FR, 46*k); n.t((cw-22)*k, 94*k, str(day.day), FR, 46*k, 90, "rs")
        for xx in range(22*k, (cw-22)*k, 11*k):
            n.d.ellipse((xx, 114*k, xx+2*k, 116*k), fill=120)
        y, evs = 158, sorted(c["days"].get(day, []))
        for j, (_, label, name, bday) in enumerate(evs):
            lines = wrap(n, name, N7, 31*k, (cw-40)*k, 3)
            if y + 36 + 36*len(lines) + (34 if j < len(evs)-1 else 0) > ch - 14:
                n.t(22*k, y*k, f"+{len(evs)-j} more", N6, 28*k, 90); break
            if bday:
                n.cake(22*k, y*k, 32*k); n.t(62*k, y*k, label, N6, 27*k, 85)
            else:
                n.t(22*k, y*k, label, N6, 27*k, 85)
            y += 36
            for line in lines:
                n.t(22*k, y*k, line, N7, 31*k, maxw=(cw-40)*k); y += 36
            y += 22
        if not evs:
            n.t(cw*k//2, 310*k, nothing(c, "free") if not c["notes"] else "–", FR, 40*k, 165, "ms")
        mask = Image.new("L", n.im.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw*k-1, ch*k-1), 12*k, fill=255)
        ang, cx = (-1.6, 1.2, -.7, 1.8, -1.3, .8, -1.9)[i], 90 + 121 + i*(W-180-242)/6
        im = n.im.rotate(ang, Image.BICUBIC, expand=True, fillcolor=255); mask = mask.rotate(ang, Image.BICUBIC, expand=True)
        size = (im.width//k, im.height//k)
        im, mask = im.resize(size, Image.LANCZOS), mask.resize(size, Image.LANCZOS)
        px, py = round(cx - size[0]/2), round(rope(cx) - 10)
        s.im.paste(95, (px+7, py+9), mask.point(lambda v: v*2//5)); s.im.paste(im, (px, py), mask)
        for dx in (-62, 62):
            yy = rope(cx+dx)
            s.d.rounded_rectangle((cx+dx-9, yy-28, cx+dx+9, yy+24), 5, fill=205, outline=40, width=3); s.d.line((cx+dx-8, yy-2, cx+dx+8, yy-2), fill=40, width=3)
    s.t(W-70, H-32, updated(c), N6, 29, 255, "rs"); put_notes(s, c, 70, H-32, N6, 29, 255)
    return s.im


# ---------- 3. Window seat: the forecast is the view ----------
def cat(q, k, ink=35, face=230):
    def el(a, b, c, d, f): q.ellipse((a*k, b*k, c*k, d*k), fill=f)
    q.pieslice((40*k, 60*k, 300*k, 290*k), 180, 360, fill=ink)
    el(2, 74, 130, 180, ink)
    q.polygon([(14*k, 108*k), (22*k, 44*k), (62*k, 80*k)], fill=ink); q.polygon([(72*k, 80*k), (112*k, 44*k), (120*k, 108*k)], fill=ink)
    for x in (32, 78):
        q.arc((x*k, 112*k, (x+24)*k, 132*k), 20, 160, fill=face, width=3*k)
    q.polygon([(61*k, 138*k), (73*k, 138*k), (67*k, 145*k)], fill=face)
    q.line((285*k, 168*k, 330*k, 168*k), fill=ink, width=20*k); el(320, 158, 340, 178, ink)
    q.rectangle((0, 176*k, 400*k, 400*k), fill=0)


def window(c):
    s, now, w = Screen(bg=236), c["now"], facts(c)
    x0, y0, ww, wh, sill = 110, 90, 860, 1010, 1130
    s.d.rectangle((x0-34, y0-34, x0+ww+34, y0+wh+34), fill=255, outline=60, width=5)
    s.im.paste(r.scenery(w["icon"], 430, 505, 4, (ww, wh)), (x0, y0))
    d = s.d
    d.rectangle((x0, y0, x0+ww, y0+wh), outline=60, width=5)
    for box in ((x0+ww//2-13, y0, x0+ww//2+13, y0+wh), (x0, y0+wh*2//5-13, x0+ww, y0+wh*2//5+13)):
        d.rectangle(box, fill=255, outline=60, width=4)
    d.rectangle((x0+ww//2-9, y0+wh*2//5-20, x0+ww//2+9, y0+wh*2//5+20), fill=255)
    # curtains, tied back
    def drape(q, k):
        pts = [(0, 0), (250, 0), (236, 260), (170, 480), (70, 610), (84, 760), (110, 1090), (0, 1090)]
        q.polygon([(a*k, b*k) for a, b in pts], fill=255)
    m = smooth(250, 1090, drape, 3)
    def folds(q, k):
        for i in range(5):
            f = i/4.6
            q.line([((f*230)*k, 0), ((f*215)*k, 260*k), ((f*150)*k, 480*k), ((f*60)*k, 610*k), ((f*74)*k, 760*k), ((f*100)*k, 1090*k)], fill=150, width=5*k, joint="curve")
        q.rounded_rectangle((-20*k, 592*k, 84*k, 632*k), 14*k, fill=80)
    body = smooth(250, 1090, folds, 3, bg=212)
    s.im.paste(body, (x0-66, y0-30), m)
    s.im.paste(body.transpose(Image.FLIP_LEFT_RIGHT), (x0+ww+66-250, y0-30), m.transpose(Image.FLIP_LEFT_RIGHT))
    d.rounded_rectangle((x0-90, y0-52, x0+ww+90, y0-32), 10, fill=60)
    d.rectangle((x0-70, sill, x0+ww+70, sill+46), fill=255, outline=60, width=5)
    d.rectangle((x0-44, sill+46, x0+ww+44, sill+60), fill=190)
    # on the sill
    sprite = smooth(400, 180, cat, 3, bg=35)
    alpha = smooth(400, 180, lambda q, k: cat(q, k, 255, 255), 3)
    s.im.paste(sprite, (x0+140, sill-174), alpha)
    pot = lambda q, k: (q.polygon([(30*k, 130*k), (130*k, 130*k), (116*k, 220*k), (44*k, 220*k)], fill=255), q.rectangle((22*k, 112*k, 138*k, 138*k), fill=255),
                        [q.ellipse(((80+a-20)*k, (b-34)*k, (80+a+20)*k, (b+34)*k), fill=255) for a, b in ((-42, 70), (0, 44), (42, 70), (-22, 90), (22, 90))])
    pm = smooth(160, 220, pot, 3)
    s.im.paste(70, (x0+640, sill-218), pm); d.rectangle((x0+662, sill-106, x0+778, sill-80), fill=110)
    s.t(x0-60, H-60, f"{w['head']}. {w['text']}.".replace("Take a jacket. ", "Take a jacket: ").replace(": Rain", ": rain").replace("Weather. Un", "Weather un"), FR, 46, maxw=ww+130)
    s.t(x0-60, H-60-66, f"{w['hi']}°C, low {w['lo']}°C", FR, 46, 70); s.t(x0+ww+60, H-60-66, f"{w['uv']}", FR, 46, 70, "rs")
    # the wall
    x, R = 1096, W - 70
    s.t(x-4, 176, now.strftime("%A"), FR, 118); s.t(x, 252, now.strftime("%B ") + str(now.day), FR, 60, 70)
    d.rounded_rectangle((x-34, 296, R+24, H-60), 28, fill=255)
    s.t(x, 372, "Today", FR, 50)
    rows = today_rows(c)
    y = agenda(s, x, 436, R, 436+56*3+8, rows, (FR, N6, N7), 38, 56, 0, 0, 196, nothing(c), grey=80)
    y = max(y, 540) + 6
    for xx in range(x, R, 14):
        d.ellipse((xx, y-14, xx+3, y-11), fill=130)
    s.t(x, y+54, "The week ahead", FR, 50)
    bot = H - 128 - 36*bool(c["notes"])
    agenda(s, x, y+118, R, bot, week_rows(c), (FR, N6, N7), 35, 54, 20, 142, 182, nothing(c), grey=80)
    put_notes(s, c, x, H-116, N6, 26); s.t(R, H-80, updated(c), N6, 26, 100, "rs")
    return s.im


# ---------- 4. Journal: an open notebook ----------
def journal(c):
    s, now, w = Screen(bg=205), c["now"], facts(c)
    d, mid = s.d, W//2
    d.rounded_rectangle((44, 44, W-30, H-30), 30, fill=150)
    d.rounded_rectangle((34, 34, W-40, H-40), 30, fill=255)
    LINE, y0 = 72, 262
    rows_w = week_rows(c)
    tight = len(rows_w) > 13
    st, z = (54, 48) if tight else (LINE, 54)
    for y in range(y0, H-60, LINE):
        d.line((70, y+12, mid-60, y+12), fill=212, width=2)
    for y in range(y0 + LINE - st, H-60, st):
        d.line((mid+60, y+12, W-76, y+12), fill=212, width=2)
    for i in range(14):                                        # shadow in the fold
        d.line((mid-14+i*2, 34, mid-14+i*2, H-41), fill=255 - 4*(14-abs(i-7)*2), width=2)
    for y in range(90, H-80, 76):                              # rings
        d.ellipse((mid-34, y, mid-18, y+16), fill=70); d.ellipse((mid+18, y, mid+34, y+16), fill=70)
        d.arc((mid-28, y-20, mid+28, y+26), 180, 360, fill=70, width=7)
    def squiggle(x, y, width, col=0, amp=5):
        pts = [(x+i, y + amp*math.sin(i/17) + 2*math.sin(i/41)) for i in range(0, int(width), 4)]
        d.line(pts, fill=col, width=5, joint="curve")
    x, R = 100, mid - 74
    name = now.strftime("%A,")
    big = fit(s, name, C7, 150, R - x - 220)
    s.t(x, 172, name, C7, big); squiggle(x, 204, s.font(C7, big).getlength(name)-20)
    s.t(x, y0+LINE-12, now.strftime("%B ") + str(now.day), C7, 78, 70)
    s.icon(w["icon"], R-190, 54, 190)
    y = y0 + LINE*2
    s.t(x, y, f"{w['hi']}°C today, down to {w['lo']}°C", C6, 64); y += LINE
    if w["icon"] == "rain":
        s.t(x, y, w["head"] + "!", C7, 68); ln = s.font(C7, 68).getlength(w["head"] + "!"); squiggle(x, y+14, ln, 0, 3)
        s.t(x+ln+24, y, "(" + w["text"][0].lower() + w["text"][1:].split(" · ")[0] + ")", C6, 56, 70, maxw=R-x-ln-24)
    else:
        s.t(x, y, w["head"] + ", " + w["text"][0].lower() + w["text"][1:], C6, 64, maxw=R-x)
    y += LINE
    s.t(x, y, w["uv"] + ": " + w["uv_tip"][0].lower() + w["uv_tip"][1:], C6, 64, maxw=R-x); y += LINE*2
    s.t(x, y, "To do today", C7, 82); squiggle(x, y+18, 300, 0, 3); y += LINE
    rows, last = today_rows(c), H - 110
    if not rows:
        s.t(x, y, nothing(c, "nothing! put the kettle on"), C6, 64, 60)
        at = (R-190, H-290, R, H-100)
        under = s.im.crop(at)
        s.art(R-190, H-290, 190, 100, r.mug); s.im.paste(ImageChops.darker(s.im.crop(at), under), at)
    for n, (_, _, (_, label, title, bday)) in enumerate(rows):
        if y + LINE > last and n < len(rows)-1:
            s.t(x+70, y, f"and {len(rows)-n} more...", C6, 60, 70); break
        if bday:
            s.cake(x, y+4, 54)
        else:
            d.line([(x+2, y-38), (x+42, y-41), (x+44, y+1), (x+1, y+3), (x+2, y-39)], fill=0, width=5, joint="curve")
        extra = "'s birthday!" if bday else "" if label == "All day" else ", " + label[0].lower() + label[1:]
        room = R - x - 70 - s.font(C6, 56).getlength(extra)
        s.t(x+70, y, title, C7, 64, maxw=room)
        used = min(room, s.font(C7, 64).getlength(title))
        s.t(x+70+used, y, extra, C7 if bday else C6, 64 if bday else 56, 0 if bday else 80, maxw=R-x-70-used)
        y += LINE
    # right-hand page
    x, R = mid + 84, W - 90
    s.t(x, 172, "This week", C7, 120); squiggle(x, 200, 380)
    rows, y = rows_w, y0 + LINE
    if not rows:
        s.t(x, y, nothing(c, "all clear, make some plans?"), C6, 64, 60)
    for n, (day, first, (_, label, title, bday)) in enumerate(rows):
        if y + st > last and n < len(rows)-1:
            s.t(x+178, y, f"and {len(rows)-n} more...", C6, z, 70); break
        if first:
            s.t(x, y, day.strftime("%a ") + str(day.day), C7, z+4)
        s.t(x+178, y, label if not bday else "birthday", C6, z-7, 80, maxw=180)
        tx = x + 362
        if bday:
            s.cake(tx, y+2, z-6); tx += z+8
        s.t(tx, y, title + ("!" if bday else ""), C7, z, maxw=R-tx); y += st
    s.t(R, H-62, updated(c).lower(), C6, 38, 110, "rs"); put_notes(s, c, x, H-62, C6, 38, 110)
    return s.im


# ---------- 5. Poster: big shapes, big number ----------
def poster(c):
    s, now, w = Screen(bg=255), c["now"], facts(c)
    PW = 880
    kind = w["icon"]
    def shapes(q, k):
        q.rectangle((0, 0, PW*k, H*k), fill=0)
        if kind == "sun":
            q.ellipse((330*k, -190*k, 1110*k, 590*k), fill=110)
            for i in range(1, 4):
                g = 390 + 62*i
                q.ellipse(((720-g)*k, (200-g)*k, (720+g)*k, (200+g)*k), outline=70, width=14*k)
        elif kind == "cloud":
            for a, b, z, f in ((520, 330, 250, 60), (760, 260, 330, 85), (300, 400, 170, 105)):
                q.pieslice(((a-z)*k, (b-z)*k, (a+z)*k, (b+z)*k), 180, 360, fill=f)
        else:
            q.pieslice((380*k, -70*k, 1020*k, 570*k), 180, 360, fill=100)
            for i in range(9):
                a = 410 + i*62
                q.line((a*k, 290*k, (a-150-20*(i % 3))*k, (560+44*(i % 3))*k), fill=100, width=14*k)
    s.im.paste(smooth(PW, H, shapes, 2), (0, 0))
    z = 560
    while s.font(UB, z).getlength(str(now.day)) > PW - 110:
        z -= 10
    s.t(64, 150, now.strftime("%A"), UB, 74, 255)
    s.t(48, 1010, str(now.day), UB, z, 255)
    s.t(64, 1130, now.strftime("%B"), UB, 74, 255)
    s.t(64, 1300, f"{w['hi']}°", UB, 104, 255); a = 64 + s.font(UB, 104).getlength(f"{w['hi']}°") + 40
    s.t(a, 1300, f"{w['lo']}°C", UB, 60, 170)
    s.t(PW-50, 1246, w["head"], N7, 46, 255, "rs"); s.t(PW-50, 1300, w["text"], N6, 36, 200, "rs")
    x, R = PW + 80, W - 80
    s.t(x, 140, "Today", UB, 60)
    s.d.rectangle((x, 172, R, 182), fill=0)
    y = agenda(s, x, 252, R, 252+66*4, today_rows(c), (N7, N6, N7), 46, 66, 0, 0, 232, nothing(c), grey=80)
    y = max(y, 400) + 50
    s.t(x, y, "Next", UB, 60)
    s.d.rectangle((x, y+32, R, y+42), fill=0)
    agenda(s, x, y+106, R, H-140-36*bool(c["notes"]), week_rows(c), (N7, N6, N7), 40, 62, 24, 160, 206, nothing(c), grey=80)
    put_notes(s, c, x, H-116)
    s.d.rectangle((x, H-100, R, H-97), fill=0)
    s.t(x, H-54, f"{w['uv']} · {w['uv_tip']}", N7, 32); s.t(R, H-54, updated(c), N6, 28, 90, "rs")
    return s.im


VIEWS = dict(paper=paper, clothesline=clothesline, window=window, journal=journal, poster=poster)


from quiet import QUIET  # noqa: E402  (needs the pieces above)


def chosen():
    lines = (Path(__file__).parent / "view.txt").read_text().splitlines()
    name = next((x.strip().lower() for x in lines if x.strip() and not x.startswith("#")), "cards")
    if name not in ("cards", "surprise", *VIEWS, *QUIET):
        raise SystemExit(f"view.txt: there is no view called '{name}'. Choose: {', '.join([*QUIET, 'surprise', 'cards', *VIEWS])}")
    return name
