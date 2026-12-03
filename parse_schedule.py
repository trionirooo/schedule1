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
    1: ("08:30", "10:00"),
    2: ("10:10", "11:40"),
    3: ("12:30", "14:00"),
    4: ("14:10", "15:40"),
    5: ("15:50", "17:20"),
    6: ("17:30", "19:00"),
}

def download_image():
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    
    for proxy_url in PROXIES:
        print(f"🔄 Пробую: {proxy_url[:60]}...")
        try:
            response = requests.get(proxy_url, headers=headers, timeout=15)
            response.raise_for_status()
            
            content_type = response.headers.get("Content-Type", "").lower()
            if "image" not in content_type and len(response.content) < 10000:
                print(f"⚠️  Подозрительный ответ (тип: {content_type}, размер: {len(response.content)})")
                continue
            
            img = Image.open(io.BytesIO(response.content))
            img.verify()
            img = Image.open(io.BytesIO(response.content))
            
            print(f"✅ Скачано через: {proxy_url[:60]}...")
            print(f"📐 Размер: {img.size}, режим: {img.mode}")
            return img
            
        except Exception as e:
            print(f"❌ Ошибка с {proxy_url[:40]}: {e}")
            continue
    
    print("💥 Не удалось скачать изображение!")
    sys.exit(1)

def preprocess_image(img):
    if img.mode != 'RGB':
        img = img.convert('RGB')
    img = img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
    enhancer = ImageEnhance.Contrast(img)
    img = enhancer.enhance(1.5)
    enhancer = ImageEnhance.Sharpness(img)
    img = enhancer.enhance(2.0)
    return img

def apply_business_rules(subj, pair_num):
    subj_lower = subj.lower()
    
    if not subj or subj in ['/', '-', '/-', '—', 'окно']:
        return "Окно"
    
    if 'разговор' in subj_lower and 'важн' in subj_lower:
        return "Разговоры о важном", "09:00", "10:00"
    
    if 'англ' in subj_lower or 'немец' in subj_lower:
        return "Англ.яз."
    
    if 'информатик' in subj_lower:
        if '/' in subj or '\\' in subj:
            return "Информатика л\\з"
        else:
            return "Информатика 27"
    
    return subj

# 1. Скачивание
image = download_image()
image.save("debug_original.jpg", "JPEG")

# 2. Предобработка
image_processed = preprocess_image(image)
image_processed.save("debug_processed.jpg", "JPEG")

# 3. OCR
text = pytesseract.image_to_string(image_processed, lang="rus+eng", config="--psm 6")
print(f"📄 Распознано символов: {len(text)}")

with open("ocr_debug.txt", "w", encoding="utf-8") as f:
    f.write(text)

lines = text.split('\n')

# 4. 🔧 НОВАЯ ЛОГИКА: находим индекс строки с группой 11-11
group_index = -1
for i, line in enumerate(lines):
    # Ищем "11-11" или "11 11" в строке
    if re.search(r'11[-\s]*11', line):
        group_index = i
        print(f"🎯 Найдена группа на строке {i+1}: [{line}]")
        break

if group_index == -1:
    print("❌ Группа 11-11 не найдена!")
    result = {
        "pairs": [],
        "last_updated": datetime.now(timezone(timedelta(hours=3))).strftime("%H:%M"),
        "error": "Группа не найдена",
        "debug": {"first_30_lines": lines[:30]}
    }
    with open("schedule.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    sys.exit(0)

# 5. Собираем строки ПОСЛЕ группы до следующей группы
schedule_lines = []
for i in range(group_index + 1, len(lines)):
    line = lines[i]
    
    # Проверяем, не началась ли следующая группа
    # Ищем паттерн: "Тр." или "Гр." + цифры-цифры (но не 11-11)
    if re.search(r'[ГТ]р\.\s*\d+[-\s]\d+', line) and not re.search(r'11[-\s]*11', line):
        print(f"🛑 Следующая группа на строке {i+1}: [{line}]")
        break
    
    # Добавляем непустые строки
    if line.strip():
        schedule_lines.append(line.strip())

print(f"📋 Найдено строк расписания: {len(schedule_lines)}")
for i, l in enumerate(schedule_lines[:20]):
    print(f"  {i+1}: [{l}]")

# 6. Парсинг пар
pairs = []

for line in schedule_lines:
    # Формат: "1.-" или "1.Литература 407" или "2.Математика 113"
    match = re.match(r'^\s*(\d+)\.\s*(.+)$', line)
    if not match:
        continue
    
    num_str = match.group(1)
    rest = match.group(2).strip()
    
    try:
        num = int(num_str)
    except ValueError:
        continue
    
    # Если просто прочерк — это окно
    if rest == '-' or rest == '—':
        subj = "Окно"
    else:
        # Отделяем предмет от аудитории
        subj_match = re.match(r'^(.+?)\s+(\d{2,4})\s*$', rest)
        if subj_match:
            subj_raw = subj_match.group(1).strip()
        else:
            subj_raw = rest
        
        # Бизнес-правила
        result = apply_business_rules(subj_raw, num)
        if isinstance(result, tuple):
            subj, start_time, end_time = result
        else:
            subj = result
    
    start_time, end_time = STANDARD_TIMES.get(num, ("--:--", "--:--"))
    
    pairs.append({
        "num": num,
        "start": start_time,
        "end": end_time,
        "subject": subj
    })

print(f"\n🎓 Найдено пар: {len(pairs)}")
for p in pairs:
    print(f"   {p['num']}. {p['start']}-{p['end']} {p['subject']}")

# 7. Сохранение
msk_tz = timezone(timedelta(hours=3))
result = {
    "pairs": pairs,
    "last_updated": datetime.now(msk_tz).strftime("%H:%M"),
    "debug": {
        "group_index": group_index,
        "schedule_lines_count": len(schedule_lines),
        "schedule_lines_sample": schedule_lines[:10]
    }
}

with open("schedule.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)

if len(pairs) == 0:
    print("\n⚠️ Пары не найдены")
else:
    print("\n✅ schedule.json успешно сгенерирован.")
