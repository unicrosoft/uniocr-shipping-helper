"""One opt-in design across real module pages; no real databases or settings."""
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QLineEdit,QPushButton,QPlainTextEdit


@pytest.mark.menu_integration
@pytest.mark.parametrize('theme',['dark','light'])
@pytest.mark.parametrize('key',['home','shipping','ocr','journal','calendar'])
def test_module_controls_share_approved_density_and_keep_data(qapp,assembled,key,theme):
    m=assembled();h=m.host
    if key=='ocr':h.resize(1920,1080)
    before=m.store.connection.serialize();palette=QPalette(qapp.palette())
    h.theme_choice.setCurrentIndex(0 if theme=='dark' else 1);assert h.menu.select(key);qapp.processEvents()
    if key=='journal':m.journal.todo.new_text.setText('미저장 합성 입력')
    primary={'home':lambda:h.home.open_buttons['shipping'],
             'shipping':lambda:m.shipping.workspace.request_button,
             'ocr':lambda:m.ocr.open_button,
             'journal':lambda:m.journal.todo.add_button,
             'calendar':lambda:m.calendar.new_button}[key]()
    explicit=key in ('home','shipping','ocr','journal','calendar')
    assert primary.font().pixelSize()==(18 if explicit else 13)
    if explicit:
        assert primary.minimumHeight()>=48
        assert ('Pretendard' in primary.font().family())
    else:assert primary.palette().color(QPalette.ColorRole.Button).name().lower()==h.workspace_theme.accent.lower()
    assert h.theme_choice.font().pixelSize()==18 and h.theme_choice.width()>=100
    assert m.store.connection.serialize()==before and qapp.palette()==palette


@pytest.mark.menu_integration
@pytest.mark.parametrize('theme',['dark','light'])
def test_owned_nested_dialog_gets_full_theme_but_external_dialog_does_not(qapp,assembled,theme):
    m=assembled();h=m.host;h.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
    outside=QDialog();original=QPalette(outside.palette());original_style=outside.styleSheet()
    dialog=QDialog(m.shipping.workspace);row=QVBoxLayout(dialog)
    field=QLineEdit('미저장 합성 입력');body=QPlainTextEdit('선택한 원문 유지');control=QPushButton('확인')
    for widget in (QLabel('합성 보조 창'),field,body,control):row.addWidget(widget)
    dialog.show();outside.show();qapp.processEvents()
    nested=QDialog(dialog);nested.show();qapp.processEvents()
    try:
        assert dialog.palette().color(QPalette.ColorRole.Window).name().lower()==h.workspace_theme.background.lower()
        assert field.font().pixelSize()==14 and body.font().pixelSize()==15 and control.font().pixelSize()==13
        assert field.text()=='미저장 합성 입력' and body.toPlainText()=='선택한 원문 유지'
        assert nested.palette().color(QPalette.ColorRole.Window).name().lower()==h.workspace_theme.background.lower()
        assert outside.palette()==original and outside.styleSheet()==original_style
    finally:nested.close();dialog.close();outside.close();nested.deleteLater();dialog.deleteLater();outside.deleteLater()


@pytest.mark.menu_integration
@pytest.mark.parametrize('theme',['dark','light'])
def test_real_shipment_editor_and_ocr_settings_share_style_without_saving(qapp,assembled,theme):
    from shipping_store import Shipment
    from shipping_ui import ShipmentEditor
    m=assembled();h=m.host;h.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
    record=m.store.save(Shipment(customer='합성 거래처',shipping_company='jiwoo'))
    before=asdict(m.store.get(record.id))
    editor=ShipmentEditor(m.store,m.store.get(record.id),m.shipping.workspace);editor.show();qapp.processEvents()
    try:
        from uni_ui.design import COLORS
        assert editor.property('uniDesignDialogRoot')
        assert editor.inputs['customer'].font().pixelSize()==18
        assert editor.request_date.known.palette().color(QPalette.ColorRole.WindowText).name().lower()==COLORS['text'].lower()
        assert editor.palette().color(QPalette.ColorRole.Window).name().lower()==COLORS['canvas'].lower()
        assert asdict(m.store.get(record.id))==before
    finally:editor.reject();editor.deleteLater();qapp.processEvents()
    h.menu.select('ocr');m.ocr.open_settings();qapp.processEvents()
    try:
        dialog=m.ocr.settings_dialog
        assert dialog is not None and dialog.property('uniDesignDialogRoot')
        assert dialog.palette().color(QPalette.ColorRole.Window).name().lower()==COLORS['canvas'].lower()
        assert m.ocr.shortcut_editor.font().pixelSize()==18
    finally:m.ocr.settings_dialog.reject();qapp.processEvents()


@pytest.mark.menu_integration
def test_all_five_sidebar_buttons_and_theme_selector_fit_minimum_window(qapp,assembled):
    m=assembled();h=m.host;h.resize(640,480);qapp.processEvents()
    assert h.width()==640 and h.height()==480
    assert h.menu.navigation.count()==5
    assert h.menu.compact_button.isVisible() and not h.menu.sidebar_area.isVisible()
    for i,spec in enumerate(h.menu.specs):
        from PySide6.QtTest import QTest
        QTest.mouseClick(h.menu.compact_button,Qt.MouseButton.LeftButton);qapp.processEvents()
        menu=h.menu.compact_menu;action=h.menu.compact_actions[spec.key]
        assert menu.isVisible() and menu.rect().contains(menu.actionGeometry(action))
        QTest.mouseClick(menu,Qt.MouseButton.LeftButton,pos=menu.actionGeometry(action).center());qapp.processEvents()
        assert h.menu.current_key==spec.key
    assert h.menu.compact_button.rect().translated(h.menu.compact_button.mapTo(h,QPoint())).right()<=640
    assert h.menu.select('ocr')
    for index in (0,1):
        h.theme_choice.setCurrentIndex(index);qapp.processEvents()
        preview=m.ocr.preview
        line_height=preview.fontMetrics().height()+2*preview.document().documentMargin()
        assert preview.viewport().height()>=line_height


@pytest.mark.parametrize('mode',['ocr','shipping'])
def test_standalone_does_not_acquire_workspace_presentation(qapp,assembled,mode):
    m=assembled(mode)
    assert not hasattr(m.host,'presentation')
    dialog=QDialog(m.host);before=dialog.styleSheet();dialog.show();qapp.processEvents()
    try:assert dialog.styleSheet()==before
    finally:dialog.close();dialog.deleteLater()

@pytest.mark.menu_integration
def test_owned_dialog_reopen_replaces_theme_without_style_growth(qapp,assembled):
    m=assembled();h=m.host;dialog=QDialog(m.shipping.workspace)
    original='QLabel#featureLabel {font-weight:600;}'
    dialog.setStyleSheet(original)
    try:
        for index in (0,1,0,1):
            h.theme_choice.setCurrentIndex(index);dialog.show();qapp.processEvents()
            assert dialog.styleSheet()==original+h.workspace_theme.dialog_style()
            assert dialog.property('workspacePresentationTheme')==h.workspace_theme.name
            dialog.hide();qapp.processEvents()
    finally:dialog.close();dialog.deleteLater()


@pytest.mark.menu_integration
@pytest.mark.parametrize('theme',['dark','light'])
@pytest.mark.parametrize('state',['normal','warning','complete'])
def test_painted_lists_keep_semantic_colors_and_blue_selection(qapp,assembled,theme,state):
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QImage,QPainter,QColor,QStandardItemModel,QStandardItem,QFontMetrics
    from PySide6.QtWidgets import QStyleOptionViewItem,QStyle
    from proof_queue_widgets import ReviewDelegate
    from shipping_store import Shipment
    m=assembled();h=m.host;h.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
    w=m.shipping.workspace
    day=w.day.date().toString('yyyy-MM-dd')
    s=m.store.save(Shipment(customer='합성 선택 행',shipping_company='jiwoo',request_date=day,loading_date=day))
    w.refresh();qapp.processEvents()
    index=w.daily_list.model().index(0,0)
    row=dict(index.data(Qt.ItemDataRole.UserRole+1))
    row['proof_status']={'warning':state=='warning','caption':'합성 확인','reasons':['합성 증빙 확인 필요']}
    row['work_complete']=state=='complete'
    model=QStandardItemModel();item=QStandardItem();item.setData(row,Qt.ItemDataRole.UserRole+1);model.appendRow(item)
    delegates=[w.daily_list.itemDelegate(),ReviewDelegate(w)]
    for delegate in delegates:
        delegate.setProperty('workspaceSelection',h.workspace_theme.selection)
        assert h.workspace_theme.name == theme
        option=QStyleOptionViewItem();option.initFrom(w.daily_list)
        # The shipping list is explicitly light; proof-review dialogs still
        # receive their owning workspace theme. Exercise both real boundaries.
        if delegate is delegates[1]:option.palette=h.workspace_theme.palette()
        option.font=w.daily_list.font();option.fontMetrics=QFontMetrics(option.font)
        height=delegate.sizeHint(option,model.index(0,0)).height()
        option.rect=QRect(0,0,320,height);option.state |= QStyle.StateFlag.State_Selected
        def render():
            image=QImage(320,height,QImage.Format.Format_ARGB32);image.fill(QColor('#ff00ff'));painter=QPainter(image)
            try:delegate.paint(painter,option,model.index(0,0))
            finally:painter.end()
            return image
        image=render()
        explicit=delegate is delegates[0]
        from uni_ui.design import COLORS
        expected=(COLORS['selected'] if state=='normal' else '#fff3c4' if state=='warning' else '#eef0f2') if explicit else h.workspace_theme.selection if state=='normal' else ('#5c4b22' if theme=='dark' else '#fff3c4') if state=='warning' else ('#383c42' if theme=='dark' else '#eef0f2')
        # x=160,y=61 crosses warning text. Inspect the padding beyond the
        # text/badge bounds, using the delegate's real warning-row height.
        assert all(image.pixelColor(x,y).name()==expected.lower()
                   for x in range(311,314) for y in range(height-13,height-10)), (type(delegate).__name__,explicit,delegate.property('highVisibility'),expected,
                       sorted({image.pixelColor(x,y).name() for x in range(311,314) for y in range(height-13,height-10)}),
                       option.palette.color(QPalette.ColorRole.Text).name())
        if state=='warning':
            ink=QColor('#503b13' if explicit else '#fff4ce' if theme=='dark' else '#503b13').rgba()
            assert any(image.pixel(x,y)==ink for y in range(5,height-5) for x in range(8,309))
        if state in ('warning','complete'):
            option.state &= ~QStyle.StateFlag.State_Selected
            unselected=render()
            assert unselected.pixelColor(312,height-12).name()==expected.lower()
            assert any(image.pixel(x,y)!=unselected.pixel(x,y)
                       for x in range(1,4) for y in range(8,height-8))
