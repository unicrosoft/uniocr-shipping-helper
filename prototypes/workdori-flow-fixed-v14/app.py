"""Five narrow flow corrections for the synthetic UI review; no product imports."""
from pathlib import Path
from copy import deepcopy
import sys,importlib.util
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'workdori-common-applied-v14'
sys.path.insert(0,str(OLD))
spec=importlib.util.spec_from_file_location('common_v14_flow_base',OLD/'app.py')
base=importlib.util.module_from_spec(spec);sys.modules[spec.name]=base;spec.loader.exec_module(base)
from model import SHIPMENTS,TODAY
from workdori_ui.dialogs import Prompt
from PySide6.QtCore import Qt,QSignalBlocker,QEvent
from PySide6.QtGui import QFont,QColor
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QComboBox,
    QScrollArea,QSizePolicy,QLabel,QGridLayout,QTableWidgetItem,QLineEdit,QPlainTextEdit)
SCREENS=base.SCREENS;load_fonts=base.load_fonts;tabular=base.tabular
UNSAVED_TITLE='저장하지 않은 변경 사항'
UNSAVED_BODY='변경 내용을 저장한 뒤 이동할까요?\n계속 편집하거나 ×로 닫으면 입력 내용이 그대로 유지됩니다.'
UNSAVED_ACTIONS=(('계속 편집','continue'),('저장하고 이동','save'))

class EventEditor(Prompt):
    """Retain the original calendar form and ask before abandoning changed inputs."""
    def __init__(self,surface,event):
        super().__init__(surface,'일정 수정' if event else '일정 등록',
            '제목과 본문을 수정하는 시제품 입력입니다. 반복 계산·저장 규칙은 연결하지 않았습니다.',
            (('취소','cancel'),('저장','save')))
        self.surface=surface;self.guard=None
        self.initial_title=event['title'] if event else '';self.initial_body=event['body'] if event else ''
        self.title_input=QLineEdit(self.initial_title);self.title_input.setPlaceholderText('일정 제목')
        self.body_input=QPlainTextEdit(self.initial_body);self.body_input.setMinimumHeight(160)
        self.layout().insertWidget(2,self.title_input);self.layout().insertWidget(3,self.body_input)
        self.buttons['save'].setEnabled(bool(self.initial_title.strip()))
        self.title_input.textChanged.connect(lambda text:self.buttons['save'].setEnabled(bool(text.strip())))
        self.resize(760,480)
    def is_dirty(self):
        return self.title_input.text()!=self.initial_title or self.body_input.toPlainText()!=self.initial_body
    def pick(self,choice):
        if choice=='cancel':self.request_close()
        else:super().pick(choice)
    def reject(self):self.request_close()
    def closeEvent(self,event):
        if self.is_dirty():event.ignore();self.request_close()
        else:super().closeEvent(event)
    def request_close(self,after_save=None):
        if self.guard is not None:return
        if not self.is_dirty():
            super().reject()
            if after_save:after_save()
            return
        guard=Prompt(self,UNSAVED_TITLE,UNSAVED_BODY,UNSAVED_ACTIONS)
        guard.buttons['save'].setEnabled(self.buttons['save'].isEnabled())
        self.guard=guard;self.surface.dialog=guard;self.surface.apply_skin(guard)
        def finished(*_):
            choice=guard.choice;self.guard=None;self.surface.dialog=self;guard.deleteLater()
            if choice=='save' and self.buttons['save'].isEnabled():
                super(EventEditor,self).pick('save')
                if after_save:after_save()
            else:self.raise_();self.activateWindow()
        guard.finished.connect(finished);guard.open()

class Surface(base.Surface):
    def __init__(self):
        self.shipments=deepcopy(SHIPMENTS);self.shipment_fields={};self.shipment_items={};self.event_editor=None
        super().__init__()
    def navigate(self,key,*,force=False):
        super().navigate(key,force=force)
        # Checkable buttons toggle before a dirty-navigation guard returns.
        for name,button in getattr(self,'nav_buttons',{}).items():button.setChecked(name==self.current_nav)
    def refresh_lists(self,*_):
        if not hasattr(self,'day_table'):return
        query=self.search.text().strip();day=self.day_input.date().toPython()
        def match(r):
            return (not self.empty_scene and query in r['customer']+' '+r['place']
                and (self.customer_filter.currentIndex()==0 or self.customer_filter.currentText()==r['customer'])
                and (self.state_filter.currentIndex()==0 or self.state_filter.currentText()==r['state']))
        monthly=[i for i,r in enumerate(self.shipments) if (r['day'].year,r['day'].month)==self.month and match(r)]
        daily=[i for i,r in enumerate(self.shipments) if r['day']==day and match(r)]
        for table,indices,is_month in ((self.month_table,monthly,True),(self.day_table,daily,False)):
            selected=table.item(table.currentRow(),0)
            selected_id=selected.data(Qt.ItemDataRole.UserRole) if selected else None
            table.setRowCount(len(indices))
            for row,index in enumerate(indices):
                r=self.shipments[index];name=('★ ' if r['urgent'] else '')+r['customer']+'\n'+r['place']
                values=(r['day'].strftime('%m.%d'),name,r['time']+'\n'+r['state']) if is_month else (r['time'],name,r['state'])
                for column,text in enumerate(values):
                    item=QTableWidgetItem(text);item.setData(Qt.ItemDataRole.UserRole,index);item.setToolTip(text)
                    if r['state']=='증빙 확인 필요':item.setBackground(QColor('#4D4329'))
                    elif r['state']=='완료':item.setBackground(QColor('#343B47'))
                    table.setItem(row,column,item)
                if index==selected_id:table.selectRow(row)
            table.verticalHeader().setDefaultSectionSize(88)
            if hasattr(table,'empty_overlay'):
                table.empty_overlay.setGeometry(table.viewport().rect());table.empty_overlay.setVisible(not indices)
            self.apply_skin(table)
        self.month_title.setText(f'{self.month[0]}.{self.month[1]:02d}')
        self.month_range.setText(f'{self.month[0]}.{self.month[1]:02d} 전체 · {len(monthly)}건')
        self.day_range.setText(day.strftime('%Y.%m.%d')+f' · {len(daily)}건')
    def detail_page(self):
        page=super().detail_page();self.bound_detail_fields={}
        for label in page.findChildren(QLabel):
            grid=label.parentWidget().layout()
            if label.text() in ('상차','하차','담당자','연락처') and isinstance(grid,QGridLayout):
                row,column,_,_=grid.getItemPosition(grid.indexOf(label))
                self.bound_detail_fields[label.text()]=grid.itemAtPosition(row+1,column).widget()
            if label.text()=='도착 전 담당자 연락\n파레트 전표 전달 필요\n지게차 상차 · 바코드 혼입 주의':self.bound_notes=label
            if label.text()=='종이컵류 · 용차 · 5톤 카고':self.bound_cargo=label
        return page
    def show_shipment(self,index):
        super().show_shipment(index)
        self.update_shipment_detail(index)
    def update_shipment_detail(self,index):
        r=self.shipments[index];data=self.shipment_fields.get(index,{})
        self.detail_customer.setText(('★ ' if r['urgent'] else '')+r['customer'])
        self.detail_place.setText(r['place']+'  ·  '+r['day'].strftime('%Y.%m.%d')+' '+r['time'])
        self.detail_quantity.setText(r['quantity'])
        values={'상차':data.get('상차지','미정')+'\n'+data.get('상차 예정일','미정')+' '+data.get('상차 예정시간','미정'),
            '하차':r['place']+'\n'+data.get('하차 예정일','미정')+' '+data.get('도착 요청시간','미정'),
            '담당자':data.get('수신인','미정'),'연락처':'미정'}
        for key,value in values.items():self.bound_detail_fields[key].setText(value)
        self.bound_notes.setText(data.get('특이사항','미정'));self.bound_cargo.setText(r['cargo'])
        rows=self.shipment_items.get(index,[['미정','미정','미정','미정','확인 필요','미정']])
        self.detail_item_table.setRowCount(len(rows))
        for row,values in enumerate(rows):
            for col,text in enumerate((values[0],values[1],values[2],values[4],'확인 필요')):
                item=QTableWidgetItem(text);item.setToolTip(text);self.detail_item_table.setItem(row,col,item)
        self.apply_skin(self.detail_item_table)
    def open_editor(self,kind):
        was_dirty=self.editor_dirty;super().open_editor(kind)
        if was_dirty or self.active_editor is None or kind!='출고 수정':return
        index=self.selected_record;r=self.shipments[index]
        data={key:'미정' for key in self.editor_inputs}
        data.update({'거래처':r['customer'],'하차지':r['place'],'메모':''})
        data.update(self.shipment_fields.get(index,{}))
        for key,control in self.editor_inputs.items():control.setText(data[key])
        rows=self.shipment_items.get(index,[['미정','미정','미정','미정','확인 필요','미정']])
        with QSignalBlocker(self.item_table):
            self.item_table.setRowCount(len(rows))
            for row,values in enumerate(rows):
                for col,text in enumerate(values):
                    item=QTableWidgetItem(text);item.setToolTip(text)
                    item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if col in (2,4) else Qt.AlignmentFlag.AlignLeft))
                    self.item_table.setItem(row,col,item)
        self.editor_dirty=False;self.editor_dirty_label.setText('변경 없음')
    def commit_preview(self,on_success=None):
        if self.editor_kind!='출고 수정':return super().commit_preview(on_success)
        index=self.selected_record;data={key:w.text() for key,w in self.editor_inputs.items()}
        rows=[[self.item_table.item(r,c).text() if self.item_table.item(r,c) else '' for c in range(self.item_table.columnCount())] for r in range(self.item_table.rowCount())]
        # Only values explicitly edited in this record are changed; legacy fixture dates keep their meaning.
        self.shipment_fields[index]=data.copy();self.shipment_items[index]=rows
        record=self.shipments[index];old_customer=record['customer'];record['customer']=data['거래처'];record['place']=data['하차지']
        super().commit_preview(on_success)
        selected=self.customer_filter.currentText();selected=record['customer'] if selected==old_customer else selected
        with QSignalBlocker(self.customer_filter):
            self.customer_filter.clear();self.customer_filter.addItems(['전체 거래처']+sorted({r['customer'] for r in self.shipments}))
            self.customer_filter.setCurrentText(selected)
        self.refresh_lists();self.update_shipment_detail(index)
        # Home rows keep stable shipment identities rather than matching names.
        if hasattr(self,'home_shipments'):
            today=[i for i,r in enumerate(self.shipments) if r['day']==TODAY]
            if index in today:
                row=today.index(index)
                for column,text in ((1,('★ ' if record['urgent'] else '')+record['customer']),(2,record['place'])):
                    self.home_shipments.item(row,column).setText(text)
                    self.home_shipments.item(row,column).setToolTip(text)
    def event_form(self,event):
        if self.dialog is not None:return
        d=EventEditor(self,event);self.event_editor=d
        def picked(choice):
            self.event_editor=None
            if choice!='save' or not d.title_input.text().strip():return
            if event:event.update(title=d.title_input.text().strip(),body=d.body_input.toPlainText())
            else:self.event_rows.append(dict(day=self.schedule_date.date().day(),date=self.schedule_date.date().toString('yyyy-MM-dd'),time='시간 미정',title=d.title_input.text().strip(),repeat='반복 없음 · 합성 시연',done=False,body=d.body_input.toPlainText()))
            self.refresh_day();self.refresh_week();self.refresh_month()
        self.open_custom(d,picked)

class PreviewArea(QScrollArea):
    """Keep the editor footer inside the real client viewport, without scaling text."""
    def __init__(self,surface):
        super().__init__();self.setWidget(surface);self.setWidgetResizable(False)
        self.viewport().installEventFilter(self)
    def eventFilter(self,obj,event):
        if obj is self.viewport() and event.type()==QEvent.Type.Resize:
            self.widget().resize(event.size())
        return super().eventFilter(obj,event)

class Window(base.Window):
    def __init__(self):
        QMainWindow.__init__(self);self.setWindowTitle('업무돌이 · UI 흐름 보완 시제품')
        self.surface=Surface();container=QWidget();layout=QVBoxLayout(container)
        self.preview_selector=QComboBox();self.preview_selector.addItems([code+' · '+value[1] for code,value in SCREENS.items()])
        self.preview_selector.currentTextChanged.connect(lambda value:self.surface.show_screen(value.split(' · ')[0]));layout.addWidget(self.preview_selector)
        # Fit the native client viewport instead of putting a full-screen canvas inside it.
        self.surface.setMinimumSize(0,0);self.surface.setMaximumSize(16777215,16777215)
        self.surface.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.preview_area=PreviewArea(self.surface);layout.addWidget(self.preview_area,1)
        self.setCentralWidget(container);self.resize(1600,1000)
    def closeEvent(self,event):
        editor=self.surface.event_editor
        if editor is not None:
            event.ignore();editor.request_close(self.close)
        else:super().closeEvent(event)

def main():
    app=QApplication.instance() or QApplication([]);load_fonts();font=QFont('Pretendard');font.setPixelSize(18);app.setFont(tabular(font))
    w=Window();w.showMaximized();return app.exec()
if __name__=='__main__':raise SystemExit(main())
