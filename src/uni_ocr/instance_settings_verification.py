"""Opt-in real process/settings checks, with synthetic documents and isolated stores."""
import hashlib,json,subprocess,time,uuid
from pathlib import Path
from hotkey_settings import HotkeySettings
from instance_verification import probe_command,write_json,settings_preserved


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    report={'passed':False,'synthetic_only':True,'production_db_opened':False,'checks':[],'shells':[]}
    def check(condition,label):
        if not condition:raise AssertionError(label)
        report['checks'].append(label)
    try:
        for shell in ('ocr','shipping'):
            folder=root/shell;folder.mkdir()
            write_json(folder/'config.json',{'namespace':'verify-'+uuid.uuid4().hex,'shell':shell})
            settings=HotkeySettings(folder/'settings.ini');settings.save('Ctrl+Alt+Shift+F10')
            original_settings=settings.path.read_bytes();owner=None;children=[];sequence=0;last=None
            comparisons=[];db_before=None
            def state():
                nonlocal last
                try:last=json.loads((folder/'state.json').read_text(encoding='utf-8'))
                except (OSError,ValueError):pass
                return last
            def wait(predicate):
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    if predicate():return
                    if owner.poll() is not None:raise AssertionError('synthetic primary exited')
                    time.sleep(.005)
                raise AssertionError('synthetic process observation timed out')
            def request(action):
                nonlocal sequence
                sequence+=1;write_json(folder/'request.json',{'id':sequence,'action':action})
                wait(lambda:state() is not None and state()['last_request']==sequence)
                value=state()
                if value['request_error']:raise AssertionError('synthetic request failed: '+str(value['request_error']))
                return value
            def launch(name):
                child=subprocess.Popen(probe_command(folder,name),creationflags=subprocess.CREATE_NO_WINDOW)
                children.append(child);return child
            def duplicate(name,count=1):
                baseline=state()['activations'];group=[launch(name+'-'+str(i)) for i in range(count)]
                for index,child in enumerate(group):
                    child.wait(timeout=30)
                    value=json.loads((folder/('result-'+name+'-'+str(index)+'.json')).read_text(encoding='utf-8'))
                    check(child.returncode==0 and value['constructed']==0,shell+': duplicate creates no new window worker or tray')
                wait(lambda:state()['activations']>baseline)
                return state()
            try:
                owner=launch('owner');wait(lambda:state() is not None)
                original={key:state()[key] for key in ('pid','shortcut','selected','zoom','words','width')}
                check(state()['hotkey_registered'],shell+': primary owns isolated configured shortcut')
                database=folder/'synthetic-shipping.sqlite3'
                if database.exists():db_before=hashlib.sha256(database.read_bytes()).hexdigest()
                for index,action in enumerate(('settings','settings_typed','minimize','hide_dialog','hide_parent','burst')):
                    before=request('settings_typed' if action=='settings_typed' else 'settings')
                    check(before['settings_open'] and before['settings_visible'] and before['settings_edit']=='Ctrl+Shift+F7',shell+': unsaved input exists before '+action)
                    if action in ('minimize','hide_dialog','hide_parent'):request(action)
                    after=duplicate('restore-'+str(index),4 if action=='burst' else 1)
                    comparisons.append({'scenario':action,'before':before,'after':after})
                    check(settings_preserved(before,after),shell+': '+action+' retains same dialog and all pending settings')
                    check(all(after[key]==value for key,value in original.items()),shell+': '+action+' retains original OCR selection zoom shortcut and process')
                    check(settings.path.read_bytes()==original_settings,shell+': '+action+' does not save pending settings implicitly')
                    request('cancel_settings')
                    inspected=request('inspect_settings')
                    check(inspected['settings_edit']==original['shortcut'] and not inspected['startup_edit'],shell+': Cancel discards only unsaved edits')
                    request('cancel_settings')
                before=request('settings');after=duplicate('before-save')
                check(settings_preserved(before,after),shell+': explicit Save starts with preserved pending input')
                saved=request('save_settings')
                check(not saved['settings_open'] and saved['shortcut']=='Ctrl+Shift+F7' and saved['hotkey_registered'],shell+': explicit Save applies configured shortcut')
                check(settings.load()==('Ctrl+Shift+F7',''),shell+': explicit Save persists only to isolated preferences')
                ratio=saved['screen_ratio']
                request('quit');owner.wait(timeout=15);check(owner.returncode==0,shell+': complete exit releases old instance')
                last=None;sequence+=1;write_json(folder/'request.json',{'id':sequence,'action':'snapshot'})
                (folder/'state.json').unlink()
                owner=launch('restarted');wait(lambda:state() is not None)
                check(state()['shortcut']=='Ctrl+Shift+F7' and state()['hotkey_registered'],shell+': fresh process reloads saved shortcut')
                check(request('inspect_settings')['settings_edit']=='Ctrl+Shift+F7',shell+': fresh settings dialog displays saved value')
                request('cancel_settings');request('quit');owner.wait(timeout=15)
                if db_before is not None:check(hashlib.sha256(database.read_bytes()).hexdigest()==db_before,shell+': settings and restarts never change synthetic shipment database')
                report['shells'].append({'shell':shell,'passed':True,'screen_ratio':ratio,'scenarios':len(comparisons)})
                report['screen_ratio']=ratio
            except Exception:
                write_json(folder/'failure-before-cleanup.json',{'state':state()})
                raise
            finally:
                write_json(folder/'settings-comparisons.json',comparisons)
                if owner is not None and owner.poll() is None:
                    try:request('quit');owner.wait(timeout=10)
                    except Exception:owner.terminate();owner.wait(timeout=5)
                for child in children:
                    if child.poll() is None:child.terminate();child.wait(timeout=5)
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    write_json(root/'instance-settings-verification.json',report)
    return 0 if report['passed'] else 1
