import json
import re
import requests
from pathlib import Path
from PIL import Image
import pytesseract
from datetime import datetime, timezone, timedelta

URLS = [
    "https://psksht.ru/rasp/rasp.jpg?no_cache=971388",
    "https://images.weserv.nl/?url=psksht.ru/rasp/rasp.jpg",
    "https://wsrv.nl/?url=psksht.ru/rasp/rasp.jpg",
]

MY_GROUP = "11-11"

BELLS = {
    "1": ("08:30", "10:00"),
    "2": ("10:10", "11:40"),
    "3": ("12:30", "14:00"),
    "4": ("14:10", "15:40"),
    "5": ("15:50", "17:20"),
    "6": ("17:30", "19:00"),
}


def try_download(url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "image/*",
        "Referer": "https://psksht.ru/rasp/",
    }
    try:
        r = requests.get(url, headers=headers, timeout=30, allow_redirects=True)
        r.raise_for_status()
        if len(r.content) < 10000:
            return None
        Path("schedule_downloaded.jpg").write_bytes(r.content)
        return "schedule_downloaded.jpg"
    except Exception as e:
        print("Download error: " + str(e))
        return None


def fetch_image():
    for name in ["rasp.jpg", "schedule.png", "schedule_downloaded.jpg"]:
        if Path(name).exists():
            return name
    for url in URLS:
        path = try_download(url)
        if path:
            return path
    raise SystemExit("Image not found")


def ocr_lines(img_path):
    img = Image.open(img_path).convert("L")
    w, h = img.size
    img = img.resize((w * 2, h * 2), Image.LANCZOS)
    data = pytesseract.image_to_data(
        img, lang="rus+eng", config="--psm 6", output_type=pytesseract.Output.DICT
    )
    buckets = {}
    for i, txt in enumerate(data["text"]):
        txt = txt.strip()
        if not txt:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        buckets.setdefault(key, []).append(
            {"t": txt, "x": data["left"][i], "y": data["top"][i]}
        )
    lines = []
    for words in buckets.values():
        words.sort(key=lambda w: w["x"])
        joined = " ".join(w["t"] for w in words)
        min_x = min(w["x"] for w in words)
        min_y = min(w["y"] for w in words)
        lines.append({"text": joined, "x0": min_x, "y0": min_y})
    lines.sort(key=lambda r: (r["y0"], r["x0"]))
    return lines


def get_column_bounds(lines):
    """Возвращает (left, right) для колонки MY_GROUP по заголовкам групп."""
    headers = []
    for line in lines:
        m = re.search(r"[ГТ]р\.\s*(\d+\s*-\s*\d+)", line["text"])
        if m:
            name = m.group(1).replace(" ", "")
            headers.append((line["x0"], name))
    if not headers:
        return None, None
    headers.sort(key=lambda h: h[0])
    print("Headers sorted by X:")
    for h in headers:
        print("  x=" + str(h[0]) + " group=" + h[1])
    idx = None
    for i, h in enumerate(headers):
        if h[1] == MY_GROUP:
            idx = i
            break
    if idx is None:
        return None, None
    left = headers[idx][0] - 60
    if idx + 1 < len(headers):
        right = headers[idx + 1][0] - 20
    else:
        right = 999999
    print("Column bounds for " + MY_GROUP + ": [" + str(left) + " .. " + str(right) + "]")
    return left, right


def extract_room_and_base(subj_raw):
    m = re.match(r"^(.+?)\s+(\d{2,4})\s*$", subj_raw)
    if m:
        return m.group(1).strip(), m.group(2)
    return subj_raw, None


def apply_rules(base, room):
    s = base.lower()
    if not base or base in ["-", "/-", "/--", ".", "..", ",", "--"]:
        return "Окно", None, None
    if "разговор" in s and "важн" in s:
        return "Разговоры о важном", room, ("09:00", "10:00")
    if "англ" in s or "немец" in s:
        return "Англ.яз.", room, None
    if "информатик" in s:
        if "/" in base or chr(92) in base:
            return "Информатика л" + chr(92) + "з", room, None
        return "Информатика 27", room, None
    subj = re.sub(r"^[^а-яА-Яa-zA-Z]+", "", base).strip()
    return subj, room, None


def parse_schedule(lines):
    left, right = get_column_bounds(lines)
    if left is None:
        print("No bounds found, fallback: first 25% width")
        left = -999999
        right = 999999

    best = {}
    print("\n=== LINES IN COLUMN ===")
    for line in lines:
        text = line["text"]
        x0 = line["x0"]
        if not (left <= x0 < right):
            continue
        m = re.match(r"^([1-6])[\.\s]*(.+)", text)
        if not m:
            continue
        num = m.group(1)
        subj_raw = m.group(2).strip()
        subj_raw = re.split(r"\s+[1-6]\s*[.\-]", subj_raw)[0].strip()
        print("  x=" + str(x0) + " num=" + num + " raw=[" + subj_raw + "]")
        base, room = extract_room_and_base(subj_raw)
        subj, room, to = apply_rules(base, room)
        start, end = to if to else BELLS.get(num, ("--:--", "--:--"))
        is_window = (subj == "Окно")
        if num not in best:
            best[num] = (subj, room, start, end)
        elif best[num][0] == "Окно" and not is_window:
            best[num] = (subj, room, start, end)

    pairs = []
    for num in sorted(best.keys()):
        subj, room, start, end = best[num]
        display = subj
        if room and room not in subj:
            display = subj + " (" + room + ")"
        pairs.append(
            {"num": int(num), "start": start, "end": end, "subject": display, "room": room}
        )
    print("\n=== FINAL PAIRS ===")
    for p in pairs:
        print("  " + str(p["num"]) + ". " + p["start"] + "-" + p["end"] + " " + p["subject"])
    return pairs


def main():
    img_path = fetch_image()
    print("Using image: " + img_path)
    lines = ocr_lines(img_path)
    pairs = parse_schedule(lines)
    msk = timezone(timedelta(hours=3))
    result = {"pairs": pairs, "last_updated": datetime.now(msk).strftime("%H:%M")}
    Path("schedule.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\nschedule.json saved with " + str(len(pairs)) + " pairs")


if __name__ == "__main__":
    main()
