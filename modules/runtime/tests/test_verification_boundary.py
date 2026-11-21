"""Probe guards are exercised in a child process and only synthetic folders."""
from pathlib import Path
import os
import subprocess
import sys


def test_legacy_module_probe_rejects_outside_database_and_network(tmp_path):
    root=tmp_path/'owned';root.mkdir()
    app=Path(__file__).resolve().parents[3]/'src/uni_ocr'
    code='''
import pathlib,sqlite3,sys
sys.path.insert(0,sys.argv[1])
from module_verification import install_test_guard
root=pathlib.Path(sys.argv[2]);outside=root.parent/'must-not-create.sqlite3'
install_test_guard(root)
c=sqlite3.connect(root/'allowed.sqlite3');c.close()
for value in (outside,outside.as_uri()+'?mode=rwc'):
    try:sqlite3.connect(value,uri=str(value).startswith('file:'))
    except PermissionError:pass
    else:raise AssertionError('outside database accepted')
assert not outside.exists()
try:sys.audit('socket.connect',None,('127.0.0.1',1))
except PermissionError:pass
else:raise AssertionError('network accepted')
print('owned database allowed; outside database and network denied')
'''
    result=subprocess.run([sys.executable,'-c',code,str(app),str(root)],env=dict(os.environ),capture_output=True,text=True,encoding='utf-8',timeout=30)
    assert result.returncode==0,result.stdout+result.stderr
    assert 'outside database and network denied' in result.stdout
