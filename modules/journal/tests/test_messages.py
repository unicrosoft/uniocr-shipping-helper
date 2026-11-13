"""Rendered confirmation dialogs in the real workspace's inherited theme."""
import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox
import _uni_ui_library
from uni_ui.pages import Page, PageSpec
from uni_ui.workspace import THEMES
from workdori_app import WorkdoriWindow
from work_journal.page import JournalPage
from work_journal.store import JournalStore


def contrast(a, b):
    def luminance(color):
        channels=[color.redF(),color.greenF(),color.blueF()]
        return sum((v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)*w
                   for v,w in zip(channels,(.2126,.7152,.0722)))
    low,high=sorted((luminance(a),luminance(b)))
    return (high+.05)/(low+.05)


@pytest.mark.parametrize('theme',['dark','light'])
@pytest.mark.parametrize('kind',['delete','discard'])
@pytest.mark.parametrize('accept',[False,True])
def test_question_text_has_rendered_contrast_and_keeps_decision_semantics(tmp_path,theme,kind,accept):
    app=QApplication.instance() or QApplication([])
    original_palette=QPalette(app.palette())
    store=JournalStore(tmp_path/'synthetic.sqlite3')
    page=JournalPage(store)
    host=WorkdoriWindow((PageSpec('journal','업무일지',lambda:Page(page)),))
    host.theme_changed.connect(page.apply_workspace_theme)
    host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
    page.apply_workspace_theme(THEMES[theme])
    host.menu.select('journal');host.resize(1000,700);host.show();app.processEvents()
    errors=[];seen=[]
    timer=QTimer();timer.setInterval(20)
    choice=('삭제' if accept else '취소') if kind=='delete' else ('입력 버리기' if accept else '계속 작성')
    def observe():
        box=QApplication.activeModalWidget()
        if not isinstance(box,QMessageBox):return
        timer.stop();seen.append(box.windowTitle())
        try:
            label=box.findChild(QLabel,'qt_msgbox_label')
            assert label is not None and label.isVisible() and label.text()
            background=box.grab().toImage().pixelColor(10,10)
            foreground=label.palette().color(QPalette.ColorRole.WindowText)
            assert contrast(foreground,background)>=4.5,(foreground.name(),background.name())
            assert background.name().lower()==THEMES[theme].background.lower()
            assert box.defaultButton().text()==('취소' if kind=='delete' else '계속 작성')
            assert app.palette()==original_palette
        except Exception as exc:errors.append(exc)
        finally:
            target=next(b for b in box.buttons() if b.text()==choice)
            QTest.mouseClick(target,Qt.MouseButton.LeftButton)
    timer.timeout.connect(observe)
    try:
        if kind=='delete':
            page.todo.new_text.setText('합성 삭제 확인');page.todo.add()
            app.processEvents();timer.start()
            rect=page.todo.delegate.action_rects(page.todo.list.visualItemRect(page.todo.list.item(0)))[1]
            QTest.mouseClick(page.todo.list.viewport(),Qt.MouseButton.LeftButton,pos=rect.center())
            assert len(store.todos())==(0 if accept else 1)
        else:
            page.tabs.setCurrentIndex(1);page.entries.body.setPlainText('보호할 합성 미저장 기록')
            app.processEvents();timer.start();QTest.mouseClick(page.entries.new_button,Qt.MouseButton.LeftButton)
            assert page.entries.body.toPlainText()==('' if accept else '보호할 합성 미저장 기록')
        assert seen and not errors,errors
    finally:
        timer.stop();host.hide();host.deleteLater();app.processEvents();store.close()
