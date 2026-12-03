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


def clean_subject(subj_raw):
    s = subj_raw.lower()
    if not subj_raw or subj_raw in ["-", "/-", "/--", ".", "..", ",", "--"]:
        return "Окно"
    if "разговор" in s and "важн" in s:
        return "Разговоры о важном"
    if "англ" in s or "немец" in s:
        return "Англ.яз."
    if "информатик" in s:
        if "/" in subj_raw or chr(92) in subj_raw:
            return "Информатика л" + chr(92) + "з"
        return "Информатика 27"
    subj = re.sub(r"^[^а-яА-Яa-zA-Z]+", "", subj_raw)
    subj = re.sub(r"\s+\d{2,4}$", "", subj)
    return subj.strip()


def parse_schedule(lines):
    pairs = []
    found = False
    group_x = 0
    seen_nums = set()

    for line in lines:
        text = line["text"]

        if not found:
            if MY_GROUP in text:
                found = True
                group_x = line["x0"]
                print("Group found at X=" + str(group_x) + " text=[" + text + "]")
            continue

        if re.search(r"[ГТ]р\.\s*\d+\s*-\s*\d+", text):
            print("Next group reached: [" + text + "]")
            break

        if abs(line["x0"] - group_x) > 150:
            continue

        m = re.match(r"^([1-6])[\.\s]*(.+)", text)
        if not m:
            continue

        num = m.group(1)
        if num in seen_nums:
            continue
        seen_nums.add(num)

        subj_raw = m.group(2).strip()
        subj_raw = re.split(r"\s+[1-6]\s*[.\-]", subj_raw)[0].strip()

        subj = clean_subject(subj_raw)
        start, end = BELLS.get(num, ("--:--", "--:--"))
        if subj == "Разговоры о важном":
            start, end = "09:00", "10:00"

        pairs.append(
            {"num": int(num), "start": start, "end": end, "subject": subj}
        )

    pairs.sort(key=lambda p: p["num"])
    return pairs


def main():
    img_path = fetch_image()
    print("Using image: " + img_path)
    lines = ocr_lines(img_path)
    dump = "\n".join(l["text"] + " | x=" + str(l["x0"]) for l in lines)
    Path("ocr_dump.txt").write_text(dump, encoding="utf-8")

    pairs = parse_schedule(lines)

    msk = timezone(timedelta(hours=3))
    result = {
        "pairs": pairs,
        "last_updated": datetime.now(msk).strftime("%H:%M"),
    }
    Path("schedule.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("Pairs found: " + str(len(pairs)))
    for p in pairs:
        print("  " + str(p["num"]) + ". " + p["start"] + "-" + p["end"] + " " + p["subject"])


if __name__ == "__main__":
    main()
