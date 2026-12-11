"""Attach to a running Pirates!.exe as a debugger and log the crash.
Run AFTER the game is up (e.g. right after making the town Indian):
    python crashcatch.py            -> writes crash_<time>.txt next to this script
Logs every access violation / illegal instruction in the game (first chance
too, since the game may swallow them), with registers and 64 stack dwords.
Ctrl+C detaches cleanly (DebugActiveProcessStop) and leaves the game running.
"""
import ctypes as C, ctypes.wintypes as W, sys, time, os, struct, subprocess
k=C.WinDLL('kernel32',use_last_error=True)
DBG_CONTINUE=0x10002; DBG_EXCEPTION_NOT_HANDLED=0x80010001
class EXCEPTION_RECORD(C.Structure):
    _fields_=[('Code',W.DWORD),('Flags',W.DWORD),('Rec',C.c_void_p),('Addr',C.c_void_p),
              ('NParams',W.DWORD),('Info',C.c_size_t*15)]
class DEBUG_EVENT(C.Structure):
    _fields_=[('Code',W.DWORD),('Pid',W.DWORD),('Tid',W.DWORD),('_pad',W.DWORD),('u',C.c_byte*160)]
class FLOATING(C.Structure): _fields_=[('b',C.c_byte*112)]
class CONTEXT(C.Structure):
    _fields_=[('ContextFlags',W.DWORD)]+[(n,W.DWORD) for n in 'Dr0 Dr1 Dr2 Dr3 Dr6 Dr7'.split()]+\
             [('Float',FLOATING)]+[(n,W.DWORD) for n in 'SegGs SegFs SegEs SegDs Edi Esi Ebx Edx Ecx Eax Ebp Eip SegCs EFlags Esp SegSs'.split()]+\
             [('Ext',C.c_byte*512)]
def pid_of(name='Pirates!.exe'):
    out=subprocess.run(['tasklist','/FO','CSV','/NH','/FI',f'IMAGENAME eq {name}'],capture_output=True,text=True).stdout
    for line in out.splitlines():
        p=line.strip('"').split('","')
        if len(p)>1 and p[0].lower()==name.lower(): return int(p[1])
pid=pid_of()
if not pid: print('waiting for Pirates!.exe ...',flush=True)
while not pid:
    time.sleep(1); pid=pid_of()
time.sleep(5)  # let the game finish starting before attaching
tries=0
while not k.DebugActiveProcess(pid):          # a short-lived launcher process can vanish first
    tries+=1
    if tries>60: sys.exit('attach failed %d'%C.get_last_error())
    time.sleep(1); pid=pid_of() or pid
k.DebugSetProcessKillOnExit(False)
log=os.path.join(os.path.dirname(os.path.abspath(__file__)),'crash_%s.txt'%time.strftime('%Y%m%d_%H%M%S'))
f=open(log,'w'); print('attached to',pid,'logging to',log); hp=None
def rd(addr,n):
    b=(C.c_char*n)(); got=C.c_size_t()
    return bytes(b[:got.value]) if k.ReadProcessMemory(hp,C.c_void_p(addr),b,n,C.byref(got)) else b''
ev=DEBUG_EVENT(); count=0
try:
    while True:
        if not k.WaitForDebugEvent(C.byref(ev),500): continue
        st=DBG_CONTINUE
        if ev.Code==3: hp=k.OpenProcess(0x1F0FFF,False,ev.Pid)   # CREATE_PROCESS
        elif ev.Code==5:
            ec=struct.unpack_from('<I',bytes(ev.u),0)[0]
            msg='%s process exited, code %08X\n'%(time.strftime('%H:%M:%S'),ec); f.write(msg); print(msg); break
        elif ev.Code==1:
            er=EXCEPTION_RECORD.from_buffer_copy(bytes(ev.u)[:C.sizeof(EXCEPTION_RECORD)])
            first=struct.unpack_from('<I',bytes(ev.u),C.sizeof(EXCEPTION_RECORD))[0]
            if er.Code in (0xC0000005,0xC000001D,0xC0000094,0xC0000096) :
                th=k.OpenThread(0x1FFFFF,False,ev.Tid); ctx=CONTEXT(); ctx.ContextFlags=0x10007
                (k.Wow64GetThreadContext if C.sizeof(C.c_void_p)==8 else k.GetThreadContext)(th,C.byref(ctx)); k.CloseHandle(th)
                s='%s code=%08X first_chance=%d eip=%08X info=%s\n'%(time.strftime('%H:%M:%S'),er.Code,first,ctx.Eip,[hex(er.Info[i]) for i in range(er.NParams)])
                s+=' '.join('%s=%08X'%(n,getattr(ctx,n)) for n in 'Eax Ebx Ecx Edx Esi Edi Ebp Esp'.split())+'\n'
                stk=rd(ctx.Esp,256); s+='stack: '+' '.join('%08X'%x for x in struct.unpack('<%dI'%(len(stk)//4),stk))+'\n'
                s+='code@eip: '+rd(ctx.Eip-16,32).hex()+'\n\n'
                f.write(s); f.flush(); print(s); count+=1
                st=DBG_EXCEPTION_NOT_HANDLED
            elif er.Code not in (0x80000003,0x4001000A,0x406D1388): st=DBG_EXCEPTION_NOT_HANDLED
        k.ContinueDebugEvent(ev.Pid,ev.Tid,st)
except KeyboardInterrupt: pass
finally:
    k.DebugActiveProcessStop(pid); f.close(); print('detached; %d faults logged'%count)
