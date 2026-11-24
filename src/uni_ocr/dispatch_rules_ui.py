"""Human-readable local rule editor; writes preferences only after explicit Save."""
from PySide6.QtCore import QTime
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QTabWidget,QWidget,
    QTimeEdit,QSpinBox,QCheckBox,QComboBox,QTableWidget,QMessageBox,QHeaderView,QScrollArea)
from shipping_input import ShippingLineEdit
from dispatch_rules import Rules,Route,REGIONS,ORIGINS,PATTERNS,defaults
from hotkey_settings import SettingsError
from shipping_ui import button,plain_label


def clock(value):
    edit=QTimeEdit(QTime(value//60,value%60));edit.setDisplayFormat('HH:mm');return edit


def number(value):
    edit=QSpinBox();edit.setRange(0,2147483647);edit.setValue(value);edit.setSuffix('분');return edit


class RuleEditor(QDialog):
    def __init__(self,settings,rules,parent=None,warning=''):
        super().__init__(parent);self.settings=settings;self.saved=False;self.setWindowTitle('배차 권장 규칙 설정')
        area=self.screen().availableGeometry();self.resize(min(780,area.width()-24),min(690,area.height()-48))
        outer=QVBoxLayout(self)
        outer.addWidget(plain_label(warning or '업무 경험에 따른 권장값입니다. 원본 일정·출고 데이터는 바꾸지 않으며 배차 가능 여부를 보장하지 않습니다.'))
        self.tabs=QTabWidget();outer.addWidget(self.tabs,1)
        general=QWidget();form=QFormLayout(general);form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.origin=QComboBox()
        for region in ORIGINS:self.origin.addItem(region,region)
        form.addRow('이동시간의 기준 상차권역',self.origin)
        self.daeso=ShippingLineEdit();self.sinnaero=ShippingLineEdit()
        form.addRow('대소 기본 상차지',self.daeso);form.addRow('신내로 기본 상차지',self.sinnaero)
        form.addRow(plain_label('상조용품은 신내로를 추천합니다. 원문 상차지를 덮어쓰지 않으며, 주소 변경은 이후 선택할 후보에만 적용합니다. 기존 출고는 그대로 유지합니다.'))
        form.addRow(plain_label('상차지 미입력은 이 기준으로 채우지 않습니다. 명시된 실제 장소가 기준 권역과 일치할 때만 이동시간을 사용합니다.'))
        self.work_start=clock(510);self.lunch_start=clock(720);self.lunch_end=clock(780);self.work_end=clock(1080)
        for title,edit in (('업무 시작',self.work_start),('점심 시작',self.lunch_start),('점심 종료',self.lunch_end),('업무 종료',self.work_end)):form.addRow(title,edit)
        form.addRow(plain_label('매일 같은 업무시간 적용 · 공휴일 자동 이동 없음. 점심 시작·업무 종료 시각은 제외하며 이전 가능 시각을 1분 단위로 표시합니다.'))
        self.lead=number(120);form.addRow('기사 섭외 여유 (120분=2시간)',self.lead)
        self.safety=QCheckBox('지정 상차시각의 안전 권장 규칙 사용');form.addRow(self.safety)
        self.safety_loading=clock(960);self.safety_request=clock(660)
        form.addRow('이 시각에 상차하면',self.safety_loading);form.addRow('같은 날 이 시각에 배차 권장',self.safety_request)
        from uni_ui.design import mark_form_required
        self.required_labels=mark_form_required(form,[self.origin,self.daeso,self.sinnaero,self.work_start,self.lunch_start,self.lunch_end,self.work_end,self.lead,self.safety_loading,self.safety_request])
        form.addRow(plain_label('안전 권장 규칙을 일반 여유시간 역산보다 우선합니다. 마감시간이 아닙니다.'))
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(general)
        self.tabs.addTab(scroll,'업무·여유시간')
        routes_page=QWidget();routes_layout=QVBoxLayout(routes_page)
        routes_layout.addWidget(plain_label('이동시간은 실제 도로 소요시간이 아닌 경험값입니다. 60분=1시간. 시간 사용을 끄면 하차시간 역산은 보류합니다. 상차일시·장소가 확인되면 상차 기준 권장은 가능합니다.'))
        self.routes=QTableWidget(len(REGIONS),5);self.routes.setHorizontalHeaderLabels(['하차 권역','시간 사용','최소(분)','최대(분)','운송 패턴'])
        from uni_ui.design import mark_required_columns
        mark_required_columns(self.routes,{2:('최소(분)',' · 시간 사용 시'),3:('최대(분)',' · 시간 사용 시'),4:('운송 패턴','')})
        self.routes.verticalHeader().hide();self.routes.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.routes.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.routes.horizontalHeader().setStretchLastSection(True)
        self.route_controls={}
        for index,region in enumerate(REGIONS):
            from PySide6.QtWidgets import QTableWidgetItem
            self.routes.setItem(index,0,QTableWidgetItem(region))
            enabled=QCheckBox('사용');low=number(0);high=number(0);pattern=QComboBox()
            for key,title in PATTERNS.items():pattern.addItem(title,key)
            self.route_controls[region]=(enabled,low,high,pattern)
            for column,widget in enumerate((enabled,low,high,pattern),1):self.routes.setCellWidget(index,column,widget)
            enabled.toggled.connect(lambda value,a=low,b=high:(a.setEnabled(value),b.setEnabled(value)))
            self.routes.setRowHeight(index,34)
        routes_layout.addWidget(self.routes,1);self.tabs.addTab(routes_page,'권역별 이동시간·패턴')
        self.error=plain_label();self.error.setStyleSheet('color:#b42318;');outer.addWidget(self.error)
        actions=QHBoxLayout();actions.addWidget(button('초기값 불러오기',lambda:self.populate(defaults())));actions.addStretch()
        self.save_button=button('규칙 저장',self.save);self.cancel_button=button('취소',self.reject)
        actions.addWidget(self.save_button);actions.addWidget(self.cancel_button);outer.addLayout(actions)
        self.populate(rules or defaults());self.initial=self.value()
        self.safety.toggled.connect(lambda v:(self.safety_loading.setEnabled(v),self.safety_request.setEnabled(v)))

    def populate(self,rules):
        self.daeso.setText(rules.daeso);self.sinnaero.setText(rules.sinnaero)
        self.origin.setCurrentIndex(self.origin.findData(rules.origin));self.lead.setValue(rules.lead)
        for key in ('work_start','work_end','lunch_start','lunch_end','safety_loading','safety_request'):
            value=getattr(rules,key);getattr(self,key).setTime(QTime(value//60,value%60))
        self.safety.setChecked(rules.safety_enabled)
        self.safety_loading.setEnabled(rules.safety_enabled);self.safety_request.setEnabled(rules.safety_enabled)
        for rule in rules.routes:
            enabled,low,high,pattern=self.route_controls[rule.region]
            enabled.setChecked(rule.maximum is not None);low.setValue(rule.minimum or 0);high.setValue(rule.maximum or 0)
            low.setEnabled(enabled.isChecked());high.setEnabled(enabled.isChecked())
            pattern.setCurrentIndex(pattern.findData(rule.pattern))

    def value(self):
        values={k:getattr(self,k).time().hour()*60+getattr(self,k).time().minute() for k in ('work_start','work_end','lunch_start','lunch_end','safety_loading','safety_request')}
        routes=tuple(Route(region,low.value() if enabled.isChecked() else None,high.value() if enabled.isChecked() else None,pattern.currentData())
            for region,(enabled,low,high,pattern) in self.route_controls.items())
        return Rules(origin=self.origin.currentData(),lead=self.lead.value(),safety_enabled=self.safety.isChecked(),routes=routes,daeso=self.daeso.text(),sinnaero=self.sinnaero.text(),**values)

    def save(self):
        try:self.settings.save(self.value())
        except SettingsError as exc:self.error.setText(str(exc));return
        self.saved=True;self.accept()

    def reject(self):
        if self.value()!=self.initial:
            answer=QMessageBox.question(self,'배차 규칙 편집 취소','저장하지 않은 배차 규칙 변경을 버릴까요?',QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)
            if answer!=QMessageBox.StandardButton.Discard:return
        super().reject()
