import requests
import json
import re
from PIL import Image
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

# 1. Скачивание
image = download_image()

# 2. Сохраняем изображение для отладки
image.save("debug_image.jpg", "JPEG")
print(f"💾 Сохранено debug_image.jpg ({len(open('debug_image.jpg','rb').read())} байт)")

# 3. Пробуем разные режимы OCR
text = ""
psm_modes = [6, 3, 4, 11]
for psm in psm_modes:
    try:
        candidate = pytesseract.image_to_string(image, lang="rus+eng", config=f"--psm {psm}")
        if len(candidate) > len(text):
            text = candidate
            best_psm = psm
    except Exception as e:
        print(f"⚠️ PSM {psm} ошибка: {e}")

print(f"🏆 Лучший PSM: {best_psm}, распознано символов: {len(text)}")

# 4. Сохраняем распознанный текст для отладки
with open("ocr_debug.txt", "w", encoding="utf-8") as f:
    f.write(text)
print("💾 Сохранено ocr_debug.txt")

# 5. Выводим первые 30 строк в лог
lines = text.split('\n')
print(f"\n📄 Первые 30 строк распознанного текста:")
for i, line in enumerate(lines[:30]):
    print(f"  {i+1:3d}: [{line}]")

# 6. Ищем группу 11-11 (гибкий поиск)
schedule_lines = []
recording = False
group_found = False

# Ищем разные варианты написания группы
group_patterns = [
    r'11[-\s]*11',
    r'11\s*-\s*11',
    r'Гр\.\s*11[-\s]*11',
]

for line in lines:
    if not group_found:
        for pattern in group_patterns:
            if re.search(pattern, line):
                recording = True
                group_found = True
                print(f"\n🎯 Найдена группа в строке: [{line}]")
                break
        continue
    
    if recording:
        # Остановка при следующей группе
        if re.search(r'Гр\.\s*\d+[-\s]\d+', line) and not re.search(r'11[-\s]*11', line):
            break
        if line.strip():
            schedule_lines.append(line.strip())

print(f"\n📋 Строк расписания после группы: {len(schedule_lines)}")

pairs = []
pair_num = 1

for line in schedule_lines:
    time_match = re.search(r'(\d{2}:\d{2})\s*[-–]\s*(\d{2}:\d{2})\s+(.*)', line)
    if time_match:
        start_time, end_time, subj_raw = time_match.groups()
        subj = re.split(r'\s+[1-5]\s*\.', subj_raw)[0].strip()
        
        if not subj or subj in ['/', '-', '/-']:
            subj = "Окно"
        elif 'англ' in subj.lower() or 'немец' in subj.lower():
            subj = "Англ.яз."
        elif 'разговор' in subj.lower() and 'важн' in subj.lower():
            subj = "Разговоры о важном"
            start_time, end_time = "09:00", "10:00"
        elif 'информатика' in subj.lower():
            subj = "Информатика л\\з" if ('/' in subj or '\\' in subj) else "Информатика 27"
                
        pairs.append({
            "num": pair_num,
            "start": start_time,
            "end": end_time,
            "subject": subj
        })
        pair_num += 1

print(f"\n🎓 Найдено пар: {len(pairs)}")
for p in pairs:
    print(f"   {p['num']}. {p['start']}-{p['end']} {p['subject']}")

# 7. Если пар не найдено — создаём файл с ошибкой для отладки
if len(pairs) == 0:
    error_result = {
        "pairs": [],
        "last_updated": datetime.now(timezone(timedelta(hours=3))).strftime("%H:%M"),
        "error": "Группа 11-11 не найдена. Смотрите ocr_debug.txt",
        "debug_first_lines": lines[:20]
    }
    with open("schedule.json", "w", encoding="utf-8") as f:
        json.dump(error_result, f, ensure_ascii=False, indent=2)
    print("\n⚠️ Пары не найдены. Проверьте ocr_debug.txt")
else:
    msk_tz = timezone(timedelta(hours=3))
    result = {
        "pairs": pairs,
        "last_updated": datetime.now(msk_tz).strftime("%H:%M")
    }
    with open("schedule.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("\n✅ schedule.json успешно сгенерирован.")
