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
        "User-Agent": "Mozilla/5.0",
        "Accept": "image/*",
        "Referer": "https://psksht.ru/rasp/",
    }
    try:
        r = requests.get(url, headers=headers, timeout=30)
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
    data = pytesseract.image_to_data(
        img, lang="rus+eng", config="--psm 6",
        output_type=pytesseract.Output.DICT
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
    headers = []
    for w in words:
        m = re.search(r"(\d+)\s*-\s*(\d+)", w["t"])
        if m and re.search(r"[ГТр]", w["t"]):
            name = m.group(1) + "-" + m.group(2)
            headers.append({
                "x": w["x"],
                "y": w["y"],
                "name": name
            })
    for i in range(len(words) - 1):
        if re.search(r"[ГТ]р\.?", words[i]["t"]):
            m = re.match(r"^(\d+)\s*-\s*(\d+)$", words[i + 1]["t"])
            if m:
                name = m.group(1) + "-" + m.group(2)
                found = False
                for h in headers:
                    if h["name"] == name:
                        if abs(h["y"] - words[i]["y"]) < 40:
                            found = True
                            break
                if not found:
                    headers.append({
                        "x": words[i]["x"],
                        "y": words[i]["y"],
                        "name": name
                    })

    target = None
    for h in headers:
        if h["name"] == MY_GROUP:
            target = h
            break
    if target is None:
        print("Group not found")
        return None

    gx = target["x"]
    gy_start = target["y"]

    down = []
    for h in headers:
        if abs(h["x"] - gx) < 60:
            if h["y"] > gy_start + 20:
                down.append(h["y"])
    gy_end = min(down) if down else gy_start + 2000

    right_candidates = []
    for h in headers:
        if h["x"] > gx + 50:
            right_candidates.append(h["x"])
    if right_candidates:
        col_width = (min(right_candidates) - gx) // 2
    else:
        col_width = 400

    print("Block: gx=" + str(gx))
    print("gy=[" + str(gy_start) + ".." + str(gy_end) + "]")
    print("col_width=" + str(col_width))
    return {
        "gx": gx,
        "gy_start": gy_start,
        "gy_end": gy_end,
        "col_width": col_width
    }


def group_words_by_line(words_in_block):
    if not words_in_block:
        return []
    words_in_block.sort(key=lambda w: (w["y"], w["x"]))
    lines = []
    current_line = [words_in_block[0]]
    current_y = words_in_block[0]["y"]
    for w in words_in_block[1:]:
        if abs(w["y"] - current_y) <= 30:
            current_line.append(w)
        else:
            current_line.sort(key=lambda x: x["x"])
            lines.append(current_line)
            current_line = [w]
            current_y = w["y"]
    if current_line:
        current_line.sort(key=lambda x: x["x"])
        lines.append(current_line)
    return lines


def line_to_text(line_words):
    return " ".join(w["t"] for w in line_words)


def extract_room_and_base(subj_raw):
    m = re.match(r"^(.+?)\s+(\d{2,4})\s*$", subj_raw)
    if m:
        return m.group(1).strip(), m.group(2)
    return subj_raw, None


def apply_rules(base, room):
    if base is None:
        return "Окно", None, None
    s = base.lower()
    if not base or base in ["-", "—", "/-", "/--"]:
        return "Окно", None, None
    if "разговор" in s and "важн" in s:
        return "Разговоры о важном", room, ("09:00", "10:00")
    if "англ" in s or "немец" in s:
        return "Англ.яз.", room, None
    if "информатик" in s:
        if "/" in base or chr(92) in base:
            return "Информатика л" + chr(92) + "з", room, None
        return "Информатика 27", room, None
    return base, room, None


def parse_schedule(words, block):
    gx = block["gx"]
    gy_start = block["gy_start"]
    gy_end = block["gy_end"]
    col_width = block["col_width"]
    words_in_block = []
    for w in words:
        if w["y"] < gy_start or w["y"] >= gy_end:
            continue
        if w["x"] < gx - 50 or w["x"] >= gx + col_width:
            continue
        words_in_block.append(w)
    print("Words in block: " + str(len(words_in_block)))
    lines = group_words_by_line(words_in_block)
    print("Lines: " + str(len(lines)))
    for i, line in enumerate(lines):
        text = line_to_text(line)
        print("  Line " + str(i) + ": [" + text + "]")
    pairs = []
    for line in lines:
        text = line_to_text(line)
        m = re.match(r"^([1-6])\s*[.]\s*(.*)", text)
        if not m:
            continue
        num = int(m.group(1))
        subj_raw = m.group(2).strip()
        print("  Pair " + str(num) + ": [" + subj_raw + "]")
        base, room = extract_room_and_base(subj_raw)
        subj, room, to = apply_rules(base, room)
        start, end = to if to else BELLS.get(str(num), ("--:--", "--:--"))
        display = subj
        if room and room not in subj:
            display = subj + " (" + room + ")"
        pairs.append({
            "num": num,
            "start": start,
            "end": end,
            "subject": display,
            "room": room
        })
    return pairs


def main():
    img_path = fetch_image()
    print("Using image: " + img_path)
    img = Image.open(img_path).convert("L")
    w, h = img.size
    img = img.resize((w * 2, h * 2), Image.LANCZOS)
    words = get_all_words(img)
    print("Total words: " + str(len(words)))
    block = find_group_block(words)
    if block is None:
        pairs = []
    else:
        pairs = parse_schedule(words, block)
    print("\n=== FINAL ===")
    for p in pairs:
        print("  " + str(p["num"]) + ". " + p["start"] + "-" + p["end"] + " " + p["subject"])
    msk = timezone(timedelta(hours=3))
    result = {
        "pairs": pairs,
        "last_updated": datetime.now(msk).strftime("%H:%M")
    }
    Path("schedule.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    print("\nDone: " + str(len(pairs)) + " pairs")


if __name__ == "__main__":
    main()
