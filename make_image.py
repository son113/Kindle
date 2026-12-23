import csv, io, json, os, re, urllib.request
from datetime import datetime, timedelta, timezone
from PIL import Image, ImageDraw, ImageFont

# Vẽ ngang 1448x1072 rồi xoay thành 1072x1448 cho Kindle
W, H = 1448, 1072
ROTATE = int(os.getenv("ROTATE", "90"))   # 90 hoặc 270 (lật chiều), 0 = không xoay
TITLE = os.getenv("TITLE", "BÁO CÁO TIẾN ĐỘ")
VN = timezone(timedelta(hours=7))
now = datetime.now(VN)
today = now.date()
WD = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
DONE = {"xong", "hoàn thành", "đã hoàn thành", "done"}


def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/" + name, size)


def read_sheet():
    """Chia sheet thành 3 khối theo dòng tiêu đề 'Bảng 1/2/3' ở cột A."""
    raw = urllib.request.urlopen(os.environ["SHEET_CSV_URL"], timeout=30).read().decode("utf-8-sig")
    blocks, cur = {1: [], 2: [], 3: []}, None
    for row in csv.reader(io.StringIO(raw)):
        a, b, c = [x.strip() for x in (row + ["", "", ""])[:3]]
        m = re.match(r"Bảng\s*([123])", a, re.I)
        if m:
            cur = int(m.group(1))
        elif cur and a:
            blocks[cur].append((a, b, c))
    if not raw.count("Bảng"):
        raise SystemExit("Không thấy 'Bảng 2', 'Bảng 3' - kiểm tra lại link CSV")
    return blocks


def pct(s):
    try:
        v = float(s.replace("%", "").replace(",", "."))
    except ValueError:
        return 0
    if "%" not in s and v <= 1:
        v *= 100
    return max(0, min(100, v))


def parse_date(s):
    for f in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def fit(d, text, f, maxw):
    if d.textlength(text, font=f) <= maxw:
        return text
    while text and d.textlength(text + "…", font=f) > maxw:
        text = text[:-1]
    return text + "…"


def right(d, x, y, text, f, fill=0):
    d.text((x - d.textlength(text, font=f), y), text, font=f, fill=fill)


def bar(d, x1, x2, y, h, p):
    d.rounded_rectangle((x1, y, x2, y + h), h // 2, fill=222, outline=100)
    if p > 0:
        d.rounded_rectangle((x1, y, x1 + max(h, (x2 - x1) * p / 100), y + h), h // 2, fill=20)


def panel(d, x1, x2, title):
    d.rounded_rectangle((x1, 150, x2, 1022), 16, outline=0, width=3)
    d.rounded_rectangle((x1, 150, x2, 214), 16, fill=0, corners=(True, True, False, False))
    d.text((x1 + 22, 163), title, font=font(32, True), fill=255)


def wrap(d, text, f, maxw, lines=2):
    out = [""]
    for w in text.split():
        trial = (out[-1] + " " + w).strip()
        if not out[-1] or d.textlength(trial, font=f) <= maxw:
            out[-1] = trial
        else:
            out.append(w)
    if len(out) > lines:
        out = out[:lines - 1] + [" ".join(out[lines - 1:])]
    return [fit(d, x, f, maxw) for x in out]


WEATHER_URL = os.getenv("WEATHER_URL") or (
    "https://api.open-meteo.com/v1/forecast?latitude=21.386&longitude=103.023"
    "&daily=temperature_2m_min,temperature_2m_max,precipitation_probability_max"
    "&timezone=Asia%2FBangkok&forecast_days=1")


def weather():
    """Dự báo hôm nay; lỗi thì trả về None để ảnh vẫn được tạo."""
    try:
        w = json.load(urllib.request.urlopen(WEATHER_URL, timeout=15))["daily"]
        lo, hi = w["temperature_2m_min"][0], w["temperature_2m_max"][0]
        rain = w["precipitation_probability_max"][0]
        return f"{lo:.0f}–{hi:.0f}°C · mưa {rain:.0f}%"
    except Exception as e:
        print("Không lấy được thời tiết:", e)
        return None


def main():
    s = read_sheet()
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    info = {a.lower(): b for a, b, _ in s[1]}
    thu = info.get("thứ") or WD[today.weekday()]
    day = parse_date(info.get("ngày", "")) or today
    tasks = [(a, parse_date(b), c) for a, b, c in s[3] if c.lower() not in DONE]
    tasks.sort(key=lambda t: (t[1] is None, t[1] or today))

    # ---- Đầu trang ----
    d.rectangle((0, 0, W, 140), fill=0)
    d.text((32, 54), f"{thu}, {day:%d/%m}", font=font(56, True), fill=255, anchor="lm")
    if info.get("âm lịch"):
        d.text((32, 110), "Âm lịch " + info["âm lịch"], font=font(24), fill=190, anchor="lm")
    wx = weather()
    if wx:
        d.text((696, 52), "Điện Biên Phủ", font=font(26), fill=210, anchor="mm")
        d.text((696, 98), wx, font=font(28, True), fill=255, anchor="mm")
    late = sum(1 for t in tasks if t[1] and t[1] < today)
    now_n = sum(1 for t in tasks if t[1] == today)
    d.text((1416, 52), f"{late} quá hạn · {now_n} hôm nay", font=font(36, True), fill=255, anchor="rm")
    d.text((1416, 100), f"Cập nhật {now:%H:%M}", font=font(24), fill=190, anchor="rm")

    # ---- Trái: vòng tiến độ + xếp hạng người chậm nhất ----
    cut = next((i for i, r in enumerate(s[2]) if not r[1]), len(s[2]))
    mains = s[2][:cut][:2]
    for i, (name, val, _) in enumerate(mains):
        cx, cy, r, v = (326 if len(mains) == 1 else 170 + i * 300), 290, 112, pct(val)
        box = (cx - r, cy - r, cx + r, cy + r)
        d.ellipse(box, outline=215, width=30)
        if v:
            d.arc(box, -90, -90 + 3.6 * v, fill=0, width=30)
        d.text((cx, cy), f"{v:.0f}%", font=font(54, True), fill=0, anchor="mm")
        for j, line in enumerate(wrap(d, name, font(28, True), 280, 2)):
            d.text((cx, 432 + j * 36), line, font=font(28, True), fill=0, anchor="mm")

    details = sorted((r for r in s[2][cut:] if r[1]), key=lambda r: pct(r[1]), reverse=True)
    heads = [r[0] for r in s[2][cut:] if not r[1]]
    if details:
        d.line((32, 500, 620, 500), fill=0, width=3)
        d.text((32, 516), fit(d, heads[0] if heads else "Chi tiết", font(28, True), 588), font=font(28, True), fill=0)
        row = min(66, 480 // len(details))
        for i, (name, val, _) in enumerate(details):
            y, v = 580 + i * row, pct(val)
            d.text((32, y), fit(d, name, font(30), 220), font=font(30), fill=0, anchor="lm")
            bar(d, 270, 505, y - 14, 28, v)
            d.text((620, y), f"{v:.0f}%", font=font(32, True), fill=0, anchor="rm")

    # ---- Phải: công việc, số ngày nằm trong ô bên trái ----
    d.line((652, 164, 652, 1048), fill=0, width=3)
    y = 164
    for i, (name, due, note) in enumerate(tasks):
        lines = wrap(d, name, font(38, True), 610, 2)
        h = max(124, 62 + 48 * len(lines))
        if y + h > (1048 if i == len(tasks) - 1 else 1000):
            d.text((684, y + 8), f"… và {len(tasks) - i} việc khác", font=font(30), fill=0)
            break
        box = (680, y + 8, 796, y + 108)
        n = (due - today).days if due else None
        if n is not None and n < 0:
            d.rounded_rectangle(box, 14, fill=0)
            big, small, ink = str(-n), "ngày trễ", 255
        else:
            d.rounded_rectangle(box, 14, outline=0, width=7 if n == 0 else 2)
            big, small, ink = ("!", "hôm nay", 0) if n == 0 else (("–", "chưa hạn", 0) if n is None else (str(n), "ngày nữa", 0))
        d.text((738, y + 46), big, font=font(48, True), fill=ink, anchor="mm")
        d.text((738, y + 86), small, font=font(21), fill=ink, anchor="mm")
        yy = y + 10
        for line in lines:
            d.text((824, yy), line, font=font(38, True), fill=0)
            yy += 48
        sub = f"Hạn {due:%d/%m}" if due else "Không có hạn"
        d.text((824, yy + 4), fit(d, sub + (f" · {note}" if note else ""), font(29), 590), font=font(29), fill=60)
        y += h
        d.line((680, y - 8, 1416, y - 8), fill=190, width=2)
    if not tasks:
        d.text((684, 200), "Không còn việc nào", font=font(34), fill=0)

    os.makedirs("out", exist_ok=True)
    if ROTATE:
        img = img.rotate(ROTATE, expand=True)
    img.save("out/kindle.png", optimize=True)
    print("OK", img.size, len(tasks), "tasks")


if __name__ == "__main__":
    main()
