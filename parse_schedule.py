import json, re, requests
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
    "1": "08:30-10:00", "2": "10:10-11:40",
    "3": "12:30-14:00", "4": "14:10-15:40", 
    "5": "15:50-17:20", "6": "17:30-19:00"
}

def try_download(url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "image/*",
        "Referer": "https://psksht.ru/rasp/"
    }
    try:
        r = requests.get(url, headers=headers, timeout=30, allow_redirects=True)
        r.raise_for_status()
        if len(r.content) < 10000:
            return None
        Path("schedule_downloaded.jpg").write_bytes(r.content)
        return "schedule_downloaded.jpg"
    except Exception:
        return None

def fetch_image():
    for name in ["rasp.jpg", "schedule.png", "schedule_downloaded.jpg"]:
        if Path(name).exists():
            return name
    for url in URLS:
        path = try_download(url)
        if path: 
            return path
    raise SystemExit("Картинка не найдена")

def ocr_lines(img_path):
    img = Image.open(img_path).convert("L")
    w, h = img.size
    img = img.resize((w * 2, h * 2), Image.LANCZOS)
    data = pytesseract.image_to_data(img, lang="rus+eng", config="--psm 6", output_type=pytesseract.Output.DICT)
    buckets = {}
    for i, txt in enumerate(data["text"]):
        txt = txt.strip()
        if not txt: continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        buckets.setdefault(key, []).append({"t": txt, "x": data["left"][i], "y": data["top"][i]})
    lines = []
    for words in buckets.values():
        words.sort(key=lambda w: w["x"])
        lines.append({"text": " ".join(w["t"] for w in words), "x0": min(w["x"] for w in words), "y0": min(w["y"] for w in words)})
    lines.sort(key=lambda r: (r["y0"], r["x0"]))
    return lines

def parse_schedule(lines):
    pairs = []
    found = False
    group_x = 0
    pair_count = 0
    MAX_PAIRS = 36  # 6 дней × 6 пар максимум
    
    for line in lines:
        text = line["text"]
        
        if not found and MY_GROUP in text:
            found = True
            group_x = line["x0"]
            print(f"🎯 Найдена группа 11-11 на X={group_x}")
            continue
        
        if found:
            # Стоп при заголовке новой группы
            if re.search(r'[ГТ]р\.\s*\d+', text):
                print(f"🛑 Новая группа: {text}")
                break
            
            # ★ ИСПРАВЛЕНО: порог 100px вместо 300 (после resize×2)
            if abs(line["x0"] - group_x) > 100:
                continue
            
            # Лимит пар
            if pair_count >= MAX_PAIRS:
                break
                
            m = re.match(r"^([1-6])[\.\s]*(.+)", text)
            if m:
                num = m.group(1)
                subj_raw = m.group(2).strip()
                subj_raw = re.split(r'\s+[1-6]\s*\.', subj_raw)[0].strip()
                
                subj_lower = subj_raw.lower()
                time_str = BELLS.get(num, "")
                
                if "разговор" in subj_lower and "важн" in subj_lower:
                    subj = "Разговоры о важном"
                    time_str = "09:00-10:00"
                elif subj_raw in ["-", "/-", "/--", ".", "..", ","] or not subj_raw:
                    subj = "Окно"
                elif "англ" in subj_lower or "немец" in subj_lower:
                    subj = "Англ.яз."
                elif "информатика" in subj_lower:
                    subj = "Информатика л\\з" if ('/' in subj_raw or '\\' in subj_raw) else "Информатика 27"
                else:
                    subj = re.sub(r"^[^а-яА-Яa-zA-Z]+", "", subj_raw)
                    # Убираем аудиторию (число в конце)
                    subj = re.sub(r"\s+\d{2,4}$", "", subj).strip()
                    
                pairs.append({"num": int(num), "start": time_str.split("-")[0], "end": time_str.split("-")[1], "subject": subj})
                pair_count += 1
    
    return pairs

def main():
    img_path = fetch_image()
    lines = ocr_lines(img_path)
    Path("ocr_dump.txt").write_text("\n".join(l["text"] for l in lines), encoding="utf-8")
    pairs = parse_schedule(lines)
    
    msk = timezone(timedelta(hours=3))
    result = {"pairs": pairs, "last_updated": datetime.now(msk).strftime("%H:%M")}
    Path("schedule.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ Найдено пар: {len(pairs)}")
    for p in pairs[:10]:
        print(f"   {p['
                    
