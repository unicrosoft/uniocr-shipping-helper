"""Atomic memory-only actions; recurring labels never generate new occurrences."""
from dataclasses import replace
from calendar_ui.ports import EventRow,TaskRow
from fixtures import EVENTS,TASKS


class MemoryCalendarPorts:
    def __init__(self):
        self.normal=tuple(EventRow('e-'+str(i),f"2026-11-{e['day']:02d}",e['title'],e['time'],e['repeat'],e['done'],e['body']) for i,e in enumerate(EVENTS))
        self.dense=tuple(EventRow('m-'+str(i),'2026-11-19',f'합성 확인 일정 {i+1:02d} · 긴 제목 표시',f'{9+i//4:02d}:{(i%4)*15:02d}',
            '반복 없음',i%4==1,f'합성 일정 {i+1:02d}의 전체 본문입니다.\n'+('확인해야 할 내용을 기록합니다.\n'*18)) for i in range(20))
        self.todo=tuple(TaskRow('t-'+str(i),title) for i,title in enumerate(TASKS));self.next_event=len(self.normal);self.next_task=len(self.todo)

    def events(self,scene='normal'):
        if scene not in ('normal','dense'):raise ValueError('Unknown UI scene')
        return getattr(self,scene)

    def save_event(self,key,day,title,body,scene):
        rows=list(self.events(scene))
        if key is None:
            key='e-'+str(self.next_event);rows.append(EventRow(key,day,title,'시간 미정','반복 없음 · 합성 시연',False,body));self.next_event+=1
        else:
            index=next(i for i,e in enumerate(rows) if e.key==key);rows[index]=replace(rows[index],title=title,body=body)
        setattr(self,scene,tuple(rows));return key

    def remove_event(self,key,scene):
        rows=self.events(scene)
        if not any(e.key==key for e in rows):raise ValueError('UI event unavailable')
        setattr(self,scene,tuple(e for e in rows if e.key!=key))

    def set_event_done(self,key,done):
        rows=list(self.normal);index=next(i for i,e in enumerate(rows) if e.key==key);rows[index]=replace(rows[index],done=done);self.normal=tuple(rows)

    def tasks(self):return self.todo

    def save_task(self,key,title):
        rows=list(self.todo)
        if key is None:
            rows.append(TaskRow('t-'+str(self.next_task),title));self.next_task+=1
        else:
            index=next(i for i,t in enumerate(rows) if t.key==key);rows[index]=replace(rows[index],title=title)
        self.todo=tuple(rows)

    def remove_task(self,key):
        if not any(t.key==key for t in self.todo):raise ValueError('UI task unavailable')
        self.todo=tuple(t for t in self.todo if t.key!=key)

    def set_task_done(self,key,done):
        rows=list(self.todo);index=next(i for i,t in enumerate(rows) if t.key==key);rows[index]=replace(rows[index],done=done);self.todo=tuple(rows)
