"""Invented dispatch tables and independent local DBs; no business originals."""
from shipping_store import SCHEMA_VERSION
from qa_company import synthetic_company,synthetic_companies,selected_review
from dataclasses import replace,asdict
from io import BytesIO
import hashlib,sqlite3
import pytest
from PySide6.QtCore import QDate
from PIL import Image,ImageDraw
from core import Word
from request_document import png_bytes,RequestError
from request_split import classify_many,registration_evidence,classify_for_review
from request_classification import classify
from request_review import RequestReview
from shipping_store import ShippingError,Shipment,ShippingStore
from test_request_layout import form
from test_request_document import packet
from test_daily_intake import window,accept_packet
from test_app import qapp,pump


def dispatch_form(*,year=True,grid=True,product_dividers=False,merged=True):
    entries=([('2030-06-01',30,30)] if year else [])+[
        ('발주자',40,120),('품명',310,120),('수량(BOX)',650,120),('출고일',900,120),('기타',1200,120)]
    if merged:entries.append(('6.5 합성제품',300,280))
    for j,(q,day) in enumerate(zip(('21','21','18','12'),('6/3(월)오후','6/4(화)오후','6/5(수)오후','6/5(수)오후'))):
        y=200+j*100
        if not merged:entries.append((f'합성제품{j+1}',310,y))
        entries.extend([(q,675,y),(day,900,y),(f'가상{j+1}시',1200,y),(f'가상{chr(0xAC00+j)}기사님',1200,y+30)])
    entries.extend([('계',500,600),('72',675,600)])
    data=form(entries);page=data.sources[0].pages[0]
    image=Image.new('RGB',(1600,2000),'white');draw=ImageDraw.Draw(image)
    if grid:
        for y in (180,280,380,480,580):
            draw.line((500,y,850,y),fill='black',width=3)
            if product_dividers:draw.line((250,y,590,y),fill='black',width=3)
    blob=png_bytes(image)
    page=replace(page,image=blob)
    source=replace(data.sources[0],data=blob,sha256=hashlib.sha256(blob).hexdigest(),pages=(page,))
    return replace(data,sources=(source,))


def pairs(data):return tuple((d.record,registration_evidence(data,d)) for d in classify_many(data))


def assert_batch_views(window,records,qapp):
    """A batch spans three schedule days; global inquiry must retain all four rows."""
    w=window.workspace
    snapshot=[asdict(window.store.get(r.id)) for r in records]
    before=window.store.connection.total_changes
    assert w.mode=='day' and w.selected_id==records[0].id
    assert w.day.date().toString('yyyy-MM-dd')==records[0].loading_date
    for day in dict.fromkeys(r.loading_date for r in records):
        w.day.setDate(QDate.fromString(day,'yyyy-MM-dd'));qapp.processEvents()
        expected={r.id for r in records if r.loading_date==day}
        assert {row['id'] for row in w.rows}==expected and len(w.rows)==len(expected)
        assert all(row['date_reasons']==('loading',) for row in w.rows)
    w.show_inquiry('all');qapp.processEvents()
    assert w.mode=='search' and w.inquiry.view=='all'
    assert {row['id'] for row in w.rows}=={r.id for r in records} and len(w.rows)==4
    assert w.inquiry.count==4
    assert window.store.connection.total_changes==before
    assert [asdict(window.store.get(r.id)) for r in records]==snapshot


def test_explicit_dispatch_table_splits_rows_without_total_and_preserves_ocr():
    data=dispatch_form();before=data
    drafts=classify_many(data)
    assert len(drafts)==4 and data==before
    assert [[i.quantity for i in d.record.items] for d in drafts]==[['21'],['21'],['18'],['12']]
    assert [d.record.loading_date for d in drafts]==['2030-06-03','2030-06-04','2030-06-05','2030-06-05']
    assert all(d.record.loading_time=='' for d in drafts)  # Afternoon is not an exact hour.
    assert len({d.record.id for d in drafts})==4
    assert len({t.id for d in drafts for t in d.record.tasks})==20
    assert [d.row_scope['row'] for d in drafts]==[1,2,3,4]
    for d in drafts:
        assert all(0<=i<len(data.sources[0].pages[0].words) for values in d.candidates.values() for c in values for i in c.words)


@pytest.mark.parametrize('grid,divider',[(False,False),(True,True)])
def test_single_product_is_not_filled_into_blank_cells_without_merged_cell_evidence(grid,divider):
    drafts=classify_many(dispatch_form(grid=grid,product_dividers=divider))
    assert len(drafts)==4 and sum(bool(d.record.items) for d in drafts)==1


def test_individual_products_and_same_date_different_routes_remain_separate():
    drafts=classify_many(dispatch_form(merged=False))
    assert len(drafts)==4 and [d.record.items[0].name for d in drafts]==[f'합성제품{j}' for j in range(1,5)]
    assert drafts[2].record.loading_date==drafts[3].record.loading_date
    assert drafts[2].record.unloading_place!=drafts[3].record.unloading_place


def test_yearless_rows_are_registered_as_unknown_without_borrowing_other_file_year():
    data=dispatch_form(year=False);other=packet(['상차일: 2040-01-02'])
    data=replace(data,sources=data.sources+other.sources)
    drafts=classify_many(data)
    assert len(drafts)==4 and all(not d.record.loading_date for d in drafts)
    assert all('6/' in d.record.special for d in drafts)


def test_ordinary_item_table_is_one_shipment():
    from test_request_tables import shipping_form
    drafts=classify_many(shipping_form())
    assert len(drafts)==1 and len(drafts[0].record.items)==2 and drafts[0].row_scope is None


@pytest.mark.parametrize('clock,expected',[('오후상차',''),('오후 2시 상차','14:00'),('09:30 상차','09:30')])
def test_numbered_schedule_and_exact_vehicle_use_only_explicit_values(clock,expected):
    data=packet(['2030-06-01',f'1.상차일:6/3 월요일 {clock}','하차일:6/4 화요일 9시 하차','2.차량:용차'])
    d=classify(data).record
    assert d.loading_date=='2030-06-03' and d.loading_time==expected
    assert d.unloading_date=='2030-06-04' and d.unloading_time=='09:00' and d.arrival_request=='9시 하차'
    assert d.transport=='hired' and clock in d.special


@pytest.mark.parametrize('line',['1.상차일:6/3 화요일 오후상차','1.상차일:6/3 월요일 25시상차','1.상차일:6/3 월요일 하차'])
def test_invalid_schedule_or_wrong_action_does_not_confirm_date(line):
    assert classify(packet(['2030-06-01',line])).record.loading_date==''


def test_cross_cell_ocr_block_can_split_at_numeric_product_size_without_changing_original():
    data=form([('상호',230,100),('품목/제품/규격',500,100),('수량',890,100),('내용',1110,100),('288박스',850,220)])
    page=data.sources[0].pages[0]
    joined=Word('가상회사6.5온스/시험컵',((175,220),(680,220),(680,270),(175,270)),99,0,.9)
    page=replace(page,words=page.words+(joined,),original_words=page.words+(joined,))
    data=replace(data,sources=(replace(data.sources[0],pages=(page,)),));before=data
    d=classify(data)
    assert d.record.customer=='가상회사'
    assert [(i.name,i.quantity) for i in d.record.items]==[('6.5온스/시험컵','288')]
    assert data==before and joined.text in d.candidates['item_name'][0].raw_line


def test_batch_archive_intakes_independent_checklists_and_reopen(window,qapp):
    data=dispatch_form();saved=window.store.register_requests(synthetic_companies(pairs(data)));window.reveal_intakes(saved)
    assert '4건' in window.workspace.notice.text()
    assert_batch_views(window,saved,qapp)
    first=window.store.get(saved[0].id);first.tasks[0].state='done';window.store.save(synthetic_company(first))
    assert all(t.state=='pending' for t in window.store.get(saved[1].id).tasks)
    archives=[window.store.request_evidence(r.id) for r in saved]
    assert len({a['packet'].sources[0].id for a in archives})==4
    assert all(a['packet'].sources[0].data==data.sources[0].data for a in archives)
    assert all(a['packet'].sources[0].pages[0].words==data.sources[0].pages[0].words for a in archives)
    assert all(window.store.intake(r.id)['state']=='unreviewed' for r in saved)
    with_store=ShippingStore(window.store.path)
    try:
        assert len(with_store.list())==4 and with_store.request_evidence(saved[2].id)==archives[2]
        assert with_store.connection.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION
    finally:with_store.close()


def test_batch_failure_rolls_back_all_rows_originals_and_intakes(window,monkeypatch):
    old=window.store.save(synthetic_company(Shipment(customer='가상 기존 건')));before=asdict(old);data=dispatch_form()
    import request_storage
    original=request_storage.append_evidence;calls=[]
    def fail(connection,record,evidence):
        calls.append(record.id);original(connection,record,evidence)
        if len(calls)==2:raise sqlite3.OperationalError('synthetic archive failure')
    with monkeypatch.context() as patch:
        patch.setattr(request_storage,'append_evidence',fail)
        with pytest.raises(ShippingError):window.store.register_requests(synthetic_companies(pairs(data)))
    assert len(window.store.list())==1 and asdict(window.store.get(old.id))==before
    assert not window.store.connection.execute("SELECT name FROM sqlite_master WHERE name='request_bundles'").fetchall()
    assert len(window.store.register_requests(synthetic_companies(pairs(data))))==4


def test_row_review_autofill_never_takes_other_rows_and_source_copy_stays_raw(window,qapp):
    data=dispatch_form(merged=False);saved=window.store.register_requests(synthetic_companies(pairs(data)))
    current=window.store.get(saved[2].id);current.items=[];current.driver='';current=window.store.save(synthetic_company(current))
    archive=window.store.request_evidence(current.id);before=archive
    dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=current,archive=archive))
    try:
        dialog.show();qapp.processEvents();dialog.fill_empty_fields()
        assert [(i.name,i.quantity) for i in dialog.value().items]==[('합성제품3','18')]
        assert '3/4행' in dialog.intro.text()
        dialog.save();assert dialog.saved is not None,dialog.error.text()
        assert window.store.request_evidence(current.id)==before
        assert len(window.store.list())==4 and window.store.intake(current.id)['state']=='reviewed'
    finally:dialog.done(0);dialog.deleteLater()


def test_gui_import_automatically_registers_all_rows_and_can_edit_each(window,qapp,monkeypatch):
    data=dispatch_form();accept_packet(monkeypatch,data)
    from request_document import SourceInput
    window.import_requests((SourceInput(name='가상.png'),))
    assert window.request_dialog is None
    registered=window.store.list();assert len(registered)==4
    saved=[window.store.get(row['id']) for row in registered]
    focused=window.workspace.selected_id
    saved.sort(key=lambda r:r.id!=focused)
    assert_batch_views(window,saved,qapp)
    assert window.workspace.current and all(window.store.has_request(r['id']) for r in window.workspace.rows)
    for row in window.workspace.rows:
        saved=window.store.get(row['id']);saved.memo='행별 합성 수정';window.store.save(synthetic_company(saved))
    assert all(window.store.get(row['id']).memo=='행별 합성 수정' for row in window.workspace.rows)


@pytest.mark.parametrize('retry',[False,True])
def test_batch_import_failure_can_cancel_or_retry_without_partial_registration(window,qapp,monkeypatch,retry):
    from request_batch import BatchRetry
    from dictionary_verification import drive
    from request_document import SourceInput
    data=dispatch_form();accept_packet(monkeypatch,data)
    original=window.store.register_requests;calls=[]
    def fail_once(*args,**kwargs):
        calls.append(True)
        if len(calls)==1:raise ShippingError('합성 저장 실패')
        return original(*args,**kwargs)
    monkeypatch.setattr(window.store,'register_requests',fail_once)
    def edit(dialog):
        assert isinstance(dialog,BatchRetry) and len(dialog.registrations)==4
        assert not window.store.list() and dialog.evidence.packet==data
        if retry:dialog.save_button.click();assert len(dialog.saved)==4
        else:dialog.reject()
    drive(qapp,lambda:window.import_requests((SourceInput(name='가상.png'),)),
          lambda:window.request_dialog if isinstance(window.request_dialog,BatchRetry) else None,edit)
    assert window.request_dialog is None and len(window.store.list())==(4 if retry else 0)


def test_separate_pages_keep_scopes_and_all_original_pages(window):
    data=dispatch_form();page=data.sources[0].pages[0]
    data=replace(data,sources=(replace(data.sources[0],pages=(page,replace(page,index=1))),))
    drafts=classify_many(data);assert len(drafts)==8
    saved=window.store.register_requests(synthetic_companies(pairs(data)))
    assert len(saved)==8 and len({t.id for r in saved for t in r.tasks})==40
    for r in saved:assert len(window.store.request_evidence(r.id)['packet'].sources[0].pages)==2


def test_batch_backup_restore_and_single_trash_keep_siblings_and_evidence(window,tmp_path):
    data=dispatch_form();saved=window.store.register_requests(synthetic_companies(pairs(data)))
    before=[asdict(window.store.get(r.id)) for r in saved]
    archives=[window.store.request_evidence(r.id) for r in saved]
    backup=tmp_path/'saved.sqlite3';window.store.backup(backup)
    window.store.set_trashed(saved[1].id,saved[1].version,True)
    assert len(window.store.list())==3
    assert all(window.store.request_evidence(r.id)==a for r,a in zip(saved,archives))
    window.store.restore(backup)
    assert len(window.store.list())==4 and [asdict(window.store.get(r.id)) for r in saved]==before


def test_row_original_copy_and_missing_scope_never_fall_back_to_other_row(window,qapp):
    data=dispatch_form();saved=window.store.register_requests(synthetic_companies(pairs(data)));r=saved[1]
    archive=window.store.request_evidence(r.id);dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=r,archive=archive))
    try:
        dialog.show();qapp.processEvents()
        scope=archive['classification']['row_scope'];index=scope['quantity_words'][0]
        dialog.evidence.view.select([index]);dialog.evidence.copy_selection()
        pump(qapp,lambda:qapp.clipboard().text()==data.sources[0].pages[0].words[index].text)
        invalid={**scope,'quantity_words':[99999]}
        with pytest.raises(RequestError,match='표 행'):classify_for_review(archive['packet'],(),invalid)
        assert window.store.request_evidence(r.id)==archive
    finally:
        # Release the QA-owned QMimeData before offscreen QApplication teardown.
        # Keep the actual copy/body and archive assertions above unchanged.
        qapp.clipboard().clear();qapp.processEvents()
        dialog.done(0);dialog.deleteLater()


def test_row_titles_are_display_only_and_records_stay_original(window):
    from shipping_summary import shipment_title
    data=dispatch_form();saved=window.store.register_requests(synthetic_companies(pairs(data)))
    rows=window.store.list();assert {shipment_title(r) for r in rows}=={f'거래처 미확인 · 표 {i}행' for i in range(1,5)}
    assert all(window.store.get(r.id).customer=='' for r in saved)


def test_existing_approved_date_label_rule_is_not_overwritten_by_row_default(window):
    rule=window.store.approve_dictionary('label','출고일','unloading_date')
    drafts=classify_many(dispatch_form(),(rule,))
    assert len(drafts)==4 and all(d.record.loading_date=='' for d in drafts)
    assert [d.record.unloading_date for d in drafts]==['2030-06-03','2030-06-04','2030-06-05','2030-06-05']


@pytest.mark.parametrize('retry',[False,True])
def test_failed_row_classification_does_not_silently_register_one_combined_case(window,qapp,monkeypatch,retry):
    import request_split
    from request_batch import BatchRetry
    from dictionary_verification import drive
    from request_document import SourceInput
    data=dispatch_form();accept_packet(monkeypatch,data);original=request_split.classify_many;calls=[]
    def fail_once(*args,**kwargs):
        calls.append(True)
        if len(calls)==1:raise ValueError('synthetic classification failure')
        return original(*args,**kwargs)
    monkeypatch.setattr(request_split,'classify_many',fail_once)
    def edit(dialog):
        assert isinstance(dialog,BatchRetry) and not window.store.list()
        if retry:dialog.save_button.click();assert len(dialog.saved)==4
        else:dialog.reject()
    drive(qapp,lambda:window.import_requests((SourceInput(name='가상.png'),)),
          lambda:window.request_dialog if isinstance(window.request_dialog,BatchRetry) else None,edit)
    assert len(window.store.list())==(4 if retry else 0)
