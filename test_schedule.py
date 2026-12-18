import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

import parse_schedule as s


class ScheduleTests(unittest.TestCase):
    def test_actual_layout(self):
        pairs = s.parse_schedule('Гр. 11-11\n1. Разговоры о важном\n2. География427\n3. География 427\n4.Информатика —/ 27')
        self.assertEqual([p['num'] for p in pairs], [1, 2, 0, 3, 4])
        self.assertEqual(pairs[0]['start'], '09:00')
        self.assertEqual(pairs[1]['room'], '427')
        self.assertEqual(pairs[2], dict(num=0, subject='Обед', start='11:40', end='12:30', room=None))
        self.assertEqual(pairs[-1]['subject'], 'Информатика л/з (27)')

    def test_neighbors(self):
        pairs = s.parse_schedule('тр.11–11\n1. История318Гр.12-11\n2. Английский язык 03\nГр.32-12\n3. Химия 304')
        self.assertEqual([p['subject'] for p in pairs], ['История (318)', 'Англ.яз. (03)'])

    def test_informatics(self):
        self.assertEqual(s.parse_schedule('гр.11-11\n1. Информатика 27')[0]['subject'], 'Информатика 27')
        self.assertEqual(s.apply_rules('Информатика \\--', '27')[0], 'Информатика л/з')

    def test_crop(self):
        image = Image.new('L', (1000, 1400), 255)
        draw = ImageDraw.Draw(image)
        for y in (60, 160, 260):
            draw.line((50, y, 950, y), 100)
        for x in (50, 275, 500):
            draw.line((x, 60, x, 260), 100)
        draw.point((265, 90), 80)
        draw.point((281, 90), 0)
        draw.point((90, 170), 0)
        _, cell = s.crop_table(image)
        self.assertEqual(cell.getextrema(), (80, 255))

    def test_bad_ocr(self):
        for text in ('Гр. 11-12\n1. История', 'Гр. 11-11', 'Гр.11-11\n1. Окно',
                     'Гр.11-11\n1. История\n3. Химия', 'Гр.11-11\n1. 427'):
            with self.assertRaises(ValueError):
                s.parse_schedule(text)

    def test_dates(self):
        self.assertEqual(s.parse_date('21 декабря (понедельник) 2026-2027 уч.год'), date(2026, 12, 21))
        self.assertEqual(s.parse_date('12 января 2026–2027'), date(2027, 1, 12))
        self.assertEqual(s.parse_date('05.09.2026'), date(2026, 9, 5))
        for text in ('21 декабря', '31 февраля 2026', '21 декабря (среда) 2026-2027'):
            with self.assertRaises(ValueError):
                s.parse_date(text)

    @patch.object(s, 'recognize')
    def test_safe_update(self, recognize):
        today = datetime.now(s.MSK).date()
        pairs = s.parse_schedule('Гр.11-11\n1. История')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'schedule.json'
            recognize.return_value = (today + timedelta(days=1), pairs)
            s.update(None, path)
            saved = path.read_bytes()
            data = json.loads(saved)
            self.assertEqual(data['group'], '11-11')
            self.assertEqual(data['date'], (today + timedelta(days=1)).isoformat())
            self.assertEqual(datetime.fromisoformat(data['updated_at']).strftime('%H:%M'), data['last_updated'])
            with patch.object(Path, 'replace') as replace:
                s.update(None, path)
                replace.assert_not_called()
            recognize.return_value = (today - timedelta(days=1), pairs)
            with self.assertRaises(ValueError):
                s.update(None, path)
            recognize.side_effect = ValueError('bad OCR')
            with self.assertRaises(ValueError):
                s.update(None, path)
            self.assertEqual(path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
