"""Explicit multi-process QA namespace. Production instance and preferences are untouched."""
import json
import ctypes
from ctypes import wintypes as W
import os
import re
from pathlib import Path
import subprocess
import sys
import time
import uuid
from PySide6.QtCore import QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication
from hotkey_settings import HotkeySettings
from startup_verification import isolated_startup
from single_instance import SingleInstance,InstanceError
from windows_startup import STARTUP_FLAG


def write_json(path,value):
    temporary=path.with_suffix('.writing')
    temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    for attempt in range(10):
        try:
            temporary.replace(path)
            break
        except PermissionError:
            if attempt==9:
                raise
            time.sleep(.005)


def complete_probe_request(runtime,request,perform):
    """A nested Qt event must see a pending request, never a false completion."""
    identifier=request['id']
    if identifier in (runtime['last_request'],runtime.get('pending_request')):return False
    runtime['pending_request']=identifier;runtime['request_error']=None
    try:perform(request['action'])
    except Exception as exc:
        runtime['request_error']={'action':request['action'],'type':type(exc).__name__}
    finally:
        runtime['last_request']=identifier;runtime['pending_request']=None
    return True


def settings_preserved(before,after):
    return bool(before['settings_open'] and after['settings_open'] and after['settings_visible']
        and before['settings_token']==after['settings_token']
        and all(before[key]==after[key] for key in ('settings_edit','startup_edit','shortcut','pid')))


def instance_probe(destination,startup=False,launch_id='owner'):
    from app import MainWindow,run_application
    from capture_verification import fixture_image
    if not re.fullmatch(r'[A-Za-z0-9-]{1,40}',launch_id):
        raise ValueError('Invalid verification launch id')
    root=Path(destination)
    config=json.loads((root/'config.json').read_text(encoding='utf-8'))
    namespace=config['namespace']
    if not namespace.startswith('verify-') or len(namespace)!=39 or not namespace[7:].isalnum():
        raise ValueError('Not an isolated instance namespace')
    shell=config.get('shell','ocr')
    if shell not in ('ocr','shipping'):raise ValueError('Unknown verification shell')
    application=QApplication([])
    constructed=[]
    runtime={'activations':0,'last_request':None,'pending_request':None,'request_error':None}
    def snapshot(window):
        return {'pid':os.getpid(),'launch_id':launch_id,'visible':window.isVisible(),'minimized':window.isMinimized(),
                'activations':runtime['activations'],'last_request':runtime['last_request'],
                'pending_request':runtime['pending_request'],'request_error':runtime['request_error'],
                'busy':window.busy,'closing':window.closing,'screen_ratio':window.devicePixelRatioF(),
                'shortcut':window.capture_sequence,'hotkey_registered':window.capture_hotkey.registered,
                'selected':sorted(window.view.selected),'zoom':window.view.transform().m11(),
                'words':[w.text for w in window.view.words],'width':window.view.sceneRect().width(),
                'settings_open':window.settings_dialog is not None,
                'settings_visible':window.settings_dialog.isVisible() if window.settings_dialog is not None else False,
                'settings_token':id(window.settings_dialog) if window.settings_dialog is not None else None,
                'startup_edit':window.startup_checkbox.isChecked() if window.settings_dialog is not None else None,
                'settings_edit':window.shortcut_editor.keySequence().toString(QKeySequence.SequenceFormat.PortableText) if window.settings_dialog is not None else None,
                'capture_pending':window.capture_session is not None,
                'capture_overlays':len(window.capture_session.overlays) if window.capture_session is not None else 0}
    def observe(window,guard):
        constructed.append(window)
        def record(phase):
            with (root/('observations-'+launch_id+'.jsonl')).open('a',encoding='utf-8') as stream:
                stream.write(json.dumps({'phase':phase,'state':snapshot(window)},ensure_ascii=False)+'\n')
        original=window.reopen_window
        def opened():
            record('restore-started')
            original()
            runtime['activations']+=1
            record('restore-completed')
        window.reopen_window=opened
        # The timer callback resolves this method on every request (not a stale copy).
        def initialize():
            window.start(None,0,image=fixture_image((900,400)))
        QTimer.singleShot(0,initialize)
        timer=QTimer(window)
        timer.setInterval(30)
        runtime['timer']=timer
        initialized=[False]
        def tick():
            if window.closing:
                return
            if not initialized[0]:
                if window.busy or window.path is None:
                    return
                window.view.select([0])
                window.view.zoom(1.2)
                initialized[0]=True
            request_path=root/'request.json'
            if request_path.exists():
                try:
                    request=json.loads(request_path.read_text(encoding='utf-8'))
                except (OSError,ValueError):
                    request=None
                def perform(action):
                    if action=='hide':
                        window.close()
                    elif action=='minimize':
                        window.showMinimized()
                    elif action=='settings':
                        window.open_settings()
                        if window.settings_dialog is None:raise RuntimeError('settings did not open')
                        window.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F7'))
                    elif action=='settings_typed':
                        from PySide6.QtCore import Qt
                        from PySide6.QtTest import QTest
                        window.open_settings()
                        if window.settings_dialog is None:raise RuntimeError('settings did not open')
                        window.shortcut_editor.clear();window.shortcut_editor.setFocus()
                        QTest.keyClick(window.shortcut_editor,Qt.Key.Key_F7,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)
                        if window.startup_checkbox.isEnabled():window.startup_checkbox.click()
                    elif action=='inspect_settings':window.open_settings()
                    elif action=='hide_dialog':window.settings_dialog.hide()
                    elif action=='hide_parent':window.hide()
                    elif action=='save_settings':window.shortcut_save_button.click()
                    elif action=='cancel_settings':
                        window.settings_dialog.reject()
                    elif action=='capture':
                        window.begin_capture()
                    elif action=='cancel_capture':
                        window.capture_session.finish(None,'검증 취소')
                    elif action=='closing_delay':
                        guard.stop_accepting()
                        timer.stop()
                        QTimer.singleShot(500,window.request_exit)
                    elif action=='crash':
                        write_json(root/'crash-intent.json',{'pid':os.getpid(),'synthetic':True})
                        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
                        kernel.GetCurrentProcess.restype=W.HANDLE
                        kernel.TerminateProcess.argtypes=[W.HANDLE,W.UINT]
                        kernel.TerminateProcess.restype=W.BOOL
                        kernel.TerminateProcess(kernel.GetCurrentProcess(),23)  # Only this synthetic process.
                    elif action=='quit':
                        window.request_exit()
                    elif action!='snapshot':raise ValueError('unknown verification action')
                if request is not None and complete_probe_request(runtime,request,perform):record('request-completed')
            write_json(root/'state.json',snapshot(window))
        timer.timeout.connect(tick)
        timer.start()
        QTimer.singleShot(180000,window.request_exit)
    def factory():
        settings=HotkeySettings(root/'settings.ini')
        if shell=='shipping':
            from shipping_app import ShippingWindow
            window=ShippingWindow(settings,database_path=root/'synthetic-shipping.sqlite3',startup_manager=isolated_startup())
            window.initialize_shipping()
            return window
        return MainWindow(settings,enable_tray=True,startup_manager=isolated_startup())
    try:
        code=run_application(application,startup=startup,namespace=namespace,
            window_factory=factory,
            observer=observe,show_errors=False)
        result={'code':code,'constructed':len(constructed),'pid':os.getpid()}
    except Exception as exc:
        result={'code':1,'constructed':len(constructed),'error':type(exc).__name__+': '+str(exc),'pid':os.getpid()}
        code=1
    write_json(root/('result-'+launch_id+'.json'),result)
    return code


def probe_command(root,launch_id,startup=False):
    arguments=['--verify-instance',str(root),launch_id]+([STARTUP_FLAG] if startup else [])
    if getattr(sys,'frozen',False):
        return [sys.executable,*arguments]
    return [sys.executable,str(Path(__file__).with_name('app.py')),*arguments]


def instance_checks(window,application,wait,check,root):
    window.capture_hotkey.close()
    destination=root/'instance-probe'
    destination.mkdir()
    namespace='verify-'+uuid.uuid4().hex
    write_json(destination/'config.json',{'namespace':namespace})
    owner=subprocess.Popen(probe_command(destination,'owner'),creationflags=subprocess.CREATE_NO_WINDOW)
    launched=[owner]
    fixture=None
    fixture_root=destination/'capture-fixture'
    sequence=[0]
    latest=[None]
    def read_state():
        path=destination/'state.json'
        try:
            latest[0]=json.loads(path.read_text(encoding='utf-8'))
        except (OSError,ValueError):
            pass
        return latest[0]
    def state_ready():
        return owner.poll() is not None or read_state() is not None
    def request(action):
        sequence[0]+=1
        write_json(destination/'request.json',{'id':sequence[0],'action':action})
        wait(lambda:read_state() is not None and read_state()['last_request']==sequence[0])
        state=read_state()
        if state.get('request_error'):raise AssertionError('synthetic request failed: '+str(state['request_error']))
        return state
    def launch(name,startup=False):
        process=subprocess.Popen(probe_command(destination,name,startup),creationflags=subprocess.CREATE_NO_WINDOW)
        launched.append(process)
        return process
    def finished(process,name):
        wait(lambda:process.poll() is not None)
        result=json.loads((destination/('result-'+name+'.json')).read_text(encoding='utf-8'))
        check(process.returncode==0 and result['constructed']==0,'secondary '+name+' exits without constructing window worker or tray')
        return result
    results={}
    try:
        wait(state_ready)
        state=read_state()
        check(owner.poll() is None and state is not None and state['hotkey_registered'],'isolated primary starts one OCR window and owns the shortcut')
        original={k:state[k] for k in ('pid','shortcut','selected','zoom','words','width')}
        request('hide')
        duplicate=launch('reopen')
        results['reopen']=finished(duplicate,'reopen')
        wait(lambda:read_state()['visible'] and read_state()['activations']>=1)
        check(all(read_state()[k]==v for k,v in original.items()),'duplicate EXE restores original document selection zoom shortcut and primary PID')
        request('minimize')
        duplicate=launch('minimized')
        finished(duplicate,'minimized')
        wait(lambda:read_state()['visible'] and not read_state()['minimized'])
        check(read_state()['pid']==original['pid'],'duplicate launch restores minimized primary')
        before=request('settings')
        check(before['settings_open'] and before['settings_edit']=='Ctrl+Shift+F7','settings input is prepared before duplicate launch')
        duplicate=launch('dialog')
        finished(duplicate,'dialog')
        wait(lambda:read_state()['activations']>before['activations'])
        after=read_state()
        write_json(destination/'settings-comparison.json',{'before':before,'after':after})
        check(settings_preserved(before,after),'reopen preserves pending settings edits and the existing dialog')
        request('cancel_settings')
        request('hide')
        before=read_state()['activations']
        duplicate=launch('startup',startup=True)
        finished(duplicate,'startup')
        check(not read_state()['visible'] and read_state()['activations']==before,'duplicate automatic startup keeps the existing tray state')
        burst=[(launch('burst'+str(i)),'burst'+str(i)) for i in range(4)]
        for process,name in burst:
            finished(process,name)
        wait(lambda:read_state()['visible'] and read_state()['activations']>before)
        check(read_state()['pid']==original['pid'],'rapid repeated launches keep exactly the same primary')
        fixture_root.mkdir()
        command=([sys.executable,'--capture-fixture',str(fixture_root)] if getattr(sys,'frozen',False)
                 else [sys.executable,str(Path(__file__).with_name('capture_verification.py')),'--fixture',str(fixture_root)])
        fixture=subprocess.Popen(command,creationflags=subprocess.CREATE_NO_WINDOW)
        wait(lambda:(fixture_root/'ready.json').exists() or fixture.poll() is not None)
        check(fixture.poll() is None,'capture selector uses synthetic fixture screens only')
        request('capture')
        wait(lambda:read_state()['capture_overlays']>0)
        before=read_state()['activations']
        duplicate=launch('capture')
        finished(duplicate,'capture')
        wait(lambda:read_state()['activations']>before)
        check(read_state()['capture_pending'] and not read_state()['visible'],'duplicate launch does not interrupt an active capture selection')
        request('cancel_capture')
        check(read_state()['visible'] and all(read_state()[k]==v for k,v in original.items()),'capture completion restores the primary without changing its OCR document')
        (fixture_root/'stop').touch()
        fixture.wait(timeout=5)
        # A graceful shutdown releases the mutex; a subsequent launch can be primary.
        request('quit')
        wait(lambda:owner.poll() is not None)
        check(owner.returncode==0,'primary full exit completes normally')
        write_json(destination/'request.json',{'id':-1,'action':'snapshot'})
        latest[0]=None
        (destination/'state.json').unlink()
        owner=launch('replacement')
        wait(lambda:read_state() is not None or owner.poll() is not None)
        check(owner.poll() is None and read_state()['pid']!=original['pid'],'new launch becomes primary after complete exit')
        # Hold a kernel handle while the owner dies to verify WAIT_ABANDONED recovery.
        contender=SingleInstance(namespace)
        try:
            sequence[0]+=1
            write_json(destination/'request.json',{'id':sequence[0],'action':'crash'})
            wait(lambda:owner.poll() is not None)
            check(owner.returncode==23,'controlled synthetic crash exit code: '+str(owner.returncode))
            check(contender.enter(timeout=2),'kernel mutex recovers after a crashed synthetic primary')
        finally:
            contender.close()
        write_json(destination/'request.json',{'id':-2,'action':'snapshot'})
        latest[0]=None
        (destination/'state.json').unlink()
        cold={name:launch(name) for name in ('coldA','coldB')}
        wait(lambda:read_state() is not None)
        primary_name=read_state()['launch_id']
        check(primary_name in cold,'simultaneous initial launches select one primary')
        owner=cold[primary_name]
        other_name=next(name for name in cold if name!=primary_name)
        finished(cold[other_name],other_name)
        check(owner.poll() is None and read_state()['hotkey_registered'],'cold-start primary keeps the sole live window and shortcut')
        prior_pid=read_state()['pid']
        request('closing_delay')
        write_json(destination/'request.json',{'id':-3,'action':'snapshot'})
        latest[0]=None
        (destination/'state.json').unlink()
        prior_owner=owner
        owner=launch('handoff')
        wait(lambda:read_state() is not None or owner.poll() is not None)
        wait(lambda:prior_owner.poll() is not None)
        check(prior_owner.returncode==0 and owner.poll() is None and read_state()['pid']!=prior_pid,'launch during shutdown becomes primary after the old process exits')
        return {'passed':True,'original_pid':original['pid'],'secondary':results['reopen']}
    except Exception:
        write_json(destination/'failure-before-cleanup.json',{'state':read_state()})
        raise
    finally:
        if fixture is not None and fixture.poll() is None:
            (fixture_root/'stop').touch()
            try:
                fixture.wait(timeout=5)
            except subprocess.TimeoutExpired:
                fixture.terminate()
                fixture.wait(timeout=5)
        if owner.poll() is None:
            try:
                request('quit')
                wait(lambda:owner.poll() is not None)
            except Exception:
                pass
        for process in launched:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)
