import csv, io, os, json, urllib.request
from datetime import datetime, date, timedelta, timezone
from PIL import Image, ImageDraw, ImageFont

# ---- Cấu hình (đổi qua biến môi trường) ----
W = int(os.getenv("KINDLE_W", 1072))      # Paperwhite 3/4/Oasis: 1072x1448
H = int(os.getenv("KINDLE_H", 1448))
CSV_URL = os.environ["SHEET_CSV_URL"]
COL_TASK = os.getenv("COL_TASK", "Công việc")
COL_DUE = os.getenv("COL_DUE", "Hạn")
COL_STATUS = os.getenv("COL_STATUS", "Trạng thái")
DONE = {"xong", "hoàn thành", "hoan thanh", "done", "x", "true", "1", "✓"}
LAT, LON = 21.386, 103.023                # Điện Biên Phủ

S = W / 1072
VN = timezone(timedelta(hours=7))
now = datetime.now(VN)
today = now.date()
WD = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
WD_SHORT = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]


def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for d in ("/usr/share/fonts/truetype/dejavu/", ""):
        try:
            return ImageFont.truetype(d + name, int(size * S))
        except OSError:
            pass
    return ImageFont.load_default()


def parse_date(s):
    s = (s or "").strip()
    for f in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    try:  # dd/mm (không có năm)
        d = datetime.strptime(s, "%d/%m")
        return date(today.year, d.month, d.day)
    except ValueError:
        return None


def fetch_tasks():
    raw = urllib.request.urlopen(CSV_URL, timeout=30).read().decode("utf-8-sig")
    tasks = []
    for r in csv.DictReader(io.StringIO(raw)):
        name = (r.get(COL_TASK) or "").strip()
        if not name:
            continue
        if (r.get(COL_STATUS) or "").strip().lower() in DONE:
            continue
        tasks.append((name, parse_date(r.get(COL_DUE))))
    tasks.sort(key=lambda t: (t[1] is None, t[1] or date.max))
    return tasks


WMO = {0: "Trời quang", 1: "Ít mây", 2: "Có mây", 3: "Nhiều mây",
       45: "Sương mù", 48: "Sương mù", 51: "Mưa phùn", 53: "Mưa phùn",
       55: "Mưa phùn", 61: "Mưa nhỏ", 63: "Mưa vừa", 65: "Mưa to",
       80: "Mưa rào", 81: "Mưa rào", 82: "Mưa rào to",
       95: "Dông", 96: "Dông", 99: "Dông"}


def fetch_weather():
    url = ("https://api.open-meteo.com/v1/forecast"
           f"?latitude={LAT}&longitude={LON}"
           "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
           "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
           "precipitation_probability_max"
           "&timezone=Asia%2FBangkok&forecast_days=5")
    try:
        return json.load(urllib.request.urlopen(url, timeout=30))
    except Exception as e:
        print("Weather error:", e)
        return None


def fit(draw, text, f, maxw):
    if draw.textlength(text, font=f) <= maxw:
        return text
    while text and draw.textlength(text + "…", font=f) > maxw:
        text = text[:-1]
    return text + "…"


def main():
    tasks = fetch_tasks()
    weather = fetch_weather()

    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    M = int(50 * S)
    y = M

    # ---- Tiêu đề ----
    d.text((M, y), f"{WD[today.weekday()]}, {today:%d/%m/%Y}", font=font(52, True), fill=0)
    y += int(70 * S)
    d.text((M, y), f"Cập nhật lúc {now:%H:%M}", font=font(26), fill=90)
    y += int(55 * S)

    # ---- Thời tiết ----
    d.text((M, y), "THỜI TIẾT · ĐIỆN BIÊN PHỦ", font=font(30, True), fill=0)
    y += int(44 * S)
    d.line((M, y, W - M, y), fill=0, width=int(4 * S))
    y += int(14 * S)

    if weather:
        c = weather["current"]
        line = (f"Hiện tại {round(c['temperature_2m'])}°C · {WMO.get(c['weather_code'], '')}"
                f" · Ẩm {c['relative_humidity_2m']}% · Gió {round(c['wind_speed_10m'])} km/h")
        d.text((M, y), line, font=font(30, True), fill=0)
        y += int(55 * S)

        cols = [M, M + int(190 * S), M + int(520 * S), M + int(780 * S)]
        hf, rf = font(24, True), font(28)
        for x, t in zip(cols, ["Ngày", "Thời tiết", "Thấp – Cao", "Mưa"]):
            d.text((x, y), t, font=hf, fill=90)
        y += int(38 * S)
        dl = weather["daily"]
        for i, ds in enumerate(dl["time"]):
            dt = datetime.strptime(ds, "%Y-%m-%d").date()
            label = "Hôm nay" if i == 0 else f"{WD_SHORT[dt.weekday()]} {dt:%d/%m}"
            d.line((M, y, W - M, y), fill=170, width=1)
            ty = y + int(8 * S)
            d.text((cols[0], ty), label, font=rf, fill=0)
            d.text((cols[1], ty), WMO.get(dl["weather_code"][i], "—"), font=rf, fill=0)
            d.text((cols[2], ty),
                   f"{round(dl['temperature_2m_min'][i])}° – {round(dl['temperature_2m_max'][i])}°C",
                   font=rf, fill=0)
            p = dl["precipitation_probability_max"][i]
            d.text((cols[3], ty), f"{p}%" if p is not None else "—", font=rf, fill=0)
            y += int(48 * S)
        d.line((M, y, W - M, y), fill=170, width=1)
    else:
        d.text((M, y), "Không tải được dữ liệu thời tiết", font=font(28), fill=90)
        y += int(50 * S)

    y += int(45 * S)

    # ---- Công việc chưa hoàn thành ----
    d.text((M, y), f"VIỆC CHƯA HOÀN THÀNH ({len(tasks)})", font=font(30, True), fill=0)
    y += int(44 * S)
    d.line((M, y, W - M, y), fill=0, width=int(4 * S))
    y += int(12 * S)

    row_h = int(62 * S)
    footer = int(60 * S)
    max_rows = max(1, (H - y - M - footer) // row_h)
    shown = tasks[:max_rows] if len(tasks) <= max_rows else tasks[:max_rows - 1]
    nf, df, tf = font(30), font(26), font(24, True)
    name_w = W - 2 * M - int(60 * S) - int(330 * S)

    if not tasks:
        d.text((M, y + int(10 * S)), "Không còn việc nào 🎉".replace(" 🎉", ""), font=nf, fill=0)

    for name, due in shown:
        by = y + int(14 * S)
        bs = int(26 * S)
        d.rectangle((M, by, M + bs, by + bs), outline=0, width=int(3 * S))
        overdue = due is not None and due < today
        d.text((M + int(48 * S), y + int(10 * S)), fit(d, name, nf, name_w),
               font=nf, fill=0)
        if due:
            delta = (due - today).days
            d.text((W - M - int(330 * S), y + int(14 * S)), f"{due:%d/%m}", font=df, fill=0)
            if delta < 0:
                txt = f"QUÁ {-delta} NGÀY"
                tw = d.textlength(txt, font=tf)
                x1 = W - M
                d.rectangle((x1 - tw - int(20 * S), y + int(8 * S), x1, y + int(50 * S)), fill=0)
                d.text((x1 - tw - int(10 * S), y + int(14 * S)), txt, font=tf, fill=255)
            else:
                txt = "Hôm nay" if delta == 0 else f"còn {delta} ngày"
                tw = d.textlength(txt, font=tf)
                d.text((W - M - tw, y + int(14 * S)), txt, font=tf, fill=0 if delta <= 1 else 90)
        else:
            d.text((W - M - int(330 * S), y + int(14 * S)), "không hạn", font=df, fill=120)
        y += row_h
        d.line((M, y - 2, W - M, y - 2), fill=200, width=1)

    if len(tasks) > len(shown):
        d.text((M, y + int(10 * S)), f"… và {len(tasks) - len(shown)} việc khác",
               font=font(26), fill=90)

    os.makedirs("out", exist_ok=True)
    img.save("out/kindle.png", optimize=True)   # PNG xám 8-bit, không alpha
    print("OK", img.size, len(tasks), "tasks")


if __name__ == "__main__":
    main()
