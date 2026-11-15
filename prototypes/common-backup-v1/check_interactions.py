"""DOM-double smoke checks only; not browser rendering or product backup tests."""
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtQml import QJSEngine


class Parser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if 'id' in values:
            self.ids.append(values['id'])


root = Path(__file__).resolve().parents[2]
source = Path(sys.argv[1]).read_text(encoding='utf-8')
parsed = Parser()
parsed.feed(source)
assert len(parsed.ids) == len(set(parsed.ids))
script = re.search(r'<script>(.*?)</script>', source, re.S).group(1)
assert not re.search(r'fetch\s*\(|XMLHttpRequest|WebSocket', script)
app = QCoreApplication([])
engine = QJSEngine()
stub = '''
var globalThis=this; var nodes={};
function element(id){return {id:id,dataset:{},textContent:'',value:'',hidden:false,
disabled:false,events:{},attrs:{},addEventListener:function(k,fn){this.events[k]=fn},
setAttribute:function(k,v){this.attrs[k]=v}};}
var pointNodes=['all','manual','legacy','broken'].map(function(k){
var n=element(k);n.dataset.point=k;return n});
var root=element('wd-backup-review');
root.querySelector=function(k){return nodes[k.slice(1)]};
root.querySelectorAll=function(){return pointNodes};
var document={getElementById:function(){return root}};
var window={addEventListener:function(){}};
function click(id){nodes[id].events.click.call(nodes[id])};
function choose(k){var n=pointNodes.filter(function(n){return n.dataset.point===k})[0];
n.events.click.call(n)};
'''
for item in parsed.ids:
    stub += f'nodes[{json.dumps(item)}]=element({json.dumps(item)});\n'
stub += "nodes['wb-days'].value='14';\n"
for code in (stub, script):
    value = engine.evaluate(code)
    assert not value.isError(), value.toString()

checks = [
    ('normal', "!nodes['wb-restore'].disabled && root.dataset.theme==='dark'"),
    ('damaged', "choose('broken'); nodes['wb-restore'].disabled && nodes['wb-includes'].textContent.indexOf('복원하지 않음')>=0"),
    ('legacy', "choose('legacy'); !nodes['wb-restore'].disabled && nodes['wb-retained'].textContent.indexOf('업무일지·달력')>=0"),
    ('confirmation', "click('wb-restore'); !nodes['wb-confirm'].hidden && nodes['wb-confirm-range'].textContent.indexOf('당시 설정')>=0"),
    ('cancel', "click('wb-confirm-cancel'); nodes['wb-confirm'].hidden"),
    ('recovery selection', "click('wb-recovery'); nodes['wb-confirm'].hidden && nodes['wb-selected-title'].textContent.indexOf('복원 전 상태')>=0"),
    ('theme', "nodes['wb-theme'].value='light'; nodes['wb-theme'].events.change.call(nodes['wb-theme']);root.dataset.theme==='light'"),
    ('backup simulation', "click('wb-backup'); nodes['wb-message'].textContent.indexOf('실제 백업은 만들지')>=0"),
    ('invalid days', "nodes['wb-days'].value='0';click('wb-settings-save');nodes['wb-message'].textContent.indexOf('확인해')>=0"),
]
for name, code in checks:
    result = engine.evaluate(code)
    assert not result.isError() and result.toBool(), (name, result.toString())

sys.path.insert(0, str(root / 'scripts'))
from module_manifest import manifest

folder = root / '.local/backup-ui-v1'
before = json.loads((folder / 'before.json').read_text(encoding='utf-8'))
assert before == manifest(root)
report = dict(mock_interactions=len(checks), unique_ids=len(parsed.ids),
              product_source_manifest_unchanged=True, actual_business_database_used=False,
              browser_render_verified=False, windows_qt_verified=False)
(folder / 'validation.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report))
