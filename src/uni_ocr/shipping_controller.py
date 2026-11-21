"""Reusable shipping request workflows, independent of the OCR application window."""
from PySide6.QtWidgets import QApplication,QDialog,QFileDialog,QMessageBox
from shipping_store import ShippingError,default_database_path


class ShippingController:
    def current_request_inputs(self):
        from request_document import current_inputs
        return current_inputs(self)

    def show_storage(self):
        try:
            path = self.store.path if self.store else (self.database_path or default_database_path())
            QMessageBox.information(self, '출고 데이터 보관',
                '이 PC의 로컬 저장 위치:\n' + str(path) + '\n\n출고·품목·체크리스트·메모·변경 이력을 보관합니다. '
                '검수 후 등록한 요청서 원본과 OCR 결과도 같은 DB에 보관합니다. 도구 메뉴의 백업·백업 복원을 사용하세요.')
        except ShippingError as exc:
            QMessageBox.warning(self, '저장 위치 확인', str(exc))

    def can_import_request(self):
        return (self.store is not None and not self.busy and not self.closing and self.request_dialog is None
                and self.archive_dialog is None and self.dictionary_dialog is None and QApplication.activeModalWidget() is None)

    def open_dictionary(self):
        if self.store is None or self.dictionary_dialog is not None or self.closing or QApplication.activeModalWidget() is not None:return
        from dictionary_ui import DictionaryManager
        dialog=DictionaryManager(self.store,self)
        self.dictionary_dialog=dialog
        try:dialog.exec()
        finally:self.dictionary_dialog=None;dialog.deleteLater()

    def open_request_files(self):
        if not self.can_import_request():return
        paths,_=QFileDialog.getOpenFileNames(self,'OCR로 접수할 요청서 선택','', '요청서 (*.pdf *.png *.jpg *.jpeg)')
        if paths:
            from request_document import SourceInput
            self.import_requests(tuple(SourceInput(path=path) for path in paths))

    def register_current_request(self):
        if not self.can_import_request():return
        from request_document import current_inputs,RequestError
        try:inputs=self.current_request_inputs()
        except RequestError as exc:self.status.setText(str(exc));return
        self.import_requests(inputs)

    def import_requests(self, inputs):
        if not self.can_import_request():return
        from request_review import RecognitionDialog,RequestReview
        recognition=RecognitionDialog(inputs,self)
        self.request_dialog=recognition
        try:accepted=recognition.exec()==QDialog.DialogCode.Accepted
        finally:
            self.request_dialog=None
            recognition.deleteLater()
        if self.exit_after_request:
            self.exit_after_request=False
            self.request_exit()
            return
        if not accepted:
            message=recognition.message or '요청서 등록을 취소했습니다. 기존 출고와 OCR은 유지됩니다.'
            self.status.setText(message)
            if self.workspace:self.workspace.notice.setText(message)
            return
        from request_kind import packet_kind
        mode=packet_kind(recognition.packet)
        if mode!='request':
            try:
                if mode=='manual':
                    review=RequestReview(self.store,recognition.packet,self)
                    review.intro.setText('발주서입니다. 출고로 자동 접수하지 않았습니다. 원문을 보며 필요한 내용을 직접 입력하고 등록하세요.')
                else:
                    from request_review import AttachmentPreview
                    review=AttachmentPreview(recognition.packet,self)
            except (ShippingError,MemoryError,ValueError,TypeError):
                self.workspace.notice.setText('문서 확인 창을 열지 못했습니다. 출고로 등록하지 않았으며 기존 자료는 유지합니다. 다시 시도해 주세요.')
                return
            self.run_request_review(review)
            return
        from request_split import classify_many,registration_evidence
        registrations=()
        try:
            drafts=classify_many(recognition.packet,self.store.dictionary_entries())
            registrations=tuple((draft.record,registration_evidence(recognition.packet,draft)) for draft in drafts)
            companies=self.choose_companies(tuple(draft.record for draft in drafts))
            if companies is None:
                self.workspace.notice.setText('출고 회사 선택을 취소했습니다. 출고를 등록하지 않았으며 기존 자료는 유지합니다.');return
            for draft,company in zip(drafts,companies):draft.record.shipping_company=company
            if len(registrations)>1:saved=self.store.register_requests(registrations,automatic=True)
            else:saved=(self.store.register_request(*registrations[0],automatic=True),)
        except (ShippingError,MemoryError,ValueError,TypeError) as exc:
            # Keep recognized pages in the existing auxiliary form for retry/cancel.
            try:
                if len(registrations)!=1:
                    from request_batch import BatchRetry
                    review=BatchRetry(self,recognition.packet,registrations,str(exc) if isinstance(exc,ShippingError) else '접수 저장에 실패했습니다.')
                else:
                    review=RequestReview(self.store,recognition.packet,self,automatic=True)
                    review.shipping_company.setCurrentIndex(review.shipping_company.findData(registrations[0][0].shipping_company))
            except (ShippingError,MemoryError,ValueError,TypeError):
                self.workspace.notice.setText('요청서를 접수하지 못했습니다. 기존 자료는 유지됩니다. 저장 공간과 요청서를 확인한 뒤 다시 시도해 주세요.')
                return
            if len(registrations)==1:
                review.error.setText(str(exc) if isinstance(exc,ShippingError) else '접수 저장에 실패했습니다. 기존 자료는 유지됩니다.')
                review.save_button.setText('접수 저장 다시 시도')
                review.intro.setText('자동 접수 저장에 실패했습니다. 인식한 내용은 이 창에 유지됩니다. 다시 저장하거나 취소할 수 있습니다.')
        else:
            self.reveal_intakes(saved)
            return
        self.run_request_review(review)

    def choose_companies(self,records):
        from jl_ui import CompanySelection
        dialog=CompanySelection(records,self,companies=self.store.company_choices(selectable=True));self.request_dialog=dialog
        try:return dialog.selected if dialog.exec()==QDialog.DialogCode.Accepted else None
        finally:self.request_dialog=None;dialog.deleteLater()

    def run_request_review(self,review):
        self.request_dialog=review
        try:
            if review.exec()==QDialog.DialogCode.Accepted and review.saved is not None:
                self.reveal_intakes(review.saved if isinstance(review.saved,tuple) else (review.saved,))
        finally:
            self.request_dialog=None
            review.deleteLater()

    def reveal_intakes(self,records):
        self.reveal_intake(records[0])
        if len(records)>1:
            self.workspace.notice.setText(f'표의 출고 {len(records)}건을 각각 미검토로 접수했습니다. 합계 행은 제외했고 원본은 각 건에 보관했습니다. 연도 없는 일정은 원문과 대조해 주세요.')

    def reveal_intake(self,record):
        self.show_page(0)
        try:
            filtered=self.workspace.focus_registered(record)
            if self.workspace.mode=='search':
                scope=' 확정 일정이 없어 전체 출고에서 등록 건을 표시합니다. 원본 일정은 변경하지 않았습니다.'
                if filtered:scope+=' 일력의 배차 준비 필터는 유지됩니다.'
            else:scope=' 등록 건을 표시하려고 배차 준비 필터를 해제했습니다.' if filtered else ''
            self.workspace.notice.setText('요청서와 OCR을 저장했습니다. 미검토 항목은 나중에 수정하고 체크리스트는 지금 관리할 수 있습니다.'+
                scope)
        except ShippingError as exc:self.workspace.notice.setText(str(exc)+' 저장한 출고는 통합 검색의 전체 기간에서 찾을 수 있습니다.')

    def review_registered_request(self,identifier):
        if not self.can_import_request():return
        from request_review import RequestReview
        try:
            archive=self.store.request_evidence(identifier)
            if archive is None:return
            review=RequestReview(self.store,archive['packet'],self,record=self.store.get(identifier),archive=archive)
        except (ShippingError,ValueError,TypeError,MemoryError):
            self.workspace.notice.setText('요청서 검토 창을 열지 못했습니다. 기존 자료는 유지됩니다. 원본 요청서나 정상 백업을 확인해 주세요.')
            return
        self.request_dialog=review
        try:
            if review.exec()==QDialog.DialogCode.Accepted:
                self.show_page(0)
                self.workspace.focus_registered(review.saved)
                self.workspace.notice.setText('검토 내용을 저장했습니다. 출고 목록에서 업무를 계속 관리하세요. 원본과 최초 자동 분류는 보존했습니다.')
        except ShippingError as exc:self.workspace.notice.setText(str(exc))
        finally:self.request_dialog=None;review.deleteLater()

    def open_request_archive(self, identifier):
        if self.store is None or self.archive_dialog is not None or self.request_dialog is not None:return
        from request_review import ArchiveViewer
        try:
            archive=self.store.request_evidence(identifier)
            if archive is None:return
            viewer=ArchiveViewer(archive,self)
        except ShippingError as exc:
            self.workspace.notice.setText(str(exc));return
        self.archive_dialog=viewer
        try:viewer.exec()
        finally:
            self.archive_dialog=None
            viewer.deleteLater()
