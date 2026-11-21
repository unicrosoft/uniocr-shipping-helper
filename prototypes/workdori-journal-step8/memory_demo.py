"""Synthetic memory adapter. Never captures real events or opens a database."""
from journal_ui.ports import LogRow,DailySnapshot,ManualSnapshot
from fixtures import LOGS,COUNTS,MANUAL


class MemoryJournalPorts:
    def __init__(self):
        self.rows=tuple(LogRow('log-'+str(i),*values) for i,values in enumerate(LOGS));self.comments={}

    def snapshot(self,day):
        normal=day=='2026-11-19'
        return DailySnapshot(day,self.rows if normal else (),tuple((caption,value if normal else '0건') for caption,value in COUNTS))

    def comment(self,day):return self.comments.get(day,'')
    def save_comment(self,day,text):self.comments[day]=text
    def manual_preview(self):return ManualSnapshot(MANUAL['date'],tuple(row[0] for row in MANUAL['table']['rows']),MANUAL['body'])
