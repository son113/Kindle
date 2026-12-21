import csv, io, os, re, urllib.request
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


def main():
    s = read_sheet()
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)

    # ---- Đầu trang: Bảng 1 ----
    info = {a.lower(): b for a, b, _ in s[1]}
    thu = info.get("thứ") or WD[today.weekday()]
    day = parse_date(info.get("ngày", "")) or today
    d.text((32, 18), f"{thu}, {day:%d/%m/%Y}", font=font(60, True), fill=0)
    if info.get("âm lịch"):
        right(d, 1416, 22, "Âm lịch: " + info["âm lịch"], font(30))
    d.text((32, 96), TITLE, font=font(30, True), fill=0)
    right(d, 1416, 100, f"Cập nhật {now:%H:%M  %d/%m}", font(24), 60)

    # ---- Trái: Bảng 2 (0, 1 hay nhiều báo cáo đều tự dồn chỗ) ----
    panel(d, 24, 640, "TIẾN ĐỘ BÁO CÁO")
    cut = next((i for i, r in enumerate(s[2]) if not r[1]), len(s[2]))
    mains = s[2][:cut][:3]
    y = 236
    for name, val, _ in mains:
        v = pct(val)
        lines = wrap(d, name, font(30, True), 450, 2)
        for j, line in enumerate(lines):
            d.text((44, y + 10 + j * 38), line, font=font(30, True), fill=0)
        right(d, 620, y, f"{v:.0f}%", font(48, True))
        y += 66 + (len(lines) - 1) * 38
        bar(d, 44, 620, y, 30, v)
        y += 58

    details = [r for r in s[2][cut:] if r[1]]
    heads = [r[0] for r in s[2][cut:] if not r[1]]
    if details:
        if mains:
            d.line((44, y, 620, y), fill=0, width=2)
            y += 14
        head = heads[0] if heads else "Chi tiết"
        d.text((44, y), fit(d, head, font(28, True), 576), font=font(28, True), fill=0)
        y += 52
        room = 1008 - y
        shown = details[:max(1, room // 44)]
        if len(details) > len(shown):   # chừa 1 dòng để báo số mục bị ẩn
            shown = details[:max(1, room // 44 - 1)]
            room -= 44
            d.text((44, y + room), f"… và {len(details) - len(shown)} mục khác", font=font(28), fill=0)
        row = min(66, room // len(shown))
        size = 30 if row >= 58 else 26
        for i, (name, val, _) in enumerate(shown):
            yy = y + i * row
            v = pct(val)
            d.text((44, yy), fit(d, name, font(size), 240), font=font(size), fill=0)
            bar(d, 296, 520, yy + 6, min(28, row - 18), v)
            right(d, 620, yy, f"{v:.0f}%", font(size + 2, True))
    if not mains and not details:
        d.text((44, 250), "Không có báo cáo", font=font(34), fill=0)

    # ---- Phải: Bảng 3 (cột C = ghi chú, nếu có) ----
    panel(d, 664, 1424, "CÔNG VIỆC")

    tasks = [(a, parse_date(b), c) for a, b, c in s[3] if c.lower() not in DONE]
    tasks.sort(key=lambda t: (t[1] is None, t[1] or today))

    # Mỗi việc cao theo số dòng: tên tối đa 4 dòng, hạn nằm bên dưới
    y = 216
    done_count = 0
    for i, (name, due, note) in enumerate(tasks, 1):
        lines = wrap(d, name, font(34), 660, 4)
        note_lines = wrap(d, note, font(28), 660, 1) if note else []
        h = 16 + 44 * len(lines) + 38 * len(note_lines) + 58
        limit = 1016 if i == len(tasks) else 970
        if y + h > limit:
            break
        yy = y + 16
        d.text((684, yy), f"{i}.", font=font(34, True), fill=0)
        for line in lines:
            d.text((740, yy), line, font=font(34), fill=0)
            yy += 44
        for line in note_lines:
            d.text((740, yy), line, font=font(28), fill=50)
            yy += 38
        label = f"Hạn: {due:%d/%m/%Y}" if due else "Không có hạn"
        d.text((740, yy + 4), label, font=font(30, True), fill=0)
        if due and due < today:
            d.rounded_rectangle((1220, yy, 1402, yy + 44), 8, fill=0)
            d.text((1311, yy + 22), "QUÁ HẠN", font=font(26, True), fill=255, anchor="mm")
        y += h
        done_count = i
        if y < 1000:
            d.line((684, y, 1404, y), fill=150, width=2)
    if done_count < len(tasks):
        d.text((740, y + 8), f"… và {len(tasks) - done_count} việc khác", font=font(30), fill=0)
    if not tasks:
        d.text((684, 250), "Không còn việc nào", font=font(34), fill=0)

    os.makedirs("out", exist_ok=True)
    if ROTATE:
        img = img.rotate(ROTATE, expand=True)
    img.save("out/kindle.png", optimize=True)
    print("OK", img.size, len(tasks), "tasks")


if __name__ == "__main__":
    main()
