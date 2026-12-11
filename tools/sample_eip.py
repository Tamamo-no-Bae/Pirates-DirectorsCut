"""Sample the instruction pointer of every thread of a running (e.g. frozen) Pirates!.exe.
usage: sample_eip.py [samples=20]   - prints EIP histogram per thread + a stack peek"""
import ctypes as C, ctypes.wintypes as W, sys, time, struct, subprocess, collections
k = C.WinDLL('kernel32', use_last_error=True)
class FLOATING(C.Structure): _fields_ = [('b', C.c_byte * 112)]
class CONTEXT(C.Structure):
    _fields_ = [('ContextFlags', W.DWORD)] + [(n, W.DWORD) for n in 'Dr0 Dr1 Dr2 Dr3 Dr6 Dr7'.split()] + \
               [('Float', FLOATING)] + [(n, W.DWORD) for n in 'SegGs SegFs SegEs SegDs Edi Esi Ebx Edx Ecx Eax Ebp Eip SegCs EFlags Esp SegSs'.split()] + \
               [('Ext', C.c_byte * 512)]
class THREADENTRY32(C.Structure):
    _fields_ = [('dwSize', W.DWORD), ('cntUsage', W.DWORD), ('th32ThreadID', W.DWORD), ('th32OwnerProcessID', W.DWORD),
                ('tpBasePri', W.LONG), ('tpDeltaPri', W.LONG), ('dwFlags', W.DWORD)]
out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH', '/FI', 'IMAGENAME eq Pirates!.exe'], capture_output=True, text=True).stdout
pid = int(out.split('","')[1])
hp = k.OpenProcess(0x1F0FFF, False, pid)
snap = k.CreateToolhelp32Snapshot(4, 0); te = THREADENTRY32(); te.dwSize = C.sizeof(te); tids = []
if k.Thread32First(snap, C.byref(te)):
    while True:
        if te.th32OwnerProcessID == pid: tids.append(te.th32ThreadID)
        if not k.Thread32Next(snap, C.byref(te)): break
n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
hist = collections.defaultdict(collections.Counter); last = {}
for _ in range(n):
    for tid in tids:
        th = k.OpenThread(0x1FFFFF, False, tid)
        k.Wow64SuspendThread(th); ctx = CONTEXT(); ctx.ContextFlags = 0x10007
        k.Wow64GetThreadContext(th, C.byref(ctx)); k.ResumeThread(th); k.CloseHandle(th)
        hist[tid][ctx.Eip] += 1; last[tid] = (ctx.Esp, ctx.Ebp)
    time.sleep(0.05)
def rd(a, n):
    b = (C.c_char * n)(); g = C.c_size_t(); k.ReadProcessMemory(hp, C.c_void_p(a), b, n, C.byref(g)); return bytes(b[:g.value])
for tid, c in hist.items():
    top = c.most_common(6)
    if all(not (0x401000 <= e < 0x6c0000 or 0x8f1000 <= e < 0x911000) for e, _ in top): continue
    print('thread %d:' % tid, ' '.join('%08x x%d' % kv for kv in top))
    esp = last[tid][0]; st = rd(esp, 256)
    rets = [v for v in struct.unpack('<%dI' % (len(st) // 4), st) if 0x401000 <= v < 0x6c0000]
    print('   stack code ptrs:', ' '.join('%08x' % v for v in rets[:14]))
