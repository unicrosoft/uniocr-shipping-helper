import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from app import MainWindow, PageView
from core import Word
from session_state import FileViewState
from test_app import qapp, pump, samples
from test_session_state import loaded, open_cached


def word(text, x, y, line, score, order=0):
    return Word(text, ((x,y),(x+100,y),(x+100,y+45),(x,y+45)), line, order, score)


def words():
    # Deliberately not stored in reading order.
    return [word('last',2200,1600,3,.4), word('safe',200,180,0,.99),
            word('12s4',650,650,1,.3), word('unknown',1400,1100,2,None),
            word('boundary',400,180,0,.85,1)]


def image():
    result=QImage(3000,2000,QImage.Format.Format_RGB32)
    result.fill(0xffffffff)
    return result


def window_with_words(qapp):
    window=MainWindow()
    window.path='synthetic.png'
    window.view.set_page(image(),words())
    window.update_controls()
    window.show()
    for _ in range(12):qapp.processEvents()
    return window


def close(window,qapp):
    window.request_exit()
    pump(qapp,lambda:not window.thread.isRunning())
    # These tests install protected synthetic QMimeData. Release it while Qt is
    # alive, after the clipboard assertions, rather than in plugin destruction.
    qapp.clipboard().clear();qapp.processEvents()


@pytest.mark.parametrize('values',[[],[word('safe',0,0,0,.99)],[word('boundary',0,0,0,.85)]])
def test_empty_and_certain_pages_have_no_navigation_target(qapp,values):
    view=PageView()
    view.set_page(image(),values)
    assert view.review_indices==() and view.review_position is None
    assert view.navigate_review(1) is None and view.navigate_review(-1) is None
    assert view.review_highlight is None and view.words==values


@pytest.mark.parametrize('direction,expected',[(1,[2,3,0]),(-1,[0,3,2])])
def test_reading_order_and_endpoints_without_wrap(qapp,direction,expected):
    view=PageView()
    original=words();view.set_page(image(),original)
    assert view.review_indices==(2,3,0)
    assert [view.navigate_review(direction) for _ in range(3)]==expected
    position=view.review_position
    assert view.navigate_review(direction) is None and view.review_position==position
    assert view.words==original


def test_navigation_centers_highlight_without_changing_zoom_selection_or_clipboard(qapp):
    window=window_with_words(qapp)
    try:
        view=window.view
        view.select([1,4]);view.zoom(4)
        original=tuple(view.words);selection=set(view.selected);transform=view.transform()
        qapp.clipboard().setText('synthetic sentinel')
        for i in [2,3,0]:
            window.navigate_review(1)
            assert tuple(view.words)==original and view.selected==selection and view.transform()==transform
            assert qapp.clipboard().text()=='synthetic sentinel'
            assert view.review_highlight.polygon()==view.polygons[i]
            assert view.review_highlight.pen().isCosmetic()
            assert view.viewport().rect().contains(view.mapFromScene(view.polygons[i].boundingRect().center()))
        assert not window.review_next.isEnabled() and window.review_previous.isEnabled()
        assert window.review_position_label.text()=='3 / 3'
        QTest.keyClick(window,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='safe boundary')
        # Return to the ambiguous word; it is still copied exactly as OCR read it.
        window.navigate_review(-1);window.navigate_review(-1)
        point=view.mapFromScene(view.polygons[2].boundingRect().center())
        QTest.mouseDClick(view.viewport(),Qt.MouseButton.LeftButton,pos=point)
        pump(qapp,lambda:qapp.clipboard().text()=='12s4')
        assert view.words[2].text=='12s4' and not window.review_previous.isEnabled()
    finally:close(window,qapp)


def test_single_target_can_be_reached_from_either_initial_direction(qapp):
    window=window_with_words(qapp)
    try:
        for direction in [-1,1]:
            window.view.replace_words([word('one',100,100,0,None)])
            assert window.review_next.isEnabled() and window.review_previous.isEnabled()
            window.navigate_review(direction)
            assert window.review_position_label.text()=='1 / 1'
            assert not window.review_next.isEnabled() and not window.review_previous.isEnabled()
            assert window.view.review_highlight is not None
    finally:close(window,qapp)


def test_visibility_toggle_preserves_explicit_review_highlight_and_copy_selection(qapp):
    window=window_with_words(qapp)
    try:
        window.view.select([1]);window.navigate_review(1)
        marker=window.view.review_highlight
        window.review_toggle.setChecked(False)
        assert not window.view.review_marks and window.view.review_highlight is marker
        window.review_toggle.setChecked(True)
        assert len(window.view.review_marks)==3 and window.view.review_highlight is marker
        assert window.view.selected=={1}
    finally:close(window,qapp)


def test_initial_and_no_candidate_buttons_are_disabled(qapp):
    window=MainWindow();window.show()
    try:
        assert not window.review_next.isEnabled() and not window.review_previous.isEnabled()
        assert window.review_position_label.text()=='— / 0'
        window.path='synthetic.png'
        window.view.set_page(image(),[word('safe',100,100,0,.99)])
        window.update_controls()
        assert not window.review_next.isEnabled() and not window.review_previous.isEnabled()
        assert window.review_position_label.text()=='— / 0'
    finally:close(window,qapp)


def test_failed_and_cancelled_open_keep_review_work_and_allow_retry(qapp,samples):
    window=MainWindow();window.show()
    try:
        loaded(window,qapp,samples/'scanned.pdf')
        window.view.replace_words([word('12s4',300,250,0,.4)])
        window.view.select([0]);window.navigate_review(1)
        snapshot=FileViewState.capture(window)
        for target,cancel in [(samples/'broken.pdf',False),(samples/'sample.png',True)]:
            window.start(str(target),0)
            if cancel:window.cancel_job()
            pump(qapp,lambda:not window.busy)
            current=FileViewState.capture(window)
            assert current.words==snapshot.words and current.selected==snapshot.selected
            assert current.review_position==snapshot.review_position
            assert current.transform==snapshot.transform
            assert (current.horizontal,current.vertical)==(snapshot.horizontal,snapshot.vertical)
            assert window.view.review_highlight is not None
        loaded(window,qapp,samples/'sample.png')
        assert window.view.review_position is None
    finally:close(window,qapp)


@pytest.mark.parametrize('operation',['replace','page'])
def test_new_ocr_results_rebuild_targets_and_remove_stale_highlight(qapp,operation):
    view=PageView();view.set_page(image(),words());view.navigate_review(1)
    new=[word('new',100,100,0,.95)]
    if operation=='replace':view.replace_words(new)
    else:view.set_page(image(),new)
    assert view.review_indices==() and view.review_position is None and view.review_highlight is None
    view.restore_review_position(99)
    assert view.review_highlight is None


@pytest.mark.parametrize('guard',['busy','closing','capture_session','settings_dialog','numeric_dialog','region_dialog','region_mode'])
def test_navigation_does_not_interfere_with_processing_or_modal_modes(qapp,guard):
    window=window_with_words(qapp)
    try:
        if guard=='region_mode':window.view.set_region_mode(True)
        else:setattr(window,guard,True if guard in ['busy','closing'] else object())
        window.update_review_navigation()
        assert not window.review_previous.isEnabled() and not window.review_next.isEnabled()
        window.navigate_review(1)
        assert window.view.review_position is None
    finally:
        if guard=='region_mode':window.view.set_region_mode(False)
        else:setattr(window,guard,False if guard in ['busy','closing'] else None)
        close(window,qapp)


def test_page_and_file_round_trip_restore_review_cursor_without_changing_saved_view(qapp,samples):
    window=MainWindow();window.show()
    pdf,png=samples/'scanned.pdf',samples/'sample.png'
    try:
        loaded(window,qapp,pdf)
        window.view.replace_words(words());window.view.select([1]);window.view.zoom(2)
        window.navigate_review(1);first=FileViewState.capture(window)
        window.go(1);pump(qapp,lambda:not window.busy)
        assert window.view.review_position is None
        window.view.replace_words([word('page2',300,250,0,.4)])
        window.navigate_review(1);second=FileViewState.capture(window)
        loaded(window,qapp,png)
        open_cached(window,qapp,pdf)
        assert window.view.review_position==second.review_position
        assert window.view.review_highlight.polygon()==window.view.polygons[0]
        window.go(0);pump(qapp,lambda:not window.busy)
        actual=FileViewState.capture(window)
        assert actual.review_position==first.review_position
        assert actual.transform==first.transform and actual.selected==first.selected
        assert (actual.horizontal,actual.vertical)==(first.horizontal,first.vertical)
        assert window.view.review_highlight.polygon()==window.view.polygons[2]
    finally:close(window,qapp)


@pytest.mark.parametrize('size',[(1120,820),(720,500),(600,420)])
def test_review_buttons_remain_reachable_in_compact_tool_panel(qapp,size):
    window=window_with_words(qapp)
    try:
        window.resize(*size)
        for _ in range(12):qapp.processEvents()
        for button in [window.review_next,window.review_previous]:
            button.setFocus(Qt.FocusReason.TabFocusReason)
            for _ in range(12):qapp.processEvents()
            assert window.tool_panel.viewport().rect().contains(QRect(button.mapTo(window.tool_panel.viewport(),QPoint()),button.size()))
        assert window.view.viewport().height()>=70
    finally:close(window,qapp)
