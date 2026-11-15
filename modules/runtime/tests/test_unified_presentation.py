"""One opt-in design across real module pages; no real databases or settings."""
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QLineEdit,QPushButton,QPlainTextEdit


@pytest.mark.menu_integration
@pytest.mark.parametrize('theme',['dark','light'])
@pytest.mark.parametrize('key',['home','shipping','ocr','journal'])
def test_module_controls_share_approved_density_and_keep_data(qapp,assembled,key,theme):
    m=assembled();h=m.host
    before=m.store.connection.serialize();palette=QPalette(qapp.palette())
    h.theme_choice.setCurrentIndex(0 if theme=='dark' else 1);assert h.menu.select(key);qapp.processEvents()
    if key=='journal':m.journal.todo.new_text.setText('미저장 합성 입력')
    primary={'home':lambda:h.home.findChild(QPushButton,'workspaceOpen'),
             'shipping':lambda:m.shipping.workspace.request_button,
             'ocr':lambda:m.ocr.open_button,
             'journal':lambda:m.journal.todo.add_button}[key]()
    assert primary.font().pixelSize()==13
    assert primary.palette().color(QPalette.ColorRole.Button).name().lower()==h.workspace_theme.accent.lower()
    assert h.theme_choice.font().pixelSize()==13 and h.theme_choice.width()>=100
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
        assert editor.inputs['customer'].font().pixelSize()==14
        assert editor.request_date.known.palette().color(QPalette.ColorRole.WindowText).name().lower()==h.workspace_theme.text.lower()
        assert editor.palette().color(QPalette.ColorRole.Window).name().lower()==h.workspace_theme.background.lower()
        assert asdict(m.store.get(record.id))==before
    finally:editor.reject();editor.deleteLater();qapp.processEvents()
    h.menu.select('ocr');m.ocr.open_settings();qapp.processEvents()
    try:
        dialog=m.ocr.settings_dialog
        assert dialog is not None and dialog.palette().color(QPalette.ColorRole.Window).name().lower()==h.workspace_theme.background.lower()
        assert m.ocr.shortcut_editor.font().pixelSize()==14
    finally:m.ocr.settings_dialog.reject();qapp.processEvents()


@pytest.mark.menu_integration
def test_all_five_tabs_and_theme_selector_fit_minimum_window(qapp,assembled):
    m=assembled();h=m.host;h.resize(640,480);qapp.processEvents()
    assert h.width()==640 and h.height()==480
    assert h.menu.navigation.count()==5
    assert all(h.menu.navigation.rect().contains(h.menu.navigation.tabRect(i)) for i in range(5))
    point=h.theme_choice.mapTo(h,QPoint())
    assert point.x()+h.theme_choice.width()<=640 and h.theme_choice.width()>=100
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
        option.font=w.daily_list.font();option.fontMetrics=QFontMetrics(option.font)
        height=delegate.sizeHint(option,model.index(0,0)).height()
        option.rect=QRect(0,0,320,height);option.state |= QStyle.StateFlag.State_Selected
        def render():
            image=QImage(320,height,QImage.Format.Format_ARGB32);image.fill(QColor('#ff00ff'));painter=QPainter(image)
            try:delegate.paint(painter,option,model.index(0,0))
            finally:painter.end()
            return image
        image=render()
        expected=h.workspace_theme.selection if state=='normal' else ('#5c4b22' if theme=='dark' else '#fff3c4') if state=='warning' else ('#383c42' if theme=='dark' else '#eef0f2')
        # x=160,y=61 crosses warning text. Inspect the padding beyond the
        # text/badge bounds, using the delegate's real warning-row height.
        assert all(image.pixelColor(x,y).name()==expected.lower()
                   for x in range(311,314) for y in range(height-13,height-10))
        if state=='warning':
            ink=QColor('#fff4ce' if theme=='dark' else '#503b13').rgba()
            assert any(image.pixel(x,y)==ink for y in range(5,height-5) for x in range(8,309))
        if state in ('warning','complete'):
            option.state &= ~QStyle.StateFlag.State_Selected
            unselected=render()
            assert unselected.pixelColor(312,height-12).name()==expected.lower()
            assert any(image.pixel(x,y)!=unselected.pixel(x,y)
                       for x in range(1,4) for y in range(8,height-8))
