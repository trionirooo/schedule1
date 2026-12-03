import requests
import json
import re
from PIL import Image
import pytesseract
from datetime import datetime, timezone, timedelta
import io
import sys

# Оригинальный URL расписания
ORIGINAL_URL = "https://psksht.ru/rasp/rasp.jpg?no_cache=971388"

# Список прокси-зеркал (пробуем по порядку)
PROXIES = [
    f"https://images.weserv.nl/?url={ORIGINAL_URL}",
    f"https://corsproxy.io/?{ORIGINAL_URL}",
    f"https://api.allorigins.win/raw?url={ORIGINAL_URL}",
    ORIGINAL_URL,  # Прямое скачивание (GitHub Actions IP может не блокироваться)
]

def download_image():
    """Пытается скачать изображение через несколько прокси"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
    for proxy_url in PROXIES:
        print(f"🔄 Пробую: {proxy_url[:60]}...")
        try:
            response = requests.get(proxy_url, headers=headers, timeout=15)
            response.raise_for_status()
            
            # Проверяем, что это действительно изображение
            content_type = response.headers.get("Content-Type", "").lower()
            if "image" not in content_type and len(response.content) < 10000:
                print(f"⚠️  Подозрительный ответ (тип: {content_type}, размер: {len(response.content)})")
                continue
            
            # Проверяем, что PIL может открыть файл
            img = Image.open(io.BytesIO(response.content))
            img.verify()  # Проверка целостности
            
            # Пересоздаём Image после verify (verify закрывает файл)
            img = Image.open(io.BytesIO(response.content))
            print(f"✅ Успешно скачано через: {proxy_url[:60]}...")
            print(f"📐 Размер изображения: {img.size}")
            return img
            
        except Exception as e:
            print(f"❌ Ошибка с {proxy_url[:40]}: {e}")
            continue
    
    print("💥 Не удалось скачать изображение ни через один прокси!")
    sys.exit(1)

# 1. Скачивание изображения
image = download_image()

# 2. OCR с русским и английским языком
text = pytesseract.image_to_string(image, lang="rus+eng", config="--psm 6")

print(f"📄 Распознано {len(text)} символов")

lines = text.split('\n')
schedule_lines = []
recording = False

for line in lines:
    if "11-11" in line or "Гр. 11-11" in line:
        recording = True
        continue
    if recording:
        if re.search(r'Гр\.\s*\d+-\d+', line):
            break
        if line.strip():
            schedule_lines.append(line.strip())

print(f"📋 Найдено строк расписания: {len(schedule_lines)}")

pairs = []
pair_num = 1

for line in schedule_lines:
    time_match = re.search(r'(\d{2}:\d{2})\s*[-–]\s*(\d{2}:\d{2})\s+(.*)', line)
    if time_match:
        start_time, end_time, subj_raw = time_match.groups()
        
        # Очистка от мусора Tesseract
        subj = re.split(r'\s+[1-5]\s*\.', subj_raw)[0].strip()
        
        # Бизнес-правила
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

print(f"🎓 Найдено пар: {len(pairs)}")
for p in pairs:
    print(f"   {p['num']}. {p['start']}-{p['end']} {p['subject']}")

msk_tz = timezone(timedelta(hours=3))
result = {
    "pairs": pairs,
    "last_updated": datetime.now(msk_tz).strftime("%H:%M")
}

with open("schedule.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)

print("✅ schedule.json успешно сгенерирован.")
