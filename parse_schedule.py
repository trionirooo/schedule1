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
    "1": ("08:30", "10:00"), "2": ("10:10", "11:40"),
    "3": ("12:30", "14:00"), "4": ("14:10", "15:40"),
    "5": ("15:50", "17:20"), "6": ("17:30", "19:00"),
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


def is_group_header(text):
    return bool(re.search(r"[ГТ]р\.\s*\d+\s*-\s*\d+", text))


def find_group_block(lines):
    """Находит блок группы 11-11: от её заголовка до следующего."""
    start_y = None
    end_y = None
    
    for line in lines:
        if is_group_header(line["text"]):
            m = re.search(r"[ГТ]р\.\s*(\d+\s*-\s*\d+)", line["text"])
            if m:
                name = m.group(1).replace(" ", "")
                if name == MY_GROUP and start_y is None:
                    start_y = line["y0"]
                    print("Found " + MY_GROUP + " at Y=" + str(start_y))
                elif start_y is not None and name != MY_GROUP:
                    end_y = line["y0"]
                    print("Next group at Y=" + str(end_y))
                    break
    
    return start_y, end_y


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
    start_y, end_y = find_group_block(lines)
    if start_y is None:
        print("Group " + MY_GROUP + " not found!")
        return []
    
    print("Block: Y=" + str(start_y) + " to " + str(end_y if end_y else "end"))
    
    pairs = []
    prev_num = 0
    
    print("\n=== LINES ===")
    for line in lines:
        y0 = line["y0"]
        text = line["text"]
        
        if y0 <= start_y:
            continue
        if end_y is not None and y0 >= end_y:
            break
        
        m = re.match(r"^([1-6])[\.\s]*(.+)", text)
        if not m:
            continue
        
        num = int(m.group(1))
        subj_raw = m.group(2).strip()
        
        # Режем склейку колонок — берём только первую часть (наша группа)
        subj_raw = re.split(r"\s+[1-6]\s*[.\-]", subj_raw)[0].strip()
        
        # Стоп при сбросе номера (следующая группа)
        if num <= prev_num and prev_num > 0:
            break
        prev_num = num
        
        print("  num=" + str(num) + " raw=[" + subj_raw + "]")
        
        base, room = extract_room_and_base(subj_raw)
        subj, room, to = apply_rules(base, room)
        start, end = to if to else BELLS.get(str(num), ("--:--", "--:--"))
        
        # Пропускаем дубли (Окно заменяем на реальный предмет)
        existing = [p for p in pairs if p["num"] == num]
        if not existing:
            display = subj
            if room and room not in subj:
                display = subj + " (" + room + ")"
            pairs.append({"num": num, "start": start, "end": end, "subject": display, "room": room})
        elif existing[0]["subject"] == "Окно" and subj != "Окно":
            display = subj
            if room and room not in subj:
                display = subj + " (" + room + ")"
            existing[0]["subject"] = display
            existing[0]["room"] = room
            existing[0]["start"] = start
            existing[0]["end"] = end
    
    print("\n=== FINAL ===")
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
    print("\nDone: " + str(len(pairs)) + " pairs")


if __name__ == "__main__":
    main()
