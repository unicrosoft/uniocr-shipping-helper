"""Compare archived and installed OCR in separate processes. Persist hashes, never document text."""
import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def data_hash(value):
    def encode_set(item):
        if isinstance(item,(set,frozenset)):return sorted(item)
        raise TypeError('Unsupported result metadata type')
    return hashlib.sha256(json.dumps(value,ensure_ascii=True,sort_keys=True,default=encode_set).encode()).hexdigest()


def child(mode, config_path, output):
    config=json.loads(Path(config_path).read_text(encoding='utf-8'))
    if mode=='legacy':
        sys.path.insert(0,config['legacy'])
        from core import LocalOCR,Document,rotate_page,selection_text,install_offline_guard
        from region import recognize_region
        from numeric_correction import propose_numeric_correction
    else:
        from uniocr import LocalOCR,Document,rotate_page,selection_text,install_offline_guard,recognize_region,propose_numeric_correction
    install_offline_guard()
    ocr=LocalOCR(config['models']);records=[]
    for case in config['cases']:
        path=Path(case['path']);before=digest(path);doc=Document(path)
        try:
            for index in range(doc.count):
                image=doc.render(index)
                options=[(False,0)] if not case['synthetic'] else [(False,0),(True,0),(False,1)]
                for enhance,rotation in options:
                    rendered=rotate_page(image,rotation)
                    words=ocr.recognize(rendered,enhance=enhance)
                    records.append({'case':case['id'],'page':index,'enhanced':enhance,'rotation':rotation,
                                    'size':rendered.size,'words':len(words),
                                    'word_data_sha256':data_hash([asdict(w) for w in words]),
                                    'text_sha256':data_hash(selection_text(words))})
                if case['id']=='synthetic-png':
                    base=ocr.recognize(image)
                    candidate=recognize_region(image,base,(70,70,1200,260),ocr)
                    records.append({'case':'region','word_data_sha256':data_hash(asdict(candidate))})
        finally:doc.close()
        assert before==digest(path),'Read-only source changed'
    proposals=[asdict(propose_numeric_correction(value,numeric_context=context)) for value,context in
               [('12I4',True),('O1OI',True),('S12b',True),('LOCAL123',True),('12O34',False)]]
    records.append({'case':'numeric','sha256':data_hash(proposals)})
    assert not any(name.startswith(('PySide6','shiboken6','app','shipping_')) for name in sys.modules)
    Path(output).write_text(json.dumps({'passed':True,'records':records,'raw_text_logged':False,'gui_imported':False},indent=2),encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--child',choices=['legacy','library'])
    parser.add_argument('--config');parser.add_argument('--output')
    parser.add_argument('--reference-archive');parser.add_argument('--library-python')
    parser.add_argument('--models');parser.add_argument('--samples-config')
    parser.add_argument('--destination')
    args=parser.parse_args()
    if args.child:
        child(args.child,args.config,args.output);return
    from datetime import datetime
    run=Path(args.destination).resolve()
    if not run.is_relative_to((ROOT/'verification').resolve()) or run.exists():raise ValueError('Use a new verification subdirectory.')
    run.mkdir(parents=True)
    work=ROOT/'.local'/('library-parity-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    work.mkdir();legacy=work/'legacy';legacy.mkdir();files=work/'documents';files.mkdir()
    with zipfile.ZipFile(args.reference_archive) as archive:
        for name in ('core.py','ocr_adapter.py','region.py','numeric_correction.py','smoke.py'):
            (legacy/name).write_bytes(archive.read('src/uni_ocr/'+name))
    environment={**os.environ,'PYTHONPATH':str(legacy)}
    subprocess.run([sys.executable,'-c','from pathlib import Path;from smoke import create_fixtures;import sys;create_fixtures(Path(sys.argv[1]))',str(files)],env=environment,check=True)
    cases=[{'id':'synthetic-'+kind,'path':str(files/name),'synthetic':True}
           for kind,name in [('png','sample.png'),('jpg','sample.jpg'),('pdf','scanned.pdf'),('blank','blank.png')]]
    originals=[]
    if args.samples_config:
        supplied=json.loads(Path(args.samples_config).read_text(encoding='utf-8-sig'))
        for index,case in enumerate(supplied['cases']):
            original=Path(case['path'])
            if original.suffix.lower() not in ('.jpg','.jpeg','.png','.pdf'):raise ValueError('Unsupported sample format')
            before=digest(original)
            if before!=case['sha256']:raise ValueError('Sample hash mismatch')
            destination=files/('sample-'+str(index)+original.suffix)
            shutil.copy2(original,destination);originals.append((original,before))
            cases.append({'id':str(index+1),'path':str(destination),'synthetic':False})
    config=work/'config.json'
    config.write_text(json.dumps({'legacy':str(legacy),'models':str(Path(args.models).resolve()),'cases':cases}),encoding='utf-8')
    environment={**os.environ};environment.pop('PYTHONPATH',None);environment.pop('PYTHONHOME',None)
    for mode,python in [('legacy',sys.executable),('library',args.library_python)]:
        subprocess.run([python,str(Path(__file__).resolve()),'--child',mode,'--config',str(config),'--output',str(run/(mode+'.json'))],
                       cwd=work,env=environment,check=True,timeout=240)
    old=json.loads((run/'legacy.json').read_text());new=json.loads((run/'library.json').read_text())
    assert old==new,'OCR output changed; compare hash records without exporting raw document text.'
    assert all(digest(path)==before for path,before in originals)
    assert files.resolve().parent==work.resolve() and work.resolve().is_relative_to((ROOT/'.local').resolve())
    shutil.rmtree(files)  # Only this run's copied/synthetic documents, after the path boundary check.
    config.unlink()      # Do not retain original document paths in public results.
    result={'passed':True,'records':len(old['records']),'provided_samples':len(originals),'synthetic_files':4,
            'exact_text_geometry_confidence':True,'originals_unchanged':True,'private_copies_removed':True,
            'raw_text_logged':False,'gui_imported':False,'production_db_opened':False,
            'reference_archive_sha256':digest(Path(args.reference_archive))}
    (run/'summary.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__':main()
