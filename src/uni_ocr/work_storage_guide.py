"""Read-only descriptions of injected owners; no DB open, creation or discovery."""
from dataclasses import dataclass
from pathlib import Path
import stat
import _uni_data_library
from uni_data.drafts import draft_path

LABELS={'shipping':'출고 자료','journal':'할 일·업무일지','calendar':'달력 일정'}
DRAFT_LABELS={'shipping':'출고·KPP·장소·단가 입력 사본','journal':'할 일·업무일지 입력 사본','calendar':'달력 입력 사본'}


@dataclass(frozen=True)
class Location:
    title:str
    path:Path
    description:str


def file_state(path):
    try:mode=path.lstat().st_mode
    except FileNotFoundError:return '미생성 · 안내를 열어도 만들지 않습니다.'
    except OSError:return '접근 상태 확인 필요 · 기존 자료는 변경하지 않습니다.'
    if stat.S_ISLNK(mode):return '연결된 경로 · 백업에서 사용 가능한지는 별도 확인이 필요합니다.'
    if not stat.S_ISREG(mode):return '일반 자료 파일이 아닙니다. 저장 위치를 확인해 주세요.'
    return '파일 있음 · 내용·무결성 검증 완료를 뜻하지 않습니다.'


class StorageGuide:
    def __init__(self,owners,*,settings_path=None):
        self.owners={role:Path(path).absolute() for role,path in owners.items() if role in LABELS}
        self.settings=Path(settings_path).absolute() if settings_path is not None else None
        self.integrated=all(role in self.owners for role in LABELS)
        self.standalone=set(self.owners)=={'shipping'}

    def locations(self):
        rows=[]
        for role,path in self.owners.items():
            description=('출고·배차·증빙·AJ/KPP·판매와 기준정보. 기준정보·AJ의 기존 임시 자료도 이 안에 저장합니다.' if role=='shipping' else
                         '저장한 할 일의 내용·완료 여부와 직접 작성 업무일지.' if role=='journal' else '저장한 일정·반복 버전·회차별 완료 기록.')
            rows.append(Location(LABELS[role],path,description))
            rows.append(Location(DRAFT_LABELS[role],draft_path(path,role),'정상 자료와 분리한 입력값·연결 근거·이전 저장 이력·반영 결과. 아직 저장하지 않은 화면 입력은 없습니다.'))
        if self.settings is not None:rows.append(Location('현재 프로그램 설정 파일',self.settings,'이 파일에 저장한 설정·업무 규칙. Windows 시작 프로그램 등록 자체는 별도입니다.'))
        return rows

    def location_text(self):
        chunks=[]
        for row in self.locations():chunks.append(row.title+'\n'+str(row.path)+'\n'+file_state(row.path)+'\n'+row.description)
        missing=[LABELS[role] for role in LABELS if role not in self.owners]
        if missing:chunks.append('현재 실행 화면에 연결되지 않은 자료\n'+' / '.join(missing)+'\n다른 저장 위치를 검색하거나 새 파일을 만들지 않습니다.')
        if self.settings is None:chunks.append('설정 파일 위치는 현재 화면에 연결되지 않았습니다. 백업·복원 화면에서 확인해 주세요.')
        return '\n\n'.join(chunks) or '현재 화면에 연결된 저장 위치가 없습니다.'

    def history_text(self):
        sections=[]
        if 'shipping' in self.owners:
            sections.append('출고·기준정보·AJ/KPP·판매·증빙\n기존 변경·검수·정정/취소 이력을 자료와 함께 보관합니다. 출고 상세의 변경 이력, 기준정보와 AJ/KPP의 이력, 증빙 검수 이력 등 기존 화면에서 확인합니다. 화면 조회나 입력 중인 글자를 모두 기록하는 것은 아닙니다.')
        if 'calendar' in self.owners:
            sections.append('달력\n일정 변경과 회차별 완료/해제, 반복 버전과 과거 완료 기록을 기존 규칙대로 보관합니다. 선택 회차 이후 수정 범위도 유지합니다.')
        if 'journal' in self.owners:
            sections.append('할 일·직접 작성 업무일지\n현재 내용과 생성·수정 시각을 보관합니다. 이전 본문 전체의 변경 이력을 따로 쌓지는 않습니다. 삭제된 기록을 모두 이력에서 되살릴 수 있다고 보장하지 않습니다. 백업에는 그 시점에 남아 있던 내용이 들어갑니다.')
        sections.append('별도 임시 입력 사본\n임시 저장한 값, 이후 저장값, 정상 자료 반영 시도와 결과를 사본 파일의 이력에 보관합니다. 임시 작성 목록은 최신 내용과 상태를 보여주는 화면이며 과거 단계별 본문을 펼치는 화면은 아닙니다. 반영 결과 확인 필요 상태는 원기록을 먼저 확인하며 자동으로 다시 반영하지 않습니다.')
        sections.append('이 안내는 기존 이력을 설명합니다. 새 이력을 만들거나, 자료를 정리·삭제·복원하지 않습니다.')
        return '\n\n'.join(sections)

    def backup_text(self):
        scope=('통합 백업 · 현재 연결된 출고/할 일·업무일지/달력과 각각의 저장된 입력 사본, 설정 파일' if self.integrated else
               '출고 단독 백업 · 현재 출고 자료와 저장된 출고 소유 입력 사본, 설정 파일. 할 일·업무일지·달력은 포함하지 않습니다.' if self.standalone else
               '현재 화면에 일부 저장 위치만 연결되어 백업 종류를 확정할 수 없습니다. 백업·복원 화면에서 범위를 확인해 주세요.')
        chunks=['새로 만드는 백업의 대상\n'+scope+'\n파일이 미생성이면 그 자료는 아직 포함할 수 없습니다. 파일이 있어도 백업 생성·무결성 확인에 성공해야 정상 백업입니다.']
        if self.settings is not None and (self.integrated or self.standalone):
            try:
                from backup_ui import BackupSettings
                if self.integrated:
                    from workspace_backup.ui import CommonSettings
                    from workspace_backup.format import targets
                    from workspace_backup.service import WorkspaceBackups
                    config=CommonSettings(self.settings,self.owners['shipping']).load()
                    paths=targets(*(self.owners[r] for r in LABELS),self.settings)
                    destination=WorkspaceBackups(paths,config['path'],days=config['days']).root
                else:
                    from daily_backup import DailyBackups
                    config=BackupSettings(self.settings,self.owners['shipping']).load()
                    destination=DailyBackups(self.owners['shipping'],config['path'],days=config['days']).root
                chunks.append('현재 저장된 백업 설정\n실제 보관 폴더: '+str(destination)+'\n일일 보관 기간: '+str(config['days'])+'일\n아직 저장하지 않은 경로·기간 입력은 여기에 적용되지 않습니다. 이 안내는 백업을 실행하지 않습니다.')
            except Exception:
                chunks.append('백업 위치·기간 확인 필요\n저장된 설정을 읽거나 경로를 확인하지 못했습니다. 기존 설정은 바꾸지 않았습니다. 백업·복원 화면에서 확인해 주세요.')
        else:chunks.append('백업 위치·기간은 현재 화면에서 확인할 수 없습니다. 백업·복원 화면의 저장된 설정을 확인해 주세요.')
        chunks.append('함께 들어가는 내용\n프로그램에 실제 저장된 요청서·OCR 원문·증빙 원본, 당시 수기값과 기존 이력은 출고 자료 안에서 함께 보관합니다. 저장한 임시 입력 사본에는 이전 저장 이력과 반영 결과도 포함합니다. 임시 사본을 정상 자료로 반영했다고 자동 삭제하지 않습니다.')
        chunks.append('포함되지 않는 내용\n화면에만 남아 있는 미저장 입력, 외부 폴더의 원본 파일 전체, EXE·ZIP·OCR 모델·임시 파일, Windows 시작 프로그램 등록 자체는 포함하지 않습니다. 별도로 만들어 둔 형식 전환 전 보관본과 과거 백업 폴더 전체를 새 백업에 다시 합치지도 않습니다.')
        chunks.append('과거 백업과 복원\n선택한 과거 백업의 실제 포함 자료는 기존 백업 상세에서 확인합니다. 현재 대상과 과거 백업이 같다고 가정하지 않습니다. 옛 백업에 없는 현재 입력 사본은 기존 일반 복원 규칙대로 보존 후 재확인하며, 복원 전 상태로 돌아가기와 당시 사본이 실제 포함된 백업은 해당 범위대로 처리합니다. 현재 자료의 복원 전 보관·명시적 승인·실패 복구 절차는 그대로입니다.')
        return '\n\n'.join(chunks)
