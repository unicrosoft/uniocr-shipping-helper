"""Exercise the real calendar-button parents, not a different QA-only owner."""
from copy import deepcopy
import pytest
from PySide6.QtCore import QTimer,Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QLabel,QApplication
from PySide6.QtTest import QTest
from shipping_store import Shipment
from proof_files import ProofFile
from proof_storage import add
from conftest import wait


def contrast(a,b):
    def lum(color):
        channels=[color.redF(),color.greenF(),color.blueF()]
        channels=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in channels]
        return sum(v*w for v,w in zip(channels,(.2126,.7152,.0722)))
    x,y=sorted((lum(a),lum(b)))
    return (y+.05)/(x+.05)


@pytest.mark.menu_integration
@pytest.mark.parametrize('mode,theme',[('menu','dark'),('menu','light'),('shipping','default')])
def test_calendar_owned_jl_proof_and_nested_review_use_one_readable_palette(qapp,assembled,samples,mode,theme):
    from jl_ui import RequestDialog
    from proof_ui import ProofDialog
    from proof_review_ui import ProofReviewDialog
    module=assembled(mode);w=module.shipping.workspace;store=module.store
    app_palette=QPalette(qapp.palette())
    if mode=='menu':module.host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
    r=store.save(Shipment(customer='테마 합성 거래처',shipping_company='jiwoo',request_date=w.day.date().toString('yyyy-MM-dd')))
    data=(samples/'sample.png').read_bytes();import hashlib
    add(store,r,'statement',[ProofFile('합성 증빙.png','image/png',data,hashlib.sha256(data).hexdigest())])
    w.focus_registered(store.get(r.id));before=deepcopy(store.get(r.id));errors=[];visited=[]
    def readable(dialog,editor):
        qapp.processEvents();palette=editor.palette()
        if hasattr(dialog,'error'):
            dialog.error.setText('저장 안내 · 확인 필요')
            qapp.processEvents()
            assert contrast(dialog.error.palette().color(QPalette.ColorRole.WindowText),dialog.palette().color(QPalette.ColorRole.Window))>=4.5
        text_role,base_role=((QPalette.ColorRole.WindowText,QPalette.ColorRole.Window) if isinstance(editor,QLabel)
                             else (QPalette.ColorRole.Text,QPalette.ColorRole.Base))
        background=dialog.palette().color(base_role) if isinstance(editor,QLabel) else palette.color(base_role)
        assert contrast(palette.color(text_role),background)>=4.5,(type(dialog).__name__,type(editor).__name__,palette.color(text_role).name(),background.name())
        for label in dialog.findChildren(QLabel):
            if label.text() and label.isVisible() and not label.styleSheet():
                parent=label.parentWidget()
                while parent is not None and (parent.palette().color(QPalette.ColorRole.Window).alpha()==0 or
                        not (parent.isWindow() or parent.autoFillBackground() or parent.testAttribute(Qt.WidgetAttribute.WA_StyledBackground))):
                    parent=parent.parentWidget()
                background=parent.palette().color(QPalette.ColorRole.Window) if parent is not None else dialog.palette().color(QPalette.ColorRole.Window)
                assert contrast(label.palette().color(QPalette.ColorRole.WindowText),background)>=4.5,(type(dialog).__name__,label.text(),label.palette().color(QPalette.ColorRole.WindowText).name(),background.name())
        assert qapp.palette()==app_palette
    def invoke(control,kind,action):
        timer=QTimer();timer.setInterval(10)
        def tick():
            dialog=QApplication.activeModalWidget()
            if not isinstance(dialog,kind):return
            timer.stop();visited.append(kind.__name__)
            try:action(dialog)
            except Exception as exc:errors.append(exc)
            finally:dialog.reject()
        timer.timeout.connect(tick);timer.start()
        w.detail.ensureWidgetVisible(control);qapp.processEvents();QTest.mouseClick(control,Qt.MouseButton.LeftButton)
        timer.stop()
    invoke(w.detail.jl_button,RequestDialog,lambda d:readable(d,d.body))
    receipt=next(t for t in r.tasks if t.title=='영수증 처리')
    def manager(dialog):
        readable(dialog,dialog.status)
        invoke(dialog.review_button,ProofReviewDialog,lambda d:readable(d,d.note))
    # QLabel status uses Window roles; test editor roles on the dialog palette as well.
    invoke(w.detail.proof_buttons[receipt.id],ProofDialog,manager)
    assert not errors,errors
    assert visited==[RequestDialog.__name__,ProofDialog.__name__,ProofReviewDialog.__name__]
    assert store.get(r.id)==before and qapp.palette()==app_palette
