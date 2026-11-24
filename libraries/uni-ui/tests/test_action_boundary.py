from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QPushButton,QLineEdit
from uni_ui.design import ActionBoundaryNotice,apply_design


def test_read_only_boundary_keeps_both_roles_without_changing_actions(qapp):
    root=QWidget();layout=QVBoxLayout(root);edit=QLineEdit('합성 입력');save=QPushButton('저장');save.setToolTip('기존 설명')
    layout.addWidget(edit);notice=ActionBoundaryNotice(root,storage='입력 보관·반영',completion='체크박스 직접 조작');layout.addWidget(notice);layout.addWidget(save)
    events=[];save.clicked.connect(lambda:events.append('save'));edit.textChanged.connect(lambda _:events.append('edit'))
    root.resize(640,180);apply_design(root);root.show();qapp.processEvents()
    assert notice.storage_label.textFormat()==notice.completion_label.textFormat()==Qt.TextFormat.PlainText
    assert notice.storage_label.isVisible() and notice.completion_label.isVisible()
    assert notice.storage_label.geometry().intersects(notice.completion_label.geometry()) is False
    assert save.text()=='저장' and save.toolTip()=='기존 설명' and edit.text()=='합성 입력' and not events
    save.click();assert events==['save'];root.hide();root.deleteLater()


def test_long_boundary_preserves_full_text_without_growing_width(qapp):
    root=QWidget();layout=QVBoxLayout(root)
    notice=ActionBoundaryNotice(root,storage='합성 긴 입력 <원문> '*30,completion='기존 완료 확인 '*30);layout.addWidget(notice)
    root.resize(360,100);root.show();qapp.processEvents()
    assert root.width()==360 and notice.minimumWidth()==0
    assert notice.storage_label.text()==notice.storage_label.toolTip()
    assert notice.completion_label.text()==notice.completion_label.accessibleDescription()
    assert notice.accessibleDescription()==notice.full_text and notice.toolTip()==notice.full_text
    assert notice.sizeHint().height()<60
    root.hide();root.deleteLater()
