"""Draws the daily reMarkable screen and encrypts it.

Public repos have public logs, so nothing here may print event names or links.
"""
import datetime as dt, hashlib, io, math, os, re, subprocess, sys, unicodedata
from pathlib import Path
from zoneinfo import ZoneInfo
import icalendar, recurring_ical_events, requests
from PIL import Image, ImageDraw, ImageFont

TZ = ZoneInfo(os.environ.get("TIMEZONE") or "America/Los_Angeles")
DAYS_AHEAD = 3   # today and the next two, so a late or skipped GitHub run does no harm
JACKET_AT = 40   # % chance of rain that triggers "Take a jacket"
BUTTONS = "right"  # which side the tablet's buttons are on when it stands sideways
W, H, GRAY, EDGE, GUTTER, PAD, COLS, ROWS = 1872, 1404, 85, 48, 24, 38, 6, 6
FONTS = Path(__file__).parent / "fonts"
R, S, B = "Nunito_600SemiBold", "Nunito_700Bold", "Fraunces_600SemiBold"
RADIUS = 40
PAGE, SOFT = 222, 226   # background behind the cards, and the fill inside icons


def fetch(url, **kw):
    r = requests.get(re.sub(r"^webcals?://", "https://", url.strip()), timeout=30, **kw)
    r.raise_for_status()
    return r


def clock(t):
    return t.strftime("%I:%M %p").lstrip("0")


# ---------- weather ----------
def get_weather(latlon):
    lat, lon = latlon.split(",")
    return fetch("https://api.open-meteo.com/v1/forecast", params={
        "latitude": lat.strip(), "longitude": lon.strip(), "timezone": str(TZ), "forecast_days": DAYS_AHEAD,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max",
        "hourly": "precipitation_probability,temperature_2m"}).json()


def summarize(j, now):
    """now: the day to describe, and the hour from which rain still matters."""
    day = now.date().isoformat()
    i = j["daily"]["time"].index(day)
    d = {k: v[i] for k, v in j["daily"].items()}
    # only hours still ahead matter to someone reading this in the morning
    hours = [(int(t[11:13]), p or 0) for t, p in
             zip(j["hourly"]["time"], j["hourly"]["precipitation_probability"]) if t[:10] == day and int(t[11:13]) >= max(6, now.hour)]
    pct = round(max((p for _, p in hours), default=d["precipitation_probability_max"] or 0))
    uv = math.floor((d["uv_index_max"] or 0) + 0.5)
    level = "Extreme" if uv >= 11 else "Very high" if uv >= 8 else "High" if uv >= 6 else ""
    w = dict(hi=round(d["temperature_2m_max"]), lo=round(d["temperature_2m_min"]), pct=pct,
             uv=f"UV {uv} {level}".strip(), uv_tip="Wear sunscreen" if level else "Moderate sun" if uv >= 3 else "Gentle sun today")
    temps = j["hourly"].get("temperature_2m") or []
    w["hours"] = [(int(t[11:13]), temp, p or 0) for t, temp, p in
                  zip(j["hourly"]["time"], temps, j["hourly"]["precipitation_probability"]) if t[:10] == day and temp is not None]
    if d["uv_index_max"] is None:
        w |= dict(uv="UV", uv_tip="Not available")
    if pct >= JACKET_AT:
        first = next((h for h, p in hours if p >= JACKET_AT), 6)
        when = "this morning" if first <= 8 else "after noon" if first == 12 else "after " + dt.time(first).strftime("%I %p").lstrip("0")
        return w | dict(icon="rain", head="Take a jacket", text=f"Rain {when} · {pct}%")
    sunny = d["weather_code"] in (0, 1)
    return w | dict(icon="sun" if sunny else "cloud", head="Sunny" if sunny else "Cloudy",
                    text="Small chance of rain" if pct >= 20 else "No rain expected")


# ---------- calendars ----------
def clean(s):
    s = "".join(c for c in str(s) if unicodedata.category(c) not in ("So", "Cs", "Co", "Cn", "Cc")
                and c not in "\ufe0f\u200d")
    return re.sub(r"\s+", " ", s).strip() or "Busy"


def local(v):
    if isinstance(v, dt.datetime):
        return v.replace(tzinfo=TZ) if v.tzinfo is None else v.astimezone(TZ)
    return v


def events(raw, today, now, birthday=False):
    """{date: [(sort, label, title, is_birthday)]} for today and the next 7 days."""
    cal = icalendar.Calendar.from_ical(raw)
    owner = str(cal.get("X-WR-CALNAME", "")).lower()
    first = dt.datetime.combine(today, dt.time(), TZ)
    out = {}
    for e in recurring_ical_events.of(cal).between(first, first + dt.timedelta(days=8)):
        if str(e.get("STATUS", "")).upper() == "CANCELLED":
            continue
        att = e.get("ATTENDEE", [])
        if any(owner and owner == re.sub("(?i)^mailto:", "", str(a)).lower() and
               str(a.params.get("PARTSTAT", "")).upper() == "DECLINED"
               for a in (att if isinstance(att, list) else [att])):
            continue
        a, title = local(e["DTSTART"].dt), clean(e.get("SUMMARY", "Busy"))
        b = local(e["DTEND"].dt) if "DTEND" in e else a
        timed = isinstance(a, dt.datetime)
        start = a.date() if timed else a
        end = b.date() if timed else max(a, b - dt.timedelta(days=1))
        if timed and b > a and b.time() == dt.time():
            end = max(start, end - dt.timedelta(days=1))
        day = max(start, today)
        if end < today or day > today + dt.timedelta(days=7) or (birthday and start < today):
            continue
        if birthday:
            title = re.sub(r"(?i)(['’]s)?\s+(\d+(st|nd|rd|th)\s+)?(birthday|bday|b-day)$", "", title)
            item = (0, "Birthday", title, True)
        elif end > day:
            item = (1, end.strftime("To %a ") + str(end.day), title, False)
        elif not timed or start < today:
            item = (1, "All day" if not timed else "Until " + clock(b), title, False)
        else:
            item = (2 + a.hour * 60 + a.minute, clock(a), title, False)
        out.setdefault(day, []).append(item)
    return out


# ---------- drawing ----------
class Screen:
    def __init__(self, w=W, h=H, bg=PAGE):
        self.im = Image.new("L", (w, h), bg)
        self.d = ImageDraw.Draw(self.im)
        self.cache = {}

    def font(self, n, z):
        return self.cache.setdefault((n, z), ImageFont.truetype(str(FONTS / f"{n}.ttf"), z))

    def t(self, x, y, s, n, z, c=0, a="ls", maxw=None):
        f = self.font(n, z)
        if maxw and f.getlength(s) > maxw:
            while s and f.getlength(s + "…") > maxw:
                s = s[:-1]
            s = s.rstrip() + "…"
        self.d.text((x, y), s, font=f, fill=c, anchor=a)

    def art(self, x, y, z, units, draw, bg=255):
        k = 6
        c = Image.new("L", (z * k, z * k), bg)
        draw(ImageDraw.Draw(c), z * k / units)
        self.im.paste(c.resize((z, z), Image.LANCZOS), (x, y))

    def cake(self, x, y, z=44, f=0, bg=255):
        def draw(q, u):
            def r(a, b, e, g, rad=0, f=f):
                q.rounded_rectangle((a*u, b*u, e*u, g*u), rad*u, fill=f)
            for cx in (12, 22, 32):
                q.ellipse(((cx-2.4)*u, u, (cx+2.4)*u, 8*u), fill=f)
                r(cx-1.5, 9.5, cx+1.5, 18)
            r(4, 18, 40, 40, 4); r(4, 27, 40, 30, 0, bg); r(0, 40, 44, 43.5, 1.5)
        self.art(x, y - round(z*.89), z, 44, draw, bg)

    def icon(self, kind, x, y, z=190, bg=255):
        def draw(q, u):
            def el(cx, cy, r, f=0):
                q.ellipse(((cx-r)*u, (cy-r)*u, (cx+r)*u, (cy+r)*u), fill=f)
            def ln(a, b, c, e, w=5):
                q.line((a*u, b*u, c*u, e*u), fill=0, width=int(w*u)); el(a, b, w/2); el(c, e, w/2)
            if kind == "sun":
                el(50, 50, 22); el(50, 50, 17, SOFT)
                for i in range(8):
                    c, s = math.cos(i*math.pi/4), math.sin(i*math.pi/4)
                    ln(50+31*c, 50+31*s, 50+42*c, 50+42*s)
                return
            o = -12 if kind == "rain" else 0
            for e, f in ((0, 0), (5, SOFT)):
                for cx, cy, r in ((28, 60, 20), (50, 46, 26), (74, 60, 20)):
                    el(cx, cy+o, r-e, f)
                q.rectangle((28*u, (55+o)*u, 74*u, (80-e+o)*u), fill=f)
            if kind == "rain":
                for cx in (30, 51, 72):
                    ln(cx, 78, cx-6, 92)
        self.art(x, y, z, 100, draw, bg)


# Little pictures, drawn on a 100 x 100 grid
def umbrella(q, u):
    q.pieslice((8*u, 14*u, 92*u, 98*u), 180, 360, fill=0)
    q.pieslice((13*u, 19*u, 87*u, 93*u), 180, 360, fill=SOFT)
    for a, b in ((8, 36), (36, 64), (64, 92)):
        q.pieslice((a*u, 48*u, b*u, 64*u), 180, 360, fill=255)
        q.arc((a*u, 48*u, b*u, 64*u), 180, 360, fill=0, width=int(5*u))
    q.rounded_rectangle((47.5*u, 8*u, 52.5*u, 84*u), 2*u, fill=0)
    q.arc((33*u, 74*u, 52.5*u, 94*u), 0, 180, fill=0, width=int(5*u))


def mug(q, u):
    q.rounded_rectangle((62*u, 46*u, 88*u, 76*u), 12*u, outline=0, width=int(5*u))
    q.rounded_rectangle((16*u, 38*u, 70*u, 88*u), 13*u, fill=0)
    q.rounded_rectangle((21*u, 43*u, 65*u, 83*u), 9*u, fill=SOFT)
    q.rectangle((16*u, 38*u, 70*u, 44*u), fill=0)
    for x in (32, 52):
        pts = [((x + 4*math.sin(i/3.2))*u, (28 - i)*u) for i in range(22)]
        q.line(pts, fill=90, width=int(4*u), joint="curve")


def pine(q, u):
    q.rectangle((46*u, 76*u, 54*u, 92*u), fill=0)
    for hw, top, low in ((18, 8, 36), (25, 24, 57), (32, 43, 79)):
        q.polygon([((50-hw)*u, low*u), (50*u, top*u), ((50+hw)*u, low*u)], fill=0)
        q.polygon([((50-hw+9)*u, (low-5)*u), (50*u, (top+9)*u), ((50+hw-9)*u, (low-5)*u)], fill=SOFT)


def small_sun(q, u):
    q.ellipse((28*u, 28*u, 72*u, 72*u), fill=0); q.ellipse((33*u, 33*u, 67*u, 67*u), fill=SOFT)
    for i in range(8):
        c, n = math.cos(i*math.pi/4), math.sin(i*math.pi/4)
        q.line(((50+31*c)*u, (50+31*n)*u, (50+42*c)*u, (50+42*n)*u), fill=0, width=int(5*u))


def scenery(kind, w, h, k=3, out=None):
    """Hills and pines under today's sky."""
    im = Image.new("L", (w*k, h*k), {"sun": 240, "cloud": 204, "rain": 190}[kind])
    q = ImageDraw.Draw(im)
    def el(cx, cy, rx, ry, f):
        q.ellipse(((cx-rx)*k, (cy-ry)*k, (cx+rx)*k, (cy+ry)*k), fill=f)
    def poly(f, *pts):
        q.polygon([(x*k, y*k) for x, y in pts], fill=f)
    def cloud(x, y, z, f):
        el(x, y, 34*z, 20*z, f); el(x+34*z, y-14*z, 32*z, 28*z, f); el(x+70*z, y, 34*z, 20*z, f)
        q.rectangle((x*k, y*k, (x+70*z)*k, (y+20*z)*k), fill=f)
    if kind == "sun":
        el(w*.72, h-180, 92, 92, 228); el(w*.72, h-180, 62, 62, 255)
    else:
        cloud(w*.62, h-208, 1.15, 250 if kind == "cloud" else 160)
        cloud(w*.36, h-176, .7, 240 if kind == "cloud" else 175)
    el(w*.80, h+70, w*.55, 200, 172)                        # far hill
    el(w*.22, h+110, w*.62, 220, 140)                       # near hill
    if kind == "rain":
        for i in range(26):
            x, y = (i*83) % (w-20) + 10, h - 172 + (i*47) % 110
            q.line((x*k, y*k, (x-7)*k, (y+20)*k), fill=110, width=3*k)
    for tx, ty, z in ((w*.10, h-66, 1.0), (w*.19, h-74, .75), (w*.55, h-70, .85), (w*.63, h-60, 1.15), (w*.90, h-70, .95)):
        q.rectangle(((tx-3*z)*k, (ty-6)*k, (tx+3*z)*k, (ty+14*z)*k), fill=40)
        for i in range(3):
            hw, top = (26 - 6*i)*z, ty - (30 + 22*i)*z
            poly(60, (tx-hw, top+30*z), (tx, top-8*z), (tx+hw, top+30*z))
    el(w*.55, h+150, w*.95, 212, 60)                        # foreground
    return im.resize(out or (w, h), Image.LANCZOS)


# Each block draws itself inside the box (left, top, right, bottom) it is given.
def block_date(s, box, c):
    l, t, r, b = box
    now, (w, h) = c["now"], (r - l, b - t)
    if h > 380:
        s.d.rectangle(box, fill=PAGE)
        mask = Image.new("L", (w*3, h*3), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w*3-1, h*3-1), RADIUS*3, fill=255)
        kind = c["weather"]["icon"] if c["weather"] else "cloud"
        s.im.paste(scenery(kind, w, h), (l, t), mask.resize((w, h), Image.LANCZOS))
        s.t(r - PAD, b - 18, updated(c), R, 27, 235, "rs")
    s.t(l + PAD, t + 96, now.strftime("%A"), B, 82, maxw=w-2*PAD)
    s.t(l + PAD, t + 156, now.strftime("%B ") + str(now.day), B, 46, 50)


def block_weather(s, box, c):
    l, t, r, b = box
    w, mid = c["weather"], (t + b) // 2
    if not w:
        s.t(l + PAD, mid - 10, "Weather", B, 48); s.t(l + PAD, mid + 46, "unavailable today", R, 42, GRAY)
        return
    if b - t < 300:                       # short version: one line
        s.icon(w["icon"], l + PAD - 8, mid - 65, 130)
        s.t(l + PAD + 150, mid + 28, f"{w['hi']}°", B, 80); s.t(r - PAD, mid + 28, f"{w['lo']}°C", B, 80, GRAY, "rs")
        return
    s.icon(w["icon"], l + PAD - 14, mid - 110, 220)
    x = l + PAD + 236
    s.t(x, mid - 116, "High", R, 40, GRAY); s.t(x - 2, mid - 18, f"{w['hi']}°C", B, 104)
    s.t(x, mid + 56, "Low", R, 40, GRAY); s.t(x - 2, mid + 154, f"{w['lo']}°C", B, 104, GRAY)


def picture_card(s, box, art, head, text):
    l, t, r, b = box
    mid, x = (t + b) // 2, l + PAD + 124
    if art:
        s.art(l + PAD - 10, mid - 52, 104, 100, art)
    s.t(x, mid - 4, head, B, 48, maxw=r-x-20)
    s.t(x, mid + 48, text, R, 35, GRAY, maxw=r-x-20)


def block_rain(s, box, c):
    w = c["weather"]
    picture_card(s, box, umbrella if not w or w["icon"] == "rain" else pine, *((w["head"], w["text"]) if w else ("Rain", "Unavailable today")))


def block_uv(s, box, c):
    w = c["weather"]
    picture_card(s, box, small_sun, *((w["uv"], w["uv_tip"]) if w else ("UV", "Unavailable today")))


def event_list(s, box, title, rows, empty, show_day, notes=()):
    """rows: [(date, first of its day?, (sort, label, title, is_birthday))]"""
    l, t, r, b = box
    x, right, limit = l + PAD, r - PAD, b - 34 - 44 * len(notes)
    s.t(x, t + 84, title, B, 58)
    y = t + 158
    lx = x + (195 if show_day else 0)
    tx = lx + 230
    if not rows:
        s.t(x, y, empty, R, 42, GRAY)
    breaks = sum(first for _, first, _ in rows) - 1 if show_day else 0
    # tighten the spacing before dropping any events
    step, gap = next(((a, g) for a, g in ((64, 30), (62, 18), (60, 8), (56, 4))
                      if y + a*(len(rows)-1) + g*breaks <= limit), (56, 4))
    for n, (day, first, (_, label, name, bday)) in enumerate(rows):
        if n and first and show_day:
            if gap >= 18:                 # dotted line between days
                for dx in range(x, right, 14):
                    s.d.ellipse((dx, y - 34 + (gap-18)//2, dx+3, y - 31 + (gap-18)//2), fill=150)
            y += gap
        left = len(rows) - n
        if y > limit or (left > 1 and y + step > limit):
            s.t(lx, min(y, limit), f"+{left} more", R, 42, GRAY)
            break
        if first and show_day:
            s.t(x, y, day.strftime("%a ") + str(day.day), B, 42)
        s.t(lx, y, label, R, 42, GRAY)
        if bday:
            s.cake(tx, y)
        s.t(tx+60*bday, y, name, S, 42, maxw=right-tx-60*bday)
        y += step
    for i, note in enumerate(reversed(notes)):
        s.t(x, b - 28 - 42*i, note, R, 32, GRAY)


def empty_text(c):
    return "Calendar unavailable" if any("calendar" in n for n in c["notes"]) else "Nothing planned. Enjoy the quiet."


def block_today(s, box, c):
    d = c["now"].date()
    if box[2] - box[0] > 800:
        s.art(box[2] - PAD - 100, box[1] + 26, 104, 100, mug)
    event_list(s, box, "Today", [(d, True, e) for e in sorted(c["days"].get(d, []))], empty_text(c), False)


def block_week(s, box, c):
    days, d0 = c["days"], c["now"].date()
    rows = [(d, i == 0, e) for d in sorted(k for k in days if k > d0) for i, e in enumerate(sorted(days[d]))]
    event_list(s, box, "The week ahead", rows, empty_text(c), True, c["notes"])


BLOCKS = dict(date=block_date, weather=block_weather, rain=block_rain, uv=block_uv, today=block_today, week=block_week)


def read_layout(text):
    used, out = {}, []
    for line in text.splitlines():
        line = line.split("#")[0].split()
        if not line:
            continue
        name, nums = line[0].lower(), line[1:]
        if name not in BLOCKS or len(nums) != 4 or not all(n.isdigit() for n in nums):
            raise SystemExit(f"layout.txt: can't read this line: {' '.join(line)}")
        c, r, w, h = map(int, nums)
        if min(c, r, w, h) < 1 or c + w - 1 > COLS or r + h - 1 > ROWS:
            raise SystemExit(f"layout.txt: '{name}' doesn't fit on the {COLS} by {ROWS} grid")
        if w < 2:
            raise SystemExit(f"layout.txt: '{name}' needs a width of at least 2")
        for cell in ((x, y) for x in range(c, c+w) for y in range(r, r+h)):
            if cell in used:
                raise SystemExit(f"layout.txt: '{name}' overlaps '{used[cell]}'")
            used[cell] = name
        out.append((name, c, r, w, h))
    return out


def updated(c):
    day = "" if c["drawn"].date() == c["now"].date() else c["drawn"].strftime("%a ")
    return "Updated " + day + clock(c["drawn"])


def draw(now, weather, days, notes, layout=None, drawn=None, view=None):
    import views
    ctx = dict(now=now, drawn=drawn or now, weather=weather, days=days, notes=notes)
    name = view or views.chosen()
    if name == "surprise":
        names = list(views.QUIET)
        name = names[now.date().toordinal() % len(names)]
    return cards(ctx, layout) if name == "cards" else {**views.VIEWS, **views.QUIET}[name](ctx)


def cards(ctx, layout=None):
    s = Screen()
    cw = (W - 2*EDGE - (COLS-1)*GUTTER) / COLS
    ch = (H - 2*EDGE - (ROWS-1)*GUTTER) / ROWS
    for name, c, r, w, h in read_layout(layout or (Path(__file__).parent / "layout.txt").read_text()):
        l, t = round(EDGE + (c-1)*(cw+GUTTER)), round(EDGE + (r-1)*(ch+GUTTER))
        box = (l, t, round(l + w*cw + (w-1)*GUTTER), round(t + h*ch + (h-1)*GUTTER))
        s.d.rounded_rectangle(box, RADIUS, fill=255)
        BLOCKS[name](s, box, ctx)
    return s.im


def upright(im):
    """The tablet's screen is portrait, so turn the finished picture onto its side."""
    return im.transpose(Image.ROTATE_270 if BUTTONS == "right" else Image.ROTATE_90)


def attempt(name, fn, notes, note):
    try:
        return fn()
    except Exception as e:              # type only: messages can contain private links
        print(f"{name}: failed ({type(e).__name__})")
        notes.append(note)


def main(out):
    drawn, notes = dt.datetime.now(TZ), []
    forecast = attempt("weather", lambda: get_weather(os.environ["LATLON"]), [], "")
    # CALENDAR_URL holds one link per line
    feeds = [(u, False, "A calendar could not be loaded") for u in os.environ.get("CALENDAR_URL", "").split()]
    feeds += [(u, True, "Birthdays could not be loaded") for u in os.environ.get("BIRTHDAY_URL", "").split()]
    raw = [(attempt(f"calendar {n}", lambda: fetch(url).content, notes, note), bday, note)
           for n, (url, bday, note) in enumerate(feeds, 1)]
    for ahead in range(DAYS_AHEAD):
        day = drawn.date() + dt.timedelta(days=ahead)
        now = dt.datetime.combine(day, dt.time(6), TZ) if ahead else drawn
        mine, days = list(notes), {}
        weather = attempt("forecast", lambda: summarize(forecast, now), [], "") if forecast else None
        for n, (data, bday, note) in enumerate(raw, 1):
            got = data and attempt(f"calendar {n}", lambda: events(data, day, now, bday), mine, note)
            for k, v in (got or {}).items():
                have = days.setdefault(k, [])
                have.extend(e for e in v if e not in have)     # same event on two calendars: show once
        png = io.BytesIO()
        upright(draw(now, weather, days, list(dict.fromkeys(mine)), drawn=drawn)).save(png, "PNG")
        seal(png.getvalue(), f"{out}/{day}.enc")
    print(f"{DAYS_AHEAD} screens drawn")


def seal(png, out):
    """sha256 line + image, encrypted. The checksum lets the tablet reject damaged files."""
    subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "100000", "-md", "sha256", "-salt",
                    "-pass", "env:SCREEN_KEY", "-out", out],
                   input=hashlib.sha256(png).hexdigest().encode() + b"\n" + png, check=True)


if __name__ == "__main__":
    read_layout((Path(__file__).parent / "layout.txt").read_text())   # layout mistakes get a clear message
    import views; views.chosen()
    try:
        main(sys.argv[1])
    except Exception as e:
        sys.exit(f"failed ({type(e).__name__})")
