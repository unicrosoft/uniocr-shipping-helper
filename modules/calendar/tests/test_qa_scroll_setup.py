"""Native input preparation must work with one visible row without relaxing checks."""
from types import SimpleNamespace
import pytest
from PySide6.QtCore import Qt,QSize
from PySide6.QtWidgets import QApplication,QListWidget,QListWidgetItem
from work_calendar.ui_verification import visible_checkbox_target


@pytest.fixture
def listing():
    app=QApplication.instance() or QApplication([])
    view=QListWidget();view.resize(360,110)
    for i in range(6):
        item=QListWidgetItem('합성 일정 '+str(i));item.setSizeHint(QSize(300,80))
        item.setData(Qt.ItemDataRole.UserRole,SimpleNamespace(series=i,key=str(i)));view.addItem(item)
    view.setCurrentRow(0);view.show()
    def settle():
        for _ in range(3):app.processEvents()
    settle()
    yield view,settle
    view.close();view.deleteLater();app.processEvents()


def test_one_complete_row_can_prepare_a_distinct_checkbox(listing):
    view,settle=listing;view.verticalScrollBar().setValue(view.verticalScrollBar().maximum()//2);settle()
    target=visible_checkbox_target(view,(1,2),'0',settle)
    assert target.data(Qt.ItemDataRole.UserRole).series not in (0,1,2)
    assert view.viewport().rect().contains(view.visualItemRect(target))
    assert view.currentRow()==0
    assert sum(view.viewport().rect().contains(view.visualItemRect(view.item(i))) for i in range(view.count()))==1


def test_no_complete_row_is_failure_instead_of_skip(listing):
    view,settle=listing;view.resize(360,50);settle()
    with pytest.raises(AssertionError,match='no pass recorded'):visible_checkbox_target(view,(),'0',settle)


def test_no_distinct_candidate_is_explicit_failure(listing):
    view,settle=listing
    with pytest.raises(AssertionError,match='no pass recorded'):visible_checkbox_target(view,(1,2,3,4,5),'0',settle)
