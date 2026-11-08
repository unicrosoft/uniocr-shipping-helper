from pathlib import Path
import json
import time
from PIL import Image, ImageDraw, ImageFont
from core import Document, LocalOCR, install_offline_guard

def create_fixtures(root):
    root.mkdir(exist_ok=True, parents=True)
    font = ImageFont.truetype('C:/Windows/Fonts/malgun.ttf', 48)
    pages = []
    for lines in [('유니 OCR 테스트', 'Hello world 123', '한국어 영어 문서 복사'), ('두 번째 페이지', 'Second page offline')]:
        image = Image.new('RGB', (1400, 650), 'white')
        draw = ImageDraw.Draw(image)
        for i, line in enumerate(lines):
            draw.text((90, 90 + 120 * i), line, font=font, fill='black')
        pages.append(image)
    pages[0].save(root / 'sample.png')
    pages[0].save(root / 'sample.jpg', quality=95)
    pages[0].save(root / 'scanned.pdf', save_all=True, append_images=pages[1:], resolution=144)
    Image.new('RGB', (800, 600), 'white').save(root / 'blank.png')
    (root / 'broken.pdf').write_bytes(b'not a pdf')
    (root / 'broken.png').write_bytes(b'not a png')

if __name__ == '__main__':
    root = Path(__file__).parent / 'tests' / 'fixtures'
    create_fixtures(root)
    install_offline_guard()
    ocr = LocalOCR()
    report = []
    for filename in ['sample.png', 'sample.jpg', 'scanned.pdf', 'blank.png']:
        document = Document(root / filename)
        try:
            for page in range(document.count):
                started = time.perf_counter()
                image = document.render(page)
                words = ocr.recognize(image)
                record = {'file': filename, 'page': page + 1, 'text': [w.text for w in words], 'seconds': round(time.perf_counter() - started, 3)}
                print(json.dumps(record, ensure_ascii=False), flush=True)
                report.append(record)
        finally:
            document.close()
    (root.parent / 'ocr-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
