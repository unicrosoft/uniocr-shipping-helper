from PySide6.QtWidgets import QWidget,QComboBox,QLineEdit,QPlainTextEdit
from uni_ui.design import field_label,set_field_required,mark_form_required,mark_required_columns,AutomaticSaveState


def test_required_label_is_safe_accessible_and_optional_is_plain(qapp):
    field=QLineEdit();caption=field_label('이름 <원문>',field,required=True)
    assert '&lt;원문&gt;' in caption.text() and '#B42318' in caption.text()
    assert caption.buddy() is field and '필수' in field.accessibleName()
    assert field_label('참고',QLineEdit()).text()=='참고'


def test_state_is_display_only_whitespace_empty_and_zero_selection(qapp):
    root=QWidget();state=QComboBox(root);state.addItem('임시','draft');state.addItem('정식','ready')
    choice=QComboBox(root);choice.addItem('선택',None);choice.addItem('명시적0',0)
    text=QLineEdit(root);memo=QPlainTextEdit(root)
    automatic=AutomaticSaveState(state,[choice,text,memo],root)
    assert not state.isEnabled() and state.currentData()=='draft'
    choice.setCurrentIndex(1);text.setText('0');memo.setPlainText('입력')
    assert state.currentData()=='ready'
    text.setText(' \t ');assert state.currentData()=='draft'
    memo.clear();text.setText('유지');assert state.currentData()=='draft'
    memo.setPlainText('입력');assert state.currentData()=='ready'
    assert automatic.parent() is root


def test_conditional_requirement_restores_caption_and_accessible_name(qapp):
    control=QLineEdit();control.setAccessibleName('기존 입력 이름')
    caption=field_label('사유 <원문>',control)
    for _ in range(2):
        set_field_required(caption,'사유 <원문>',control)
        assert caption.property('uniRequired') and '&lt;원문&gt;' in caption.text()
        assert control.accessibleName()=='기존 입력 이름 필수'
        set_field_required(caption,'사유 <원문>',control,required=False)
        assert caption.text()=='사유 <원문>' and control.accessibleName()=='기존 입력 이름'


def test_required_header_renders_red_without_changing_rows_or_model(qapp):
    from PySide6.QtWidgets import QTableWidget
    from PySide6.QtGui import QColor
    table=QTableWidget(2,2);table.setHorizontalHeaderLabels(['출고 회사','참고'])
    table.horizontalHeader().setSectionsMovable(True);table.horizontalHeader().setSectionsClickable(True)
    table.setColumnWidth(0,180);table.setColumnWidth(1,180)
    header=mark_required_columns(table,{0:('출고 회사','')})
    assert header.sectionsMovable() and header.sectionsClickable() and table.columnWidth(0)==180
    table.setColumnWidth(0,180);table.setColumnWidth(1,180);table.resize(410,160);table.show();qapp.processEvents()
    before=table.rowHeight(0);image=header.grab().toImage()
    assert table.horizontalHeaderItem(0).text()=='출고 회사' and table.rowHeight(0)==before
    assert any(image.pixelColor(x,y)==QColor('#B42318') for x in range(min(180,image.width())) for y in range(image.height()))
    table.close()
