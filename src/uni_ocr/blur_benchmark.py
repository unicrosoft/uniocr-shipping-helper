"""Synthetic, reproducible OCR comparison. Never reads personal documents."""
import sys
from pathlib import Path
import json
import re
import time
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
sys.path.insert(0, str(Path(__file__).parent))
from core import LocalOCR, install_offline_guard

TEXT = ['한국어 영어 문서 복사', '오늘 회의는 오후 세 시입니다', 'Hello world invoice 12345']

def distance(a,b):
    row = list(range(len(b)+1))
    for i,ca in enumerate(a,1):
        next_row=[i]
        for j,cb in enumerate(b,1):
            next_row.append(min(next_row[-1]+1,row[j]+1,row[j-1]+(ca!=cb)))
        row=next_row
    return row[-1]

def normalized(text):
    return re.sub(r'\s+','',text)

def fixture(size, blur, ink, font='malgun.ttf', lines=None):
    image = Image.new('RGB',(900,220),'white')
    draw = ImageDraw.Draw(image)
    face = ImageFont.truetype('C:/Windows/Fonts/'+font,size)
    for index,line in enumerate(lines or TEXT):
        draw.text((30,20+index*60),line,font=face,fill=(ink,ink,ink))
    return image.filter(ImageFilter.GaussianBlur(blur))

def transform(image,mode):
    if mode=='baseline':
        return image
    if mode=='contrast':
        return ImageOps.autocontrast(ImageOps.grayscale(image),cutoff=0.5).convert('RGB')
    scaled=image.resize((image.width*2,image.height*2),Image.Resampling.LANCZOS)
    if mode=='upscale':
        return scaled
    scaled=ImageOps.autocontrast(ImageOps.grayscale(scaled),cutoff=0.5)
    if mode=='enhance':
        scaled=scaled.filter(ImageFilter.UnsharpMask(radius=1.5,percent=150,threshold=3))
    return scaled.convert('RGB')

if __name__=='__main__':
    install_offline_guard()
    ocr=LocalOCR()
    result=[]
    expected=normalized(''.join(TEXT))
    cases=[(20,0,0),(20,0.6,160),(20,1.0,160),(20,1.3,160),(24,0.8,190),(24,1.2,190),(28,1.3,180),(28,1.6,180)]
    cases += [(size,blur,200) for size in [12,14,16,18] for blur in [0.6,1.0,1.4,1.8]]
    for size,blur,ink in cases:
        image=fixture(size,blur,ink)
        for mode in ['baseline','contrast','upscale','upcontrast','enhance']:
            start=time.perf_counter()
            text=' '.join(w.text for w in ocr.recognize(transform(image,mode)))
            result.append(dict(size=size,blur=blur,ink=ink,mode=mode,errors=distance(expected,normalized(text)),characters=len(expected),seconds=round(time.perf_counter()-start,3),text=text))
    root=Path(__file__).parent/'blur-results'
    root.mkdir(exist_ok=True)
    (root/'exploration.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for mode in ['baseline','contrast','upscale','upcontrast','enhance']:
        entries=[r for r in result if r['mode']==mode]
        print(mode, 'errors',sum(r['errors'] for r in entries),'/',sum(r['characters'] for r in entries),flush=True)
