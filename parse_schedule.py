import requests
import json
import re
from PIL import Image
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

# Стандартное время пар (МСК)
STANDARD_TIMES = {
    1: ("08:30", "10:00"),
    2: ("10:10", "11:40"),
    3: ("12:30", "14:00"),
    4: ("14:10", "15:40"),
    5: ("15:50", "17:20"),
    6: ("17:30", "19:00"),
}

def download_image():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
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

def apply_business_rules(subj, pair_num):
    """Применяет бизнес-правила к названию предмета"""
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

# 2. OCR
text = pytesseract.image_to_string(image, lang="rus+eng", config="--psm 6")
print(f"📄 Распознано символов: {len(text)}")

# 3. Сохраняем для отладки
with open("ocr_debug.txt", "w", encoding="utf-8") as f:
    f.write(text)

lines = text.split('\n')

# 4. 🔧 Ищем группу 11-11 — принимаем и "Гр." и "Тр." (Tesseract путает Г/Т)
schedule_lines = []
recording = False
group_found = False

# [ГТ]р\. — означает "Гр." ИЛИ "Тр."
GROUP_PATTERN = r'[ГТ]р\.\s*11[-\s]*11'
NEXT_GROUP_PATTERN = r'[ГТ]р\.\s*\d+[-\s]\d+'

for line in lines:
    if not group_found:
        if re.search(GROUP_PATTERN, line):
            recording = True
            group_found = True
            print(f"🎯 Найдена группа: [{line}]")
            continue
        continue
    
    if recording:
        # Стоп при следующей группе (но не та же 11-11)
        if re.search(NEXT_GROUP_PATTERN, line) and not re.search(r'11[-\s]*11', line):
            print(f"🛑 Следующая группа: [{line}]")
            break
        if line.strip():
            schedule_lines.append(line.strip())

print(f"📋 Строк расписания: {len(schedule_lines)}")
for i, l in enumerate(schedule_lines[:15]):
    print(f"  {i+1}: [{l}]")

# 5. Парсинг пар
# Формат: "1.Литература 407" или "1. Биология 003"
pairs = []

for line in schedule_lines:
    match = re.match(r'^\s*(\d+)\.\s*(.+)$', line)
    if not match:
        continue
    
    num_str = match.group(1)
    rest = match.group(2).strip()
    
    try:
        num = int(num_str)
    except ValueError:
        continue
    
    # Отделяем предмет от аудитории (число в конце)
    subj_match = re.match(r'^(.+?)\s+(\d{2,4})\s*$', rest)
    if subj_match:
        subj_raw = subj_match.group(1).strip()
    else:
        subj_raw = rest
    
    # Стандартное время
    start_time, end_time = STANDARD_TIMES.get(num, ("--:--", "--:--"))
    
    # Бизнес-правила
    result = apply_business_rules(subj_raw, num)
    if isinstance(result, tuple):
        subj, start_time, end_time = result
    else:
        subj = result
    
    pairs.append({
        "num": num,
        "start": start_time,
        "end": end_time,
        "subject": subj
    })

print(f"\n🎓 Найдено пар: {len(pairs)}")
for p in pairs:
    print(f"   {p['num']}. {p['start']}-{p['end']} {p['subject']}")

# 6. Сохранение
msk_tz = timezone(timedelta(hours=3))
result = {
    "pairs": pairs,
    "last_updated": datetime.now(msk_tz).strftime("%H:%M"),
    "debug_lines": schedule_lines[:10]
}

with open("schedule.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)

if len(pairs) == 0:
    print("\n⚠️ Пары не найдены. Проверьте ocr_debug.txt")
else:
    print("\n✅ schedule.json успешно сгенерирован.")
