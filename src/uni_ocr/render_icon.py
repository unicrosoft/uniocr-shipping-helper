from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage,QPainter
from PIL import Image
root=Path(__file__).resolve().parent/'assets'
app=QApplication([])
renderer=QSvgRenderer(str(root/'uniocr.svg'))
assert renderer.isValid()
image=QImage(1024,1024,QImage.Format.Format_ARGB32)
image.fill(Qt.GlobalColor.transparent)
painter=QPainter(image)
renderer.render(painter)
painter.end()
assert image.save(str(root/'uniocr.png'))
with Image.open(root/'uniocr.png') as png:
    png.save(root/'uniocr.ico',format='ICO',sizes=[(16,16),(20,20),(24,24),(32,32),(40,40),(48,48),(64,64),(128,128),(256,256)])
print('Original SVG, transparent PNG, and multi-resolution Windows ICO exported')
