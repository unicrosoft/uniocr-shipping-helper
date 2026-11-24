from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QComboBox,QLineEdit,QPushButton
from uni_ui.design import AutomaticSaveState,AutomaticSaveAction,MissingFieldsNotice,field_label


def test_missing_fields_refresh_before_route_changes_without_writes(qapp):
    root=QWidget();layout=QVBoxLayout(root);fields=[QLineEdit(),QLineEdit()]
    for caption,control in zip(('거래처','수량'),fields):
        control.setAccessibleName('입력 화면 '+caption)
        field_label(caption,control,required=True);layout.addWidget(control)
    state=QComboBox();state.addItem('임시','draft');state.addItem('정식','ready')
    tracker=AutomaticSaveState(state,fields,root)
    notice=MissingFieldsNotice(root,tracker.missing,changed=tracker.changed);layout.addWidget(notice)
    assert notice.fields==('거래처','수량') and not notice.isHidden()
    fields[0].setText('합성');assert notice.fields==('수량',) and state.currentData()=='draft'
    fields[1].setText('0');assert state.currentData()=='ready' and notice.isHidden()
    fields[1].setText(' \t ');assert notice.fields==('수량',) and not notice.isHidden()
    root.deleteLater()


def test_long_notice_elides_display_only_and_does_not_resize_form(qapp):
    root=QWidget();layout=QVBoxLayout(root);save=QPushButton();layout.addWidget(save)
    missing=['항목 '+str(i)+' <원문>' for i in range(20)]
    route=AutomaticSaveAction(save,root,missing=lambda:missing,can_draft=lambda:True)
    notice=MissingFieldsNotice(root,route.missing,changed=route.changed);layout.addWidget(notice)
    root.resize(360,160);root.show();qapp.processEvents()
    assert root.width()==360 and notice.textFormat()==Qt.TextFormat.PlainText
    assert notice.text()!=notice.full_text and '…' in notice.text()
    assert all(v in notice.toolTip() for v in missing) and notice.accessibleDescription()==notice.full_text
    assert notice.fontMetrics().horizontalAdvance(notice.text())<=notice.contentsRect().width()-2*notice.margin()
    missing[:]=['항목 1'];route.refresh();assert notice.fields==('항목 1',)
    root.close();root.deleteLater()
