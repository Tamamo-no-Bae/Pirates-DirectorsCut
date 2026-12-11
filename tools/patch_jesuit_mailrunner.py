"""Jesuit-owned major towns spawn Mail Runners instead of War Canoes.

FUN_00413710 (city ship spawn) zero-fills the ship record, then
`switch(owner)` (jump table @0x414BD4, cases 0..3) picks a type. Owners 4..7
hit `ja 0x413B39` and keep type 0 = War Canoe. We redirect that `ja` into a
cave: owner 6 (Jesuit) -> type 0x12 (Mail Runner); everything else unchanged.
usage: patch_jesuit_mailrunner.py <in.exe> <out.exe>
"""
import sys,struct
src,dst=sys.argv[1],sys.argv[2]
d=bytearray(open(src,'rb').read())
off=lambda va: va-0x400000
JA=0x413A47; CAVE=0x6891E0; DEFAULT=0x413B39; STORE=0x413B36
assert d[off(JA):off(JA)+6]==bytes.fromhex('0f87ec000000'), 'unexpected bytes at ja'
assert d[off(CAVE):off(CAVE)+32]==b'\xcc'*32, 'cave not free'
def rel(frm,ln,to): return struct.pack('<i',to-(frm+ln))
c=bytearray()
c+=bytes.fromhex('83f806')                       # cmp eax,6
c+=b'\x0f\x85'+rel(CAVE+len(c),6,DEFAULT)        # jne default (unchanged path)
c+=b'\xb8'+struct.pack('<I',0x12)                # mov eax,0x12  (Mail Runner)
c+=b'\xe9'+rel(CAVE+len(c),5,STORE)              # jmp store (mov [ebx],ax)
d[off(CAVE):off(CAVE)+len(c)]=c
d[off(JA):off(JA)+6]=b'\x0f\x87'+rel(JA,6,CAVE)  # ja cave
open(dst,'wb').write(d); print('patched',len(c),'cave bytes ->',dst)
