"""Adapt RapidOCR 3.10 character scores without editing the dependency."""
from rapidocr import RapidOCR


def aligned_scores(text, scores, parts):
    # RapidOCR's character boxes omit whitespace, while decoder scores include it.
    # Preserve the original decoder alignment before box calculation discards it.
    if len(text) != len(scores) or ''.join(p[0] for p in parts) != ''.join(text.split()):
        return [None] * len(parts)
    return [score for char,score in zip(text,scores) if not char.isspace()]


class ConfidenceOCR(RapidOCR):
    def calc_word_boxes(self, img, dt_boxes, rec_res):
        texts = tuple(rec_res.txts)
        scores = [list(getattr(info,'confs',())) for info in rec_res.word_results]
        boxes = super().calc_word_boxes(img,dt_boxes,rec_res)
        if len(boxes) != len(texts):
            return tuple(tuple((text,None,box) for text,_,box in row) for row in boxes)
        result=[]
        for text,conf,row in zip(texts,scores,boxes):
            aligned=aligned_scores(text,conf,row)
            result.append(tuple((entry[0],score,entry[2]) for entry,score in zip(row,aligned)))
        return tuple(result)
