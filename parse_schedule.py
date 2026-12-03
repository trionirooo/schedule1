import requests
import json
import re
from PIL import Image, ImageEnhance
import pytesseract
from datetime import datetime, timezone, timedelta
import io
import sys

ORIGINAL_URL = "https://psksht.ru/rasp/rasp.jpg?no_cache=971388"

PROXIES = [
    f"https://images.weserv.nl/?url={ORIGINAL_URL}",
    f"https://corsproxy.io/?{ORIGINAL_URL}",
    f"https://api.allorigins.win/raw?url={ORIGINAL_URL}",
    ORIGINAL_URL,
]

STANDARD_TIMES = {
    1: ("08:30", "10:00"), 2: ("10:10", "11:40"), 3: ("12:30", "14:00"),
    4: ("14:10", "15:40"), 5: ("15:50", "17:20"), 6: ("17:30", "19:00"),
}

def download_image():
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    for proxy_url in PROXIES:
        print(f"🔄 Пробую: {proxy_url[:55]}...")
        try:
            response = requests.get(proxy_url, headers=headers, timeout=15)
            response.raise_for_status()
            ct = response.headers.get("Content-Type", "").lower()
            if "image" not in ct and len(response.content) < 10000:
                continue
            img = Image.open(io.BytesIO(response.content)); img.verify()
            img = Image.open(io.BytesIO(response.content))
            print(f"✅ Скачано. Размер: {img.size}")
            return img
        except Exception as e:
            print(f"❌ {e}")
    print("💥 Не удалось скачать!"); sys.exit(1)

def preprocess(img):
    if img.mode != 'RGB': img = img.convert('RGB')
    img = img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
    img = ImageEnhance.Contrast(img).enhance(1.5)
    img = ImageEnhance.Sharpness(img).enhance(2.0)
    return img

def crop_left_column(img):
    """Жёсткий кроп левых 20% изображения — только колонка 11-11."""
    W, H = img.size
    crop_width = int(W * 0.20)  # 20% ширины
    print(f"✂️  Кроп: x[0..{crop_width}] y[0..{H}] (20% ширины)")
    return img.crop((0, 0, crop_width, H))

def apply_business_rules(subj):
    s = subj.lower()
    if not subj or subj in ['/', '-', '/-', '—', 'окно']:
        return "Окно"
    if 'разговор' in s and 'важн' in s:
        return "Разговоры о важном"
    if 'англ' in s or 'немец' in s:
        return "Англ.яз."
    if 'информатик' in s:
        return "Информатика л\\з" if ('/' in subj or '\\' in subj) else "Информатика 27"
    return subj

# 1. Скачивание + предобработка
image = download_image()
image.save("debug_original.jpg", "JPEG")
image_processed = preprocess(image)

# 2. 🔧 Жёсткий кроп левой колонки
cropped = crop_left_column(image_processed)
cropped.save("debug_cropped.jpg", "JPEG")

# 3. OCR только левой колонки
text = pytesseract.image_to_string(cropped, lang="rus+eng", config="--psm 6")
with open("ocr_debug.txt", "w", encoding="utf-8") as f:
    f.write(text)
lines = [l.strip() for l in text.split('\n') if l.strip()]
print(f"📄 Строк в левой колонке: {len(lines)}")
for l in lines[:15]:
    print(f"   [{l}]")

# 4. Парсинг пар
pairs = []
for line in lines:
    m = re.match(r'^(\d+)\s*[.\-]\s*(.+)$', line)
    if not m:
        continue
    num = int(m.group(1))
    rest = m.group(2).strip()

    # Режем склейку колонок
    rest = re.split(r'\s+[1-5]\s*[.\-]', rest)[0].strip()

    # Убираем аудиторию
    subj_match = re.match(r'^(.+?)\s+\d{2,4}\s*$', rest)
    subj_raw = subj_match.group(1).strip() if subj_match else rest

    subj = apply_business_rules(subj_raw)
    start, end = STANDARD_TIMES.get(num, ("--:--", "--:--"))
    if subj == "Разговоры о важном":
        start, end = "09:00", "10:00"
    pairs.append({"num": num, "start": start, "end": end, "subject": subj})

print(f"\n🎓 Пар для 11-11: {len(pairs)}")
for p in pairs:
    print(f"   {p['num']}. {p['start']}-{p['end']} {p['subject']}")

# 5. Сохранение
msk = timezone(timedelta(hours=3))
result = {"pairs": pairs, "last_updated": datetime.now(msk).strftime("%H:%M")}
with open("schedule.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
print("✅ schedule.json готов." if pairs else "⚠️ Пар нет — смотрите debug_cropped.jpg")
