"""Package allowlisted synthetic kit, validate every extracted byte, preserve production release."""
from pathlib import Path, PurePosixPath, PureWindowsPath
import json
import stat
import zipfile

from prepare_manual_check_049 import ROOT, digest


def main():
    meta = json.loads((ROOT / '.local/manual-kit-049-latest.json').read_text(encoding='utf-8'))
    work, kit = Path(meta['work']), Path(meta['kit'])
    guards = json.loads((work / 'launcher-test-results.json').read_text(encoding='utf-8'))
    checklist = json.loads((work / 'checklist-test-results.json').read_text(encoding='utf-8'))
    assert guards['syntax_passed'] and sum(c['status'] == 'passed' for c in guards['results']) == 10
    assert checklist['passed'] and checklist['rows'] == 41
    (kit / '준비 검증 범위.txt').write_text('''업무돌이 0.2.49 다른 PC 확인 세트 — 준비 검증 범위

확인한 것
- 현재 실사용 ZIP의 EXE와 라이선스 지문 대조·복사. 새 EXE를 빌드하지 않음.
- 실제 업무 DB·원문·개인 설정을 열지 않고 합성 DB3개·이미지·2쪽PDF·원문 전사 제작.
- 출고13·업무일지1·달력2의 SQLite 무결성 검사.
- Windows PowerShell5.1 구문 및 실행기 경계10개: 초기화, 재실행 입력 보존,
  특수문자·한글 경로, 부분 DB·전체 DB 소실 거부, 초기자료/EXE 손상 거부,
  다른 저장소·이동한 폴더 거부, 자식 실행 실패 전달.
  이 검사에서는 프로세스 실행만 시험 대역으로 바꾸었고 작은 가짜 실행파일로 지문 검사를 확인함.
  실제 EXE의 동일성은 별도로 지문 대조함. 이 10개는 실제 업무 GUI 41항목 통과를 뜻하지 않음.
- 한글·공백·& 경로에서 실제 CMD → PowerShell 경계 확인. 제품 실행 부분만 시험 대역으로 대체함.
- 점검표41개 미실행 초기값·집계·수정 경고·결과TXT 내용: Node DOM대역 검사.
- ZIP CRC·파일별 SHA256·새 폴더 추출 일치·기존 실사용 ZIP 및 배포 폴더 지문 보존.

미실행·미검증
- 연결 폴더 생성이 이 준비 환경에서 거부되어 Junction 경로 부정검사2개는 미실행.
  경로 보호 규칙을 제거하거나 완화하지 않았음.
- 점검표 실제 브라우저 렌더링/다운로드, 이 새 실행기로 실제 GUI 조작41항목은 준비 검사와 별개.
- 다른 물리 PC·실제 Python 미설치 클린 PC·회사 보안 정책·IME·혼합 DPI·장기 운용 미검증.
- 기존 RPC 진단과 간헐 접근 거부의 정확한 원인은 미확정. 이번 자료 준비로 해결 처리하지 않음.
- 이전 0.2.49 EXE 통합·백업·복원 검증 결과는 별도 기록이며 이번 통과 건수에 합산하지 않음.
- 최초 검사 대역 코드에 불필요한 +가 있어 PowerShell 해석 전에 실패했음.
  검사기만 수정해 새 폴더에서 다시 검사했으며 제품은 이 최초 시도에서 실행되지 않았음.

사용자 점검
점검표.html의 결과는 모두 미실행으로 시작함. 실제 결과만 기록하고 TXT로 저장.
백업은 같은 PC의 시험저장소에서 생성·복원. B0/B1 값을 비교하고 별도 재실행까지 확인.
정상 저장·완료·배차 접수·메시지 전송은 서로 다름. 실제 업무 자료는 선택하지 않음.
이 실행기는 저장 경로를 분리하며 운영체제 격리 기능은 아님.
''', encoding='utf-8-sig', newline='\r\n')
    files = sorted(p for p in kit.rglob('*') if p.is_file())
    names = [p.relative_to(kit).as_posix() for p in files]
    root_files = {'시험용으로 실행.cmd', '먼저 읽기.txt', '점검표.html', '점검표_인쇄용.txt', '준비 검증 범위.txt'}
    assert len(set(n.casefold() for n in names)) == len(names)
    for path, name in zip(files, names):
        assert not path.is_symlink() and not path.is_junction()
        assert name in root_files or name.startswith(('프로그램/', '시험자료/', '합성초기자료/'))
        assert '시험저장소' not in name and not name.endswith(('.ini', '.log', '.py', '.pyc', '.dmp', '.onnx', '.lock'))
    assert sorted(n for n in names if n.endswith('.sqlite3')) == ['합성초기자료/calendar.sqlite3', '합성초기자료/journal.sqlite3', '합성초기자료/shipping.sqlite3']
    assert [n for n in names if n.endswith('.exe')] == ['프로그램/업무돌이-0.2.49.exe']
    hashes = {name: digest(path) for name, path in zip(names, files)}
    manifest = kit / 'SHA256SUMS.txt'
    manifest.write_text(''.join(sha + '  ' + name + '\n' for name, sha in hashes.items()), encoding='utf-8')
    files.append(manifest); hashes[manifest.name] = digest(manifest)
    out = ROOT / 'releases' / ('Workdori-0.2.49-other-PC-check-' + meta['stamp'] + '.zip')
    partial = out.with_suffix('.zip.partial')
    assert not out.exists() and not partial.exists()
    with zipfile.ZipFile(partial, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for path in files:
            archive.write(path, kit.name + '/' + path.relative_to(kit).as_posix())
    extracted = work / 'zip-verification'; extracted.mkdir()
    with zipfile.ZipFile(partial) as archive:
        assert archive.testzip() is None and len(archive.infolist()) == len(hashes)
        assert len(set(i.filename.casefold() for i in archive.infolist())) == len(hashes)
        for info in archive.infolist():
            name = PurePosixPath(info.filename)
            assert not name.is_absolute() and not PureWindowsPath(info.filename).drive
            assert '..' not in name.parts and ':' not in info.filename and '\\' not in info.filename
            assert not stat.S_ISLNK(info.external_attr >> 16)
            relative = name.relative_to(kit.name).as_posix()
            target = extracted / info.filename
            assert target.resolve().is_relative_to(extracted)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(info))
            assert digest(target) == hashes[relative]
    assert digest(Path(meta['source_zip'])) == meta['source_zip_sha256']
    package = json.loads((ROOT / '.local/release-step10/package/package-report.json').read_text(encoding='utf-8'))
    assert all(digest(ROOT / package['release'] / n) == sha for n, sha in meta['payload_baseline'].items())
    partial.rename(out)
    out.with_suffix('.zip.sha256.txt').write_text(digest(out) + '  ' + out.name + '\n', encoding='utf-8')
    report = dict(zip=str(out), bytes=out.stat().st_size, sha256=digest(out), files=len(hashes),
        payload_hashes=hashes, exe_sha256=meta['exe_sha256'], checklist_items=41, schemas=[13, 1, 2],
        crc_ok=True, fresh_extract_matches=True, product_code_changed=False, exe_rebuilt=False,
        real_business_data_used=False, personal_settings_used=False, original_zip_preserved=True,
        initial_drafts_or_backups_included=False, actual_gui_this_preparation=False,
        physical_other_pc_verified=False, python_free_clean_pc_verified=False,
        launcher=guards, checklist=checklist, work=str(work), extracted=str(extracted))
    (ROOT / '.local/manual-kit-049-package-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('zip', 'bytes', 'sha256', 'files', 'checklist_items')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
