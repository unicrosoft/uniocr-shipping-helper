"""Standalone part behavior, with no old screen or product imports."""
from pathlib import Path
import sys,unittest,json
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'prototypes'))
def audit(event,args):
 if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('No DB/network in UI parts test')
sys.addaudithook(audit)
from workdori_ui import *
from workdori_ui.assets import load_fonts,tabular
from workdori_ui.theme import stylesheet,COLORS
from workdori_ui.tables import GridDelegate,font_plan
from workdori_ui.presentation import apply_typography
from workdori_ui.layout import normalize_layout
from workdori_ui.forms import group
from PySide6.QtCore import Qt,QDate
from PySide6.QtGui import QFont,QColor
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QStyleOptionSpinBox,QStyle,QStyleOptionViewItem,QLineEdit,QTableWidgetItem
from PySide6.QtTest import QTest
app=QApplication([]);load_fonts();f=QFont('Pretendard');f.setPixelSize(18);app.setFont(tabular(f))
class PartsTest(unittest.TestCase):
 def setUp(self):self.root=QWidget();self.root.setStyleSheet(stylesheet());self.layout=QVBoxLayout(self.root)
 def tearDown(self):self.root.close();self.root.deleteLater();app.processEvents()
 def show(self,*widgets):
  for w in widgets:self.layout.addWidget(w)
  self.root.show();app.processEvents()
 def test_button_callback_remains_single_after_restyle(self):
  calls=[];b=button('저장',lambda:calls.append(1),primary=True);self.show(b)
  for _ in range(3):apply_typography(self.root,calendar_type=())
  b.click();self.assertEqual(calls,[1]);self.assertEqual(b.property('role'),'primary')
 def test_disabled_button_does_not_call(self):
  calls=[];b=button('삭제',lambda:calls.append(1),enabled=False);b.click();self.assertFalse(calls);self.assertTrue(b.toolTip())
 def test_module_button_checkable_callback_is_explicit(self):
  calls=[];b=module_button('출고',lambda:calls.append(1));self.assertEqual(b.property('role'),'navigation');b.click();self.assertTrue(b.isChecked());self.assertEqual(calls,[1])
 def test_plain_text_label(self):
  w=label('<b>합성 회사</b>','section');self.assertEqual(w.text(),'<b>합성 회사</b>');self.assertEqual(w.textFormat(),Qt.TextFormat.PlainText)
 def test_text_and_readonly_preserved(self):
  value='긴 거래처명 ABC 0123456789';w=text_input(value,read_only=True);self.show(w);apply_typography(self.root,calendar_type=());self.assertEqual(w.text(),value);self.assertTrue(w.isReadOnly())
 def test_search_icon_not_duplicated(self):
  w=text_input('',placeholder='거래처 검색');self.show(w)
  for _ in range(4):apply_typography(self.root,calendar_type=())
  self.assertEqual(len(w.actions()),1);self.assertEqual(w.text(),'')
 def test_multiline_content_not_rewritten(self):
  value='합성 메모\n소주컵 5박스 확인 필요\n'*30;w=multiline_input(value);self.show(w);apply_typography(self.root,calendar_type=());self.assertEqual(w.toPlainText(),value)
 def test_fields_are_owned_by_caller(self):
  holder,controls=fields([('거래처','합성'),('주소','미정')],editable=True);self.show(holder);controls['거래처'].setText('수정');self.assertEqual(controls['주소'].text(),'미정');self.assertEqual(controls['거래처'].text(),'수정')
 def test_group_exposes_same_control_instances(self):
  controls={};g=group('기본 정보',[('거래처','합성')],controls);self.show(g);self.assertIs(controls['거래처'],g.findChild(QLineEdit))
 def test_scroll_owns_content(self):
  content=QWidget();area=scroll(content);self.show(area);self.assertIs(area.widget(),content);self.assertTrue(area.widgetResizable())
 def test_grid_uses_existing_spacing(self):
  panel,lay=box('합성');normalize_layout(panel);self.assertEqual(lay.contentsMargins().left(),24);self.assertEqual(lay.spacing(),16)
 def test_date_requires_value(self):
  with self.assertRaises(TypeError):date_edit()
 def test_date_center_44_and_48_restyle_keeps_value(self):
  for h in (44,48):
   d=date_edit(QDate(2026,11,30).toPython());d.setFixedSize(200,h);self.show(d);d.lineEdit().setMinimumHeight(48)
   for _ in range(3):align_dates(d);app.processEvents()
   e=d.lineEdit();self.assertEqual(e.minimumHeight(),0);self.assertAlmostEqual(e.y()+(e.height()-1)/2,(d.height()-1)/2);self.assertEqual(d.date(),QDate(2026,11,30));self.assertEqual(d.height(),h)
 def test_prompt_close_does_not_choose_action(self):
  p=Prompt(self.root,'확인','합성 안내',[('계속 편집','continue'),('저장','save')]);p.reject();self.assertIsNone(p.choice);self.assertEqual(set(p.buttons),{'continue','save'})
 def test_prompt_only_selected_action(self):
  p=Prompt(self.root,'확인','합성 안내',[('계속 편집','continue'),('저장','save')]);p.buttons['save'].click();self.assertEqual(p.choice,'save')
 def test_table_raw_values_preserved_on_selection(self):
  t=table(['거래처','수량'],[['합성 회사','864']],delegate_factory=GridDelegate);self.show(t);before=[[t.item(r,c).text() for c in range(2)] for r in range(1)];t.selectRow(0);self.assertEqual(before,[[t.item(r,c).text() for c in range(2)] for r in range(1)]);self.assertEqual(t.editTriggers(),t.EditTrigger.NoEditTriggers)
 def test_selection_metrics_are_stable(self):
  t=table(['거래처'],[['길고 긴 합성 거래처명 0123456789']],delegate_factory=GridDelegate);self.show(t);d=t.itemDelegate();o=QStyleOptionViewItem();o.font=app.font();o.rect=t.visualRect(t.model().index(0,0));before=d.plan(t.model().index(0,0),o);t.selectRow(0);self.assertEqual(before,d.plan(t.model().index(0,0),o));self.assertEqual(d.paint_font(o,True).weight(),600);self.assertEqual(d.paint_font(o,False).weight(),400)
 def test_warning_color_remains_under_selection(self):
  t=table(['상태'],[['확인 필요']],delegate_factory=GridDelegate);item=t.item(0,0);item.setBackground(QColor('#fff3c4'));self.assertEqual(t.itemDelegate().colors(t.model().index(0,0),True)[:2],(COLORS['warning_bg'],COLORS['warning']))
 def test_aj_adjustment_distinct(self):
  t=table(['수량'],[['12']],delegate_factory=GridDelegate);it=t.item(0,0);it.setBackground(QColor('#FFD5B0'));it.setData(Qt.ItemDataRole.UserRole,'aj-adjusted');self.assertEqual(t.itemDelegate().colors(t.model().index(0,0),True)[2],'adjusted')
 def test_font_loading_idempotent(self):self.assertEqual(load_fonts(),load_fonts());self.assertEqual(len(load_fonts()),3)
 def test_no_screen_or_product_import(self):self.assertFalse(any(n in sys.modules for n in ('prototype','model','app','uni_ocr','workdori_db')))
if __name__=='__main__':
 result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(PartsTest))
 out=ROOT/'output/design/workdori-prompt-compact-20261120/unit-result.json';out.write_text(json.dumps({'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'platform':app.platformName(),'db_and_network_blocked':True},indent=2),encoding='utf-8');sys.exit(not result.wasSuccessful())
