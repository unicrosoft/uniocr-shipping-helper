from dataclasses import replace
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout
from uni_ui.theme import DEFAULT_THEME, Theme, controls_style, ocr_window_style
from uni_ui.widgets import plain_label, button, combo, scroll
from uni_ui.layouts import FlowLayout


def test_shared_controls_preserve_plain_text_and_native_input(qapp):
    label = plain_label('<b>원문</b>', 'source')
    assert label.textFormat() == Qt.TextFormat.PlainText and label.text() == '<b>원문</b>'
    assert label.objectName() == 'source' and label.wordWrap()
    count = []
    action = button('저장', lambda: count.append(1))
    action.click()
    assert count == [1]
    picker = combo({'unknown': '미정', 'yes': '선택'}, 'yes')
    assert picker.currentData() == 'yes'
    assert combo({'unknown': '미정'}, 'invalid').currentData() == 'unknown'
    content = QWidget()
    area = scroll(content)
    assert area.widget() is content and area.widgetResizable()


def test_theme_change_has_one_source_and_does_not_mutate_default():
    changed = replace(DEFAULT_THEME, font_family='Arial', surface='#eeeeee', control_border='#123456', radius=4)
    a, b = controls_style(changed), ocr_window_style(changed)
    assert '#123456' in a and 'border-radius:4px' in a and '#eeeeee' in a
    assert 'Arial' in b and 'Malgun Gothic' not in b
    assert DEFAULT_THEME.font_family == 'Malgun Gothic' and DEFAULT_THEME.surface == 'white'
    assert controls_style() == controls_style(Theme())


@pytest.mark.parametrize('values', [dict(font_family='x";color:red;'), dict(surface='url(https://example.com)'),
                                  dict(radius=-1), dict(radius=True)])
def test_theme_properties_are_validated(values):
    with pytest.raises(ValueError):
        Theme(**values)


def test_shared_flow_layout_wraps_without_business_module(qapp):
    root = QWidget()
    layout = FlowLayout(root)
    for i in range(4):
        item = button('긴 도구 이름 '+str(i), lambda: None)
        item.setMinimumWidth(100)
        layout.addWidget(item)
    assert layout.heightForWidth(160) > layout.heightForWidth(800)
    assert layout.count() == 4 and layout.takeAt(0) is not None and layout.count() == 3
    root.deleteLater()
