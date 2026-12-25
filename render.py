"""Draws the daily reMarkable screen and encrypts it.

Public repos have public logs, so nothing here may print event names or links.
"""
import datetime as dt, hashlib, math, os, re, subprocess, sys, unicodedata
from pathlib import Path
from zoneinfo import ZoneInfo
import icalendar, recurring_ical_events, requests
from PIL import Image, ImageDraw, ImageFont

TZ = ZoneInfo(os.environ.get("TIMEZONE") or "America/Los_Angeles")
JACKET_AT = 40   # % chance of rain that triggers "Take a jacket"
W, H, M, GRAY = 1404, 1872, 96, 85
X, BOTTOM = W - M, H - 70
FONTS = Path(__file__).parent / "fonts"
R, S, B = "Inter-Medium", "Inter-SemiBold", "InterDisplay-Bold"


def fetch(url, **kw):
    r = requests.get(re.sub(r"^webcals?://", "https://", url.strip()), timeout=30, **kw)
    r.raise_for_status()
    return r


def clock(t):
    return t.strftime("%I:%M %p").lstrip("0")


# ---------- weather ----------
def get_weather(latlon, now):
    lat, lon = latlon.split(",")
    j = fetch("https://api.open-meteo.com/v1/forecast", params={
        "latitude": lat.strip(), "longitude": lon.strip(), "timezone": str(TZ), "forecast_days": 1,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max",
        "hourly": "precipitation_probability"}).json()
    return summarize(j, now)


def summarize(j, now):
    d = {k: v[0] for k, v in j["daily"].items()}
    # only hours still ahead matter to someone reading this in the morning
    hours = [(int(t[11:13]), p or 0) for t, p in
             zip(j["hourly"]["time"], j["hourly"]["precipitation_probability"]) if int(t[11:13]) >= max(6, now.hour)]
    pct = round(max((p for _, p in hours), default=d["precipitation_probability_max"] or 0))
    uv = math.floor((d["uv_index_max"] or 0) + 0.5)
    level = "Extreme" if uv >= 11 else "Very high" if uv >= 8 else "High" if uv >= 6 else ""
    w = dict(hi=round(d["temperature_2m_max"]), lo=round(d["temperature_2m_min"]), pct=pct,
             uv=f"UV {uv} {level}".strip(), uv_tip="Wear sunscreen" if level else "")
    if pct >= JACKET_AT:
        first = next((h for h, p in hours if p >= JACKET_AT), 6)
        word = "Rain likely" if pct >= 60 else "Rain possible"
        when = "from the morning" if first <= 8 else "after " + dt.time(first).strftime("%I %p").lstrip("0")
        return w | dict(icon="rain", head="Take a jacket", text=f"{word} {when}")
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
    def __init__(self):
        self.im = Image.new("L", (W, H), 255)
        self.d = ImageDraw.Draw(self.im)
        self.cache = {}

    def font(self, n, z):
        return self.cache.setdefault((n, z), ImageFont.truetype(str(FONTS / f"{n}.otf"), z))

    def t(self, x, y, s, n, z, c=0, a="ls", maxw=None):
        f = self.font(n, z)
        if maxw and f.getlength(s) > maxw:
            while s and f.getlength(s + "…") > maxw:
                s = s[:-1]
            s = s.rstrip() + "…"
        self.d.text((x, y), s, font=f, fill=c, anchor=a)

    def art(self, x, y, z, units, draw):
        k = 6
        c = Image.new("L", (z * k, z * k), 255)
        draw(ImageDraw.Draw(c), z * k / units)
        self.im.paste(c.resize((z, z), Image.LANCZOS), (x, y))

    def cake(self, x, y):
        def draw(q, u):
            def r(a, b, e, g, rad=0, f=0):
                q.rounded_rectangle((a*u, b*u, e*u, g*u), rad*u, fill=f)
            for cx in (12, 22, 32):
                q.ellipse(((cx-2.4)*u, u, (cx+2.4)*u, 8*u), fill=0)
                r(cx-1.5, 9.5, cx+1.5, 18)
            r(4, 18, 40, 40, 4); r(4, 27, 40, 30, 0, 255); r(0, 40, 44, 43.5, 1.5)
        self.art(x, y - 39, 44, 44, draw)

    def icon(self, kind, x, y):
        def draw(q, u):
            def el(cx, cy, r, f=0):
                q.ellipse(((cx-r)*u, (cy-r)*u, (cx+r)*u, (cy+r)*u), fill=f)
            def ln(a, b, c, e, w=6):
                q.line((a*u, b*u, c*u, e*u), fill=0, width=int(w*u)); el(a, b, w/2); el(c, e, w/2)
            if kind == "sun":
                el(50, 50, 21); el(50, 50, 15, 255)
                for i in range(8):
                    c, s = math.cos(i*math.pi/4), math.sin(i*math.pi/4)
                    ln(50+31*c, 50+31*s, 50+42*c, 50+42*s)
                return
            o = -12 if kind == "rain" else 0
            for e, f in ((0, 0), (6, 255)):
                for cx, cy, r in ((28, 60, 20), (50, 46, 26), (74, 60, 20)):
                    el(cx, cy+o, r-e, f)
                q.rectangle((28*u, (55+o)*u, 74*u, (80-e+o)*u), fill=f)
            if kind == "rain":
                for cx in (30, 51, 72):
                    ln(cx, 78, cx-6, 92)
        self.art(x, y, 190, 100, draw)


def draw(now, weather, days, notes):
    s, t0 = Screen(), now.date()
    t = s.t
    t(M, 200, now.strftime("%A"), B, 130)
    t(X, 200, now.strftime("%B ") + str(now.day), R, 58, GRAY, "rs")
    s.d.rectangle((M, 256, X, 261), fill=0)
    if weather:
        w = weather
        s.icon(w["icon"], M - 4, 296)
        t(M+240, 340, "High", R, 44, GRAY); t(M+236, 472, f"{w['hi']}°C", B, 150)
        t(M+700, 340, "Low", R, 44, GRAY); t(M+696, 472, f"{w['lo']}°C", B, 150, GRAY)
        t(M, 574, w["head"], B, 50); t(M+370, 574, w["text"], R, 46)
        t(X, 574, f"{w['pct']}%", R, 46, GRAY, "rs")
        t(M, 648, w["uv"], B, 50); t(M+370, 648, w["uv_tip"], R, 46)
    else:
        t(M, 420, "Weather unavailable today", S, 56)
    t(X, 648, "Updated " + clock(now), R, 32, GRAY, "rs")

    empty = "Calendar unavailable" if any("calendar" in n for n in notes) else "Nothing planned"
    y = 768
    t(M, y, "Today", B, 64); y += 78
    todays = sorted(days.get(t0, []))
    shown = todays if len(todays) <= 6 else todays[:5]
    for _, label, title, bday in shown:
        t(M, y, label, R, 46, GRAY)
        if bday:
            s.cake(M+290, y)
        t(M+290+60*bday, y, title, S, 46, maxw=X-M-290-60*bday); y += 74
    if len(shown) < len(todays):
        t(M+290, y, f"+{len(todays)-len(shown)} more", R, 46, GRAY); y += 74
    if not todays:
        t(M, y, empty, R, 46, GRAY); y += 74
    y += 12
    s.d.rectangle((M, y, X, y+2), fill=0)
    y += 90
    t(M, y, "Next 7 days", B, 64); y += 88

    limit = BOTTOM - 56 * len(notes)
    rows = [(d, i, e) for d in sorted(k for k in days if k > t0) for i, e in enumerate(sorted(days[d]))]
    if not rows:
        t(M, y, empty, R, 46, GRAY)
    # tighten the gaps between days before dropping any events
    ndays = len({r[0] for r in rows})
    gap = 34 if y + 66*(len(rows)-1) + 34*(ndays-1) <= limit else 12
    for n, (d, i, (_, label, title, bday)) in enumerate(rows):
        if n and i == 0:
            y += gap
        left = len(rows) - n
        if y > limit or (left > 1 and y + 66 > limit):
            t(M+230, min(y, limit), f"+{left} more", R, 42, GRAY)
            break
        if i == 0:
            t(M, y, d.strftime("%a ") + str(d.day), B, 46)
        t(M+230, y, label, R, 42, GRAY)
        if bday:
            s.cake(M+470, y)
        t(M+470+60*bday, y, title, S, 42, maxw=X-M-470-60*bday); y += 66
    for i, note in enumerate(reversed(notes)):
        t(M, H - 50 - 46*i, note, R, 34, GRAY)
    return s.im


def attempt(name, fn, notes, note):
    try:
        return fn()
    except Exception as e:              # type only: messages can contain private links
        print(f"{name}: failed ({type(e).__name__})")
        notes.append(note)


def main(out):
    now, notes, days = dt.datetime.now(TZ), [], {}
    weather = attempt("weather", lambda: get_weather(os.environ["LATLON"], now), [], "")
    # CALENDAR_URL holds one link per line
    feeds = [(u, False, "A calendar could not be loaded today") for u in os.environ.get("CALENDAR_URL", "").split()]
    feeds += [(u, True, "Birthdays could not be loaded today") for u in os.environ.get("BIRTHDAY_URL", "").split()]
    for n, (url, bday, note) in enumerate(feeds, 1):
        got = attempt(f"calendar {n}", lambda: events(fetch(url).content, now.date(), now, bday), notes, note)
        for k, v in (got or {}).items():
            have = days.setdefault(k, [])
            have.extend(e for e in v if e not in have)     # same event on two calendars: show once
    notes = list(dict.fromkeys(notes))
    tmp = Path("screen.png")
    draw(now, weather, days, notes).save(tmp)
    seal(tmp.read_bytes(), out)
    print("screen drawn")


def seal(png, out):
    """sha256 line + image, encrypted. The checksum lets the tablet reject damaged files."""
    subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "100000", "-md", "sha256", "-salt",
                    "-pass", "env:SCREEN_KEY", "-out", out],
                   input=hashlib.sha256(png).hexdigest().encode() + b"\n" + png, check=True)


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception as e:
        sys.exit(f"failed ({type(e).__name__})")
