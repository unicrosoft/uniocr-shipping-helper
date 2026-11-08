"""Package RC1 only after successful, complete local QA. Never overwrite ZIPs."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'src/uni_ocr'
RELEASE=ROOT/'releases/UniOCR-2.0-RC1'


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def rel(path):return path.relative_to(ROOT).as_posix()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['tests','exe','layout','build','before','after','identity']:
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    evidence={name:(ROOT/getattr(args,name)).resolve() for name in vars(args)}
    if not all(p.is_relative_to(ROOT/'verification') for p in evidence.values()):
        raise ValueError('Use local verification evidence only.')
    tests,exe,layout,build=[evidence[name] for name in ['tests','exe','layout','build']]
    ts=read(tests/'summary.json')
    assert ts=={'tests':531,'errors':0,'failures':0,'skipped':0,'passed':True},ts
    legacy=read(exe/'result/verification.json')
    assert legacy['passed'] and len(legacy['checks'])==399
    scaled=read(layout/'summary.json')
    assert scaled['Passed'] and scaled['Mode']=='standalone-exe'
    assert [x['Factor'] for x in scaled['Scales']]==[1,1.25,1.5,1.75,2]
    for entry in scaled['Scales']:
        report=read(Path(entry['Report'])/'layout-verification.json')
        assert report['passed'] and len(report['checks'])==150
        assert report['screen_ratio']==entry['Ratio']==entry['Factor']
    before,after=read(evidence['before']),read(evidence['after'])
    assert before['passed'] and after['passed']
    assert set(after['changed_source_files'])=={'app.py','README.txt'}
    baseline=read(ROOT/'docs/source-1.22-manifest.json')
    names=sorted(baseline['files'])
    for name in names:
        if not (SOURCE/name).resolve().is_relative_to(SOURCE.resolve()):raise ValueError('Invalid source path')
        assert digest(SOURCE/name)==after['source_hashes'][name]
    assert len(names)==182
    old=ROOT/'releases/UniOCR-1.22-Difference/UNIOCR-1.22-project-source.zip'
    with zipfile.ZipFile(old) as archive:
        old_app=archive.read('UNIOCR/src/uni_ocr/app.py').decode('utf-8').replace('\r\n','\n')
        old_readme=archive.read('UNIOCR/src/uni_ocr/README.txt').decode('utf-8').replace('\r\n','\n')
    current=(SOURCE/'app.py').read_text(encoding='utf-8')
    assert current.replace('유니 OCR 2.0 RC1 · 오프라인 문서 복사','유니 OCR 1.22 · 오프라인 문서 복사')==old_app
    assert (SOURCE/'README.txt').read_text(encoding='utf-8').endswith(old_readme)
    sha=digest(RELEASE/'UniOCR.exe')
    launch=read(exe/'launch.json')
    assert sha==launch['SHA256'].lower()==scaled['SHA256'].lower()==digest(Path(launch['IsolatedExe']))
    environment=read(build/'environment.json')
    assert environment['passed'] and len(environment['dependencies'])==38 and len(environment['model_hashes'])==2
    assert digest(RELEASE/'LICENSE.txt')==digest(SOURCE/'LICENSE.txt')
    assert digest(RELEASE/'사용안내.txt')==digest(SOURCE/'README.txt')
    assert digest(RELEASE/'배포안내.txt')==digest(ROOT/'docs/RC-2.0-GUIDE.txt')
    inventory=(SOURCE/'THIRD_PARTY/INVENTORY.txt').read_text(encoding='utf-8').splitlines()
    development_only={'iniconfig':'iniconfig','pluggy':'pluggy','Pygments':'pygments','pytest':'pytest'}
    toc=ROOT/'.local/build'/build.name.removeprefix('build-')/'UniOCR/PYZ-00.toc'
    modules={entry[0] for entry in ast.literal_eval(toc.read_text(encoding='utf-8'))[1]}
    for name,version in environment['dependencies'].items():
        if name in development_only:
            prefix=development_only[name]
            assert not any(m==prefix or m.startswith(prefix+'.') for m in modules),name
            if name=='pytest':assert not any(m=='_pytest' or m.startswith('_pytest.') for m in modules)
        else:assert f'{name} {version}' in inventory,name
    notice_files=[]
    legacy_notice_caches=[]
    for path in sorted((SOURCE/'THIRD_PARTY').rglob('*')):
        if path.is_file():
            name=path.relative_to(SOURCE/'THIRD_PARTY').as_posix()
            if '__pycache__' in path.parts or path.suffix=='.pyc':
                legacy_notice_caches.append(name)
                continue
            assert digest(path)==digest(RELEASE/'licenses/third-party'/name),name
            notice_files.append(name)
    identity=read(evidence['identity'])
    assert identity['signature_status']=='NotSigned'
    title_verified=identity.get('title_verified') is True
    if title_verified:
        witness=identity['observed_windows']
        assert len(witness)==1 and witness[0]['title']=='유니 OCR 2.0 RC1 · 오프라인 문서 복사'
        assert Path(witness[0]['app'].removeprefix('process:')).resolve()==Path(launch['IsolatedExe']).resolve()
    manifest={'version':'2.0 RC1','baseline':'1.22','changed_baseline_files':['README.txt','app.py'],
              'added_source_files':[],'files':{name:{'sha256':digest(SOURCE/name),'bytes':(SOURCE/name).stat().st_size} for name in names}}
    (ROOT/'docs/source-2.0-rc1-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    summary={'version':'2.0 RC1','passed':True,'tests':ts,'legacy_exe_checks':399,'gui_checks_per_scale':150,
             'scales':scaled['Scales'],'source_files':182,'functional_code_unchanged_from_1_22':True,
             'user_settings_unchanged':True,'production_run_unchanged':True,'old_releases_unchanged':True,
             'old_releases':list(after['old_releases']),'exe_sha256':sha,'notice_files_checked':len(notice_files),
             'signature_status':'NotSigned','runtime_title_verified':title_verified,
             'notice_inventory_versions':34,'development_only_packages_not_in_exe':list(development_only),
             'legacy_notice_cache_files_excluded_from_notice_comparison':legacy_notice_caches,
             'capture_environment':legacy.get('capture_environment'),
             'evidence':{name:rel(path) for name,path in evidence.items()},
             'unverified':['native Explorer OLE drag','actual reboot/login startup','physical mixed-DPI move/capture',
                           'other PC/Windows 10/company policy','actual business-document accuracy/large files/OS-wide traffic']}
    (ROOT/'docs/rc-2.0-rc1-verification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    title='RC EXE의 창 제목을 Windows 창 목록에서도 확인했습니다.' if title_verified else 'RC 창 제목은 소스·기존 GUI 실행 경로를 대조했으나 별도 Windows 창 목록 관찰은 미확인입니다.'
    rows='\n'.join(f"| {x['Factor']*100:g}% | {x['Ratio']:g} | {x['Checks']} 통과 |" for x in scaled['Scales'])
    report=f'''# UniOCR 2.0 RC1 마감 검증

2026-10-26 · Windows 11 x64 · 1.22 기반 · 새 기능 없음

기존 531개 회귀, RC EXE 독립 실행 399항목, 다섯 프로세스 배율에서 각각 150항목을 확인하고 배포 후보를 만들었습니다. 앱의 기능 코드는 1.22와 같으며 앱 제목과 README만 바뀌었습니다. 정식 2.0의 모든 실제 환경 검증이 끝났다는 의미는 아닙니다.

## 변경한 것

앱 제목을 2.0 RC1로 표시하고 기존 변경 이력을 유지한 안내를 덧붙였습니다. 배포 안내에는 최초 실행, 기존 앱 완전 종료, 메모리 작업 정리, 설정 호환, 자동 실행 EXE 경로 갱신, 1.22로 복귀, 실패 시 대처와 인식 한계를 정리했습니다. 빌드 기본 이름·배포 안내 동봉과 RC 보존/패키징 점검 스크립트를 추가했습니다. {title}

[배포 안내](RC-2.0-GUIDE.txt) · [RC 체크리스트](RC-2.0-CHECKLIST.md) · [1.22 변경 표시 안내](DIFFERENCE-1.22.md)

## 실제 확인한 것

| 구분 | 결과 | 근거 |
|---|---|---|
| 전체 회귀 | 기존 531개 통과, 실패·오류·건너뜀 0 | [JUnit](../{rel(tests/'pytest.xml')}) |
| RC EXE 독립 실행 | 기존 399항목 통과 | [검증 JSON](../{rel(exe/'result/verification.json')}) |
| EXE 배율·화면·비교·복사 | 100~200% 각각 150항목 통과 | [배율 요약](../{rel(layout/'summary.json')}) |
| 환경 | 고정 의존성 38개·모델 2개 확인, 새 다운로드 없음 | [빌드 환경](../{rel(build/'environment.json')}) |
| 사용자 설정/실제 Run 등록 | 전후 읽기 전용 해시 일치, 원문 설정은 복제하지 않음 | [전후 보존](../{rel(evidence['after'])}) |
| 기존 배포본 | 1.18~1.22의 EXE·배포 ZIP·소스 ZIP 15개 대조 | [작업 전 기록](../{rel(evidence['before'])}) |
| 고지 동봉 | 앱 LICENSE, 외부 THIRD_PARTY 비캐시 자료 {len(notice_files)}개 파일 해시, 고지 버전 목록 34개 대조 | [기계 판독 요약](rc-2.0-rc1-verification.json) |

| 요청한 Qt 프로세스 배율 | 확인된 화면 DPR | 결과 |
|---|---|---|
{rows}

파일·PDF 페이지·회전 복원, 원문 더블클릭/Ctrl+C, 숫자 후보 별도 복사, 영역 적용/취소/되돌리기·보존본·색 표시, 붙여넣기·Qt 파일 드롭, 캡처·전역 키·트레이·중복 실행·격리 자동 실행 시험을 기존 코드 그대로 실행했습니다. 실제 캡처 시험의 모니터 정보는 원시 EXE 기록에 있습니다. Qt 배율 시험은 실제 혼합 DPI 장비 검증과 구분합니다.

RC EXE를 별도 폴더로 복사하고 Windows 전용 PATH에서 PYTHONHOME/PYTHONPATH를 제거한 상태로 실행했습니다. 이는 같은 PC의 독립 실행 검증이며 다른 깨끗한 PC에서의 설치 시험과 다릅니다. 배포 EXE와 두 검증에 사용한 EXE의 SHA256이 같습니다. 이번 RC는 코드 서명되지 않았습니다.

```text
{sha}
```

## 변경하지 않은 것

1.22 소스 182개 중 180개는 해시가 같고 app.py는 창 제목 문자열 교체 외에 텍스트도 동일합니다. README에는 기존 전체 내용이 그대로 남아 있습니다. 엔진·모델·숫자 규칙·원본 복사·메모리 복원·설정 경로/키·자동 실행·보안 경계·requirements·spec·기존 테스트와 EXE 검증 코드를 바꾸지 않았습니다. 설정 마이그레이션·초기화·원본 파일 변환은 없습니다.

실제 사용자 설정·실제 Run 등록은 수정하지 않았습니다. 자동 실행 등록·설정 저장 시험은 기존 격리 설정과 시험 레지스트리를 사용했습니다. 기존 다섯 배포본은 보존하고 RC를 별도 releases/UniOCR-2.0-RC1/에 만들었습니다. 원본 문서·OCR 결과는 자동 저장하지 않으며 이번 검증에는 합성 자료만 사용했습니다. 실제 회사 자료·환경변수·자격 증명·실제 설정 원문을 배포물에 넣지 않았습니다.

외부 고지는 기존 파일의 동봉과 버전/해시를 점검한 것입니다. 별도 법률 검토나 외부 공개 배포 승인을 의미하지 않습니다. 앱 MIT, 모델 출처·해시, 종속성별 고지는 기존 라이선스를 유지합니다.

고정 개발 환경 38개 중 iniconfig·pluggy·Pygments·pytest 4개는 기존 고지 목록에 없으며, RC 빌드의 PYZ 모듈 목록에서 EXE에 포함되지 않았음을 대조했습니다. 개발 환경 버전 확인 38개와 배포 고지 버전 목록 34개를 혼동하지 않습니다.

기존 고지 폴더의 109개 파일 중 4개는 packaging 계열의 __pycache__ 바이트코드이며 고지 문서가 아니므로 문서 해시 대조에서 제외했습니다. 비캐시 자료 105개의 외부 동봉 해시는 소스와 같습니다. 첫 패키징 점검은 이 캐시까지 문서로 비교해 중단했으며, 검증 도구의 분류만 수정했습니다. 원본 1.22와 제품 소스의 캐시 4개는 삭제하지 않았고, 182개 소스 보존 대조에도 포함합니다. 새 외부 라이선스 ZIP 항목에서는 캐시를 제외합니다.

## 못 한 것과 정식판 전 확인

| 미확인 항목 | 이번 상태 | 후속 방법 |
|---|---|---|
| 탐색기 직접 다중 파일 드롭 | computer-use API는 한 창 기준의 드래그만 제공하여 실행하지 않음. Qt 이벤트는 통과 | 합성 PDF+PNG를 실제 마우스로 드롭 → 목록 선택 → OCR → 페이지/파일 복귀 확인 |
| 실제 재부팅/로그인 자동 실행 | PC를 재시작하거나 실제 Run 값을 바꾸지 않음 | 작업 정리 후 GUI에서 명시적으로 설정하고 로그인·트레이·전역 캡처 확인 |
| 실제 혼합 DPI | 프로세스 배율 및 기존 물리 캡처와 구분 | 서로 다른 실제 배율 모니터에서 창 이동·캡처 좌표 확인 |
| 다른 PC·Windows 10·회사 정책 | 해당 환경에서 실행하지 않음 | 해당 PC에서 압축 해제·실행·복사·캡처·종료 확인 |
| 실제 문서 정확도·대용량·OS 전체 통신 | 합성/기능 검증 범위 밖 | 별도 범위 합의 후 평가. 기존 P3 결과는 1.20 기준으로 유지 |

색 표시·신뢰도 표시는 정답 판정이 아닙니다. 흐린 글자 보정이 악화하거나 혼합 코드·번호 구분자가 잘못 인식되는 한계는 기존과 같습니다. RC의 지원/검증 범위를 위처럼 명시하며 미확인 항목을 통과로 바꾸지 않았습니다. 이 RC를 기반으로 실제 환경 결과를 모아 최종 2.0 여부를 판단합니다.

[RC 소스 해시](source-2.0-rc1-manifest.json) · [기계 판독 결과](rc-2.0-rc1-verification.json) · [P3 품질 평가](P3-QUALITY-1.20.md)

## 재현과 보관

개발 절차의 test.ps1 → build.ps1 → verify-exe.ps1 → verify-layout.ps1 순서로 실행합니다. rc_audit.py는 전후 사용자 설정/Run/기존 배포본 해시를 읽기 전용으로 대조하고 finalize_rc.py는 완료한 증거를 검증한 뒤 ZIP을 만듭니다. GUI 시험끼리는 병렬 실행하지 않습니다. 기존 ZIP이 있으면 덮어쓰지 않고 중단합니다.

원시 기록과 합성 이미지 링크는 이 PC의 Git 제외 verification/를 참조합니다. 소스 ZIP에는 가상환경·.local 작업 캐시·검증 원문·결과를 넣지 않습니다. 기준 소스에 이미 포함된 고지 폴더 캐시 4개는 182개 원본 보존 목록대로 남습니다. 배포 EXE·ZIP 해시는 별도 SHA256SUMS.txt에, ZIP 안 EXE 해시는 EXE-SHA256.txt에 있습니다.
'''
    (ROOT/'docs/RC-2.0-VERIFICATION.md').write_text(report,encoding='utf-8')
    notes='''UniOCR 2.0 RC1 검증 결과 · 2026-10-26

확인: 기존 531개 테스트 / EXE 독립 실행 399항목 / 다섯 프로세스 배율 각각 150항목.
확인: 실제 사용자 설정·자동 실행 등록 해시, 기존 1.18~1.22 배포본 보존, 고지 동봉·ZIP/소스 해시.
환경: Windows 11 x64 한 PC. 코드 서명 없음. 새 기능·엔진·모델·설정 변환 없음.
미확인: 탐색기 직접 OLE 드롭, 실제 재로그인/재부팅, 실제 혼합 DPI, 다른 PC·Windows 10·회사 정책.
원문/복사/로컬 오프라인 유지. 합성 자료로 시험했으며 실제 회사 자료를 사용하지 않았습니다.
정식 2.0의 모든 실환경 검증이 끝났다는 의미가 아닙니다.
배포안내.txt에서 실행·업그레이드·이전 버전 복귀·자동 실행 경로 갱신을 확인하세요.
'''
    (RELEASE/'검증결과.txt').write_text(notes,encoding='utf-8')
    (RELEASE/'EXE-SHA256.txt').write_text(sha+'  UniOCR.exe\n',encoding='utf-8')
    windows_zip=RELEASE/'UniOCR-2.0-RC1-Windows-x64.zip'
    source_zip=RELEASE/'UNIOCR-2.0-RC1-project-source.zip'
    with zipfile.ZipFile(windows_zip,'x',zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(RELEASE.rglob('*')):
            if path.is_file() and path.suffix not in {'.zip','.pyc'} and '__pycache__' not in path.parts and path.name!='SHA256SUMS.txt':
                archive.write(path,'UniOCR-2.0-RC1/'+path.relative_to(RELEASE).as_posix())
    with zipfile.ZipFile(source_zip,'x',zipfile.ZIP_DEFLATED) as archive:
        for name in ['.gitignore','README.md','pytest.ini']:archive.write(ROOT/name,'UNIOCR/'+name)
        for folder in ['scripts','docs','licenses']:
            for path in sorted((ROOT/folder).rglob('*')):
                if path.is_file() and '__pycache__' not in path.parts:
                    archive.write(path,'UNIOCR/'+path.relative_to(ROOT).as_posix())
        for name in names:archive.write(SOURCE/name,'UNIOCR/src/uni_ocr/'+name)
    for path in [windows_zip,source_zip]:
        with zipfile.ZipFile(path) as archive:assert archive.testzip() is None
    with zipfile.ZipFile(source_zip) as archive:
        for name,record in manifest['files'].items():
            assert hashlib.sha256(archive.read('UNIOCR/src/uni_ocr/'+name)).hexdigest()==record['sha256']
        assert not any(x in name.split('/') for name in archive.namelist() for x in ['.venv','.local','verification','releases'])
    with zipfile.ZipFile(windows_zip) as archive:
        assert hashlib.sha256(archive.read('UniOCR-2.0-RC1/UniOCR.exe')).hexdigest()==sha
    (RELEASE/'SHA256SUMS.txt').write_text(''.join(digest(p)+'  '+p.name+'\n' for p in [RELEASE/'UniOCR.exe',windows_zip,source_zip]),encoding='utf-8')
    print(json.dumps({'passed':True,'tests':531,'exe_checks':399,'gui_checks_per_scale':150,
                      'source_files':182,'unchanged_functional_code':True,'notice_files':len(notice_files),
                      'old_releases_preserved':5,'zip_integrity':True,'exe_sha256':sha}))


if __name__=='__main__':main()
