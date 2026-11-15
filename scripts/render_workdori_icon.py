"""Export only the approved Workdori SVG; keep UniOCR assets untouched."""
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage,QPainter
from PIL import Image


def main():
    root=Path(__file__).resolve().parents[1]/'src/uni_ocr/assets'
    app=QApplication.instance() or QApplication([])
    renderer=QSvgRenderer(str(root/'workdori.svg'))
    if not renderer.isValid():raise ValueError('Invalid approved Workdori SVG')
    image=QImage(1024,1024,QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter=QPainter(image)
    try:renderer.render(painter)
    finally:painter.end()
    if not image.save(str(root/'workdori.png')):raise OSError('Workdori PNG export failed')
    sizes=[(n,n) for n in (16,20,24,32,40,48,64,96,128,256)]
    with Image.open(root/'workdori.png') as source:
        source.save(root/'workdori.ico',format='ICO',sizes=sizes)
    print('Workdori transparent PNG and 10-resolution Windows ICO exported')
    return 0


if __name__=='__main__':raise SystemExit(main())
