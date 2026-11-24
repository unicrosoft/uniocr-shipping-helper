from PySide6.QtWidgets import QWidget,QPushButton,QLineEdit
from uni_ui.design import AutomaticSaveAction


def test_presence_proposal_never_writes_or_confirms_and_preserves_zero(qapp):
    parent=QWidget();button=QPushButton(parent);field=QLineEdit(parent);calls=[]
    action=AutomaticSaveAction(button,parent,missing=lambda:[] if field.text().strip() else ['수량'],
        can_draft=lambda:False,signals=[field.textChanged])
    button.clicked.connect(lambda:calls.append('explicit'))
    assert button.text()=='임시 저장' and not button.isEnabled() and '수량' in button.toolTip()
    field.setText('0');assert button.text()=='저장' and button.property('uniSaveRoute')=='ready' and button.isEnabled()
    assert not calls and '검증' in button.accessibleDescription()
    field.setText('잘못된 수량');assert button.property('uniSaveRoute')=='ready' and not calls
    button.click();assert calls==['explicit']
    field.clear();assert button.property('uniSaveRoute')=='draft' and not button.isEnabled()
    assert action.parent() is parent
