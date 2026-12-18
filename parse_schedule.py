import json
import re
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from time import time_ns

import pytesseract
import requests
from PIL import Image

MY_GROUP = '11-11'
MSK = timezone(timedelta(hours=3))
BELLS = {
    1: ('08:30', '10:00'),
    2: ('10:10', '11:40'),
    3: ('12:30', '14:00'),
    4: ('14:10', '15:40'),
    5: ('15:50', '17:20'),
    6: ('17:30', '19:00'),
}
MONTHS = 'января февраля марта апреля мая июня июля августа сентября октября ноября декабря'.split()
WEEK = 'понедельник вторник среда четверг пятница суббота воскресенье'.split()
GROUP = re.compile(r'[гт][рp]\.?\s*(\d{2})\s*-\s*(\d{2})', re.I)


def fetch_image():
    source = f'psksht.ru/rasp/rasp.jpg?no_cache={time_ns()}'
    for prefix in ('https://', 'https://images.weserv.nl/?url=', 'https://wsrv.nl/?url='):
        try:
            response = requests.get(prefix + source, timeout=30, headers={
                'User-Agent': 'Mozilla/5.0', 'Referer': 'https://psksht.ru/rasp/',
            })
            response.raise_for_status()
            with Image.open(BytesIO(response.content)) as image:
                return image.convert('L')
        except (requests.RequestException, OSError) as exc:
            print('Download error:', exc)
    raise RuntimeError('No schedule image')


def normalize(text):
    return re.sub('[‐‑–—−]', '-', text).replace('|', ' ').strip()


def parse_date(header):
    text = ' '.join(normalize(header).lower().split())
    numeric = re.search(r'\b(\d{1,2})[./](\d{1,2})[./](20\d\d)\b', text)
    if numeric:
        day, month, year = map(int, numeric.groups())
    else:
        dm = re.search(r'\b(\d{1,2})\s*(' + '|'.join(MONTHS) + r')\b', text)
        years = re.search(r'\b(20\d\d)(?:\s*[-/]\s*(20\d\d))?', text)
        if not dm or not years:
            raise ValueError('Missing schedule date: ' + text)
        day = int(dm[1])
        month = MONTHS.index(dm[2]) + 1
        year = int(years[1])
        if years[2]:
            if int(years[2]) != year + 1:
                raise ValueError('Invalid academic year')
            if month < 9:
                year += 1
    result = date(year, month, day)
    for i, name in enumerate(WEEK):
        if name in text and result.weekday() != i:
            raise ValueError('Weekday does not match date')
    return result


def first_two_rules(strip, coverage):
    # Count dark pixels per scanline. Merge adjacent pixels of thick rules.
    edges = []
    for y in range(strip.height):
        row = strip.crop((0, y, strip.width, y + 1))
        if sum(row.histogram()[:216]) >= strip.width * coverage:
            if not edges or y > edges[-1] + 2:
                if edges:
                    return edges[-1], y
            edges.append(y)
    raise ValueError('Missing table borders')


def crop_table(image):
    # Locate the printed cell BEFORE OCR, so even glued words cannot cross columns.
    w, h = image.size
    top, bottom = first_two_rules(image.crop((0, 0, w, h // 3)), 0.65)
    strip = image.crop((0, top + 2, w, bottom - 2))
    left, right = first_two_rules(strip.transpose(Image.Transpose.TRANSPOSE), 0.8)
    if not (0 < top < h * .15 and bottom - top < h * .13
            and left < w * .15 and .16 * w < right - left < .31 * w):
        raise ValueError('Unexpected table layout')
    return image.crop((0, 0, w, top - 3)), image.crop((left + 3, top + 3, right - 3, bottom - 3))


def extract_room_and_base(raw):
    text = GROUP.split(raw, maxsplit=1)[0]
    text = re.split(r'[1-6][.)]\s*[А-ЯЁ]', text, maxsplit=1)[0].strip()
    text = re.sub(r'(?<=\d)\s*[А-ЯЁ][а-яё]{2,}.*$', '', text)
    match = re.search(r'(?:каб\.?\s*)?\(?(?<!\d)(\d{2,4})\)?[.,\s]*$', text, re.I)
    if not match:
        return text.strip(), None
    base = text[:match.start()].strip()
    return base, match[1]


def apply_rules(base, room):
    s = (base or '').lower()
    if not s or re.fullmatch(r'[-/\\\s.]+', s):
        return 'Окно', None, None
    if 'разговор' in s and 'важн' in s:
        return 'Разговоры о важном', room, ('09:00', '10:00')
    if 'англ' in s or 'немец' in s:
        return 'Англ.яз.', room, None
    if 'информатик' in s:
        if '/' in base or '\\' in base:
            return 'Информатика л/з', room, None
        return 'Информатика 27', room, None
    return re.sub(r'([а-яё])([А-ЯЁ][а-яё])', r'\1 \2', base), room, None


def parse_schedule(text):
    lines = [' '.join(line.split()) for line in normalize(text).splitlines() if line.strip()]
    header = GROUP.fullmatch(lines[0]) if lines else None
    if not header or '-'.join(header.groups()) != MY_GROUP:
        raise ValueError('Expected upper-left group ' + MY_GROUP)
    pairs = []
    previous = 0
    for line in lines[1:]:
        if GROUP.match(line):
            break
        if 'обед' in line.lower():
            continue
        match = re.fullmatch(r'([1-6])\s*[.)]\s*(.+)', line)
        if not match:
            raise ValueError('Unrecognized line: ' + line)
        num = int(match[1])
        if previous and num != previous + 1:
            raise ValueError('Missing or duplicate lesson')
        base, room = extract_room_and_base(match[2])
        subject, room, override = apply_rules(base, room)
        if not base or not re.search('[А-Яа-яЁё]{2}', subject):
            raise ValueError('Invalid subject: ' + line)
        if previous == 2 and num == 3:
            pairs.append(dict(num=0, start=BELLS[2][1], end=BELLS[3][0], subject='Обед', room=None))
        start, end = override or BELLS[num]
        if room and not subject.endswith(' ' + room):
            subject += f' ({room})'
        pairs.append(dict(num=num, start=start, end=end, subject=subject, room=room))
        previous = num
    if not any(p['num'] and p['subject'] != 'Окно' for p in pairs):
        raise ValueError('No lessons')
    return pairs


def ocr(image, scale):
    enlarged = image.resize((image.width * scale, image.height * scale), Image.Resampling.LANCZOS)
    return pytesseract.image_to_string(enlarged, lang='rus', config='--psm 6')


def recognize(image):
    header, cell = crop_table(image)
    for scale in (2, 3):
        try:
            return parse_date(ocr(header, scale)), parse_schedule(ocr(cell, scale))
        except ValueError as exc:
            print('OCR:', exc)
    raise ValueError('Unable to verify schedule')


def update(image, path=Path('schedule.json')):
    day, pairs = recognize(image)
    now = datetime.now(MSK)
    old = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    if day < now.date() or day.isoformat() < old.get('date', ''):
        raise ValueError('Stale schedule: ' + day.isoformat())
    result = dict(group=MY_GROUP, date=day.isoformat(), pairs=pairs)
    if old.get('updated_at') and all(old.get(k) == v for k, v in result.items()):
        print('Schedule unchanged')
        return
    result.update(updated_at=now.isoformat(timespec='seconds'), last_updated=now.strftime('%H:%M'))
    tmp = path.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)
    print(result)


if __name__ == '__main__':
    update(fetch_image())
