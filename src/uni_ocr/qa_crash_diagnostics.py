"""Explicit local sample QA only: stack locations and enumerated stages, never OCR text."""
import faulthandler
import json
import os
from pathlib import Path
import tempfile

STAGES={'before_ocr','after_ocr','case_complete','combined_ocr','database_reopen','finished'}


class SampleDiagnostics:
    def __init__(self,root):
        self.root=Path(root);self.fd=None;self.stack_name=None
        self.stage_path=None

    def __enter__(self):
        # Do not replace a handler owned by a caller or a test runner.
        if not faulthandler.is_enabled():
            fd,path=tempfile.mkstemp(prefix='ocr-fault-',suffix='.log',dir=self.root)
            try:faulthandler.enable(file=fd,all_threads=True)
            except BaseException:os.close(fd);raise
            self.fd=fd;self.stack_name=Path(path).name
        try:fd,path=tempfile.mkstemp(prefix='ocr-stage-',suffix='.json',dir=self.root)
        except BaseException:self.__exit__();raise
        os.close(fd);self.stage_path=Path(path)
        return self

    def checkpoint(self,stage,case,checks):
        if not isinstance(stage,str) or stage not in STAGES or type(case) is not int or type(checks) is not int or case<0 or checks<0:
            raise ValueError('Only enumerated stages and numeric counters may be logged')
        payload={'stage':stage,'case':case,'checks':checks}
        temporary=self.stage_path.with_suffix('.pending')
        temporary.write_text(json.dumps(payload),encoding='utf-8')
        temporary.replace(self.stage_path)

    def metadata(self):
        return {'stack_log':self.stack_name,'stage_log':self.stage_path.name,
                'captures_document_text':False,'enabled_only_for_explicit_sample_qa':True}

    def __exit__(self,*exc):
        if self.fd is not None:
            faulthandler.disable();os.close(self.fd);self.fd=None
