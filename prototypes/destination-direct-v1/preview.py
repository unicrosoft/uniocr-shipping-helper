"""Destination-only UI design; reuses existing PageView/Word without any OCR or DB."""
import argparse
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

AUDIT={'database_attempts':0,'network_attempts':0}
def audit(event,args):
    if event=='sqlite3.connect':AUDIT['database_attempts']+=1;raise PermissionError('Design refuses databases')
    if event in {'socket.connect','socket.connect_ex','socket.getaddrinfo','socket.bind','socket.sendto'}:
        AUDIT['network_attempts']+=1;raise PermissionError('Design is offline')
sys.addaudithook(audit)
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src/uni_ocr'))
from ocr_view import PageView
from core import Word
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import Qt,QPoint,QTimer
from PySide6.QtGui import QImage,QFont,QFontDatabase,QColor,QPen,QBrush
from PySide6.QtWidgets import (QApplication,QDialog,QWidget,QVBoxLayout,QHBoxLayout,QLabel,
    QPushButton,QPlainTextEdit,QComboBox,QGroupBox,QSplitter,QScrollArea,QFrame,QSizePolicy,QMessageBox)
from design_state import DesignState,Origin


@dataclass(frozen=True)
class Page:
    image:bytes
    words:tuple
    locations:tuple


def fixtures():
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',31)
    title=ImageFont.truetype('C:/Windows/Fonts/malgunbd.ttf',42)
    result=[]
    for page in (0,1):
        image=Image.new('RGB',(1200,1080),'white');draw=ImageDraw.Draw(image)
        draw.text((300,45),'생산/출고요청서 · 합성',font=title,fill='black')
        draw.text((65,145),'품목 1: 6.5 합성컵A(160g) / 648박스',font=font,fill='black')
        draw.text((65,210),'품목 2: 190g 합성컵B / 216박스',font=font,fill='black')
        draw.text((65,320),'※ 주의사항 안의 장소를 직접 선택합니다.',font=font,fill='#474f5d')
        words=[];locations=[]
        def line(y,tokens,ocr=None,location=''):
            x=65
            for order,text in enumerate(tokens):
                width=int(draw.textlength(text,font=font));draw.text((x,y),text,font=font,fill='black')
                recognized=ocr[order] if ocr else text
                words.append(Word(recognized,((x,y),(x+width,y),(x+width,y+43),(x,y+43)),y//50,order,.73 if text!=recognized else .99))
                locations.append(location);x+=width+17
        if page==0:
            line(470,['납품처:','합성상사-가상지점'],['납품처:','합성상샤-가상지점'],'주의사항 첫째 줄')
            line(710,['참고:','합성상사-가상지점'],['참고:','합성상샤-가상지점'],'하단 참고 문구')
        else:
            line(450,['납품처:','QA-긴','물류센터'],'','주의사항 첫째 줄')
            line(530,['강원특별자치도','합성시','시험로','123'],'','주의사항 둘째 줄')
            line(720,['연락','후','하차'],'','별도 운송 요청')
        draw.text((65,950),'합성 선택 좌표입니다. 실제 OCR을 실행한 결과가 아닙니다.',font=font,fill='#59616e')
        out=BytesIO();image.save(out,format='PNG');result.append(Page(out.getvalue(),tuple(words),tuple(locations)))
    return tuple(result)


def label(text='',kind=''):
    w=QLabel(text);w.setWordWrap(True);w.setTextFormat(Qt.TextFormat.PlainText)
    if kind:w.setObjectName(kind)
    return w
def button(text,callback):
    w=QPushButton(text);w.clicked.connect(callback);return w
def text_box(height=62,readonly=False):
    w=QPlainTextEdit();w.setReadOnly(readonly);w.setMinimumHeight(height);w.setMaximumHeight(height);return w
def group(title,parent):
    box=QGroupBox(title);layout=QVBoxLayout(box);layout.setContentsMargins(10,15,10,10);layout.setSpacing(6);parent.addWidget(box);return layout
def install_fonts(app):
    identifier=QFontDatabase.addApplicationFont('C:/Windows/Fonts/malgun.ttf');families=QFontDatabase.applicationFontFamilies(identifier)
    font=QFont(families[0] if families else 'Malgun Gothic');font.setPixelSize(14);app.setFont(font)


class Preview(QDialog):
    def __init__(self,theme='dark',existing='',grouped=False,conflicting=False):
        super().__init__();self.theme=theme;self.model=DesignState(existing,grouped,conflicting);self.pages=fixtures()
        self.source_only=False;self.annotation=[];self.applied_origin=None
        self.setWindowTitle('업무돌이 · 원본에서 하차지 직접 지정 · 설계 시안');self.setMinimumSize(640,400)
        root=QVBoxLayout(self);root.setContentsMargins(10,8,10,8);root.setSpacing(6)
        heading=QHBoxLayout();heading.addWidget(label('원본에서 하차지 지정','heading'),1)
        self.enlarge=button('원문 크게',self.toggle_source);heading.addWidget(self.enlarge)
        self.theme_button=button('라이트',self.toggle_theme);heading.addWidget(self.theme_button);root.addLayout(heading)
        self.splitter=QSplitter(Qt.Orientation.Horizontal);self.splitter.setChildrenCollapsible(False)
        self.left=QWidget();left=QVBoxLayout(self.left);left.setContentsMargins(0,0,0,0);left.setSpacing(5)
        controls=QHBoxLayout();self.page_choice=QComboBox();self.page_choice.addItems(['합성 요청서 · 1/2쪽','합성 요청서 · 2/2쪽']);controls.addWidget(self.page_choice,1)
        self.mode=QComboBox();self.mode.addItems(['검수 OCR','처음 OCR']);controls.addWidget(self.mode)
        self.fit_choice=QComboBox();self.fit_choice.addItems(['너비 맞춤','페이지 맞춤']);controls.addWidget(self.fit_choice);left.addLayout(controls)
        self.view=PageView();self.view.setMinimumSize(140,110);self.view.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored);left.addWidget(self.view,1)
        self.location_label=label('선택한 문구 없음','muted');left.addWidget(self.location_label)
        left.addWidget(label('파랑 채움: 선택 · 초록 테두리: 적용 근거\n주황 점선: 기존 OCR 인식 확인 표시','muted'))
        self.source_notice=label('합성 이미지와 OCR 단어입니다. 기존 PageView로 클릭·드래그 선택합니다.','muted');left.addWidget(self.source_notice)
        self.splitter.addWidget(self.left)
        content=QWidget();body=QVBoxLayout(content);body.setContentsMargins(4,4,4,4);body.setSpacing(6)
        scope=group('적용 대상 · 현재 검수만',body)
        self.scope_label=label(('현재 배차 묶음 A' if grouped else '현재 출고 검수 A')+'\n'+'\n'.join(self.model.members));scope.addWidget(self.scope_label)
        scope.addWidget(label('묶음 밖 품목·다른 출고에는 적용하지 않습니다. 배차 접수와 별개입니다.','muted'))
        self.scope_warning=label('행별 후보가 서로 다릅니다: '+' / '.join(self.model.row_candidates)+'\n현재 묶음의 입력을 바꾸기 전에 대상을 다시 확인합니다.','warning');self.scope_warning.setVisible(conflicting);scope.addWidget(self.scope_warning)
        chosen=group('선택한 OCR 원문 · 수정하지 않음',body);self.raw=text_box(68,True);chosen.addWidget(self.raw)
        self.origin_label=label('페이지·위치는 선택 후 표시합니다.','muted');chosen.addWidget(self.origin_label)
        candidate=group('하차지 입력 후보 · 사용자 수정 가능',body);self.candidate=text_box(70);candidate.addWidget(self.candidate)
        self.candidate_status=label('','muted');candidate.addWidget(self.candidate_status)
        candidate_actions=QHBoxLayout();self.refresh_button=button('선택 문구로 후보 갱신',self.refresh_candidate);candidate_actions.addWidget(self.refresh_button)
        self.cancel_button=button('선택 취소',self.cancel_selection);candidate_actions.addWidget(self.cancel_button);candidate.addLayout(candidate_actions)
        compare=group('변경 비교 / 현재 하차지 입력',body);self.before=label();compare.addWidget(self.before)
        self.current_field=text_box(66,True);compare.addWidget(self.current_field)
        self.field_state=label('','warning');compare.addWidget(self.field_state)
        compare.addWidget(label('장소 문구 지정이며 완성된 주소 확인은 별도입니다. 상차지·거래처는 바꾸지 않습니다.','muted'))
        route=group('OCR 인식이 이미지와 다를 때',body)
        route.addWidget(label('선택 원문은 그대로 두고 후보를 수정할 수 있습니다. 재인식은 기존 UniOCR 영역 재인식 동선을 별도로 검토하며 자동 실행하지 않습니다.','muted'))
        body.addStretch();self.right=QScrollArea();self.right.setWidgetResizable(True);self.right.setFrameShape(QFrame.Shape.NoFrame);self.right.setWidget(content)
        self.right.setMinimumSize(290,0);self.right.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored);self.splitter.addWidget(self.right)
        self.splitter.setStretchFactor(0,52);self.splitter.setStretchFactor(1,48);root.addWidget(self.splitter,1)
        self.status=label('','status');root.addWidget(self.status)
        actions=QHBoxLayout();self.apply_button=button('하차지에 적용',self.apply_candidate);self.apply_button.setObjectName('primary');actions.addWidget(self.apply_button)
        self.save_button=QPushButton('최종 저장 · 기존 절차');self.save_button.setEnabled(False);actions.addWidget(self.save_button);actions.addStretch();actions.addWidget(button('닫기',self.reject));root.addLayout(actions)
        self.page_choice.currentIndexChanged.connect(self.show_page);self.mode.currentIndexChanged.connect(self.show_page)
        self.fit_choice.currentIndexChanged.connect(self.fit_source);self.view.selection_changed.connect(self.selected)
        self.candidate.textChanged.connect(self.candidate_edited)
        self.view.copy_requested.connect(lambda text:self.source_notice.setText('선택 원문 복사 신호 · 시안에서는 클립보드를 변경하지 않습니다.'))
        self.resize(1300,900);self.apply_theme();self.show_page();QTimer.singleShot(0,self.fit_source)

    def fingerprint(self):
        page=self.pages[self.page_choice.currentIndex()]
        data=[(w.text,w.polygon,w.line,w.order) for w in page.words]
        return sha256(page.image+json.dumps([self.mode.currentIndex(),data],ensure_ascii=False).encode()).hexdigest()
    def show_page(self,*args):
        self.annotation=[];page=self.pages[self.page_choice.currentIndex()];image=QImage.fromData(page.image,'PNG')
        self.model.page_available=not image.isNull();self.model.page_fingerprint=self.fingerprint()
        if image.isNull():
            image=QImage(100,100,QImage.Format.Format_RGB888);image.fill(Qt.GlobalColor.white);self.view.set_page(image,[])
            self.source_notice.setText('페이지 이미지를 표시하지 못했습니다. 후보와 기존 입력은 보존하며 적용은 보류합니다.')
        else:
            self.view.set_page(image,list(page.words));self.source_notice.setText('합성 원문 · 단어 클릭/드래그 선택 · 자동 주소 완성 없음')
        self.fit_source();self.draw_applied();self.refresh()
    def fit_source(self,*args):
        if self.fit_choice.currentIndex()==1:self.view.fit_page()
        else:
            rect=self.view.sceneRect()
            if rect.width():self.view.resetTransform();self.view.scale(max(.1,(self.view.viewport().width()-18)/rect.width()),max(.1,(self.view.viewport().width()-18)/rect.width()))
    def selected(self,count):
        page_index=self.page_choice.currentIndex();page=self.pages[page_index];indices=tuple(sorted(self.view.selected))
        origin=None
        if indices and self.model.page_available:
            origin=Origin('synthetic-request',page_index,'initial' if self.mode.currentIndex()==1 else 'used',indices,
                tuple(self.view.words[i].polygon for i in indices),self.view.selected_text(),self.model.page_fingerprint,
                ' / '.join(dict.fromkeys(page.locations[i] for i in indices)))
        self.model.select(origin);self.refresh()
    def candidate_edited(self):self.model.edit_candidate(self.candidate.toPlainText());self.refresh(update_candidate=False)
    def refresh_candidate(self):
        if self.model.candidate_edited:
            result=QMessageBox.question(self,'후보 문구 갱신','수정 중인 후보를 현재 선택한 OCR 문구로 바꿀까요? 하차지 입력에는 아직 적용하지 않습니다.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if result!=QMessageBox.StandardButton.Yes:return
        try:self.model.refresh_candidate()
        except ValueError as exc:self.status.setText(str(exc));return
        self.refresh()
    def cancel_selection(self):self.model.cancel_selection();self.view.select([]);self.refresh()
    def apply_candidate(self):
        try:intent=self.model.prepare()
        except ValueError as exc:self.status.setText(str(exc));return
        confirmed=False
        if self.model.needs_confirmation(intent):
            dialog=QMessageBox(self);dialog.setWindowTitle('하차지 교체 확인')
            conflict=('\n행별 원문 후보: '+' / '.join(self.model.row_candidates)) if self.model.row_candidates else ''
            dialog.setText('현재 검수 대상에만 적용합니다.\n\n대상: '+' / '.join(intent.members)+conflict+'\n\n기존 하차지:\n'+(intent.before or '미입력')+'\n\n적용할 하차지:\n'+intent.after+'\n\n페이지: '+str(intent.origin.page+1)+'쪽 · '+intent.origin.location+'\nDB 저장이나 배차 접수는 하지 않습니다.')
            replace=dialog.addButton('교체 적용',QMessageBox.ButtonRole.AcceptRole);keep=dialog.addButton('기존 값 유지',QMessageBox.ButtonRole.RejectRole);dialog.setDefaultButton(keep);dialog.exec()
            confirmed=dialog.clickedButton()==replace
            if not confirmed:self.status.setText('교체를 취소했습니다. 기존 하차지와 후보 수정은 유지합니다.');return
        try:self.model.apply(intent,confirmed)
        except ValueError as exc:self.status.setText(str(exc));return
        self.applied_origin=intent.origin;self.draw_applied();self.refresh()
    def draw_applied(self):
        for marker in self.annotation:
            if marker.scene() is self.view.scene():self.view.scene().removeItem(marker)
        self.annotation=[];origin=self.applied_origin
        if origin and self.model.page_available and origin.page==self.page_choice.currentIndex() and origin.page_fingerprint==self.model.page_fingerprint:
            for index in origin.word_indices:
                marker=self.view.scene().addPolygon(self.view.polygons[index],QPen(QColor('#0f766e'),3,Qt.PenStyle.DashLine),QBrush(Qt.BrushStyle.NoBrush));marker.setZValue(2);marker.setAcceptedMouseButtons(Qt.MouseButton.NoButton);self.annotation.append(marker)
    def refresh(self,update_candidate=True):
        m=self.model;selection=m.selection
        self.raw.setPlainText(selection.text if selection else '')
        detail=f'{selection.page+1}/2쪽 · {selection.location} · {len(selection.word_indices)}단어' if selection else '선택한 문구 없음'
        self.location_label.setText(detail);self.origin_label.setText(detail)
        if update_candidate and self.candidate.toPlainText()!=m.candidate:
            self.candidate.blockSignals(True);self.candidate.setPlainText(m.candidate);self.candidate.blockSignals(False)
        if m.stale and m.candidate_origin:
            self.candidate_status.setText(f'수정 후보의 근거: {m.candidate_origin.page+1}쪽 · {m.candidate_origin.location}\n현재 선택과 다릅니다. 후보를 갱신하거나 취소하세요.')
        else:self.candidate_status.setText('사용자 보정 후보 · OCR 원문은 유지합니다.' if m.candidate_edited else '선택 OCR 문구 그대로 · 완성 주소로 판단하지 않습니다.')
        last=m.pending_assignments[-1] if m.pending_assignments else None
        if last and last['applied_value']==m.field_value==m.candidate:
            self.before.setText('변경 전: '+(last['before'] or '미입력')+'\n반영 후: '+m.field_value)
        else:self.before.setText('현재 하차지: '+(m.field_value or '미입력')+'\n적용 후보: '+(m.candidate or '선택 후 표시'))
        self.current_field.setPlainText(m.field_value)
        self.field_state.setText('검수 입력에 반영됨 · 최종 미저장' if m.pending_assignments else ('기존 하차지 유지 · 신규 적용 전' if m.field_value else '하차지 미확정 · 적용 전'))
        reason=m.reason();self.apply_button.setEnabled(not reason);self.apply_button.setToolTip(reason or '현재 검수 하차지 입력에만 반영합니다.')
        self.refresh_button.setEnabled(m.selection is not None);self.cancel_button.setEnabled(bool(m.candidate or m.selection))
        self.status.setText((reason or '하차지에 적용할 수 있습니다. 기존 값이 다르면 교체를 확인합니다.')+'\n적용 ≠ 최종 저장 · 실제 저장은 기존 검수 절차에서 수행 / 시안 저장 미연결')
    def toggle_source(self):self.source_only=not self.source_only;self.right.setVisible(not self.source_only);self.enlarge.setText('입력 함께 보기' if self.source_only else '원문 크게')
    def toggle_theme(self):self.theme='light' if self.theme=='dark' else 'dark';self.apply_theme()
    def apply_theme(self):
        bg,panel,field,text,muted,border,blue,warn=('#171b23','#222733','#303846','#f1f3f8','#b9c4d3','#465266','#699bf7','#ffe59b') if self.theme=='dark' else ('#f3f5f8','#fff','#fff','#202733','#536174','#c4ccd8','#2865c9','#795611')
        self.setStyleSheet(f'''QDialog,QWidget{{background:{bg};color:{text};font-size:14px;}} QLabel{{background:transparent;}} QLabel#heading{{font-size:21px;}} QLabel#muted{{font-size:12px;color:{muted};}} QLabel#warning{{color:{warn};}}
          QLabel#status{{background:{panel};padding:6px;border:1px solid {border};font-size:12px;}} QGroupBox{{background:{panel};border:1px solid {border};border-radius:5px;margin-top:12px;}} QGroupBox::title{{subcontrol-origin:margin;left:10px;padding:0 5px;}}
          QPlainTextEdit,QComboBox{{background:{field};color:{text};border:1px solid {border};border-radius:4px;padding:5px;selection-background-color:{blue};}} QPushButton{{background:{field};color:{text};border:1px solid {border};border-radius:4px;padding:6px 9px;}} QPushButton:disabled{{color:{muted};}} QPushButton#primary{{background:{blue};color:{'#101c30' if self.theme=='dark' else '#fff'};}} QScrollArea{{border:0;}} QSplitter::handle{{background:{border};}}''')
        self.theme_button.setText('라이트' if self.theme=='dark' else '다크')
    def reject(self):
        if self.model.dirty:
            result=QMessageBox.question(self,'미저장 검수 입력','최종 저장 전인 후보/하차지 입력이 있습니다. 계속 검수할까요?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.Yes)
            if result==QMessageBox.StandardButton.Yes:return
        super().reject()
    def closeEvent(self,event):self.reject();event.ignore() if self.isVisible() else event.accept()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--light',action='store_true');args=parser.parse_args()
    app=QApplication([]);install_fonts(app);w=Preview('light' if args.light else 'dark');w.show();raise SystemExit(app.exec())
if __name__=='__main__':main()
