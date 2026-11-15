"""Verify all approved ICO frames against actual embedded Windows PE resources."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import pefile
from PIL import Image


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release',type=Path,required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1];release=args.release.resolve()
    if not release.is_relative_to(root/'releases'):raise ValueError('Use a release from this checkout')
    manifest=json.loads((release/'build.json').read_text(encoding='utf-8-sig'))
    artifacts=[a for a in manifest['artifacts'] if a['mode']=='menu']
    if len(artifacts)!=1:raise ValueError('One integrated artifact is required')
    artifact=artifacts[0]
    if Path(artifact['file']).name!=artifact['file']:raise ValueError('Invalid executable name')
    exe=release/artifact['file'];exe_hash=hashlib.sha256(exe.read_bytes()).hexdigest()
    assert exe_hash.upper()==artifact['sha256'].upper()
    ico=root/'src/uni_ocr/assets/workdori.ico';raw=ico.read_bytes()
    reserved,kind,count=struct.unpack_from('<HHH',raw)
    assert (reserved,kind,count)==(0,1,10)
    frames=[]
    for i in range(count):
        entry=struct.unpack_from('<BBBBHHII',raw,6+16*i)
        width,height,colors,unused,planes,bits,length,offset=entry
        frames.append((entry[:7],raw[offset:offset+length]))
    with Image.open(ico) as image:
        sizes=sorted(image.ico.sizes())
        for size in sizes:
            frame=image.ico.getimage(size).convert('RGBA')
            assert any(a>100 and g>r+20 and g>b+10 for r,g,b,a in frame.get_flattened_data()),size
    resources={}
    pe=pefile.PE(str(exe),fast_load=True)
    try:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_RESOURCE']])
        for category in pe.DIRECTORY_ENTRY_RESOURCE.entries:
            if category.id not in (3,14):continue
            for name in category.directory.entries:
                for language in name.directory.entries:
                    data=language.data.struct
                    resources[(category.id,name.id,language.id)]=pe.get_data(data.OffsetToData,data.Size)
    finally:pe.close()
    groups=[(key,value) for key,value in resources.items() if key[0]==14]
    assert len(groups)==1
    (_,_,language),group=groups[0]
    assert struct.unpack_from('<HHH',group)==(0,1,count)
    for i,(expected,data) in enumerate(frames):
        entry=struct.unpack_from('<BBBBHHIH',group,6+14*i)
        assert entry[:7]==expected,(i,entry,expected)
        assert resources[(3,entry[7],language)]==data,('embedded icon frame differs',i)
    result={'passed':True,'exe_sha256':exe_hash,'approved_ico_sha256':hashlib.sha256(raw).hexdigest(),
            'frames':count,'sizes':sizes,'embedded_frames_byte_equal':True,'green_sprout_pixels_present_all_sizes':True,
            'business_database_used':False,'scope':'Windows PE icon resources and approved asset frames; no Explorer cache or pinned shortcut verification'}
    (release/'icon-verification.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result))
    return 0


if __name__=='__main__':raise SystemExit(main())
