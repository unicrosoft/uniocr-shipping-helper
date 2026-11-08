"""Independent library tests: no desktop conftest, GUI, database or real documents."""
from pathlib import Path
import os

import pytest
from PIL import Image, ImageDraw, ImageFont

from uniocr import install_offline_guard, UniOCR

install_offline_guard()


@pytest.fixture(scope='session')
def documents(tmp_path_factory):
    root = tmp_path_factory.mktemp('synthetic-only')
    font = ImageFont.truetype(os.environ.get('UNIOCR_TEST_FONT', 'C:/Windows/Fonts/malgun.ttf'), 48)
    pages = []
    for lines in [('한국어 영어 문서 복사', 'Hello world 123'), ('두 번째 페이지', 'Second page offline')]:
        image = Image.new('RGB', (1400, 650), 'white')
        draw = ImageDraw.Draw(image)
        for i, line in enumerate(lines):
            draw.text((90, 90 + 120*i), line, font=font, fill='black')
        pages.append(image)
    pages[0].save(root/'sample.png')
    pages[0].save(root/'sample.jpg', quality=95)
    pages[0].save(root/'scanned.pdf', save_all=True, append_images=pages[1:], resolution=144)
    Image.new('RGB', (800, 600), 'white').save(root/'blank.png')
    return root


@pytest.fixture(scope='session')
def model_root():
    # Caller supplies resources. The package never reaches back into the desktop app.
    return Path(os.environ['UNIOCR_TEST_MODELS'])


@pytest.fixture(scope='session')
def service(model_root):
    return UniOCR(model_root=model_root)
