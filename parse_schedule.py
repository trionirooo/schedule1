import requests
import json
import re
from PIL import Image
import pytesseract
from datetime import datetime, timezone, timedelta
import io

# 1. Скачивание через прокси-зеркало (обход блокировки)
IMAGE_URL = "https://images.weserv.nl/?url=psksht.ru/rasp/rasp.jpg?no_cache=971388"
response = requests.get(IMAGE_URL, timeout=10)
image = Image.open(io.BytesIO(response.content))

# 2. OCR с русским и английским языком
text = pytesseract.image_to_string(image, lang="rus+eng", config="--psm 6")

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

msk_tz = timezone(timedelta(hours=3))
result = {
    "pairs": pairs,
    "last_updated": datetime.now(msk_tz).strftime("%H:%M")
}

with open("schedule.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)

print("✅ schedule.json успешно сгенерирован.")
