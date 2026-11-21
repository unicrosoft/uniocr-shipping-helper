"""Approved presentation contracts, with no business module or storage imports."""
import pytest
from PySide6.QtCore import Qt,QDate,QPoint
from PySide6.QtGui import QFont,QPalette
from PySide6.QtWidgets import QWidget,QVBoxLayout,QDateEdit,QStyle,QStyleOptionSpinBox,QStyleOptionViewItem,QAbstractItemView,QTableView
from PySide6.QtTest import QTest

def settle(qapp):
    for _ in range(5):qapp.processEvents()

def test_opt_in_does_not_change_existing_defaults_or_other_windows(qapp):
    from uni_ui.theme import DEFAULT_THEME,controls_style
    from uni_ui.design import apply_design,button
    original=(controls_style(),QFont(qapp.font()),QPalette(qapp.palette()))
    untouched=QWidget();before=(untouched.font(),untouched.styleSheet(),untouched.palette())
    root=QWidget();layout=QVBoxLayout(root);b=button('저장');layout.addWidget(b);apply_design(root);root.show();settle(qapp)
    assert b.font().family()=='Pretendard' and b.height()>=48
    assert (controls_style(),qapp.font(),qapp.palette())==original and DEFAULT_THEME.font_family=='Malgun Gothic'
    assert (untouched.font(),untouched.styleSheet(),untouched.palette())==before
    root.close();untouched.close()

def test_assets_are_local_repeatable_and_have_validated_identifiers(qapp):
    from uni_ui.design.assets import load_fonts,read_resource,icon,asset_manifest
    assert load_fonts()==load_fonts() and len(load_fonts())==3
    assert asset_manifest()['pretendard']['version']=='1.3.9'
    assert asset_manifest()['lucide']['version']=='1.75.0'
    assert read_resource('fonts/Pretendard-Regular.ttf')
    assert not icon('save').pixmap(24,24).isNull()
    for args in [('../secret',),('save','red;image:url(x)'),('save','#182230',9)]:
        with pytest.raises(ValueError):icon(*args)
    with pytest.raises(ValueError):read_resource('../secret')

def test_explicit_controls_preserve_text_callbacks_and_disabled_state(qapp):
    from uni_ui.design import button,line_edit,multiline_edit,label
    count=[];b=button('저장',lambda:count.append(1),role='primary',icon_name='save');b.click();assert count==[1]
    b.setEnabled(False);b.click();assert count==[1] and b.text()=='저장'
    field=line_edit('미정');field.setText('사용자 수정');assert field.text()=='사용자 수정'
    assert label('<b>원문</b>').textFormat()==Qt.TextFormat.PlainText
    memo=multiline_edit('원문\n두 번째 줄',read_only=True);assert memo.isReadOnly() and memo.toPlainText()=='원문\n두 번째 줄'

def test_table_selection_is_display_only_and_uses_stable_geometry(qapp):
    from uni_ui.design import table,apply_design,STATUS_ROLE,COLORS
    t=table(('거래처','수량'),[('매우 긴 합성 거래처명 '*5,'1,024'),('다른 합성 거래처','9')],numeric_columns=(1,),selection_mode=QAbstractItemView.SelectionMode.MultiSelection)
    t.item(0,0).setData(STATUS_ROLE,'warning');t.item(0,1).setData(STATUS_ROLE,'warning');apply_design(t);t.resize(760,300);t.show();settle(qapp)
    delegate=t.itemDelegate();index=t.model().index(0,0);opt=QStyleOptionViewItem();opt.initFrom(t);opt.rect=t.visualRect(index);opt.font=t.font()
    original=t.item(0,0).text();plan=delegate.plan(index,opt);size=(t.rowHeight(0),t.columnWidth(0),t.visualRect(index))
    t.selectRow(0);t.selectRow(1);settle(qapp)
    assert delegate.paint_font(opt,True).weight()==QFont.Weight.DemiBold
    assert delegate.paint_font(opt,False).weight()==QFont.Weight.Normal
    assert delegate.plan(index,opt)==plan and (t.rowHeight(0),t.columnWidth(0),t.visualRect(index))==size
    assert delegate.colors(index,True,False)[0]==COLORS['warning_bg']
    assert t.item(0,0).text()==original and t.item(0,0).toolTip()==original
    assert t.item(0,1).textAlignment()&int(Qt.AlignmentFlag.AlignRight)
    assert len({i.row() for i in t.selectedIndexes()})==2
    assert delegate.colors(t.model().index(1,0),False,True)[0]!=delegate.colors(t.model().index(1,0),True,False)[0]
    t.close()

def test_unknown_business_background_is_not_reclassified(qapp):
    from uni_ui.design import table
    from PySide6.QtGui import QColor
    t=table(('상태',),[('업무 모듈이 지정한 상태',)])
    t.item(0,0).setBackground(QColor('#e7e9ee'));index=t.model().index(0,0)
    assert t.itemDelegate().colors(index,True,False)[0]=='#e7e9ee'

def test_date_attachment_keeps_value_format_range_and_signal_contract(qapp):
    from uni_ui.design import install_calendar,CalendarPopup,apply_design
    d=QDateEdit();d.setCalendarPopup(True);d.setDisplayFormat('yyyy.MM.dd');d.setDateRange(QDate(2026,1,1),QDate(2027,12,31));d.setDate(QDate(2026,11,30));d.setFixedHeight(48)
    values=[];d.dateChanged.connect(values.append);before=(d.date(),d.displayFormat(),d.minimumDate(),d.maximumDate())
    popup=install_calendar(d,today_provider=lambda:QDate(2026,11,20));assert isinstance(popup,CalendarPopup)
    for _ in range(3):apply_design(d);assert install_calendar(d) is popup
    d.show();settle(qapp);assert not values and (d.date(),d.displayFormat(),d.minimumDate(),d.maximumDate())==before
    opt=QStyleOptionSpinBox();d.initStyleOption(opt);rect=d.style().subControlRect(QStyle.ComplexControl.CC_SpinBox,opt,QStyle.SubControl.SC_SpinBoxEditField,d)
    assert abs(d.lineEdit().geometry().center().y()-rect.center().y())<=1
    assert d.lineEdit().geometry().top()>=0 and d.lineEdit().geometry().bottom()<d.height()
    assert d.lineEdit().alignment()&Qt.AlignmentFlag.AlignVCenter
    d.close()

def test_unspecified_date_is_never_invented(qapp):
    from uni_ui.design import date_edit
    for value in [None,QDate(),'미정']:
        with pytest.raises((ValueError,TypeError)):date_edit(value)

def test_calendar_native_navigation_selection_and_roles(qapp):
    from uni_ui.design import date_edit,COLORS
    from PySide6.QtWidgets import QToolButton
    d=date_edit(QDate(2026,11,30));p=d.calendarWidget();p._today_provider=lambda:QDate(2026,11,20)
    assert p.cell_style(QDate(2026,11,20))['today'] and p.cell_style(QDate(2026,11,30))['selected']
    assert p.cell_style(QDate(2026,11,30))['background']==COLORS['blue']
    assert not p.findChild(QToolButton,'qt_calendar_prevmonth').icon().isNull()
    d.show();QTest.mouseClick(d,Qt.MouseButton.LeftButton,pos=QPoint(d.width()-16,d.height()//2));settle(qapp)
    assert p.isVisible()
    view=p.findChild(QTableView,'qt_calendar_calendarview');view.setFocus();QTest.keyClick(view,Qt.Key.Key_Left);settle(qapp)
    assert p.selectedDate()==QDate(2026,11,29)
    p.setEnabled(False);assert not p.cell_style(QDate(2026,11,29))['enabled']
    p.close();d.close()

@pytest.mark.parametrize('body',['변경 내용을 저장할까요?','긴 안내 문구와 경로를 확인하세요. '*24+'\n'+'아주긴합성파일이름'*35])
def test_content_prompt_wraps_and_keeps_explicit_actions(qapp,body):
    from uni_ui.design import Prompt
    d=Prompt(None,'저장하지 않은 변경 사항',body,(('계속 편집','continue'),('저장하고 이동','save')))
    d.show();settle(qapp)
    assert d.message.text()==body and list(d.buttons)==['continue','save']
    assert d.title_label.font().pixelSize()==24 and d.title_label.font().weight()==QFont.Weight.Bold
    assert d.message.font().pixelSize()==20
    assert d.message.height()>=d.message.heightForWidth(d.message.width())
    assert all(b.height()>=48 and b.font().pixelSize()==18 for b in d.buttons.values())
    assert d.height()<=1080 and d.width()<=1920
    d.buttons['save'].setEnabled(False);d.buttons['save'].click();assert d.isVisible() and d.choice is None
    d.buttons['continue'].click();settle(qapp);assert not d.isVisible() and d.choice=='continue'

def test_prompt_close_and_extra_input_are_caller_owned(qapp):
    from uni_ui.design import Prompt,line_edit
    d=Prompt(None,'수정','값을 확인하세요.',(('취소','cancel'),('저장','save')));field=line_edit('보호할 입력');d.add_content(field);d.show();settle(qapp)
    field.setText('변경한 합성 입력');d.reject();settle(qapp)
    assert d.choice is None and field.text()=='변경한 합성 입력'
    d.show();settle(qapp);d.buttons['save'].click();settle(qapp);assert d.choice=='save' and field.text()=='변경한 합성 입력'
