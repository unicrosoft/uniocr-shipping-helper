"""UI snapshots/explicit actions. Not a recurrence engine or persistence format.

Caller writes must be atomic: failures must leave the previous snapshot intact.
"""
from dataclasses import dataclass
from typing import Protocol

@dataclass(frozen=True)
class EventRow:
    key:str
    day:str
    title:str
    time:str
    repeat:str
    done:bool
    body:str

@dataclass(frozen=True)
class TaskRow:
    key:str
    title:str
    done:bool=False

class CalendarPorts(Protocol):
    def events(self,scene:str='normal')->tuple[EventRow,...]: ...
    def save_event(self,key:str|None,day:str,title:str,body:str,scene:str)->str: ...
    def remove_event(self,key:str,scene:str)->None: ...
    def set_event_done(self,key:str,done:bool)->None: ...
    def tasks(self)->tuple[TaskRow,...]: ...
    def save_task(self,key:str|None,title:str)->None: ...
    def remove_task(self,key:str)->None: ...
    def set_task_done(self,key:str,done:bool)->None: ...
