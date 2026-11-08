"""Display-only grapheme differences, with Qt UTF-16 cursor coordinates."""
from dataclasses import dataclass
from difflib import SequenceMatcher
from PySide6.QtCore import QTextBoundaryFinder


@dataclass(frozen=True)
class Mark:
    start: int
    end: int
    kind: str


@dataclass(frozen=True)
class TextDifference:
    before: tuple
    after: tuple
    changed: int
    added: int
    missing: int


def graphemes(text):
    """Keep raw graphemes; CRLF occupies one position in QPlainTextEdit."""
    finder=QTextBoundaryFinder(QTextBoundaryFinder.BoundaryType.Grapheme,text)
    data=text.encode('utf-16-le')
    tokens=[]; positions=[0]; previous=0
    finder.toStart()
    while (boundary:=finder.toNextBoundary()) != -1:
        token=data[previous*2:boundary*2].decode('utf-16-le')
        tokens.append(token)
        positions.append(positions[-1]+(1 if token=='\r\n' else boundary-previous))
        previous=boundary
    return tokens,positions


def compare_texts(before,after):
    """Greedy textual alignment, not correctness scoring or text correction.

    Strip identical edges first. Standard-library popular-token filtering keeps
    long repetitive OCR regions responsive; ambiguous repeats may be grouped.
    """
    a,apos=graphemes(before); b,bpos=graphemes(after)
    prefix=0
    while prefix<min(len(a),len(b)) and a[prefix]==b[prefix]:prefix+=1
    ae,be=len(a),len(b)
    while ae>prefix and be>prefix and a[ae-1]==b[be-1]:ae-=1;be-=1
    left=[]; right=[]; changed=added=missing=0
    def mark(target,positions,start,end,kind):
        if start<end:target.append(Mark(positions[start],positions[end],kind))
    matcher=SequenceMatcher(None,a[prefix:ae],b[prefix:be],autojunk=True)
    for tag,i,j,k,l in matcher.get_opcodes():
        i+=prefix;j+=prefix;k+=prefix;l+=prefix
        if tag=='equal':continue
        paired=min(j-i,l-k) if tag=='replace' else 0
        # Popular-token filtering can put a large repeated run in one replace
        # block. Keep identical positional pairs clear rather than coloring
        # unchanged characters along with the actual replacements.
        offset=0
        while offset<paired:
            if a[i+offset]==b[k+offset]:
                offset+=1
                continue
            start=offset
            while offset<paired and a[i+offset]!=b[k+offset]:offset+=1
            mark(left,apos,i+start,i+offset,'changed')
            mark(right,bpos,k+start,k+offset,'changed')
            changed+=offset-start
        mark(left,apos,i+paired,j,'missing');missing+=j-i-paired
        mark(right,bpos,k+paired,l,'added');added+=l-k-paired
    return TextDifference(tuple(left),tuple(right),changed,added,missing)
