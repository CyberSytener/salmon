"""Process-wide admission control for Salmon. No persistent input or result cache."""
from collections import Counter
from concurrent.futures import Future
from contextlib import contextmanager
from copy import deepcopy
import os
from threading import Condition, Lock
import time


def cpu_ticks():
    if os.name=="nt":
        import ctypes
        idle,kernel,user = (ctypes.c_ulonglong() for _ in range(3))
        if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle),ctypes.byref(kernel),ctypes.byref(user)):
            return idle.value,kernel.value+user.value
    elif os.path.exists("/proc/stat"):
        with open("/proc/stat") as stream:
            ticks = list(map(int,stream.readline().split()[1:9]))
        return sum(ticks[3:5]),sum(ticks)


class Load:
    def __init__(self):
        self.lock = Lock()
        self.previous = cpu_ticks()
        self.sample = time.monotonic()
        self.cpu = None
        self.active = []
        self.model_ms = 0
        self.last = None

    @contextmanager
    def inference(self):
        start = time.monotonic()
        with self.lock:
            self.active.append(start)
        try:
            yield
        finally:
            with self.lock:
                self.active.remove(start)
                self.last = time.monotonic()
                ms = 1000*(self.last-start)
                self.model_ms = .75*self.model_ms+.25*ms if self.model_ms else ms

    def snapshot(self):
        with self.lock:
            now = time.monotonic()
            if now-self.sample>=.1:
                ticks = cpu_ticks()
                if ticks and self.previous and ticks[1]>self.previous[1]:
                    idle = (ticks[0]-self.previous[0])/(ticks[1]-self.previous[1])
                    self.cpu = max(0,min(100,round(100*(1-idle))))
                self.previous,self.sample = ticks,now
            elapsed = 1000*(now-min(self.active)) if self.active else 0
            return dict(cpu=self.cpu,active=len(self.active),modelMs=round(max(self.model_ms,elapsed)),
                        recent=self.last is not None and now-self.last<5)


LOAD = Load()


def available_mb():
    if os.name=="nt":
        import ctypes
        # MEMORYSTATUSEX has two DWORDs followed by seven DWORD64s (incl. ullAvailPhys).
        buf = (ctypes.c_uint64*8)()
        buf[0] = 64
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(buf)):
            return buf[2]//1048576
    elif os.path.exists("/proc/meminfo"):
        with open("/proc/meminfo") as stream:
            for line in stream:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1])//1024
    return None


# Relative CPU slots, approximate incremental RAM (MiB), priority, parallel limit.
PROFILE = {"document":(1,64,0,4),"ocr":(2,256,1,2),"model":(2,512,1,2),
           "video":(3,384,2,1),"registry":(1,16,3,3)}


class Dispatcher:
    def __init__(self):
        self.cv = Condition()
        self.queue = []
        self.running = Counter()
        self.finished = Counter()
        self.joined = Counter()
        self.flights = {}
        self.peak = 0

    def next_task(self):
        cpu = LOAD.snapshot()["cpu"] or 0
        slots = min(10,max(2,os.cpu_count() or 2))
        if cpu>=80:
            slots = 2
        elif cpu>=60:
            slots = max(2,slots//2)
        used = sum(PROFILE[k][0]*n for k,n in self.running.items())
        ram = available_mb()
        reserved = sum(PROFILE[k][1]*n for k,n in self.running.items())
        now = time.monotonic()
        def priority(item):
            return PROFILE[item[1]][2]-int((now-item[0])/2)
        for ticket in sorted(self.queue,key=priority):
            _,kind,_ = ticket
            weight,memory,_,limit = PROFILE[kind]
            if not used or (self.running[kind]<limit and used+weight<=slots
                            and (ram is None or reserved+memory+512<=ram)):
                return ticket

    @contextmanager
    def slot(self,kind):
        # Acquire only around leaf work. Never wait on another dispatcher job inside.
        ticket = (time.monotonic(),kind,object())
        with self.cv:
            self.queue.append(ticket)
            try:
                while self.next_task() is not ticket:
                    self.cv.wait(.25)
                self.running[kind]+=1
                self.peak = max(self.peak,sum(self.running.values()))
            finally:
                self.queue.remove(ticket)
                self.cv.notify_all()
        try:
            yield
        finally:
            with self.cv:
                self.running[kind]-=1
                self.finished[kind]+=1
                self.cv.notify_all()

    def once(self,kind,key,fn):
        # In-flight only. Independent copies for callers that edit findings.
        token = (kind,key)
        with self.cv:
            future = self.flights.get(token)
            if future is None:
                future = self.flights[token] = Future()
                owner = True
            else:
                self.joined[kind]+=1
                owner = False
        if not owner:
            return deepcopy(future.result())
        try:
            value = fn()
            future.set_result(deepcopy(value))
            return value
        except BaseException as exc:
            future.set_exception(exc)
            raise
        finally:
            with self.cv:
                del self.flights[token]

    def status(self):
        with self.cv:
            return dict(active=sum(self.running.values()),waiting=len(self.queue),peak=self.peak,
                        finished=dict(self.finished),joined=dict(self.joined))


POOL = Dispatcher()
