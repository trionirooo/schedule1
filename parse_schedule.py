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


def ocr_words(img):
    """Возвращает список слов с координатами (left, top, width, text)."""
    data = pytesseract.image_to_data(
        img, lang="rus+eng", config="--psm 6", output_type=pytesseract.Output.DICT
    )
    words = []
    for i in range(len(data["text"])):
        t = data["text"][i].strip()
        if not t:
            continue
        words.append({
            "x": data["left"][i], "y": data["top"][i],
            "w": data["width"][i], "h": data["height"][i], "t": t
        })
    return words


def find_group_headers(words):
    """Собираем заголовки групп как (x, y, name)."""
    headers = []
    for w in words:
        m = re.search(r"(\d+)\s*-\s*(\d+)", w["t"])
        if m and re.search(r"[ГТр]|гр|Гр|Тр", w["t"]):
            name = m.group(1) + "-" + m.group(2)
            headers.append({"x": w["x"], "y": w["y"], "name": name})
    # дополнительно ищем "Гр." отдельно + "11-11" отдельно (склейка)
    for i in range(len(words) - 1):
        if re.search(r"[ГТ]р\.?", words[i]["t"]):
            m = re.match(r"^(\d+)\s*-\s*(\d+)$", words[i + 1]["t"])
            if m:
                name = m.group(1) + "-" + m.group(2)
                if not any(h["name"] == name and abs(h["y"] - words[i]["y"]) < 40 for h in headers):
                    headers.append({"x": words[i]["x"], "y": words[i]["y"], "name": name})
    return headers


def crop_block(img, headers):
    """Обрезает картинку до колонки MY_GROUP (только её блок)."""
    target = None
    for h in headers:
        if h["name"] == MY_GROUP:
            target = h
            break
    if target is None:
        print("Header " + MY_GROUP + " not found in headers: " + str([h["name"] for h in headers]))
        return None

    gx, gy = target["x"], target["y"]
    W, H = img.size

    # правая граница = заголовок самой левой колонки справа от нас
    right_candidates = [h["x"] for h in headers if h["x"] > gx + 50]
    gx_right = min(right_candidates) if right_candidates else W

    # нижняя граница = заголовок той же колонки (x близок к gx) ниже нас
    down_candidates = [h["y"] for h in headers if abs(h["x"] - gx) < 60 and h["y"] > gy + 20]
    gy_end = min(down_candidates) if down_candidates else H

    left = max(0, gx - 20)
    top = max(0, gy - 10)
    right = max(left + 100, gx_right - 20)
    bottom = max(top + 100, gy_end - 10)

    print("Crop box: L=" + str(left) + " T=" + str(top) + " R=" + str(right) + " B=" + str(bottom))
    return img.crop((left, top, right, bottom))


def extract_room_and_base(subj_raw):
    m = re.match(r"^(.+?)\s+(\d{2,4})\s*$", subj_raw)
    if m:
        return m.group(1).strip(), m.group(2)
    return subj_raw, None


def apply_rules(base, room):
    s = base.lower()
    if not base or base in ["-", "/-", "/--", ".", "..", ",", "--", "—", "/—"]:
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


def parse_cropped(img):
    """OCR уже обрезанного блока -> пары."""
    text = pytesseract.image_to_string(img, lang="rus+eng", config="--psm 6")
    print("\n=== CROPPED OCR TEXT ===")
    print(text)

    pairs = []
    for line in text.split("\n"):
        line = line.strip()
        m = re.match(r"^([1-6])\s*[.\-–—]*\s*(.*)$", line)
        if not m:
            continue
        num = int(m.group(1))
        subj_raw = m.group(2).strip()
        subj_raw = re.split(r"\s+[1-6]\s*[.\-–—]", subj_raw)[0].strip()

        base, room = extract_room_and_base(subj_raw)
        subj, room, to = apply_rules(base, room)
        start, end = to if to else BELLS.get(str(num), ("--:--", "--:--"))

        display = subj
        if room and room not in subj:
            display = subj + " (" + room + ")"
        pairs.append({"num": num, "start": start, "end": end, "subject": display, "room": room})

    # дедуп по номеру: не-Окно побеждает Окно
    best = {}
    for p in pairs:
        n = p["num"]
        if n not in best or (best[n]["subject"] == "Окно" and p["subject"] != "Окно"):
            best[n] = p
    return [best[k] for k in sorted(best.keys())]


def main():
    img_path = fetch_image()
    print("Using image: " + img_path)

    img = Image.open(img_path).convert("L")
    w, h = img.size
    img = img.resize((w * 2, h * 2), Image.LANCZOS)

    words = ocr_words(img)
    headers = find_group_headers(words)
    print("Headers: " + str([(x["name"], x["x"], x["y"]) for x in headers]))

    block = crop_block(img, headers)
    if block is None:
        print("CROP FAILED")
        pairs = []
    else:
        block.save("debug_cropped.jpg", "JPEG")
        pairs = parse_cropped(block)

    print("\n=== FINAL ===")
    for p in pairs:
        print("  " + str(p["num"]) + ". " + p["start"] + "-" + p["end"] + " " + p["subject"])

    msk = timezone(timedelta(hours=3))
    result = {"pairs": pairs, "last_updated": datetime.now(msk).strftime("%H:%M")}
    Path("schedule.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\nDone: " + str(len(pairs)) + " pairs")


if __name__ == "__main__":
    main()
