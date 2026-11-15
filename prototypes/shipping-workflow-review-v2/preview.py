"""Presentation-only refinements of the preserved approved v1 mockup."""
import argparse
import importlib.util
from pathlib import Path
import sys

V1=Path(__file__).resolve().parent.parent/'shipping-workflow-review-v1'
sys.path.insert(0,str(V1))
spec=importlib.util.spec_from_file_location('approved_shipping_preview',V1/'preview.py')
approved=importlib.util.module_from_spec(spec);spec.loader.exec_module(approved)

from PySide6.QtCore import Qt, QTimer, QEvent
from PySide6.QtGui import QFont, QPainter, QColor, QPen
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QBoxLayout,
    QLabel,QCheckBox,QPushButton,QFrame,QSizePolicy)

SCENES=('normal','short','urgent','proof','completed','items','auxiliary','long-address','long','legacy','visit','unknown')


class TaskCheckBox(QCheckBox):
    """Same checkbox input; draw a real tick so completion is not color-only."""
    def hitButton(self,point):return self.rect().contains(point)

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.isChecked():
            p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor('#17263E'),2.1,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
            from PySide6.QtCore import QPointF
            y=self.height()/2
            p.drawLine(QPointF(5,y),QPointF(9,y+4));p.drawLine(QPointF(9,y+4),QPointF(16,y-4));p.end()


class Preview(approved.Preview):
    def __init__(self,theme='dark',scene='normal'):
        self.review_scene=scene
        super().__init__(theme,scene if scene in ('normal','proof','long','legacy','visit','unknown') else 'normal')
        a=next(r for r in self.rows if r['id']=='a')
        if scene=='short':
            a.update(urgent=False,signals='일반 출고 · 수량 확인 대기',special='도착 30분 전 연락')
        elif scene=='urgent':
            a['special']='상차 09:00, 하차 15:00까지 도착\n수작업 하차 / 1톤 카고\n차량 높이 2.1M 이하 요청\n도착 30분 전 연락\n하차장 B동 우측 출입구 이용\n파레트 전표 전달 필요\n샘플 1세트 별도 전달\n2차 하차 여부는 담당자에게 확인'
        elif scene=='long-address':
            a['place']='충청북도 음성군 대소읍 대금로 888-8 합성물류단지 제2동 뒤편 출고장, 정문 경비실 확인 후 우측 하역장으로 진입'
            a['destination']='서울특별시 성동구 성수이로 100 합성유통센터 B동 지하 1층 출고담당 수령구역, 대형차량은 후문 진입 후 담당자 안내에 따라 하차'
        elif scene=='items':
            a['items'][0]=('6.5온스 종이컵','1000개입 / 합성 포장 규격\n박스 외부 라벨 부착','120','박스','무지 / 인쇄 상태 확인 후 인계')
        if scene=='completed':self.current_id='e'
        self.refresh_list();self.setWindowTitle('출고도우미 3열 UI · 세부 가독성 보완안 — 합성 자료')
        self.notice.setWordWrap(False);self.notice.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)

    def apply_theme(self):
        super().apply_theme();c=approved.COLORS[self.theme]
        # Only work-panel typography changes. Keep center, large name and ratios.
        self.setStyleSheet(self.styleSheet()+f'''
            QFrame#workPanel {{background:{c['surface']};border-radius:9px;}}
            QFrame#workPanel QLabel#muted {{font-size:13px;color:{c['muted']};}}
            QFrame#workPanel QLabel#taskState {{font-size:12px;color:{c['muted']};}}
            QFrame#workPanel QLabel#deliveryState {{font-size:13px;font-weight:600;color:{c['text']};}}
            QFrame#workPanel QCheckBox {{font-size:15px;spacing:10px;}}
            QFrame#workPanel QPushButton {{font-size:14px;}}
            QFrame#workPanel QLabel#warning {{font-size:13px;}}
            QLabel#statusText {{font-size:13px;color:{c['muted']};}}
        ''')

    def render(self,r):
        super().render(r)
        if r is None:return
        self.task_row_lookup={}
        self.work.setObjectName('workPanel')
        self.task_rows=[];self.task_states=[];self.task_menus=[]
        for index,old in enumerate(list(self.task_buttons)):
            row=old.parentWidget();layout=row.layout();state=r['tasks'][index]
            check=TaskCheckBox(old.text());check.setChecked(old.isChecked());check.setEnabled(old.isEnabled())
            check.setAccessibleName(old.text()+' · '+{'done':'완료','pending':'미완료','na':'해당 없음'}[state])
            check.setToolTip('시안 전용 · 기존 행 클릭·완료 해제 확인·증빙 필수 조건은 변경하지 않습니다.')
            check.clicked.connect(lambda _=False,b=check,s=state:self.simulate_task(b,s))
            if state=='done':
                font=check.font();font.setStrikeOut(True);check.setFont(font)
            layout.replaceWidget(old,check);old.setParent(None);old.deleteLater()
            badge=approved.label({'done':'완료','pending':'미완료','na':'해당 없음'}[state],'taskState',False)
            badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.insertWidget(1,badge);self.task_states.append(badge)
            self.task_buttons[index]=check;self.task_rows.append(row);self.task_menus.append(layout.itemAt(layout.count()-1).widget())
            self.task_row_lookup[row]=check;row.installEventFilter(self)
        self.delivery_label.setObjectName('deliveryState')
        self.proof_button=None;self.jl_button=None
        for i in range(self.work_layout.count()):
            w=self.work_layout.itemAt(i).widget()
            if isinstance(w,QPushButton):
                if w.text()=='증빙 확인 열기':self.proof_button=w;w.setText('증빙 관리·확인')
                elif w.text()=='제이엘 요청문 검토':self.jl_button=w
        # Keep status descriptive; the blue explicit-confirmation action stays separate.
        self.work_intro.setText('현재 출고의 업무 · 상태 변경은 직접 확인')
        self.delivery_explainer.setText('배송 확인과 증빙 확인·업무 완료는 별도입니다.')
        # Replace only the old placeholder fold with a read-only synthetic expansion.
        for i in range(self.detail_layout.count()):
            w=self.detail_layout.itemAt(i).widget()
            if isinstance(w,QPushButton) and w.text().startswith('원본·메모·변경 이력'):
                self.aux_toggle=w;w.clicked.disconnect();w.setCheckable(True)
                self.auxiliary=QWidget();aux=QVBoxLayout(self.auxiliary);aux.setContentsMargins(0,8,0,4);aux.setSpacing(10)
                for title,value in (
                    ('원본 요청서','합성 출고요청서.png · 원본 파일 접근은 연결하지 않은 시안입니다.'),
                    ('메모','합성 검토 메모입니다. 하차장 위치와 전달할 내용을 다시 확인합니다.\n시안에서는 편집·저장하지 않습니다.'),
                    ('변경 이력','2026-11-13 08:40 · 요청서 등록 (합성)\n2026-11-13 08:50 · 물품 확인 메모 (합성)\n기존 완료 상태·시각·이력은 변경하지 않습니다.')):
                    aux.addWidget(approved.label(title,'section'));aux.addWidget(approved.label(value))
                self.auxiliary.hide();w.toggled.connect(self.auxiliary.setVisible)
                self.detail_layout.insertWidget(i+1,self.auxiliary);break
        self.field_values={}
        # Base field group follows the special-instructions block. Only identify labels.
        def visit(layout):
            for j in range(layout.count()):
                item=layout.itemAt(j);w=item.widget()
                if w and w.layout():
                    inner=w.layout()
                    if inner.count()==2 and isinstance(inner.itemAt(0).widget(),QLabel) and isinstance(inner.itemAt(1).widget(),QLabel):
                        title=inner.itemAt(0).widget().text()
                        if title in ('상차지','하차지'):self.field_values[title]=inner.itemAt(1).widget()
                    visit(inner)
        visit(self.detail_layout)
        self.items.setWordWrap(True)
        for i in range(self.items.rowCount()):
            for j in range(self.items.columnCount()):
                cell=self.items.item(i,j)
                if cell:cell.setToolTip(cell.text())
        self.items_toggle.toggled.connect(lambda _:QTimer.singleShot(0,self.resize_item_rows))
        if self.review_scene=='items':self.items_toggle.setChecked(True)
        if self.review_scene=='auxiliary':self.aux_toggle.setChecked(True)
        self.polish_work();QTimer.singleShot(0,self.resize_item_rows)

    def resize_item_rows(self):
        if hasattr(self,'items') and self.items.isVisible():
            self.items.resizeRowsToContents()
            # Keep the small synthetic table in the center's document flow.
            height=self.items.horizontalHeader().height()+sum(self.items.rowHeight(i) for i in range(self.items.rowCount()))+4
            self.items.setMinimumHeight(height);self.items.setMaximumHeight(height)

    def eventFilter(self,obj,event):
        check=getattr(self,'task_row_lookup',{}).get(obj)
        if check is not None and event.type()==QEvent.Type.MouseButtonRelease and event.button()==Qt.MouseButton.LeftButton:
            if check.isEnabled():check.click()
            return True
        return super().eventFilter(obj,event)

    def polish_work(self):
        if not hasattr(self,'task_rows'):return
        compact=self.width()<1220
        self.work_layout.setContentsMargins(16 if not compact else 12,12 if not compact else 10,16 if not compact else 12,12 if not compact else 10)
        self.work_layout.setSpacing(6 if not compact else 4)
        for row,menu in zip(self.task_rows,self.task_menus):
            row.setFixedHeight(40 if not compact else 34);menu.setFixedSize(36 if not compact else 32,36 if not compact else 32)
        for b in (self.delivery,self.proof_button,self.jl_button):
            if b:b.setMinimumHeight(38 if not compact else 32)
        delivery_row=self.delivery.parentWidget();delivery_layout=delivery_row.layout()
        delivery_layout.setDirection(QBoxLayout.Direction.LeftToRight if compact else QBoxLayout.Direction.TopToBottom)
        for i in range(delivery_layout.count()):delivery_layout.setStretch(i,0)
        delivery_row.setFixedHeight(36 if compact else 70)
        for w in (self.work_intro,self.delivery_explainer):w.setVisible(not compact)

    def responsive(self):
        super().responsive();self.polish_work()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'items') and self.items.isVisible():QTimer.singleShot(0,self.resize_item_rows)


def main():
    p=argparse.ArgumentParser();p.add_argument('--theme',choices=approved.COLORS,default='dark');p.add_argument('--scene',choices=SCENES,default='short')
    args=p.parse_args();app=QApplication(sys.argv);app.setStyle('Fusion');w=Preview(args.theme,args.scene);w.resize(1600,900);w.show();sys.exit(app.exec())


if __name__=='__main__':main()
