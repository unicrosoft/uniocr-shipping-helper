"""The real composition exposes overview without loading unrelated pages."""
import pytest
import json
from PySide6.QtCore import QTimer,QPoint,QRect
from PySide6.QtWidgets import QApplication


def test_integrated_entry_and_shipping_tools_use_current_owned_paths(assembled,qapp):
    c=assembled();seen=[];errors=[]
    def close_dialog():
        d=c.drafts.dialog if c.drafts is not None else None
        if d is None:return
        timer.stop();seen.append(d)
        try:
            assert c.drafts.index.owners=={'shipping':c.store.path,'journal':c.backups.paths['journal'],'calendar':c.backups.paths['calendar']}
            assert c.journal is None and c.calendar is None
            assert not d.items and d.continue_button.isEnabled() is False
            assert any(a.text()=='임시 작성 목록' for a in c.shipping.workspace.tools_menu.actions())
        except Exception as exc:errors.append(exc)
        d.reject()
    timer=QTimer();timer.setInterval(10);timer.timeout.connect(close_dialog);timer.start()
    watchdog=QTimer();watchdog.setSingleShot(True)
    def expired():
        errors.append(AssertionError('Overview did not open'))
        d=QApplication.activeModalWidget()
        if d is not None:d.reject()
    watchdog.timeout.connect(expired);watchdog.start(5000)
    try:c.draft_button.click()
    finally:timer.stop();watchdog.stop()
    assert seen and not errors,errors
    assert c.drafts.dialog is None and c.journal is None and c.calendar is None


def test_standalone_shipping_overview_does_not_resolve_other_module_stores(assembled,qapp):
    c=assembled('shipping');seen=[]
    timer=QTimer();timer.setInterval(10)
    def close_dialog():
        if c.drafts is not None and c.drafts.dialog is not None:
            timer.stop();seen.append(dict(c.drafts.index.owners));c.drafts.dialog.reject()
    timer.timeout.connect(close_dialog);timer.start()
    watchdog=QTimer();watchdog.setSingleShot(True);watchdog.timeout.connect(lambda:QApplication.activeModalWidget().reject() if QApplication.activeModalWidget() else None);watchdog.start(5000)
    try:c.show_drafts()
    finally:timer.stop();watchdog.stop()
    assert seen==[{'shipping':c.store.path}] and c.journal is None and c.calendar is None


@pytest.mark.parametrize('size',[(1920,1080),(640,480)])
def test_common_footer_keeps_draft_backup_and_version_reachable(assembled,qapp,tmp_path,size):
    c=assembled();host=c.host;area=host.screen().availableGeometry()
    if size[0]==1920:host.showMaximized()
    else:host.resize(*size);host.move(area.topLeft()+QPoint(8,8));host.show()
    qapp.processEvents()
    for w in (c.draft_button,c.backup_button,host.version):
        assert w.isVisible() and host.rect().contains(QRect(w.mapTo(host,QPoint()),w.size()))
        if qapp.platformName()=='windows':assert area.contains(QRect(w.mapToGlobal(QPoint()),w.size()))
    if qapp.platformName()=='windows':
        if host.isMaximized():
            # Compare with the same layout without the new entry. Native frame
            # and Qt/DPI rounding are not an assertion about button visibility.
            current=(host.height(),host.minimumSizeHint().height())
            geometry=dict(client=QRect(host.mapToGlobal(QPoint()),host.size()).getRect(),frame=host.frameGeometry().getRect(),work_area=area.getRect())
            c.draft_button.hide();qapp.processEvents();baseline=(host.height(),host.minimumSizeHint().height())
            c.draft_button.show();qapp.processEvents()
            (tmp_path/'window-boundary.json').write_text(json.dumps(dict(current=current,without_new_button=baseline,geometry=geometry)),encoding='utf8')
            assert current==baseline
        else:assert area.contains(host.frameGeometry())
    assert host.grab().save(str(tmp_path/f'draft-entry-{size[0]}.png'))
