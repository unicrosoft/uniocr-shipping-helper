"""Assemble the reviewed modules without changing their standalone launchers."""
from pathlib import Path
import importlib.util,sys
from contextlib import contextmanager

STEPS={3:'workdori-reference-step3',5:'workdori-pallet-step5',6:'workdori-closing-step6',
       7:'workdori-calendar-step7',8:'workdori-journal-step8',9:'workdori-ocr-step9',10:'workdori-settings-step10'}

def folder(step):
    if getattr(sys,'frozen',False):return Path(sys._MEIPASS)/'preview_steps'/str(step)
    return Path(__file__).resolve().parents[1]/STEPS[step]

def prepare():
    if not getattr(sys,'frozen',False):
        root=Path(__file__).resolve().parents[2]
        sys.path.insert(0,str(root/'libraries/uni-ui/src'))
        for step in STEPS:sys.path.insert(0,str(folder(step)))

def load(step,name):
    key=f'_review_step{step}_{name}'
    if key in sys.modules:return sys.modules[key]
    spec=importlib.util.spec_from_file_location(key,folder(step)/(name+'.py'))
    module=importlib.util.module_from_spec(spec);sys.modules[key]=module
    try:spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(key,None);raise
    return module

@contextmanager
def fixture_scope(step):
    # The independently reviewed demos use the same generic module name.
    # Scope that alias only while loading their adapter; retain unique modules.
    previous=sys.modules.get('fixtures');sys.modules['fixtures']=load(step,'fixtures')
    try:yield
    finally:
        if previous is None:sys.modules.pop('fixtures',None)
        else:sys.modules['fixtures']=previous

def adapter(step,name):
    with fixture_scope(step):return getattr(load(step,'memory_demo'),name)()
