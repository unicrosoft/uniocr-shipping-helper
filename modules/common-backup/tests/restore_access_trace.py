"""Test-only, scoped operation evidence. Never imported by the desktop product."""
import json
import os
from pathlib import Path
import threading
import time
import traceback


class RestoreTrace:
    def __init__(self,paths,root):
        self.paths=paths;self.root=Path(root).resolve();self.events=[]
        assert all(Path(p).resolve().is_relative_to(self.root)for p in paths.values())
        self.output=self.root/'restore-access-trace.json'

    def record(self,operation,**values):
        self.events.append(dict(order=len(self.events),monotonic_ns=time.perf_counter_ns(),thread=threading.get_native_id(),operation=operation,**values))
        self.output.write_text(json.dumps(self.events,ensure_ascii=False,indent=2),encoding='utf-8')

    def path(self,path):
        p=Path(path).resolve();assert p.is_relative_to(self.root)
        return str(p.relative_to(self.root))

    def attributes(self,path):
        try:
            stat=Path(path).stat()
            return dict(size=stat.st_size,windows_attributes=getattr(stat,'st_file_attributes',None))
        except OSError as exc:return dict(error=type(exc).__name__,winerror=getattr(exc,'winerror',None))

    def error(self,operation,exc,**values):
        self.record(operation,error=type(exc).__name__,winerror=getattr(exc,'winerror',None),errno=getattr(exc,'errno',None),
            filename=str(getattr(exc,'filename',None)),filename2=str(getattr(exc,'filename2',None)),traceback=''.join(traceback.format_exception(exc)),**values)

    def install(self,patch):
        import workspace_backup.restore as module
        install=module._install;recover=module.recover_pending;replace=os.replace
        def scoped_install(source,target):
            role=next(k for k,p in self.paths.items()if Path(p)==Path(target))
            self.record('install.begin',role=role,source=self.path(source),target=self.path(target),target_attributes=self.attributes(target))
            try:result=install(source,target)
            except BaseException as exc:self.error('install.error',exc,role=role);raise
            self.record('install.end',role=role);return result
        def scoped_replace(source,target):
            try:scoped=Path(source).resolve().is_relative_to(self.root)and Path(target).resolve().is_relative_to(self.root)
            except (TypeError,ValueError):scoped=False
            if scoped:self.record('replace.begin',source=self.path(source),target=self.path(target),target_attributes=self.attributes(target))
            try:result=replace(source,target)
            except BaseException as exc:
                if scoped:self.error('replace.error',exc)
                raise
            if scoped:self.record('replace.end',source=self.path(source),target=self.path(target))
            return result
        def scoped_recover(paths):
            self.record('recover.begin')
            try:result=recover(paths)
            except BaseException as exc:self.error('recover.error',exc);raise
            self.record('recover.end',recovered=result);return result
        patch.setattr(module,'_install',scoped_install);patch.setattr(module,'recover_pending',scoped_recover);patch.setattr(os,'replace',scoped_replace)
