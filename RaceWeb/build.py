"""Put the car pictures into race.template.html and write Course.html, one file that needs nothing else.
Needs Pillow."""
import base64
import io
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'tools'))
import draw_race_cars as cars
from PIL import Image

SCALE = 9                                   # pixels per unit, sharp on large screens
NAMES = [f'car{i}' for i in range(6)]+['other0', 'other1', 'other2', 'rival', 'tree0', 'tree1', 'building0', 'building1', 'building2',
                                       'planet0', 'planet1', 'coin', 'diamond', 'boom', 'shadow']


def pictures():
    found = {}

    def keep(self, name):
        im = self.im.resize((cars.WIDE*SCALE, cars.TALL*SCALE), Image.LANCZOS)
        out = io.BytesIO()
        im.save(out, 'WEBP', quality=88, method=6)
        found[name] = 'data:image/webp;base64,'+base64.b64encode(out.getvalue()).decode()
    cars.Picture.save = keep
    cars.draw_all()
    return {name: found[name] for name in NAMES}


if __name__ == '__main__':
    page = (HERE/'race.template.html').read_text(encoding='utf-8')
    assert page.count('/*PICTURES*/{}') == 1
    page = page.replace('/*PICTURES*/{}', json.dumps(pictures()))
    (HERE/'Course.html').write_text(page, encoding='utf-8', newline='\n')
    print(f'Course.html, {len(page)//1024} KB')
