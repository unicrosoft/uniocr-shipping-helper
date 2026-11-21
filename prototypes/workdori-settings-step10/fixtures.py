"""Same synthetic initial settings and two canned scenes as the approved UI."""
from settings_preview_ui import PreviewValues,BackupScene


def synthetic_values():
    return PreviewValues(False,'Ctrl+F2',(('표시 이름','김업무 · 합성 사용자'),('사용자 ID','합성 사용자 예시')),
        (BackupScene('합성 정상 백업 · 2026.11.19',True),BackupScene('합성 손상 백업 · 실패 예시',False)))
