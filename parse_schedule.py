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

def find_and_crop_group_area(img):
    """
    Находит область с группой 11-11 и обрезает изображение до этой области.
    Возвращает обрезанное изображение.
    """
    # Получаем координаты всех слов
    data = pytesseract.image_to_data(img, lang="rus+eng", output_type=pytesseract.Output.DICT)
    
    # Ищем "11-11" или "11" "11"
    target_x = None
    target_y = None
    target_w = None
    target_h = None
    
    for i, text in enumerate(data['text']):
        # Ищем "11-11" или просто "11" (может быть разбито на два слова)
        if re.search(r'11[-\s]*11', text) or (text == '11' and i + 1 < len(data['text']) and data['text'][i+1] == '11'):
            target_x = data['left'][i]
            target_y = data['top'][i]
            target_w = data['width'][i]
            target_h = data['height'][i]
            
            # Если "11" разбито на два слова, объединяем
            if text == '11' and i + 1 < len(data['text']) and data['text'][i+1] == '11':
                target_w = data['left'][i+1] + data['width'][i+1] - target_x
                target_h = max(target_h, data['height'][i+1])
            
            print(f"🎯 Найдено '11-11' на координатах: x={target_x}, y={target_y}, w={target_w}, h={target_h}")
            break
    
    if target_x is None:
        print("❌ Не удалось найти '11-11' на изображении")
        return None
    
    # Определяем область для обрезки (с запасом)
    # Берём область начиная с найденных координат, шириной ~1/3 изображения (левая колонка)
    img_width, img_height = img.size
    
    # Левая граница — немного левее найденного текста
    left = max(0, target_x - 50)
    # Верхняя граница — немного выше
    top = max(0, target_y - 20)
    # Правая граница — примерно 1/3 ширины изображения (одна колонка)
    right = min(img_width, left + img_width // 3)
    # Нижняя граница — до конца изображения
    bottom = img_height
    
    print(f"✂️  Обрезаем: left={left}, top={top}, right={right}, bottom={bottom}")
    
    # Обрезаем изображение
    cropped = img.crop((left, top, right, bottom))
    return cropped

def preprocess_image(img):
    if img.mode != 'RGB':
        img = img.convert('RGB')
    img = img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
    enhancer = ImageEnhance.Contrast(img)
    img = enhancer.enhance(1.5)
    enhancer = ImageEnhance.Sharpness(img)
    img = enhancer.enhance(2.0)
    return img

def apply_business_rules(subj):
    subj_lower = subj.lower()
    
    if not subj or subj in ['/', '-', '/-', '—', 'окно']:
        return "Окно"
    
    if 'разговор' in subj_lower and 'важн' in subj_lower:
        return "Разговоры о важном"
    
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

# 2. 🔧 Находим и обрезаем область с группой 11-11
cropped_image = find_and_crop_group_area(image)

if cropped_image is None:
    print("❌ Не удалось найти группу 11-11")
    result = {
        "pairs": [],
        "last_updated": datetime.now(timezone(timedelta(hours=3))).strftime("%H:%M"),
        "error": "Группа не найдена на изображении"
    }
    with open("schedule.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    sys.exit(0)

cropped_image.save("debug_cropped.jpg", "JPEG")
print(f"💾 Сохранено debug_cropped.jpg")

# 3. Предобработка обрезанного изображения
image_processed = preprocess_image(cropped_image)
image_processed.save("debug_processed.jpg", "JPEG")

# 4. OCR только обрезанной области
text = pytesseract.image_to_string(image_processed, lang="rus+eng", config="--psm 6")
print(f"📄 Распознано символов: {len(text)}")

with open("ocr_debug.txt", "w", encoding="utf-8") as f:
    f.write(text)

lines = text.split('\n')

print(f"\n📄 Распознанный текст:")
for i, line in enumerate(lines[:20]):
    print(f"  {i+1}: [{line}]")

# 5. Парсинг пар (теперь текст чистый, без склеенных колонок)
pairs = []

for line in lines:
    # Формат: "1.-" или "1.Литература 407"
    match = re.match(r'^\s*(\d+)\.\s*(.+)$', line)
    if not match:
        continue
    
    pair_num = int(match.group(1))
    rest = match.group(2).strip()
    
    # Если прочерк
    if rest == '-' or rest == '—':
        subj = "Окно"
    else:
        # Отделяем предмет от аудитории
        subj_match = re.match(r'^(.+?)\s+(\d{2,4})\s*$', rest)
        if subj_match:
            subj_raw = subj_match.group(1).strip()
        else:
            subj_raw = rest
        
        subj = apply_business_rules(subj_raw)
    
    start_time, end_time = STANDARD_TIMES.get(pair_num, ("--:--", "--:--"))
    
    # Разговоры о важном — особое время
    if subj == "Разговоры о важном":
        start_time, end_time = "09:00", "10:00"
    
    pairs.append({
        "num": pair_num,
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
    "last_updated": datetime.now(msk_tz).strftime("%H:%M")
}

with open("schedule.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)

if len(pairs) == 0:
    print("\n⚠️ Пары не найдены")
else:
    print("\n✅ schedule.json успешно сгенерирован.")
