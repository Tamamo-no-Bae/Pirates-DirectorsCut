"""Venice = owner 7 (phase 1). Apply after patch_jesuit_mailrunner / indian_town_crash /
borderless / pillarbox. Needs Pak9.FPK (tools/build_venice_assets.py) in Assets.

  * Text.INI -> Txtv.INI         Venetian / a Venetian / Venice (+ Indians, Jesuits) names
  * suffix table 0x725694[7]     'set' -> 'ven'   (flags, pennant, ship livery, crew)
  * letter table 0x6F5FE4[7]     0 -> 's'         (Spanish town/tavern/daughter/mayor scenes)
  * town-flag billboard 0x464113 index by OWNER instead of town type (vanilla: equal for towns)
  * city ship spawn              owner 6 -> Mail Runner (as before), owner 7 -> Ocean Barque
  * governor FUN_00482200        owner 7 -> French governor model, skin gov_f_1 -> gov_ven.dds
  * letters: shipwright/bartender/barmaid 0x6F5FFC[7]='s', player uniform 0x70D594[7]='V'
  * ship livery FUN_004BC7E0: drop the suffix whitelist exit (unknown suffix -> applied, bit 0x400)
  * town music: Venetian towns/settlements use variant 15 (TownMain-015.wav)
                                 slot 7 (0x8609F0..FC): small/puerto = nav_s_lrg,
                                 set (founded settlements) = sp_town_tiny, scat = nav_s_scat
Code/strings go in the .text slack after the pillarbox code (0x6BFE10..0x6C0000).
usage: patch_venice.py <in.exe> <out.exe>
"""
import sys, struct, keystone
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
off = lambda va: va - 0x400000
def put(va, old, new):
    o = off(va); old = bytes.fromhex(old) if isinstance(old, str) else old
    assert d[o:o+len(old)] == old, 'unexpected bytes at %x: %s' % (va, d[o:o+len(old)].hex())
    d[o:o+len(new)] = new

# ---- strings in slack
BASE = 0x6BFE10
assert set(d[off(BASE):off(0x6C0000)]) <= {0}, 'slack in use (preview build?)'
S = {}; pos = BASE
for k, s in (('ven', b'ven'), ('govven', b'gov_ven.dds'), ('m_lrg', b'nav_s_lrg.nif'),
             ('m_tiny', b'sp_town_tiny.nif'), ('m_scat', b'nav_s_scat.nif')):
    S[k] = pos; d[off(pos):off(pos)+len(s)] = s; pos = (pos + len(s) + 1 + 3) & ~3
CODE = (pos + 15) & ~15

# ---- data patches
put(0x70E274, b'Text.INI', b'Txtv.INI')
put(0x70DAE0, b'opedia', b'opediv')            # Piratepedia text -> opediv_enu.txt (Venice entry, Pak9)
put(0x7256B0, struct.pack('<I', 0x7082C4), struct.pack('<I', S['ven']))     # suffix[7] 'set' -> 'ven'
put(0x6F5FEB, b'\x00', b's')                                                 # letter[7] -> 's'
put(0x6F6003, b'\x00', b's')              # shipwright/bartender/barmaid letter table 0x6F5FFC[7] -> 's'
put(0x70D59B, b'\x00', b'V')              # player uniform letter table 0x70D594[7] -> 'V' (PC_<rank>_V.dds)
put(0x4BC887, '0f85bf000000', b'\x90' * 6)   # ship livery: accept suffixes beyond the vanilla whitelist

# ---- code caves
def model(slot, name):
    return f"""
    mov edx, {S[name]}
    call load_model
    mov dword ptr [{slot}], eax"""
asm = f"""
flag_owner:
    movsx edx, byte ptr [esi+0x860b74]
    ret
ship_type:
    cmp eax, 6
    je ship_mail
    cmp eax, 7
    jne 0x413b39
    mov eax, 27                       ; Venice: Carrack (ship type 27, patch_venice_tables.py 'carrack')
    jmp 0x413b36
ship_mail:
    mov eax, 0x12
    jmp 0x413b36
gov_venice:
    cmp eax, 7
    jne 0x4822e2
    mov ebx, 0x7093b8
    lea eax, [esp+0x14]
    call 0x412f10
    push 1
    push {S['govven']}
    lea edx, [esp+0x20]
    call 0x4f2600
    add esp, 8
    mov ebx, 0x70939c
    lea eax, [esp+0x10]
    call 0x412f10
    mov ebp, dword ptr [esp+0x18]
    jmp 0x4822e2
load_model:                       ; edx = name -> eax = model object (0 on failure)
    push edx
    push 0xc0
    call 0x533c78
    add esp, 4
    pop edx
    test eax, eax
    jz lm_done
    mov edi, eax
    mov dword ptr [edi+4], 0
    mov dword ptr [edi], 0x6fd14c
    mov dword ptr [edi+0x1c], 0
    mov dword ptr [edi+0x64], 0
    mov dword ptr [edi+0xbc], 0
    inc dword ptr [0x727444]
    push 0
    push 0
    push 0
    push 0
    push -1
    push 0
    push 0
    push 0
    push 0
    push dword ptr [0x8ea000]
    mov ebx, 1
    mov eax, edx
    mov ecx, edi
    call 0x4bdca0
    mov eax, edi
lm_done:
    ret
music_town:                       ; town screen: [0x8C8200] = edi, Venice -> variant 15
    mov dword ptr [0x8c8200], edi
    pushfd
    push eax
    mov eax, dword ptr [0x72c774]
    shl eax, 5
    cmp byte ptr [eax+0x860b74], 7
    jne mt_done
    mov dword ptr [0x8c8200], 15
    cmp edi, 14
    jne mt_poor
    mov dword ptr [0x8c8200], 16      ; settlement (7 + 7)
mt_poor:
    cmp edi, 18
    jne mt_done
    mov dword ptr [0x8c8200], 17      ; poor town (7 + 11)
mt_done:
    pop eax
    popfd
    ret
music_sail_ecx:                   ; sailing near a town (ebx = city*0x20)
    mov dword ptr [0x8c8200], ecx
    pushfd
    cmp byte ptr [ebx+0x860b74], 7
    jne msc_done
    mov dword ptr [0x8c8200], 17      ; poor-town path (owner + 11)
msc_done:
    popfd
    ret
music_sail_eax:
    mov dword ptr [0x8c8200], eax
    pushfd
    cmp byte ptr [ebx+0x860b74], 7
    jne ms_done
    mov dword ptr [0x8c8200], 15
ms_done:
    popfd
    ret
venice_models:
    mov dword ptr [0x860978], edi
    pushad
{model(0x8609f0, 'm_lrg')}
{model(0x8609f4, 'm_tiny')}
{model(0x8609f8, 'm_scat')}
{model(0x8609fc, 'm_lrg')}
    popad
    ret
"""
ks = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_32)
asm = chr(10).join(l.split(';')[0].rstrip() for l in asm.splitlines())
code = bytes(ks.asm(asm, CODE)[0])
def label(n): return CODE + len(bytes(ks.asm(asm.split(n + ':')[0], CODE)[0] or b''))
L = {n: label(n) for n in ('flag_owner', 'ship_type', 'gov_venice', 'venice_models', 'music_town', 'music_sail_ecx', 'music_sail_eax')}
assert CODE + len(code) <= 0x6C0000, hex(CODE + len(code))
d[off(CODE):off(CODE)+len(code)] = code
def call(frm, to, ln):  return b'\xe8' + struct.pack('<i', to - (frm + 5)) + b'\x90' * (ln - 5)
def ja(frm, to):        return b'\x0f\x87' + struct.pack('<i', to - (frm + 6))
put(0x464113, '8b96800b8600', call(0x464113, L['flag_owner'], 6))
o = off(0x413A47); assert d[o:o+2] == b'\x0f\x87'                            # vanilla ja or Jesuit cave
d[o:o+6] = ja(0x413A47, L['ship_type'])
put(0x48221D, '0f87bf000000', ja(0x48221D, L['gov_venice']))
put(0x46C37A, '893d78098600', call(0x46C37A, L['venice_models'], 6))
put(0x4A787B, '893d00828c00', call(0x4A787B, L['music_town'], 6))
put(0x4A788B, '893d00828c00', call(0x4A788B, L['music_town'], 6))
put(0x465840, '890d00828c00', call(0x465840, L['music_sail_ecx'], 6))
put(0x465848, 'a300828c00',   call(0x465848, L['music_sail_eax'], 5))
open(dst, 'wb').write(d)
print('venice patch: code %#x-%#x' % (CODE, CODE + len(code)), {k: hex(v) for k, v in L.items()})
