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


def get_all_words(img):
    """Возвращает список всех слов с координатами."""
    data = pytesseract.image_to_data(
        img, lang="rus+eng", config="--psm 6", output_type=pytesseract.Output.DICT
    )
    words = []
    for i in range(len(data["text"])):
        t = data["text"][i].strip()
        if not t:
            continue
        words.append({
            "x": data["left"][i],
            "y": data["top"][i],
            "w": data["width"][i],
            "h": data["height"][i],
            "t": t
        })
    return words


def find_group_block(words):
    """Находит блок группы 11-11: (gx, gy_start, gy_end, col_width)."""
    headers = []
    for w in words:
        m = re.search(r"(\d+)\s*-\s*(\d+)", w["t"])
        if m and re.search(r"[ГТр]", w["t"]):
            name = m.group(1) + "-" + m.group(2)
            headers.append({"x": w["x"], "y": w["y"], "name": name})
    for i in range(len(words) - 1):
        if re.search(r"[ГТ]р\.?", words[i]["t"]):
            m = re.match(r"^(\d+)\s*-\s*(\d+)$", words[i + 1]["t"])
            if m:
                name = m.group(1) + "-" + m.group(2)
                if not any(h["name"] == name and abs(h["y"] - words[i]["y"]) < 40 for h in headers):
                    headers.append({"x": words[i]["x"], "y": words[i]["y"], "name": name})

    target = None
    for h in headers:
        if h["name"] == MY_GROUP:
            target = h
            break
    if target is None:
        print("Group " + MY_GROUP + " not found in headers: " + str([h["name"] for h in headers]))
        return None

    gx = target["x"]
    gy_start = target["y"]

    # Следующий заголовок в той же колонке
    down = [h["y"] for h in headers if abs(h["x"] - gx) < 60 and h["y"] > gy_start + 20]
    gy_end = min(down) if down else gy_start + 2000

    # Ширина колонки
    right_candidates = [h["x"] for h in headers if h["x"] > gx + 50]
    if right_candidates:
        col_width = (min(right_candidates) - gx) // 2
    else:
        col_width = 400

    print("Block: gx=" + str(gx) + " gy=[" + str(gy_start) + ".." + str(gy_end) + "] col_width=" + str(col_width))
    return {"gx": gx, "gy_start": gy_start, "gy_end": gy_end, "col_width": col_width}


def group_words_by_line(words_in_block):
    """Группирует слова по Y-координате (одна строка = слова с близким Y)."""
    if not words_in_block:
        return []
    
    # Сортируем по Y
    words_in_block.sort(key=lambda w: (w["y"], w["x"]))
    
    lines = []
    current_line = [words_in_block[0]]
    current_y = words_in_block[0]["y"]
    
    for w in words_in_block[1:]:
        # Если Y отличается не более чем на 30 пикселей — та же строка
        if abs(w["y"] - current_y) <= 30:
            current_line.append(w)
        else:
            # Новая строка
            current_line.sort(key=lambda x: x["x"])
            lines.append(current_line)
            current_line = [w]
            current_y = w["y"]
    
    if current_line:
        current_line.sort(key=lambda x: x["x"])
        lines.append(curr
