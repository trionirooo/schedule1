import requests
import json
import re
from PIL import Image, ImageEnhance
import pytesseract
from datetime import datetime, timezone, timedelta
import io
import sys
import base64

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

def preprocess_image(img):
    """Улучшает изображение для лучшего OCR"""
    # Конвертируем в RGB если нужно
    if img.mode != 'RGB':
        img = img.convert('RGB')
    
    # Увеличиваем размер в 2 раза для лучшего распознавания
    img = img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
    
    # Увеличиваем контраст
    enhancer = ImageEnhance.Contrast(img)
    img = enhancer.enhance(1.5)
    
    # Увеличиваем резкость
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

# 2. Сохраняем оригинал для отладки
image.save("debug_original.jpg", "JPEG")
print(f"💾 Сохранено debug_original.jpg")

# 3. Предобработка
image_processed = preprocess_image(image)
image_processed.save("debug_processed.jpg", "JPEG")
print(f"💾 Сохранено debug_processed.jpg (улучшенное)")

# 4. OCR с разными режимами
texts = {}
for psm in [6, 3, 4, 11, 12]:
    try:
        text = pytesseract.image_to_string(image_processed, lang="rus+eng", config=f"--psm {psm}")
        texts[psm] = text
        print(f"📝 PSM {psm}: {len(text)} символов")
    except Exception as e:
        print(f"⚠️ PSM {psm} ошибка: {e}")

# Выбираем текст с наибольшим количеством символов
best_psm = max(texts.keys(), key=lambda k: len(texts[k]))
text = texts[best_psm]
print(f"🏆 Лучший PSM: {best_psm}")

# 5. Сохраняем весь текст
with open("ocr_debug.txt", "w", encoding="utf-8") as f:
    f.write(text)
print(f"💾 Сохранено ocr_debug.txt ({len(text)} символов)")

# 6. Выводим первые 50 строк
lines = text.split('\n')
print(f"\n📄 Первые 50 строк:")
for i, line in enumerate(lines[:50]):
    print(f"  {i+1:3d}: [{line}]")

# 7. Ищем группу 11-11 (гибкий поиск)
schedule_lines = []
recording = False
group_found = False

# Ищем любые упоминания 11-11
for i, line in enumerate(lines):
    # Проверяем разные варианты написания
    if re.search(r'11[-\s]*11', line):
        print(f"\n🔍 Найдено '11-11' в строке {i+1}: [{line}]")
        
        # Проверяем, есть ли перед этим "Гр." или "Тр."
        if re.search(r'[ГТ]р\.', line, re.IGNORECASE):
            recording = True
            group_found = True
            print(f"✅ Найдена группа с префиксом: [{line}]")
            continue
        else:
            # Может быть просто "11-11" без "Гр."
            # Проверяем контекст
            print(f"⚠️  Найдено '11-11' но без 'Гр./Тр.': [{line}]")
            # Всё равно начинаем запись
            recording = True
            group_found = True
            continue
    
    if recording:
        # Стоп при следующей группе
        if re.search(r'[ГТ]р\.\s*\d+[-\s]\d+', line, re.IGNORECASE) and not re.search(r'11[-\s]*11', line):
            print(f"🛑 Следующая группа: [{line}]")
            break
        if line.strip():
            schedule_lines.append(line.strip())

print(f"\n📋 Строк расписания: {len(schedule_lines)}")

# 8. Парсинг пар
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
    
    subj_match = re.match(r'^(.+?)\s+(\d{2,4})\s*$', rest)
    if subj_match:
        subj_raw = subj_match.group(1).strip()
    else:
        subj_raw = rest
    
    start_time, end_time = STANDARD_TIMES.get(num, ("--:--", "--:--"))
    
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

# 9. Сохранение с полной диагностикой
msk_tz = timezone(timedelta(hours=3))
result = {
    "pairs": pairs,
    "last_updated": datetime.now(msk_tz).strftime("%H:%M"),
    "debug": {
        "group_found": group_found,
        "schedule_lines_count": len(schedule_lines),
        "schedule_lines_sample": schedule_lines[:10],
        "first_30_lines": lines[:30],
        "total_text_length": len(text),
        "best_psm": best_psm
    }
}

with open("schedule.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)

if len(pairs) == 0:
    print("\n⚠️ Пары не найдены. Смотрите debug в schedule.json")
else:
    print("\n✅ schedule.json успешно сгенерирован.")
