"""Synthetic Qt widget captures and presentation checks; no persistence test."""
from pathlib import Path
from argparse import ArgumentParser
import hashlib,json,os,subprocess
from preview import *
from PySide6.QtCore import QPoint,QRect
from PySide6.QtTest import QTest
parser=ArgumentParser();parser.add_argument('--output',type=Path,required=True);a=parser.parse_args();out=a.output.resolve()
if not out.is_relative_to(ROOT/'.local/calendar-color-v1'):raise ValueError('Use a new prototype output directory')
out.mkdir(parents=True,exist_ok=False)
tracked=subprocess.check_output(['git','ls-files','-z','src','libraries','modules','scripts'],cwd=ROOT).decode().strip('\0').split('\0')
fingerprints={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in tracked if (ROOT/n).is_file()}
app=QApplication([]);app.setQuitOnLastWindowClosed(False);fonts(app)
report={'prototype_only':True,'db_connections':0,'network_connections':0,'persistent_writes':False,'qt_platform':app.platformName(),'requested_scale':os.environ.get('QT_SCALE_FACTOR','1'),'physical_screen_certified':False,'samples':[],'checks':{},'errors':[]}
def settle():
    for _ in range(4):app.processEvents();QTest.qWait(12)
def save(w,name):
    pix=w.grab();assert pix.save(str(out/name));return [pix.width(),pix.height()]
def contained(w,parent):return parent.rect().contains(QRect(w.mapTo(parent,QPoint()),w.size()))
for theme in ('dark','light'):
 for size in ((1920,1080),(960,540),(640,480)):
  for mode in ('month','week','day'):
   for colored in (False,True):
    store=SyntheticStore();page=ColorPage(store,colored=colored,theme=theme);page.resize(*size);page.mode.setCurrentIndex(['month','week','day'].index(mode));page.show();settle();page.seed_ratios();settle()
    listing=page.month_list if mode=='month' else page.day_list if mode=='day' else page.week.columns[6]
    if listing.count():page.choose(listing.item(1 if listing.count()>1 else 0).data(Qt.ItemDataRole.UserRole));listing.scrollToTop()
    settle();side='after' if colored else 'before';name=f'{theme}-{mode}-{size[0]}x{size[1]}-{side}.png';pixels=save(page,name)
    sample={'theme':theme,'mode':mode,'size':list(size),'actual_size':[page.width(),page.height()],'dpr':page.devicePixelRatioF(),'pixels':pixels,'colored':colored,'capture':name,'month_side_sizes':page.month_side.sizes(),'day_sizes':page.day_page.sizes(),'week_columns':len(page.week.columns),'row_height':listing.itemDelegate().HEIGHT,'fixed_buttons_inside_detail':all(contained(w,page.active_detail) for w in (page.edit_button,page.delete_button)),'full_title_and_body_preserved':page.selected.event.title in page.details.toPlainText() and page.selected.event.details in page.details.toPlainText()}
    if not all([sample['full_title_and_body_preserved'],sample['fixed_buttons_inside_detail'],len(page.week.columns)==7,listing.itemDelegate().HEIGHT==46]):report['errors'].append(name)
    report['samples'].append(sample)
    if colored and mode=='day' and size==(1920,1080):
     # Actual Qt hover input on an unselected, visible title row.
     rect=listing.visualItemRect(listing.item(2));QTest.mouseMove(listing.viewport(),rect.center());settle();save(page,f'{theme}-day-hover.png')
     old=page.selected;before_done=[(r.key,r.done,r.completed_at) for r in page.rows]
     rect=listing.visualItemRect(listing.item(3));QTest.mouseClick(listing.viewport(),Qt.MouseButton.LeftButton,pos=QPoint(rect.x()+70,rect.center().y()));settle()
     report['checks'][theme+'_row_select_not_complete']=before_done==[(r.key,r.done,r.completed_at) for r in page.rows] and page.selected.key!=old.key
    if colored and mode=='month' and size==(1920,1080):
     for kind in ('new','edit','edit-completed'):
      item=None if kind=='new' else next(r for r in page.rows if r.date=='2026-11-15' and r.done==(kind=='edit-completed'))
      editor=ColorEditor(store,'2026-11-15',page,item=item);editor.resize(650,750);editor.show();settle()
      if kind=='new':editor.title.setText('합성 · 새 일정 색상 미리보기');editor.select_color('blue')
      else:editor.select_color(store.key(item))
      settle();report['checks'][theme+'_'+kind+'_swatches']=len(editor.swatches)==7 and sum(b.isChecked() for b in editor.swatches.values())==1
      report['checks'][theme+'_'+kind+'_save_inside']=contained(editor.save_button,editor)
      save(editor,f'{theme}-editor-{kind}.png')
      if kind=='edit':
       editor.select_color('green');report['checks'][theme+'_color_only_dirty']=editor.dirty()
       title=editor.title.text();editor.save();report['checks'][theme+'_preview_not_saved']=not editor.saved and title==editor.title.text() and store.write_attempts==0
       editor.resize(440,380);settle();save(editor,f'{theme}-editor-small.png');report['checks'][theme+'_small_save_inside']=contained(editor.save_button,editor)
      editor.hide();editor.deleteLater();settle()
    if colored and mode=='month' and size==(1920,1080):
     page.date.setDate(QDate(2026,12,15));settle();page.choose(next(r for r in page.rows if r.series==1 and r.date=='2026-12-15'));settle();save(page,f'{theme}-month-december-after.png')
    page.hide();page.deleteLater();settle()
store=SyntheticStore();nov=next(r for r in store.occurrences('2026-11-15','2026-11-15') if r.series==1);dec=next(r for r in store.occurrences('2026-12-15','2026-12-15') if r.series==1)
report['checks']['synthetic_nov_yellow_dec_blue']=store.key(nov)=='yellow' and store.key(dec)=='blue'
legacy=next(r for r in store.occurrences('2026-11-15','2026-11-15') if r.series==25);report['checks']['legacy_default_blue']=store.key(legacy)=='blue'
def lum(hex):
 x=[int(hex[i:i+2],16)/255 for i in (1,3,5)];x=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in x];return sum(v*k for v,k in zip(x,(.2126,.7152,.0722)))
report['contrast_ratios']={name:round((lum(color)+.05)/(lum(INK)+.05),2) for key,name,color in PALETTE}
report['checks']['contrast_all_at_least_4_5']=min(report['contrast_ratios'].values())>=4.5
report['checks']['product_tracked_sources_unchanged']=all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h for n,h in fingerprints.items());report['product_source_count']=len(fingerprints)
report['failed_checks']=[k for k,v in report['checks'].items() if not v]
(out/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'samples':len(report['samples']),'checks':report['checks'],'errors':report['errors'],'contrast':report['contrast_ratios'],'dpr':report['samples'][0]['dpr']},ensure_ascii=False))
raise SystemExit(1 if report['errors'] or report['failed_checks'] else 0)
