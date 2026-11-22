"""Sales lazy page, menu state and common backup/exit boundaries."""
import pytest
from PySide6.QtWidgets import QDialog


@pytest.mark.menu_integration
def test_sales_single_borrowed_repository_page_and_modal_guards(assembled,qapp):
    c=assembled();h=c.host;before=c.store.connection.serialize()
    assert c.sales is None and h.menu.select('sales');page=c.sales
    assert page.store is c.store and c.store.connection.serialize()==before
    assert h.menu.select('journal')and h.menu.select('sales')and c.sales is page
    dialog=QDialog(page);page.active_dialog=dialog
    assert not page.may_leave()and not c.prepare_exit()and not c.may_change_theme()
    page.active_dialog=None;dialog.deleteLater();assert page.may_leave()


@pytest.mark.parametrize('theme',[0,1])
@pytest.mark.menu_integration
def test_sales_common_controls_theme_and_small_workspace(assembled,qapp,theme):
    c=assembled();c.host.theme_choice.setCurrentIndex(theme);c.host.menu.select('sales');p=c.sales
    assert p.query.font().pixelSize()==18 and 'Pretendard' in p.query.font().family()
    c.host.resize(640,480);qapp.processEvents();assert c.host.width()==640 and c.host.height()==480
    assert p.split.orientation().name=='Vertical'and p.page_scroll.verticalScrollBar().maximum()>0
