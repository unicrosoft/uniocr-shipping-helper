from blur_benchmark import *
install_offline_guard()
ocr=LocalOCR()
lines=['계약 내용과 금액을 확인하세요', '담당자 연락처와 접수 번호', 'Payment due October 2026']
expected=normalized(''.join(lines))
records=[]
for font in ['malgunbd.ttf','malgunsl.ttf']:
    for size in [14,18,22]:
        for blur in [0.7,1.2,1.7]:
            image=fixture(size,blur,190,font,lines)
            for mode in ['baseline','contrast']:
                words=ocr.recognize(image,enhance=mode=='contrast')
                text=' '.join(w.text for w in words)
                records.append(dict(font=font,size=size,blur=blur,mode=mode,errors=distance(expected,normalized(text)),characters=len(expected),text=text))
root=Path(__file__).parent/'blur-results'
(root/'holdout.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
for mode in ['baseline','contrast']:
    entries=[r for r in records if r['mode']==mode]
    print(mode,sum(r['errors'] for r in entries),'/',sum(r['characters'] for r in entries))
