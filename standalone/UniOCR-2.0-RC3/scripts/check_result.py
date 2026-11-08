import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

kind,source,destination=sys.argv[1:]
if kind=='tests':
    tree=ET.parse(source).getroot()
    suites=[tree] if tree.tag=='testsuite' else list(tree.findall('testsuite'))
    result={name:sum(int(s.attrib.get(name,0)) for s in suites) for name in ['tests','errors','failures','skipped']}
    result['passed']=result['tests']>result['skipped'] and result['errors']==result['failures']==0
else:
    report=json.loads(Path(source).read_text(encoding='utf-8'))
    result={'passed':report.get('passed') is True,'checks':len(report.get('checks',[])),
            'error':report.get('error'),'capture_environment':report.get('capture_environment')}
    result['passed']=result['passed'] and result['checks']>0
Path(destination).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
raise SystemExit(0 if result['passed'] else 1)
