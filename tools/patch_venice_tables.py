"""Give owner 7 (Venice) its own slots in per-nation tables and scene switches.
Apply after patch_venice.py. Adds a '.pmod' section (RWX) and relocates tables there with
8 entries: 0..6 = the bytes vanilla reads (identical behaviour for owners 0-6),
7 = Venice's own entry (seeded from a chosen nation; edit VENICE_* below to change).

Tables (town scenes, FUN_00482E60):
  fog distance float[]   0x725FFC  (2300/2000/1800/2100/1700)   readers 0x4833E4, 0x483638
  light level  int[]     0x726010  (15/20/18/17/17)             reader  0x483658
  ambient rgb  float[3]  0x726828                                reader  0x48366A
Switch jump tables (bound raised to 7; slots 5/6 -> vanilla default):
  governor study 0x483AFC (s/e/default=f/d)   tavern 0x483B0C (s/e/f/default=d/pir)
  ballroom 0x418CE0 (s/e/default=f/d)
Governor camera 0x4834F5: room-style byte table (Venice -> style of VENICE_ROOMS nation).
usage: patch_venice_tables.py <in.exe> <out.exe>
"""
import sys, struct, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pe_addsection import add_section
import keystone

VENICE_SCENES = 0      # whose scene values/rooms Venice starts from (0 = Spain)

src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
if os.environ.get('PMOD_PAD'):                      # Steam layout: an empty (no file data) filler section moves .pmod
    add_section(d, b'.pad', int(os.environ['PMOD_PAD'], 16), 0xC0000080, no_data=True)   # to 0x38000000 (loader address)
SEC = add_section(d, b'.pmod', 0x20000)
def fo(va):                                        # file offset for any VA (orig sections are raw==virtual)
    return va - SEC + (len(d) - 0x20000) if va >= SEC else va - 0x400000
cur = [SEC]
ALLOCS = []
def alloc(n, align=16):
    cur[0] = (cur[0] + align - 1) & ~(align - 1); a = cur[0]; cur[0] += n; ALLOCS.append((a, a + n)); return a
def rd(va, n): return bytes(d[fo(va):fo(va) + n])
def wr(va, b):
    if va >= SEC:                                   # .pmod writes must stay inside their own allocation
        assert any(s0 <= va and va + len(b) <= s1 for s0, s1 in ALLOCS), 'cave overflow at %#x (+%d)' % (va, len(b))
    d[fo(va):fo(va) + len(b)] = b
def put(va, old, new):
    old = bytes.fromhex(old) if isinstance(old, str) else old
    assert rd(va, len(old)) == old, 'unexpected bytes at %x: %s' % (va, rd(va, len(old)).hex())
    wr(va, new)
def repoint(insn_va, old_disp, new_disp):
    """replace a disp32/imm32 == old_disp inside the instruction at insn_va"""
    blob = rd(insn_va, 16); i = blob.find(struct.pack('<I', old_disp))
    assert 0 < i <= 8, 'disp %x not in insn at %x' % (old_disp, insn_va)
    wr(insn_va + i, struct.pack('<I', new_disp))

def relocate_table(old, entsize, readers, seed=VENICE_SCENES):
    """copy the 5 vanilla entries (s/e/f/d/pirate) + Indian/Jesuit entries (copies of the pirate entry: vanilla
    reads past the table there - fog 0.0 = scene drawn as pure fog) + Venice entry (copy of entry `seed`)"""
    new = alloc(entsize * 8)
    wr(new, rd(old, entsize * 5) + rd(old + entsize * 4, entsize) * 2 + rd(old + entsize * seed, entsize))
    for r in readers: repoint(r, old, new)
    return new

def extend_switch(cmp_va, cmp_old, jmp_va, table, n_old, default, venice_case):
    put(cmp_va, cmp_old, bytes.fromhex(cmp_old)[:-1] + b'\x07')
    targets = list(struct.unpack('<%dI' % n_old, rd(table, 4 * n_old)))
    targets += [default] * (7 - n_old) + [targets[venice_case]]
    new = alloc(32); wr(new, struct.pack('<8I', *targets))
    repoint(jmp_va, table, new)
    return new

T = {}
T['fog']     = relocate_table(0x725FFC, 4,  [0x4833E4, 0x483638])
T['light']   = relocate_table(0x726010, 4,  [0x483658])
T['ambient'] = relocate_table(0x726828, 12, [0x48366A])
T['gov_study'] = extend_switch(0x482F8D, '83f803', 0x482F98, 0x483AFC, 4, 0x483056, VENICE_SCENES)
T['tavern']    = extend_switch(0x483141, '83f804', 0x483150, 0x483B0C, 5, 0x48320D, VENICE_SCENES)
T['ballroom']  = extend_switch(0x415B41, '83f803', 0x415B4A, 0x418CE0, 4, 0x415C7D, VENICE_SCENES)

# governor camera: vanilla tests owner 2/3 -> short camera, 0/1 -> tall. Per-nation room style byte.
rooms = alloc(8); wr(rooms, bytes([0, 1, 2, 3, 4, 5, 6, VENICE_SCENES]))
code = alloc(64)
ks = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_32)
asm = f"""
    push ecx
    movzx ecx, byte ptr [edx+0x860b74]
    mov al, byte ptr [ecx+{rooms}]
    pop ecx
    ret
"""
c = bytes(ks.asm(asm, code)[0]); wr(code, c)
put(0x4834F5, '8a82740b8600', b'\xe8' + struct.pack('<i', code - (0x4834F5 + 5)) + b'\x90')
T['room_style'] = rooms

# town characters (FUN_00482A00): vanilla clamps the owner to 0..3 (0..4 for some types), so Venice
# became Dutch. Owner 7 now skips the clamp; downstream code has Venice slots (letters, governor hook).
code2 = alloc(32)
asm2 = '''
    mov ecx, dword ptr [esp+0x14]
    cmp eax, 7
    je 0x482a4f
    mov dl, byte ptr [ecx+0x725fd8]
    jmp 0x482a23
'''
c2 = bytes(ks.asm(asm2, code2)[0]); wr(code2, c2)
put(0x482A19, '8b4c24148a91d85f7200', bytes([0xE9]) + struct.pack('<i', code2 - (0x482A19 + 5)) + bytes([0x90]) * 5)
T['char_owner'] = code2

# town music: Venice gets its own variant family 15 (town) / 16 (settlement) / 17 (poor town).
# Vanilla stores owner (+7 settlement, +11 poor) -> for owner 7 that is 7 / 14 / 18. Re-target the
# five music call sites (set up by patch_venice.py) to helpers that apply this mapping.
code3 = alloc(160)
asm3 = """
venice_map:
    mov eax, dword ptr [0x8c8200]
    cmp eax, 14
    je vm16
    cmp eax, 18
    je vm17
    mov eax, 15
    jmp vmst
vm16:
    mov eax, 16
    jmp vmst
vm17:
    mov eax, 17
vmst:
    mov dword ptr [0x8c8200], eax
    ret
town_edi:
    mov dword ptr [0x8c8200], edi
    pushfd
    push eax
    mov eax, dword ptr [0x72c774]
    shl eax, 5
    cmp byte ptr [eax+0x860b74], 7
    jne te_done
    call venice_map
te_done:
    pop eax
    popfd
    ret
sail_ecx:
    mov dword ptr [0x8c8200], ecx
    pushfd
    push eax
    cmp byte ptr [ebx+0x860b74], 7
    jne sc_done
    call venice_map
sc_done:
    pop eax
    popfd
    ret
sail_eax:
    mov dword ptr [0x8c8200], eax
    pushfd
    push eax
    cmp byte ptr [ebx+0x860b74], 7
    jne sa_done
    call venice_map
sa_done:
    pop eax
    popfd
    ret
"""
c3 = bytes(ks.asm(asm3, code3)[0]); wr(code3, c3)
def lab(n): return code3 + len(bytes(ks.asm(asm3.split(n + ':')[0], code3)[0] or b''))
for site, helper in ((0x4A787B, 'town_edi'), (0x4A788B, 'town_edi'), (0x465840, 'sail_ecx'), (0x465848, 'sail_eax')):
    assert rd(site, 1) == bytes([0xE8]), 'music site %x not hooked by patch_venice' % site
    wr(site + 1, struct.pack('<i', lab(helper) - (site + 5)))
T['music'] = code3

# owner gates that turned Venice away: governor FUN_0040C730 ('if owner > 3 return' after the
# pirate/indian/jesuit/settlement branches) and shipwright FUN_00410180 ('owner > 4 -> skip').
code4 = alloc(48)
asm4 = """
    cmp al, 7
    je 0x40c7cd
    cmp al, 4
    jge 0x40fdda
    jmp 0x40c7cd
"""
c4 = bytes(ks.asm(asm4, code4)[0]); wr(code4, c4)
put(0x40C7C5, '3c040f8d0d360000', bytes([0xE9]) + struct.pack('<i', code4 - (0x40C7C5 + 5)) + bytes([0x90]) * 3)
code5 = alloc(80)
asm5 = """
    cmp byte ptr [eax+0x860b74], 7
    je 0x41021b
    cmp byte ptr [eax+0x860b74], 4
    jle 0x41021b
    cmp byte ptr [eax+0x860b74], 6
    jg 0x410253
    cmp ebp, 0x2d
    jae 0x410253
    jmp 0x41021b
"""
c5 = bytes(ks.asm(asm5, code5)[0]); wr(code5, c5)
put(0x410212, '80b8740b8600047f38', bytes([0xE9]) + struct.pack('<i', code5 - (0x410212 + 5)) + bytes([0x90]) * 4)
T['gov_gate'] = code4; T['shipwright_gate'] = code5

# diplomacy: new-game setup (FUN_00403470, after the war-init loop at 0x40431F). Code that picks
# 'a nation at war with X' by retrying rand() (governor missions, FUN_0044EA50) never ends for a nation
# with no enemies, and Venice (7) started at peace with everyone. Pirates/Indians are left as vanilla;
# Venice starts at war with VENICE_ENEMY instead. war[a + b*8] at 0x85A168, 1 = war.
VENICE_ENEMY = 0   # Spain
code6 = alloc(64)
W = lambda a, b: 0x85A168 + (a + b * 8) * 4
asm6 = """
    mov dword ptr [%#x], 1
    mov dword ptr [%#x], 1
    xor eax, eax
    mov ecx, 0x1280
    ret
""" % (W(7, VENICE_ENEMY), W(VENICE_ENEMY, 7))
c6 = bytes(ks.asm(asm6, code6)[0]); wr(code6, c6)
put(0x40431F, '33c0b980120000', bytes([0xE8]) + struct.pack('<i', code6 - (0x40431F + 5)) + bytes([0x90]) * 2)
T['venice_wars'] = code6

# favor for Pirates/Indians/Jesuits/Venice: vanilla only gives favor (0x869A78, short per nation) to nations 0..3
# when an enemy is beaten. Owners 4..7 now gain favor for beating their enemies (war[victim + n*8] == 1) and lose it
# for attacks on their allies (war == -1, if 0x85A158), but the ally loss stops at favor -5 (5,000 gold bounty at most):
# 2026-11-24g, the Jesuits (allied only with Spain) had a 24,000 bounty without one Jesuit fight.
#   ship-defeat loops in FUN_0045E700 (0x45F39D, 0x45F578; esi = victim)
#   FUN_00404FF0 (0x404FF8; ebp = victim, ax = amount, ebx = 'hostile act' flag)
code7 = alloc(256)
asm7 = """
favor_ship:
    pushfd
    push eax
    push ecx
    push edx
    mov ecx, 4
fs_l:
    lea edx, [esi+ecx*8]
    mov eax, dword ptr [edx*4+0x85a168]
    cmp eax, 1
    jne fs_neg
    inc word ptr [ecx*2+0x869a78]
    jmp fs_c
fs_neg:
    cmp eax, -1
    jne fs_c
    cmp dword ptr [0x85a158], 0
    je fs_c
    cmp word ptr [ecx*2+0x869a78], -5
    jle fs_c
    dec word ptr [ecx*2+0x869a78]
fs_c:
    inc ecx
    cmp ecx, 8
    jb fs_l
    pop edx
    pop ecx
    pop eax
    popfd
    lea edi, [esi*4+0x85a168]
    ret
favor_fn:
    pushfd
    push ecx
    push edx
    push esi
    mov esi, 4
ff_l:
    lea edx, [ebp+esi*8]
    mov ecx, dword ptr [edx*4+0x85a168]
    cmp ecx, 1
    jne ff_neg
    add word ptr [esi*2+0x869a78], ax
    jmp ff_c
ff_neg:
    cmp ecx, -1
    jne ff_c
    test ebx, ebx
    je ff_c
    cmp dword ptr [0x85a158], 0
    je ff_c
    mov dx, word ptr [esi*2+0x869a78]
    cmp dx, -5
    jle ff_c
    sub dx, ax
    cmp dx, -5
    jge ff_st
    mov dx, -5
ff_st:
    mov word ptr [esi*2+0x869a78], dx
ff_c:
    inc esi
    cmp esi, 8
    jb ff_l
    pop esi
    pop edx
    pop ecx
    popfd
    mov esi, dword ptr [0x85a100]
    ret
"""
c7 = bytes(ks.asm(asm7, code7)[0]); wr(code7, c7)
def lab7(n): return code7 + len(bytes(ks.asm(asm7.split(n + ':')[0], code7)[0] or b''))
for site in (0x45F39D, 0x45F578):
    put(site, '8d3cb568a18500', bytes([0xE8]) + struct.pack('<i', lab7('favor_ship') - (site + 5)) + bytes([0x90]) * 2)
put(0x404FF8, '8b3500a18500', bytes([0xE8]) + struct.pack('<i', lab7('favor_fn') - (0x404FF8 + 5)) + bytes([0x90]))
T['favor'] = code7

# governor installation after conquering a town (FUN_00405??? at 0x405A04): vanilla menu offers the
# 4 Europeans and accepts index < 4. New menu lists all 8 owners in id order (index == nation),
# bound -> 7. Type: Pirate/Indian/Jesuit become haven/village/mission (type = owner, vanilla style);
# Venice keeps the town's European type (or settlement type 7).
MENU_OPTS = ['Yes, a Spanish Viceroy.', 'Yes, an English Lord.', 'Yes, a French Nobleman.', 'Yes, a Dutch Burgher.', 'Yes, a Pirate Captain.', 'Yes, an Indian Chief.', 'Yes, a Jesuit Abbot.', 'Yes, a Venetian Patrician.', 'No thanks.']
menu = ''.join(' %s' % o + chr(10) for o in MENU_OPTS).encode('latin1') + bytes([0])
smenu = alloc(len(menu), 4); wr(smenu, menu)
put(0x405A04, '68' + struct.pack('<I', 0x6FB398).hex(), bytes([0x68]) + struct.pack('<I', smenu))
put(0x405A61, '83f8037f6a', bytes.fromhex('83f8077f6a'))
code8 = alloc(48)
asm8 = """
    push eax
    cmp eax, 7
    jne gt_store
    mov eax, dword ptr [edi+0x860b80]
    cmp eax, 7
    je gt_store
    cmp eax, 4
    jb gt_store
    xor eax, eax
gt_store:
    mov dword ptr [edi+0x860b80], eax
    pop eax
    ret
"""
c8 = bytes(ks.asm(asm8, code8)[0]); wr(code8, c8)
put(0x405A7A, '898780 0b8600'.replace(' ', ''), bytes([0xE8]) + struct.pack('<i', code8 - (0x405A7A + 5)) + bytes([0x90]))
T['gov_install'] = code8

# status screen ("Personal Status"): vanilla lists ranks for the 4 Europeans in 58px rows
# (title / icon / reward text under each other). All 8 owners now: rows of 33px from y0+74,
# reward text ("Letter of Marque", bounty, "No Rank") moved right of the icons on the icon line,
# rank-2+ badges on the icon line, bounty skulls capped at 6. Badge hover/click ids keep the vanilla
# formula 199 - 10*nation - rank (now 120..199); hover name drawn right of the badges; a ranked row's bounty text
# sits one rank-name width (76px) further right so the hover name never covers it (2026-11-24h).
ST_Y0, ST_STEP = 0x4A, 33
put(0x44074F, '8d4c0205', bytes([0x6A, ST_STEP, 0x59, 0x90]))         # row step: push 33 / pop ecx
put(0x440758, '83c566', bytes([0x83, 0xC5, ST_Y0]))                   # first row y = y0 + 74
put(0x44090A, '81fb8e9a8600', bytes.fromhex('81fb969a8600'))           # 8 nations
put(0x440817, '83f80e7e05b80e000000', bytes.fromhex('83f8067e05b806000000'))   # skulls <= 6
put(0x440F2C, '83c50c', bytes.fromhex('83c500'))                       # badges on the icon line
code9 = alloc(384)
asm9 = """
    movzx eax, byte ptr [ebx]
    cmp eax, 1
    jae st_fixed
    movsx ecx, word ptr [ebx-0x10]
    test ecx, ecx
    jge st_fixed
    mov eax, 3
    sub eax, ecx
    cdq
    and edx, 3
    add eax, edx
    sar eax, 2
    cmp eax, 6
    jle st_n
    mov eax, 6
st_n:
    imul eax, eax, 12
    add eax, 42
    jmp st_draw
st_fixed:
    mov eax, 56
st_draw:
    push 0
    push -1
    push 1
    push -1
    push 0x33
    lea edx, [ebp+6]
    push edx
    push eax
    push 0x869b48
    xor eax, eax
    call 0x4b06c0
    jmp 0x4408f9
st_bounty:
    movzx eax, byte ptr [ebx]
    cmp eax, 9
    jbe st_b1
    mov eax, 9
st_b1:
    dec eax
    imul eax, eax, 23
    add eax, 33+76
    push 0
    push -1
    push 1
    push -1
    push 0x33
    lea edx, [ebp+6]
    push edx
    push eax
    push 0x869b48
    xor eax, eax
    call 0x4b06c0
    add esp, 0x28
    jmp 0x440ee7
st_hover:
    mov ecx, edx
    imul ebx, eax, 33
    add ebx, dword ptr [0x7261ec]
    add ebx, 0x50
    movzx edi, byte ptr [eax*2+0x869a88]
    cmp edi, 9
    jbe st_h1
    mov edi, 9
st_h1:
    dec edi
    imul edi, edi, 23
    add edi, 33
    push ecx
    push 0x6ff990
    mov esi, 0x8e9f58
    call 0x4f6090
    push 0
    push -1
    push 1
    push 0xffffcc00
    push 0x33
    push ebx
    push edi
    push 0x869b48
    xor eax, eax
    call 0x4b06c0
    jmp 0x441c1e
"""
c9 = bytes(ks.asm(asm9, code9)[0]); wr(code9, c9)
def lab9(n): return code9 + len(bytes(ks.asm(asm9.split(n + ':')[0], code9)[0] or b''))
def jmp5(site, to, n): return bytes([0xE9]) + struct.pack('<i', to - (site + 5)) + bytes([0x90]) * (n - 5)
put(0x4408D6, rd(0x4408D6, 0x23), jmp5(0x4408D6, code9, 0x23))
put(0x440EC3, rd(0x440EC3, 0x24), jmp5(0x440EC3, lab9('st_bounty'), 0x24))
put(0x441B71, '81fd9f000000', bytes.fromhex('81fd77000000'))           # hover ids 120..199
put(0x441B98, rd(0x441B98, 0x86), jmp5(0x441B98, lab9('st_hover'), 0x86))
put(0x442235, '81fe9f020000', bytes.fromhex('81fe77020000'))           # click ids 0x278..0x2c7
nat = bytes(ks.asm('mov eax, 0xc7; sub eax, esi; cdq; push 10; pop ecx; idiv ecx; mov ebx, eax; jmp 0x442280', 0x442257)[0])
put(0x442257, rd(0x442257, 0x29), nat + bytes([0x90]) * (0x29 - len(nat)))
T['status_ranks'] = code9

# diplomacy: vanilla random war/peace events (FUN_00460480 tail at 0x460DC3) pair two of the 4
# Europeans; governor ultimatum/peace missions (0x40F9A4) target a European; several "pick a nation
# the owner is at war with" loops spin forever if the owner has no war. Now: Venice, Indians and
# Jesuits join the random events (Venice weighted like a European, pick = rand%12), war counts cover
# 0-3,5-7 (not Pirates); the Jesuits only declare war on the Indians (first-picked nation = declarer,
# low nibble of the event code), others may declare war on the Jesuits.
# Governor missions may target Spain..Holland, Indians, Jesuits or Venice.
# Enemy loops bounded (vanilla schedule first, then any nation, fallback Pirates).
# Governor war/treaty lists cover all owners (Pirates skipped).
code10 = alloc(512)
asm10 = """
dip:
    call ebp
    cdq
    push 13
    pop ecx
    idiv ecx
    mov eax, edx
    call map12
    mov edi, eax
    call ebp
    cdq
    push 13
    pop ecx
    idiv ecx
    mov eax, edx
    call map12
    mov esi, eax
    cmp edi, esi
    je dip_out
    call ebp
    cdq
    push 3
    pop ecx
    idiv ecx
    test edx, edx
    jne dip_out
    mov eax, edi
    call cntw
    mov ecx, eax
    mov eax, esi
    call cntw
    mov edx, eax
    lea ebx, [esi+edi*8]
    lea ebp, [edi+esi*8]
    mov eax, dword ptr [ebx*4+0x85a168]
    cmp eax, -1
    je dip_cancel
    test eax, eax
    je dip_peace
    cmp eax, 1
    jne dip_out
    cmp ecx, 1
    jle dip_out
    cmp edx, 1
    jle dip_out
    push 0x11
    jmp dip_zero
dip_cancel:
    push 0x13
dip_zero:
    pop eax
    push 0
    push 0
    mov ecx, esi
    shl ecx, 4
    or ecx, edi
    push ecx
    push eax
    call 0x43a970
    add esp, 0x10
    xor eax, eax
    mov dword ptr [ebp*4+0x85a168], eax
    mov dword ptr [ebx*4+0x85a168], eax
    jmp 0x460f25
dip_peace:
    add edx, ecx
    cmp edx, 4
    jge dip_treaty
    cmp edi, 6
    jne dip_war
    cmp esi, 5
    jne dip_out
dip_war:
    push 0
    push 0
    mov ecx, esi
    shl ecx, 4
    or ecx, edi
    push ecx
    push 0x10
    call 0x43a970
    add esp, 0x10
    mov eax, 1
    mov dword ptr [ebp*4+0x85a168], eax
    mov dword ptr [ebx*4+0x85a168], eax
    jmp 0x460f25
dip_treaty:
    push 0
    push 0
    mov ecx, esi
    shl ecx, 4
    or ecx, edi
    push ecx
    push 0x12
    call 0x43a970
    add esp, 0x10
    or eax, -1
    mov dword ptr [ebp*4+0x85a168], eax
    mov dword ptr [ebx*4+0x85a168], eax
dip_out:
    jmp 0x460f25
map12:
    cmp eax, 12
    jne map_0
    mov eax, 4
    ret
map_0:
    cmp eax, 8
    jae map_a
    shr eax, 1
    ret
map_a:
    cmp eax, 10
    jae map_b
    mov eax, 7
    ret
map_b:
    sub eax, 5
    ret
cntw:
    push ebx
    push edx
    mov ebx, eax
    shl ebx, 5
    xor eax, eax
    xor edx, edx
cnt_l:
    cmp edx, 4
    je cnt_s
    cmp dword ptr [ebx+edx*4+0x85a168], 1
    jne cnt_s
    inc eax
cnt_s:
    inc edx
    cmp edx, 8
    jb cnt_l
    pop edx
    pop ebx
    ret
pick:
    call dword ptr [0x6c0304]
    cdq
    and eax, 7
    mov ebp, eax
    ret
enemy4:
    xor eax, eax
    jmp en_go
enemy5:
    mov eax, 9
en_go:
    push ebx
    push esi
    push edi
    push ebp
    mov edi, eax
    mov ebp, dword ptr [esp+20]
    shl ebp, 5
en_l:
    inc edi
    cmp edi, 90
    ja en_fb
    mov esi, 4
    cmp edi, 10
    jb en_r
    mov esi, 5
    cmp edi, 50
    jb en_r
    mov esi, 8
en_r:
    call dword ptr [0x6c0304]
    cdq
    idiv esi
    mov eax, edx
    cmp dword ptr [ebp+eax*4+0x85a168], 1
    jne en_l
    jmp en_x
en_fb:
    mov eax, 4
en_x:
    pop ebp
    pop edi
    pop esi
    pop ebx
    ret
wl_cnt:
    cmp dword ptr [eax], 1
    jne wl_c0
    bts edx, ecx
    inc esi
wl_c0:
    ret
wl_chk:
    cmp dword ptr [edx*4+0x85a168], 1
    ret
"""
L10 = ['dip', 'pick', 'enemy4', 'enemy5', 'wl_cnt', 'wl_chk']       # entry points, read back from a .long tail
c10 = bytes(ks.asm(asm10 + ''.join('.long %s' % n + chr(10) for n in L10), code10)[0])
addrs = dict(zip(L10, struct.unpack('<%dI' % len(L10), c10[-4 * len(L10):])))
c10 = c10[:-4 * len(L10)]; wr(code10, c10)
def lab10(n): return addrs[n]
def call5(site, to, n): return bytes([0xE8]) + struct.pack('<i', to - (site + 5)) + bytes([0x90]) * (n - 5)
def asm_at(src, va): return bytes(ks.asm(src, va)[0])
put(0x460DC3, rd(0x460DC3, 0x2A), jmp5(0x460DC3, lab10('dip'), 0x2A))                # random events
put(0x40F9A4, rd(0x40F9A4, 0x17), call5(0x40F9A4, lab10('pick'), 5) + asm_at('jmp 0x40f9bd', 0x40F9A9) + bytes([0x90]) * 16)
gov_en = asm_at('mov esi, edx; movsx eax, byte ptr [esi+0x860b74]; push eax; call %d; add esp, 4; mov edi, eax; jmp 0x40f9f4' % lab10('enemy5'), 0x40F9CC)
put(0x40F9CC, rd(0x40F9CC, 0x28), gov_en + bytes([0x90]) * (0x28 - len(gov_en)))
newgov = asm_at('mov eax, dword ptr [esp+0x18]; movsx ecx, byte ptr [eax+0x860b74]; push ecx; call %d; add esp, 4; mov edx, eax; jmp 0x40afe2' % lab10('enemy5'), 0x40AFC0)
put(0x40AFC0, rd(0x40AFC0, 0x22), newgov + bytes([0x90]) * (0x22 - len(newgov)))
put(0x44EA50, rd(0x44EA50, 5), jmp5(0x44EA50, lab10('enemy4'), 5))
# governor war list
put(0x40C976, rd(0x40C976, 0xF), call5(0x40C976, lab10('wl_cnt'), 0xF))
put(0x40C989, '83f904', bytes.fromhex('83f908'))
wl = asm_at('call %d; jne 0x40ca61' % lab10('wl_chk'), 0x40C9AA)
put(0x40C9AA, rd(0x40C9AA, 0xE), wl + bytes([0x90]) * (0xE - len(wl)))
put(0x40CA62, '83fb04', bytes.fromhex('83fb08'))
WAR_NAMES = {4: b'the bloodthirsty Pirates', 5: b'the savage Indians', 6: b'the meddling Jesuits', 7: b'the scheming Venetians'}
wtab = alloc(32, 4)
for n in range(8):
    if n < 4: tgt = struct.unpack('<I', rd(0x40FDE8 + 4 * n, 4))[0]
    else:
        sv = alloc(len(WAR_NAMES[n]) + 1, 4); wr(sv, WAR_NAMES[n] + bytes([0]))
        tgt = alloc(16); wr(tgt, asm_at('push %d; jmp 0x40ca4b' % sv, tgt))
    wr(wtab + 4 * n, struct.pack('<I', tgt))
put(0x40CA25, '83fb03', bytes.fromhex('83fb07'))
repoint(0x40CA2A, 0x40FDE8, wtab)
# governor treaty list (Pirates never allied)
put(0x40CAF4, 'b904000000', bytes.fromhex('b908000000'))
put(0x40CBED, '83fb04', bytes.fromhex('83fb08'))
T['diplomacy'] = code10

# settlements: Indian chiefs (owner 5) and Jesuit abbots (owner 6) only had their own offers (war canoe /
# refugees, medicine, amnesty). Their "nothing new" replies (Indian 0x40BD4E 'war canoe under repair',
# Jesuit 0x40B37A 'Back so soon?') now first try a diplomatic mission like a governor's: ultimatum or peace
# offer to the nearest town of a random nation (not Pirates/self; the Jesuits send ultimatums only to the
# Indians, peace offers to anyone they are at war with), carried by the settlement's own ship (War Canoe /
# Jesuit Mail Runner 0x12). Needs no running mission and favor >= 0 with the settlement's nation.
# 2026-12-11 (Pirates64 port review): pirate captains (owner 4) now have their own errand lines (ult4/pea4); they
# used the Indian elders' text before.
# Pirate raid (0x40A8A5) and Indian attack (0x40BB35) target lists: nations 0-3 + Venice minus the
# settlement's owner; with 5 candidates the one whose nearest town is farthest is dropped (4 menu slots).
DIP_TXT = {
    'ult4': b'The Brethren of the Coast have chosen to send an ultimatum to the @NATIONALITY city of @CITYNAME which will surely lead to war with @NATION.',
    'pea4': b'The Brethren of the Coast wish to offer peace to the @NATIONALITY city of @CITYNAME.',
    'ult5': b'The council of elders has chosen to send an ultimatum to the @NATIONALITY city of @CITYNAME which will surely lead to war with @NATION.',
    'pea5': b'The council of elders wishes to offer peace to the @NATIONALITY city of @CITYNAME.',
    'ult6': b'The Father Superior has ordered me to dispatch an ultimatum to the @NATIONALITY city of @CITYNAME which will surely lead to war with @NATION.',
    'pea6': b'The Father Superior has ordered me to dispatch an offer of peace to the @NATIONALITY city of @CITYNAME.',
}
SA = {}
for k, v in DIP_TXT.items():
    SA[k] = alloc(len(v) + 1, 4); wr(SA[k], v + bytes([0]))
gmask = alloc(16, 4); gship = alloc(4, 4); gpend = alloc(4, 4)
code11 = alloc(2048)
asm11 = """
dipm:
    push dword ptr [esp+4]
    call dipm_prep
    add esp, 4
    test eax, eax
    je dw_ret
    push ebx
    mov ebx, dword ptr [esp+8]
    shl ebx, 5
    movsx ebx, byte ptr [ebx+0x860b74]
    push 0
    push 0x30
    call 0x4879f0
    add esp, 8
    cmp byte ptr [0x8c827f], 0
    je dm_m1
    push 0x8c8288
    call 0x489130
    add esp, 4
    mov byte ptr [0x8c827f], 0
dm_m1:
    push -1
    push -1
    push -1
    mov eax, 0xe
    mov dword ptr [0x722734], 0x6f
    cmp ebx, 6
    jne dm_m2
    mov eax, 0x12
    mov dword ptr [0x722734], 0x65
dm_m2:
    call 0x4a2080
    add esp, 12
    call 0x4a21c0
    push 0
    push 0
    push -1
    push 0
    push 0x40ae00
    push -1
    push 0
    push 0x6f5896
    mov eax, dword ptr [0x85a268]
    cdq
    and edx, 0xf
    add eax, edx
    sar eax, 4
    push eax
    mov eax, dword ptr [0x85a26c]
    cdq
    and edx, 0xf
    add eax, edx
    sar eax, 4
    push eax
    call 0x430190
    add esp, 40
    call escort_apply
    pop ebx
    mov eax, 1
dw_ret:
    ret
escort_apply:
    test eax, eax
    jne ea_r
    push ecx
    mov ecx, dword ptr [GSHIP]
    imul ecx, ecx, 0x45c
    or dword ptr [ecx+0x814350], 0x400000
    pop ecx
ea_r:
    ret
dipm_prep:
    push ebx
    push esi
    push edi
    push ebp
    sub esp, 20
    mov ebx, dword ptr [esp+40]
    imul eax, ebx, 0x94
    cmp dword ptr [eax+0x85bf84], 0
    jne dm_no
    mov edi, ebx
    shl edi, 5
    movsx esi, byte ptr [edi+0x860b74]
    mov dword ptr [esp+16], esi
    cmp esi, 4
    jb dm_no
    cmp esi, 6
    ja dm_no
    movsx eax, word ptr [esi*2+0x869a78]
    test eax, eax
    js dm_no
    mov ebp, 24
dm_try:
    dec ebp
    js dm_no
    call dword ptr [0x6c0304]
    and eax, 7
    mov ecx, eax
    cmp ecx, esi
    je dm_try
    cmp esi, 6
    jne dm_cand
    cmp ecx, 5
    je dm_cand
    lea eax, [ecx+esi*8]
    cmp dword ptr [eax*4+0x85a168], 1
    jne dm_try
dm_cand:
    mov dword ptr [esp+4], ecx
    push 0xc0008000
    push 9999
    mov edx, 1
    shl edx, cl
    push edx
    push dword ptr [edi+0x860b6c]
    push dword ptr [edi+0x860b68]
    call 0x45fcb0
    add esp, 20
    cmp eax, -1
    je dm_try
    mov dword ptr [esp], eax
    push esi
    call ENEMY5
    add esp, 4
    xor ecx, ecx
    cmp esi, 4
    jne dm_ty0
    inc ecx
dm_ty0:
    cmp esi, 6
    jne dm_ty
    mov ecx, 0x12
dm_ty:
    push -1
    push eax
    push ecx
    push dword ptr [esp+12]
    push ebx
    call 0x44eb10
    add esp, 20
    test eax, eax
    jle dm_no
    mov dword ptr [esp+8], eax
    imul ecx, ebx, 0x94
    mov dword ptr [ecx+0x85bf84], eax
    shl eax, 5
    mov edx, dword ptr [eax+0x85a97c]
    mov dword ptr [esp+12], edx
    mov ecx, dword ptr [esp+4]
    lea eax, [ecx+esi*8]
    mov ebp, 1
    cmp dword ptr [eax*4+0x85a168], 1
    jne dm_t
    mov ebp, 2
dm_t:
    mov eax, dword ptr [esp+8]
    shl eax, 5
    mov dword ptr [eax+0x85a984], ebp
    mov eax, dword ptr [esp+12]
    call 0x413080
    mov eax, ULT5
    cmp ebp, 1
    je dm_f1
    mov eax, PEA5
dm_f1:
    cmp dword ptr [esp+16], 4
    jne dm_f1b
    mov eax, ULT4
    cmp ebp, 1
    je dm_f2
    mov eax, PEA4
    jmp dm_f2
dm_f1b:
    cmp dword ptr [esp+16], 6
    jne dm_f2
    mov eax, ULT6
    cmp ebp, 1
    je dm_f2
    mov eax, PEA6
dm_f2:
    mov ecx, dword ptr [esp]
    lea ecx, [ecx+ecx*2]
    lea edx, [ecx*4+0x8dbd08]
    mov ecx, dword ptr [esp+4]
    push ecx
    push dword ptr [edx+8]
    push dword ptr [edx+4]
    push dword ptr [edx]
    push ecx
    push eax
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 24
    mov eax, 0x6f6618
    cmp ebp, 1
    je dm_f3
    mov eax, 0x6f66dc
dm_f3:
    mov ecx, dword ptr [esp+12]
    imul ecx, ecx, 0x45c
    movsx ecx, word ptr [ecx+0x8142f8]
    push dword ptr [0x7267d0]
    push dword ptr [0x7267cc]
    push dword ptr [0x7267c8]
    push ecx
    push eax
    mov esi, 0x8e9f58
    call 0x4f60b0
    add esp, 20
    push 0x6f65d0
    mov esi, 0x8e9f58
    call 0x4f60b0
    add esp, 4
    push 0x6f6590
    mov esi, 0x8e9f58
    call 0x4f60b0
    add esp, 4
    mov eax, dword ptr [esp+12]
    mov dword ptr [GSHIP], eax
dm_yes:
    mov eax, 1
    jmp dm_ret
dm_no:
    xor eax, eax
dm_ret:
    add esp, 20
    pop ebp
    pop edi
    pop esi
    pop ebx
    ret
hk_ind:
    push dword ptr [esp+0x34]
    call dipm
    add esp, 4
    test eax, eax
    jne 0x40bdd0
    push 0x6f83e8
    jmp 0x40bd53
hk_pir:
    push dword ptr [esp+0x94]
    call dipm_prep
    add esp, 4
    mov dword ptr [GPEND], eax
    test eax, eax
    jne 0x40a6f8
    push 0x6f8b78
    jmp 0x40a6f0
hk_pir2:
    add esp, 0x28
    cmp dword ptr [GPEND], 0
    je 0x40abaf
    mov dword ptr [GPEND], 0
    call escort_apply
    jmp 0x40abaf
hk_jes:
    push dword ptr [esp+0x2c]
    call dipm
    add esp, 4
    test eax, eax
    jne 0x40b7cf
    push 0x6f86c0
    jmp 0x40b37f
build4:
    pushad
    mov ebx, dword ptr [esp+36]
    movsx esi, byte ptr [ebx+0x860b74]
    sub esp, 40
    xor edi, edi
    xor ebp, ebp
b4_l:
    cmp ebp, 5
    jae b4_done
    mov ecx, ebp
    cmp ecx, 4
    jne b4_n
    mov ecx, 7
b4_n:
    cmp ecx, esi
    je b4_next
    mov edx, 1
    shl edx, cl
    mov dword ptr [esp+edi*8], edx
    push 0xc0008000
    push 9999
    push edx
    push dword ptr [ebx+0x860b6c]
    push dword ptr [ebx+0x860b68]
    call 0x45fcb0
    add esp, 20
    mov edx, 0x7fffffff
    cmp eax, -1
    je b4_d
    shl eax, 5
    mov edx, dword ptr [eax+0x860b68]
    sub edx, dword ptr [ebx+0x860b68]
    mov ecx, edx
    sar ecx, 31
    xor edx, ecx
    sub edx, ecx
    mov eax, dword ptr [eax+0x860b6c]
    sub eax, dword ptr [ebx+0x860b6c]
    mov ecx, eax
    sar ecx, 31
    xor eax, ecx
    sub eax, ecx
    add edx, eax
b4_d:
    mov dword ptr [esp+edi*8+4], edx
    inc edi
b4_next:
    inc ebp
    jmp b4_l
b4_done:
    cmp edi, 5
    jb b4_copy
    xor eax, eax
    xor ecx, ecx
b4_m:
    mov edx, dword ptr [esp+ecx*8+4]
    cmp edx, dword ptr [esp+eax*8+4]
    jle b4_m2
    mov eax, ecx
b4_m2:
    inc ecx
    cmp ecx, 5
    jb b4_m
    mov edx, dword ptr [esp+32]
    mov dword ptr [esp+eax*8], edx
    mov edx, dword ptr [esp+36]
    mov dword ptr [esp+eax*8+4], edx
    mov edi, 4
b4_copy:
    xor ecx, ecx
b4_c:
    xor edx, edx
    cmp ecx, edi
    jae b4_c2
    mov edx, dword ptr [esp+ecx*8]
b4_c2:
    mov dword ptr [ecx*4+GMASK], edx
    inc ecx
    cmp ecx, 4
    jb b4_c
    add esp, 40
    popad
    ret
hk_hav:
    push ebp
    call build4
    add esp, 4
    push 0x6f8b08
    jmp 0x40a85a
hk_can:
    push ebx
    call build4
    add esp, 4
    push 0x6f8388
    jmp 0x40baed
"""
for k, v in (('ENEMY5', lab10('enemy5')), ('ULT4', SA['ult4']), ('PEA4', SA['pea4']), ('ULT5', SA['ult5']), ('PEA5', SA['pea5']), ('ULT6', SA['ult6']),
             ('PEA6', SA['pea6']), ('GMASK', gmask), ('GSHIP', gship), ('GPEND', gpend)):
    asm11 = asm11.replace(k, str(v))
L11 = ['dipm', 'hk_ind', 'hk_jes', 'build4', 'hk_hav', 'hk_can', 'hk_pir', 'hk_pir2']
c11 = bytes(ks.asm(asm11 + ''.join('.long %s' % n + chr(10) for n in L11), code11)[0])
a11 = dict(zip(L11, struct.unpack('<%dI' % len(L11), c11[-4 * len(L11):])))
c11 = c11[:-4 * len(L11)]; wr(code11, c11)
assert len(c11) < 2048
put(0x40BD4E, '68e8836f00', jmp5(0x40BD4E, a11['hk_ind'], 5))
put(0x40B37A, '68c0866f00', jmp5(0x40B37A, a11['hk_jes'], 5))
put(0x40A6EB, '68788b6f00', jmp5(0x40A6EB, a11['hk_pir'], 5))                 # haven 'men set out to sea'
put(0x40A84D, '83c428e95a030000', jmp5(0x40A84D, a11['hk_pir2'], 8))
put(0x40A855, '68088b6f00', jmp5(0x40A855, a11['hk_hav'], 5))
put(0x40BAE8, '6888836f00', jmp5(0x40BAE8, a11['hk_can'], 5))
for site in (0x40A8A5, 0x40BB35):
    put(site, 'ba01000000d3e2', bytes.fromhex('8b148d') + struct.pack('<I', gmask))
T['settlements'] = code11

# large (major, city < 0x2C) Pirate/Indian/Jesuit towns: the leader (pirate captain / chief / abbot) acts like a
# governor: Letter of Marque at favor >= 1, promotions with the vanilla favor formula
# (favor - (rank+1)^2/2 - rank + town attitude >= 0, rank < 9), home city 0x869A98, event 0x24 for the log.
# If something was granted the message is shown through the leader's own 'nothing new' dialog UI and the visit
# ends there; otherwise the usual leader offers (raids, canoe, refugees, diplomatic missions) follow.
LG_TXT = {
    'm4': b'The Brethren of the Coast welcome you. Sail under our colours and plunder the ships of our enemies!',
    'm5': b'The council of elders names you a friend of our people. Strike at the ships of our enemies and you will be honoured!',
    'm6': b'The Society of Jesus grants you its blessing. Protect our missions from the ships of those who would harm them!',
    'p4': b'In recognition of your deeds, the @NATIONALITY captains name you @RANK! ',
    'p5': b'In recognition of your service to the @NATIONALITY people, the council of elders names you @RANK! ',
    'p6': b'In recognition of your service to the @NATIONALITY missions, the Father Superior names you @RANK! ',
}
LA = {}
for k, v in LG_TXT.items():
    LA[k] = alloc(len(v) + 1, 4); wr(LA[k], v + bytes([0]))
ltab = alloc(24, 4)
wr(ltab, struct.pack('<6I', LA['m4'], LA['m5'], LA['m6'], LA['p4'], LA['p5'], LA['p6']))
# 2026-11-24e: an Indian promotion (owner 5) to Baron (rank 6) or higher also brings a lost-city map piece while
# fewer than 4 lost cities are found and the current lost-city map is incomplete (same test as the daughter's
# 'recent visitor' gift); the piece is handed over at the end of the chief visit (section 'chief_lostcity').
lc_pend = alloc(4, 4); wr(lc_pend, struct.pack('<i', -1))
lc_text = alloc(192, 4); wr(lc_text, bytes([10]) + b"'Our elders still speak of the lost city of the @LOSTCITY, where our ancestors once lived. Take these markings, they will guide you there.'" + bytes([10, 0]))
code12 = alloc(640)
asm12 = """
lgov:
    push ebx
    push esi
    push edi
    mov ebx, dword ptr [esp+16]
    cmp ebx, 0x2d
    jae lg_no
    mov eax, ebx
    shl eax, 5
    movsx edi, byte ptr [eax+0x860b74]
    cmp edi, 4
    jb lg_no
    cmp edi, 6
    ja lg_no
    movzx ecx, byte ptr [edi*2+0x869a88]
    movsx eax, word ptr [edi*2+0x869a78]
    test ecx, ecx
    jne lg_promo
    cmp eax, 1
    jl lg_no
    mov byte ptr [edi*2+0x869a88], 1
    push 0
    push 0
    mov eax, edi
    shl eax, 4
    or eax, 1
    push eax
    push 0x24
    call 0x43a970
    add esp, 16
    push dword ptr [edi*4+LTAB-16]
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 4
    jmp lg_yes
lg_promo:
    cmp ecx, 9
    jae lg_no
    lea edx, [ecx+1]
    imul edx, edx
    shr edx, 1
    sub eax, edx
    sub eax, ecx
    imul edx, ebx, 0x94
    movsx edx, word ptr [edx+0x85bf7c]
    add eax, edx
    test eax, eax
    js lg_no
    inc ecx
    mov byte ptr [edi*2+0x869a88], cl
    mov word ptr [edi*2+0x869a98], bx
    imul edx, ebx, 0x94
    inc word ptr [edx+0x85bf7c]
    push ecx
    push 0
    push 0
    mov eax, edi
    shl eax, 4
    or eax, ecx
    push eax
    push 0x24
    call 0x43a970
    add esp, 16
    pop ecx
    push ecx
    push ecx
    push edi
    push dword ptr [edi*4+LTAB-4]
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 12
    pop ecx
    push edi
    push ecx
    push 0x6f777c
    mov esi, 0x8e9f58
    call 0x4f60b0
    add esp, 12
    cmp edi, 5
    jne lg_yes
    cmp byte ptr [edi*2+0x869a88], 6
    jb lg_yes
    movsx eax, word ptr [0x869b1e]
    cmp eax, 4
    jge lg_yes
    test dword ptr [0x85a610], 0xf00
    jne lg_lc
    cmp dword ptr [0x85a500], 0
    jne lg_yes
lg_lc:
    mov dword ptr [LCP], ebx
    push eax
    push LCT
    mov esi, 0x8e9f58
    call 0x4f60b0
    add esp, 8
lg_yes:
    mov eax, 1
    jmp lg_ret
lg_no:
    xor eax, eax
lg_ret:
    pop edi
    pop esi
    pop ebx
    ret
hg_ind:
    mov dword ptr [0x722734], 0x33
    push eax
    push ecx
    push ebx
    call lgov
    add esp, 4
    pop ecx
    test eax, eax
    pop eax
    jne 0x40bd60
    cmp ecx, edi
    jmp 0x40bab7
hg_jes:
    mov byte ptr [0x8c827f], 0
    push eax
    push esi
    call lgov
    add esp, 4
    test eax, eax
    jne hg_jes_ui
    pop eax
    test eax, 0x10000
    jmp 0x40b36d
hg_jes_ui:
    pop eax
    jmp 0x40b38c
hg_pir:
    mov eax, ebp
    shr eax, 5
    push eax
    call lgov
    add esp, 4
    test eax, eax
    jne hg_pir_ui
    test dword ptr [ebp+0x860b70], 0x10000
    jmp 0x40a6e0
hg_pir_ui:
    mov esi, 0x8e9f58
    jmp 0x40a6f8
"""
asm12 = asm12.replace('LTAB', str(ltab))
asm12 = asm12.replace('LCP', str(lc_pend)).replace('LCT', str(lc_text))
L12 = ['lgov', 'hg_ind', 'hg_jes', 'hg_pir']
c12 = bytes(ks.asm(asm12 + ''.join('.long %s' % n + chr(10) for n in L12), code12)[0])
a12 = dict(zip(L12, struct.unpack('<%dI' % len(L12), c12[-4 * len(L12):])))
c12 = c12[:-4 * len(L12)]; wr(code12, c12)
assert len(c12) < 512
# hg_ind keeps eax (= &town quest slot 0x85BF84 + town*0x94, stored at 0x40BAC5); before 2026-11-24p it returned
# lgov's 0 there and ordering the war canoe (0x40BCDF) wrote to address 0 - crash in every Indian town.
put(0x40BAAD, rd(0x40BAAD, 10), jmp5(0x40BAAD, a12['hg_ind'], 10))
put(0x40B366, rd(0x40B366, 7), jmp5(0x40B366, a12['hg_jes'], 7))
put(0x40A6D6, rd(0x40A6D6, 10), jmp5(0x40A6D6, a12['hg_pir'], 10))
T['leader_gov'] = code12

# map: Indian-owned major towns (city < 0x2C) with town type 5 (village, set by the governor-install menu) are
# drawn like a European town (type switch 0x463F81 -> case 0): model slot by owner = nav_ind_lrg, fort, 'ind' flag.
code13 = alloc(48)
c13 = bytes(ks.asm("""
    mov edx, dword ptr [esi+0x860b80]
    cmp edx, 5
    jne m13
    cmp esi, 0x5a0
    jae m13
    xor edx, edx
m13:
    cmp edx, 7
    jmp 0x463f8a
""", code13)[0]); wr(code13, c13)
put(0x463F81, '8b96800b860083fa07', jmp5(0x463F81, code13, 9))
T['ind_port_map'] = code13

# map model slot 5 (0x8609D0..DC, Indians): small/scat/puerto = nav_ind_lrg.nif (Pak9, built by tools/nif_build.py
# from design_indian_port/a4.json), set = native_town.nif. The model-table loader call at 0x46C37A (patch_venice's
# venice_models) is wrapped; load_model is found by its byte pattern in the .text slack.
lm = bytes(d).find(bytes.fromhex('5268c0000000e8'), fo(0x6BFE10), fo(0x6C0000))
assert lm > 0, 'load_model not found'
LOAD_MODEL = lm + 0x400000
vm_call = 0x46C37A
assert rd(vm_call, 1) == bytes([0xE8])
VENICE_MODELS = vm_call + 5 + struct.unpack('<i', rd(vm_call + 1, 4))[0]
s_ind = alloc(16, 4); wr(s_ind, b'nav_ind_lrg.nif' + bytes([0]))
s_nat = alloc(16, 4); wr(s_nat, b'native_town.nif' + bytes([0]))
code14 = alloc(96)
c14 = bytes(ks.asm("""
    call %d
    pushad
    mov edx, %d
    call %d
    mov dword ptr [0x8609d0], eax
    mov dword ptr [0x8609d8], eax
    mov dword ptr [0x8609dc], eax
    mov edx, %d
    call %d
    mov dword ptr [0x8609d4], eax
    popad
    ret
""" % (VENICE_MODELS, s_ind, LOAD_MODEL, s_nat, LOAD_MODEL), code14)[0]); wr(code14, c14)
wr(vm_call + 1, struct.pack('<i', code14 - (vm_call + 5)))
T['ind_models'] = code14

# shipwrights in major (city < 0x2C) Indian/Jesuit towns. Jesuit menu: Talk/Trade with the Abbot/Shipwright,
# remap (0x411925) 1->2, 2->3, k>=3 -> k+2. Indian menu: Talk to the Chief/Tavern/Merchant/Shipwright = the
# governor-menu order (identity) incl. Divide the Plunder (2026-11-24f). The shipwright gate (0x410212, code5) lets owners 5/6 in
# for major towns; shipwright scene letter 0x6F5FFC[5]/[6] = 's' (Spanish shipwright).
MENU_I = b'\nDo you...\n Talk to the Chief\n Visit the Tavern\n Trade with the Merchant\n Consult with the Shipwright\n Divide the Plunder\n' + bytes([0])
MENU_J = b'\nDo you...\n Talk to the Abbot\n Trade with the Abbot\n Consult with the Shipwright\n' + bytes([0])
smi = alloc(len(MENU_I), 4); wr(smi, MENU_I)
smj = alloc(len(MENU_J), 4); wr(smj, MENU_J)
put(0x6F6001, bytes(2), b'ss')
code15 = alloc(224)
asm15 = """
sw_mi:
    cmp ebx, 0x5a0
    jae sw_mi0
    push %d
    jmp 0x4117cf
sw_mi0:
    push 0x6f5bcc
    jmp 0x4117cf
sw_mj:
    cmp ebx, 0x5a0
    jae sw_mj0
    push %d
    jmp 0x4117b8
sw_mj0:
    push 0x6f5c04
    jmp 0x4117b8
sw_map:
    mov eax, dword ptr [ebx+0x860b80]
    cmp eax, 6
    je sw_m1
    cmp eax, 5
    jne 0x411947
sw_m1:
    test esi, esi
    jle 0x411947
    cmp ebx, 0x5a0
    jae sw_van
    cmp eax, 5
    jne sw_jes
    jmp 0x411947
sw_jes:
    cmp esi, 3
    jae sw_big
    inc esi
    jmp 0x411947
sw_big:
    add esi, 2
    jmp 0x411947
sw_van:
    xor ecx, ecx
    cmp esi, 1
    setne cl
    lea ecx, [ecx+ecx+1]
    add esi, ecx
    jmp 0x411947
""" % (smi, smj)
L15 = ['sw_mi', 'sw_mj', 'sw_map']
c15 = bytes(ks.asm(asm15 + ''.join('.long %s' % n + chr(10) for n in L15), code15)[0])
a15 = dict(zip(L15, struct.unpack('<3I', c15[-12:]))); c15 = c15[:-12]; wr(code15, c15)
put(0x4117CA, '68cc5b6f00', jmp5(0x4117CA, a15['sw_mi'], 5))
put(0x4117B3, '68045c6f00', jmp5(0x4117B3, a15['sw_mj'], 5))
put(0x411925, rd(0x411925, 0x22), jmp5(0x411925, a15['sw_map'], 0x22))
T['shipwright_ij'] = code15

# large Indian towns, part 2: tavern (scene table entry 5 = the pirate tavern with pirate staff/shipwright, tavern
# exterior letter 0x6F5FE4[5] = 's'), proper merchant (0x41106E: owner 4/5/6 major towns skip the haven/village barter stock and use
# the town economy), and town flags under their own names (billboard suffix table copy: [5] 'inp' -> flag_inp0-3,
# because the vanilla placeholder flag_ind3 wins over Pak9's copy).
tav = T['tavern']
wr(tav + 20, rd(tav + 16, 4))                 # [5] = pirate tavern
put(0x6F6001, b's', b'p')                     # bartender/barmaid/shipwright letter [5] = 'p' (pirate staff)
put(0x6F5FE9, bytes(1), b's')
code16 = alloc(64)
c16 = bytes(ks.asm("""
    cmp edi, 0x5a0
    jae van16
    cmp eax, 2
    jbe 0x411082
van16:
    test eax, eax
    je 0x41133b
    dec eax
    je 0x4112ad
    dec eax
    je 0x41124d
    jmp 0x411082
""", code16)[0]); wr(code16, c16)
put(0x41106E, rd(0x41106E, 0x14), jmp5(0x41106E, code16, 0x14))
s_inp = alloc(4, 4); wr(s_inp, b'inp' + bytes([0]))
bsfx = alloc(32, 4)
sfx = list(struct.unpack('<8I', rd(0x725694, 32))); sfx[5] = s_inp
wr(bsfx, struct.pack('<8I', *sfx))
repoint(0x46411A, 0x725694, bsfx)
T['ind_town2'] = code16

# Captain's Log 'International Relations' panel (FUN_0043CDE0): vanilla loops pairs of the 4 Europeans into 6 rows
# of 60px (flags from a 16-slot stack array, hover ids 0..5). Replaced: all 8 owners, every pair at war (1) or with a
# treaty (-1), up to 28 cells in 2 columns x 14 rows of 27px at half size; 32 relation flags + war/treaty icons are
# (re)loaded into .pmod globals each time the log opens (0x43CFF9, old ones released); hover ids 0x400+k
# (0x43E182) show '@NATIONALITY and @NATIONALITY / War|Treaty'.
SFX8 = ['spa', 'eng', 'fre', 'dut', 'pir', 'ind', 'mis', 'ven']
VARS = [('treaty', 'left'), ('war', 'left'), ('treaty', 'right'), ('war', 'right')]
names = []
for vr, sd in VARS:
    for sfx in SFX8:
        nm = ('flag_%s_%s_%s.dds' % (vr, sfx, sd)).encode() + bytes([0])
        a = alloc(len(nm), 4); wr(a, nm); names.append(a)
gnames = alloc(4 * 32, 4); wr(gnames, struct.pack('<32I', *names))
gtex = alloc(4 * 34, 4)                       # 32 flags + war icon + treaty icon
gpair = alloc(28 * 3, 4)
gvars = alloc(32, 4)                          # i, j, st, k, bx, by, tex
khalf = alloc(4, 4); wr(khalf, struct.pack('<f', 0.1375))
GI, GJ, GST, GK, GBX, GBY = (gvars + 4 * n for n in range(6))
code17 = alloc(1024)
asm17 = """
loadtex:
    push ebx
    push esi
    push edi
    mov edi, eax
    push 0xc0
    call 0x533c78
    add esp, 4
    test eax, eax
    je lt_out
    mov esi, eax
    mov dword ptr [esi+4], 0
    mov dword ptr [esi], 0x6fd14c
    mov dword ptr [esi+0x1c], 0
    mov dword ptr [esi+0x64], 0
    mov dword ptr [esi+0xbc], 0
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
    push dword ptr [0x8ea008]
    xor ebx, ebx
    mov eax, edi
    mov ecx, esi
    call 0x4bdca0
    mov dword ptr [esi+4], 1
    mov eax, esi
lt_out:
    pop edi
    pop esi
    pop ebx
    ret
relload:
    xor esi, esi
rl_l:
    mov ecx, dword ptr [esi*4+GTEX]
    test ecx, ecx
    je rl_new
    mov dword ptr [esi*4+GTEX], 0
    dec dword ptr [ecx+4]
    jne rl_new
    mov eax, dword ptr [ecx]
    push 1
    call dword ptr [eax]
rl_new:
    cmp esi, 32
    jae rl_icon
    mov eax, dword ptr [esi*4+GNAMES]
    jmp rl_ld
rl_icon:
    mov eax, 0x700008
    cmp esi, 32
    je rl_ld
    mov eax, 0x6ffffc
rl_ld:
    call loadtex
    mov dword ptr [esi*4+GTEX], eax
    inc esi
    cmp esi, 34
    jb rl_l
    ret
hk_load:
    pushad
    call relload
    popad
    push 0xc0
    jmp 0x43cffe
drawtex:
    test eax, eax
    je dt_out
    mov dword ptr [GBX+8], eax
    fild dword ptr [eax+0x38]
    fmul dword ptr [KHALF]
    fiadd dword ptr [GBY]
    call 0x5f0ddc
    push eax
    mov eax, dword ptr [GBX+8]
    fild dword ptr [eax+0x34]
    fmul dword ptr [KHALF]
    fiadd dword ptr [GBX]
    call 0x5f0ddc
    pop edx
    push 0
    push 0x41dc0000
    push edx
    push eax
    push dword ptr [GBX+8]
    call 0x4bba60
dt_out:
    ret
cellxy:
    mov eax, dword ptr [GK]
    xor edx, edx
    mov ecx, 14
    div ecx
    shl eax, 6
    add eax, 8
    imul edx, edx, 27
    add edx, 36
    ret
drawcell:
    call cellxy
    mov dword ptr [GBX], eax
    mov dword ptr [GBY], edx
    mov ecx, dword ptr [GI]
    cmp dword ptr [GST], 1
    jne dc_t1
    add ecx, 8
dc_t1:
    mov eax, dword ptr [ecx*4+GTEX]
    call drawtex
    add dword ptr [GBX], 18
    mov ecx, dword ptr [GJ]
    add ecx, 16
    cmp dword ptr [GST], 1
    jne dc_t2
    add ecx, 8
dc_t2:
    mov eax, dword ptr [ecx*4+GTEX]
    call drawtex
    sub dword ptr [GBX], 18
    cmp dword ptr [GST], 1
    jne dc_tr
    add dword ptr [GBX], 5
    add dword ptr [GBY], 19
    mov eax, dword ptr [GTEX+128]
    call drawtex
    jmp dc_hit
dc_tr:
    add dword ptr [GBX], 19
    add dword ptr [GBY], 14
    mov eax, dword ptr [GTEX+132]
    call drawtex
dc_hit:
    call cellxy
    movsx ecx, word ptr [0x86c330]
    cmp ecx, 190
    jae dc_out
    lea ebx, [edx+6]
    mov word ptr [ecx*2+0x86be80], bx
    add ebx, 25
    mov word ptr [ecx*2+0x86bb60], bx
    mov word ptr [ecx*2+0x86c010], ax
    add eax, 57
    mov word ptr [ecx*2+0x86bcf0], ax
    mov eax, dword ptr [GK]
    add eax, 0x400
    mov word ptr [ecx*2+0x86c1a0], ax
    inc word ptr [0x86c330]
dc_out:
    ret
relpanel:
    pushad
    cmp dword ptr [GTEX], 0
    jne rp_go
    call relload
rp_go:
    mov dword ptr [GK], 0
    xor esi, esi
rp_i:
    lea edi, [esi+1]
rp_j:
    cmp edi, 8
    jae rp_ni
    lea eax, [edi+esi*8]
    mov eax, dword ptr [eax*4+0x85a168]
    cmp eax, 1
    je rp_have
    cmp eax, -1
    jne rp_nj
rp_have:
    mov ecx, dword ptr [GK]
    cmp ecx, 28
    jae rp_done
    lea ecx, [ecx+ecx*2]
    mov edx, esi
    mov byte ptr [ecx+GPAIR], dl
    mov edx, edi
    mov byte ptr [ecx+GPAIR+1], dl
    mov byte ptr [ecx+GPAIR+2], al
    mov dword ptr [GI], esi
    mov dword ptr [GJ], edi
    mov dword ptr [GST], eax
    call drawcell
    inc dword ptr [GK]
rp_nj:
    inc edi
    jmp rp_j
rp_ni:
    inc esi
    cmp esi, 7
    jb rp_i
rp_done:
    popad
    jmp 0x43e0c6
hk_hover:
    cmp edi, 0x400
    jge hv_mine
    test edi, edi
    jl 0x43e298
    jmp 0x43e18a
hv_mine:
    lea eax, [edi-0x400]
    cmp eax, 28
    jae 0x43e3c2
    mov dword ptr [GK], eax
    lea ebx, [eax+eax*2]
    movsx edx, byte ptr [ebx+GPAIR+1]
    movsx eax, byte ptr [ebx+GPAIR]
    push edx
    push eax
    push 0x6fff50
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 12
    push 0x6fff44
    cmp byte ptr [ebx+GPAIR+2], 1
    jne hv_t
    mov dword ptr [esp], 0x6fff4c
hv_t:
    mov esi, 0x8e9f58
    call 0x4f60b0
    add esp, 4
    push 0
    push 0x18
    call 0x4879f0
    add esp, 8
    call cellxy
    add edx, 22
    mov dword ptr [GBX], eax
    mov dword ptr [GBY], edx
    push 0
    push -1
    push 1
    push 0xff000000
    push 0x3c
    lea ecx, [edx+1]
    push ecx
    lea ecx, [eax+3]
    push ecx
    push 0x869b48
    xor eax, eax
    call 0x4b06c0
    add esp, 32
    push 0
    push -1
    push 1
    push -1
    push 0x3c
    push dword ptr [GBY]
    mov ecx, dword ptr [GBX]
    add ecx, 2
    push ecx
    push 0x869b48
    xor eax, eax
    call 0x4b06c0
    add esp, 32
    jmp 0x43e3c2
"""
for k, v in (('GTEX', gtex), ('GNAMES', gnames), ('GPAIR', gpair), ('KHALF', khalf), ('GBX', GBX), ('GBY', GBY),
             ('GI', GI), ('GJ', GJ), ('GST', GST), ('GK', GK)):
    asm17 = asm17.replace(k, str(v))
L17 = ['relpanel', 'hk_load', 'hk_hover']
c17 = bytes(ks.asm(asm17 + ''.join('.long %s' % n + chr(10) for n in L17), code17)[0])
a17 = dict(zip(L17, struct.unpack('<3I', c17[-12:]))); c17 = c17[:-12]; wr(code17, c17)
put(0x43DD57, rd(0x43DD57, 9), jmp5(0x43DD57, a17['relpanel'], 9))
put(0x43CFF9, '68c0000000', jmp5(0x43CFF9, a17['hk_load'], 5))
put(0x43E182, rd(0x43E182, 8), jmp5(0x43E182, a17['hk_hover'], 8))
T['relations'] = code17

# New-game minor settlements (FUN_0046C8D0 placement loop, slot var [esp+0x1c], x [esp+0x20], y ebx/[esp+0x2c],
# nearest town [esp+0x14], valid [esp+0x10]):
# * Bermuda: the first slot (0x2F) skips the random search and is placed on Bermuda's nav cell (389, 282) - the
#   island is only 7 low coast cells, never valid for the random rule (land > 4, y < 246) - then forced to type 7
#   (European settlement, owner by the vanilla rule: nearest major town's nation 2/3, else random) at 0x46D59E.
# * Venice in the settlement pool: the random-nation branch (0x46DA74, vanilla rand%3+1 = Eng/Fre/Dut) becomes
#   rand%7: 0..5 -> Eng/Fre/Dut, 6 -> Venice (1 in 7 of that branch).
# * Venetian settlement names: FUN_0046C870 (name group = owner, 20 names each at 0x8DB678) reads past the 7 vanilla
#   groups for owner 7, so group 7 gets its own 20-name table + used-mask.
# * Notorious pirates (ship flag 0x4000): defeating one is never a hostile act (FUN_00404FF0 with ebx = 0), so no
#   favor loss with the Pirates or their allies (0x45EE47 generic defeat, 0x45F2C4 notorious-pirate bonus call).
BERMUDA = (389, 282)
VEN_NAMES = ['Nuova Venezia', 'San Marco', 'Murano', 'Burano', 'Torcello', 'Chioggia', 'Lido', 'Rialto',
             'Dorsoduro', 'Giudecca', 'Mestre', 'Nuova Treviso', 'Nuova Padova', 'Vicenza', 'Nuova Verona',
             'Zara', 'Spalato', 'Corfu', 'Candia', 'Ragusa']
vtab = alloc(12 * 20, 4)
for k, nm in enumerate(VEN_NAMES):
    b = nm.encode('latin1')
    s = alloc(8 + len(b) + 1, 4); wr(s, struct.pack('<II', len(b), len(b)) + b + bytes([0]))   # cap, len, chars
    wr(vtab + 12 * k, struct.pack('<III', 0, 0, s + 8))
vmask = alloc(4, 4); gberm = alloc(4, 4); gven = alloc(4, 4)
code18 = alloc(400)
asm18 = """
bm_slot:
    mov dword ptr [esp+0x18], 0
    cmp dword ptr [esp+0x1c], 0x2f
    jne 0x46cf38
    mov dword ptr [GBERM], 1
    mov dword ptr [esp+0x20], BX
    mov ebx, BY
    mov dword ptr [esp+0x2c], ebx
    mov dword ptr [esp+0x10], 1
    jmp 0x46d042
bm_type:
    cmp dword ptr [esp+0x1c], 0x2f
    jne bt_go
    cmp dword ptr [GBERM], 1
    jne bt_go
    mov dword ptr [GBERM], 2
    mov byte ptr [ebp+0x860b74], 7
bt_go:
    mov esi, dword ptr [esp+0x1c]
    movsx eax, byte ptr [ebp+0x860b74]
    jmp 0x46d5a9
ven_pick:
    call dword ptr [0x6c0304]
    cdq
    push 7
    pop ecx
    idiv ecx
    cmp edx, 6
    je vp_v
    shr edx, 1
    inc edx
    jmp 0x46da84
vp_v:
    mov edx, 7
    jmp 0x46da84
names:
    cmp edi, 7
    je nm_v
    push ebx
    mov ebx, dword ptr [edi*4+0x8ca938]
    jmp 0x46c878
nm_v:
    push ebx
    push esi
    mov ebx, dword ptr [VMASK]
    cmp ebx, 0xfffff
    jae nm_r
nm_l:
    mov eax, 1
    shl eax, cl
    test ebx, eax
    je nm_set
    lea eax, [ecx+1]
    cdq
    mov ecx, 20
    idiv ecx
    mov ecx, edx
    jmp nm_l
nm_set:
    or ebx, eax
    mov dword ptr [VMASK], ebx
nm_r:
    lea eax, [ecx+ecx*2]
    lea eax, [eax*4+VTAB]
    pop esi
    pop ebx
    ret
st_init:
    mov dword ptr [GBERM], 0
    mov dword ptr [GVEN], 0
    mov dword ptr [VMASK], 0
    mov dword ptr [esp+0x1c], 0x2f
    jmp 0x46cf30
ven_min:
    cmp dl, 7
    je vm_cnt
    cmp dword ptr [GVEN], 3
    jae vm_done
    mov dl, 7
vm_cnt:
    inc dword ptr [GVEN]
vm_done:
    mov word ptr [esi], 0x32
    jmp 0x46da89
noto1:
    test dword ptr [esi+0x814350], 0x4000
    je 0x404ff0
    push ebx
    xor ebx, ebx
    push dword ptr [esp+8]
    call 0x404ff0
    add esp, 4
    pop ebx
    ret
noto2:
    push ebx
    xor ebx, ebx
    push dword ptr [esp+8]
    call 0x404ff0
    add esp, 4
    pop ebx
    ret
"""
for k, v in (('GBERM', gberm), ('GVEN', gven), ('VMASK', vmask), ('VTAB', vtab), ('BX', BERMUDA[0]), ('BY', BERMUDA[1])):
    asm18 = asm18.replace(k, str(v))
L18 = ['bm_slot', 'bm_type', 'ven_pick', 'names', 'noto1', 'noto2', 'st_init', 'ven_min']
c18 = bytes(ks.asm(asm18 + ''.join('.long %s' % n + chr(10) for n in L18), code18)[0])
a18 = dict(zip(L18, struct.unpack('<%dI' % len(L18), c18[-4 * len(L18):]))); c18 = c18[:-4 * len(L18)]; wr(code18, c18)
# (bm_slot/bm_type: the Bermuda settlement is no longer forced; Bermuda is the major town in slot 44, see below)
put(0x46DA74, rd(0x46DA74, 16), jmp5(0x46DA74, a18['ven_pick'], 16))
put(0x46C870, rd(0x46C870, 8), jmp5(0x46C870, a18['names'], 8))
def call5(site, to): return bytes([0xE8]) + struct.pack('<i', to - (site + 5))
put(0x45EE47, rd(0x45EE47, 5), call5(0x45EE47, a18['noto1']))
put(0x45F2C4, rd(0x45F2C4, 5), call5(0x45F2C4, a18['noto2']))
# Minimum 3 Venetian settlements per new game: the first 3 type-7 settlements (random coast cells, so
# random places) become Venetian unless enough already rolled Venice; counters reset at the placement-loop start.
put(0x46CF20, rd(0x46CF20, 10), jmp5(0x46CF20, a18['st_init'], 10))
put(0x46DA84, rd(0x46DA84, 5), jmp5(0x46DA84, a18['ven_min'], 5))
T['settle2'] = code18

# ---- Bermuda = major Pirate town in slot 44 ('Florida Chan.', vanilla: unreachable Spanish dummy in the Pacific) ----
# The Montalban hideout land battle used town 44 as its stage (garrison byte + land battle city 0x2C); it moves to
# slot 46 (second 'Europe', only the treasure-fleet spawn point). New-game town data comes from the static template
# 0x7242D0 (128 x 0x20, copied by FUN_0046C8D0); slot 44 there becomes Bermuda. The 'major town' bound 0x2C is raised
# to 0x2D at every reviewed site (list in FINDINGS 14b); unrolled 4-step loops, UI tables, per-city jump tables,
# random major picks (% 0x2C) and the settlement-owner rule (0x46DA53) are left as they are.
BERM_CELL = (389, 282)
BERM_VIS_Y = 281600                               # model drawn ~1/3 cell south of the cell (cityloc is visual)
BERM_ANGLE = 0x70000000                           # dir 4 = south (dir 0 = +y = north)
TPL = 0x7242D0 + 44 * 0x20
tpl = bytearray(rd(TPL, 0x20))
struct.pack_into('<ii', tpl, 0, *BERM_CELL)
struct.pack_into('<I', tpl, 8, 0)                  # flags
tpl[0xC] = 4; tpl[0xD] = 30; tpl[0xE] = 20; tpl[0xF] = 0   # owner Pirates, 6000 people, 400 soldiers
struct.pack_into('<i', tpl, 0x10, 20)
struct.pack_into('<i', tpl, 0x14, 120)            # wealth (<=199)
struct.pack_into('<i', tpl, 0x18, 4)              # type 4 (haven)
struct.pack_into('<I', tpl, 0x1C, 0x11111111)     # exists in every era
wr(TPL, bytes(tpl))
# hideout battle -> slot 46
put(0x45DE7C, 'a2f6108600', bytes.fromhex('a2') + struct.pack('<I', 0x861136))
put(0x45DEBC, 'b82c000000', bytes.fromhex('b82e000000'))
put(0x433D85, '83ff2c', bytes.fromhex('83ff2e'))
def bump(va, old, new):
    import capstone
    i = next(capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32).disasm(rd(va, 16), va))
    b = bytearray(i.bytes)
    ob = struct.pack('<I', old) if old > 0x7f else bytes([old]); nb = struct.pack('<I', new) if old > 0x7f else bytes([new])
    k = bytes(b).rfind(ob); assert k > 0, 'no %x at %x: %s' % (old, va, i.bytes.hex())
    b[k:k + len(ob)] = nb; wr(va, bytes(b))
for va in (0x410D46, 0x411221, 0x411EA0, 0x413A54, 0x413AA8, 0x413AD8, 0x413B08, 0x413F75,
           0x44E61D, 0x464B54, 0x464C2B, 0x464FFF, 0x46511B, 0x46B9CA):
    bump(va, 0x2C, 0x2D)
for va, old, st in ((0x4011C6, 0x85D8EC, 0x94), (0x40439D, 0x85D8F4, 0x94), (0x406408, 0x8610F0, 0x20),
                    (0x40AED4, 0x8610F0, 0x20), (0x40CD45, 0x8610E8, 0x20), (0x414F66, 0x8610F0, 0x20),
                    (0x428A9F, 0x8610F5, 0x20), (0x428D3F, 0x85D90C, 0x94), (0x44E974, 0x85D8F4, 0x94),
                    (0x45725A, 0x8610F0, 0x20), (0x460D3F, 0x8610F0, 0x20), (0x46CDF0, 0x8610E8, 0x20),
                    (0x46CE09, 0x8610E8, 0x20), (0x46CE87, 0x8610E8, 0x20), (0x46CEF6, 0x8610E8, 0x20),
                    (0x447228, 0x85B430, 0x10), (0x4ED4F3, 0x8610E8, 0x20)):
    bump(va, old, old + st)
put(0x45FCC8, '83c32c', bytes.fromhex('83c32d'))                  # nearest-major search count
# Bermuda's name: 'Florida Chan.' is edited in place right after the new-game name load (call 0x402950 @0x404366)
code19 = alloc(96)
c19 = bytes(ks.asm("""
    call 0x402950
    pushad
    mov edi, dword ptr [0x8dbf20]
    test edi, edi
    je bn_out
    cmp dword ptr [edi-8], 7
    jl bn_out
    mov dword ptr [edi], 0x6d726542
    mov dword ptr [edi+4], 0x00616475
    mov dword ptr [edi-4], 7
bn_out:
    popad
    ret
""", code19)[0]); wr(code19, c19)
put(0x404366, rd(0x404366, 5), call5(0x404366, code19))
# Bermuda's cityloc entry (0x85B170 + 44*16; the sailing-map model/label position, saved with the game; vanilla 0)
# is written right after the new-game cityloc load (call 0x402880 @0x46CCE0); its angle is then computed by the
# new-game init like every entry >= 44.
code21 = alloc(48)
c21 = bytes(ks.asm('''
    call 0x402880
    mov dword ptr [0x85b430], %d
    mov dword ptr [0x85b434], %d
    ret
''' % (BERM_CELL[0] * 1000 + 500, BERM_VIS_Y), code21)[0]); wr(code21, c21)
put(0x46CCE0, rd(0x46CCE0, 5), call5(0x46CCE0, code21))
# ships launched by Pirate-owned major towns: Brigantine (vanilla: no case -> War Canoe)
o = 0x413A47; assert rd(o, 2) == b'\x0f\x87'
prev = o + 6 + struct.unpack('<i', rd(o + 2, 4))[0]
code20 = alloc(32)
c20 = bytes(ks.asm("""
    cmp eax, 4
    jne %d
    mov eax, 2
    jmp 0x413b36
""" % prev, code20)[0]); wr(code20, c20)
wr(o, b'\x0f\x87' + struct.pack('<i', code20 - (o + 6)))
T['bermuda'] = code19

# ---- Ship type 27 = Carrack, hull class 9 (FINDINGS 16) ----
# * Stats table 0x723B08 (27 x 0x44) -> .pmod (28 rows); every disp/imm inside its first row is re-pointed by a .text
#   operand scan. Speed polar 0x724238 (9 x 16) -> .pmod (10 rows; refs 0x477482/0x47749E).
# * type % 9 / type / 9 sites get helpers: 'mov reg,9 / idiv reg' -> call; type 27 yields class C (9 = own actor and
#   speed row, 8 = treasure galleon for what it shares: battle overlay, froth, per-class float/icon tables, class
#   switches; 27 = its own stats row for handling) and grade 1. Grade-only sites (magic 0x38E38E39) -> grade 1.
# * Main actor: the 46-object model array (static ctor 0x6BA320) has an unused constructed slot 9 (0x8CC0D8);
#   carrack.kfm + carrack-lowend.kfm are loaded into it after the treasure galleon (hook 0x429B0D).
import capstone
CARRACK = 27
CROW = [6, 4, 0, 140, 32, 125, 0x80, 450, 1493, 1818, 0, 29, 678, 100, 100, 100, 100]
OLD_ST, OLD_POL = 0x723B08, 0x724238
newst = alloc(28 * 0x44, 4); wr(newst, rd(OLD_ST, 27 * 0x44) + struct.pack('<17i', *CROW))
POLAR9 = [-1, -1, 2, 4, 6, 7, 8, 8, 8, 8, 8, 7, 6, 4, 2, -1]        # top 8, forward speed from 45 deg off the wind
newpol = alloc(10 * 16, 4); wr(newpol, rd(OLD_POL, 9 * 16) + struct.pack('<16b', *POLAR9))
_md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); _md.skipdata = True
_n = 0
for ins in _md.disasm(rd(0x401000, 0x2BEC8A), 0x401000):
    b = bytearray(ins.bytes); ch = False
    for k in range(len(b) - 3):
        v = struct.unpack_from('<I', b, k)[0]
        if OLD_ST <= v < OLD_ST + 0x44:
            struct.pack_into('<I', b, k, v - OLD_ST + newst); ch = True
        elif v in (OLD_POL, OLD_POL + 1):
            struct.pack_into('<I', b, k, v - OLD_POL + newpol); ch = True
    if ch: wr(ins.address, bytes(b)); _n += 1
print('carrack: %d table refs re-pointed' % _n, file=sys.stderr)
code28 = alloc(1536)
REGS = {'ecx': 'b909000000f7f9', 'edi': 'bf09000000f7ff', 'esi': 'be09000000f7fe', 'ebx': 'bb09000000f7fb'}
helpers = []; asm28_parts = []
def H(reg, inv, outv):
    n = 'cls_%s_%d_%d' % (reg, inv, outv)
    if n not in helpers:
        helpers.append(n)
        asm28_parts.append(n + ':\n    cmp eax, %d\n    jne %s_n\n    mov edx, %d\n    mov eax, 1\n    mov %s, 9\n    ret\n'
                           '%s_n:\n    mov %s, 9\n    cdq\n    idiv %s\n    ret\n' % (inv, n, outv, reg, n, reg, reg))
    return n
def G(reg):
    n = 'grd_%s' % reg
    if n not in helpers:
        helpers.append(n)
        asm28_parts.append(n + ':\n    mov eax, 0x38e38e39\n    imul %s\n    cmp %s, %d\n    jne %s_r\n    mov edx, 2\n'
                           '%s_r:\n    ret\n' % (reg, reg, CARRACK, n, n))
    return n
SITES = [('C9', 'ecx', 0x44A90F), ('C9', 'ecx', 0x4504C1), ('C9', 'ecx', 0x461927), ('C9', 'ecx', 0x467893),
         ('C9', 'edi', 0x477472), ('C9', 'ecx', 0x47A903), ('C9', 'ecx', 0x4DDA2A), ('C9', 'ecx', 0x42F882),
         ('K9', 'ecx', 0x45B78A),
         ('C9', 'ecx', 0x408795), ('C8', 'ecx', 0x41492D), ('C8', 'ecx', 0x43F210), ('C8', 'edi', 0x44EF26),
         ('C8', 'ecx', 0x450501), ('C8', 'ecx', 0x45A86B), ('C8', 'ecx', 0x45A8BD), ('C8', 'ecx', 0x461AC9),
         ('C8', 'ecx', 0x4679DE), ('C8', 'ecx', 0x4766D5), ('C8', 'ecx', 0x47671F), ('C8', 'ecx', 0x478694),
         ('C8', 'ecx', 0x47A949), ('C8', 'ecx', 0x47A9F9), ('C8', 'ecx', 0x47C341), ('C8', 'ecx', 0x47E09D),
         ('C8', 'ecx', 0x4D8BC3), ('C8', 'ebx', 0x4E039C), ('C9', 'ecx', 0x45AA11), ('C9', 'ecx', 0x4D620A),
         ('ROW', 'edi', 0x46891C), ('ROW', 'esi', 0x47783B)]
MODE = {'C9': (CARRACK, 9), 'C8': (CARRACK, 8), 'ROW': (CARRACK, CARRACK), 'K9': (9, 9)}
GSITES = [('ecx', 0x45BA5C), ('ecx', 0x45BED5), ('ecx', 0x46197E), ('ecx', 0x46760C), ('ecx', 0x4E0695),
          ('ecx', 0x4D922D), ('esi', 0x450920)]
site_h = [H(reg, *MODE[m]) for m, reg, a in SITES]
gsite_h = [G(reg) for reg, a in GSITES]
s_ck = alloc(16, 4); wr(s_ck, b'carrack.kfm\x00')
s_cl = alloc(24, 4); wr(s_cl, b'carrack-lowend.kfm\x00')
asm28_parts.append('ld_carrack:\n    push dword ptr [esp+8]\n    push dword ptr [esp+8]\n    call 0x4bdd90\n'
                   + '    push 0\n' * 4 + '    push -1\n' + '    push 0\n' * 4 +
                   '    push dword ptr [0x8e9ff8]\n    mov eax, %d\n    mov ecx, 0x8cc0d8\n    call 0x4bdca0\n'
                   '    push %d\n    push 0x8cc0d8\n    call 0x4bdd90\n    ret 8\n' % (s_ck, s_cl))
helpers.append('ld_carrack')
asm28 = ''.join(asm28_parts)
c28 = bytes(ks.asm(asm28 + ''.join('.long %s\n' % n for n in helpers), code28)[0])
a28 = dict(zip(helpers, struct.unpack('<%dI' % len(helpers), c28[-4 * len(helpers):]))); c28 = c28[:-4 * len(helpers)]; wr(code28, c28)
for (m, reg, a), hn in zip(SITES, site_h):
    put(a, REGS[reg], call5(a, a28[hn]) + b'\x90\x90')
for (reg, a), hn in zip(GSITES, gsite_h):
    put(a, 'b8398ee338' + ('f7e9' if reg == 'ecx' else 'f7ee'), call5(a, a28[hn]) + b'\x90\x90')
put(0x429B0D, rd(0x429B0D, 5), call5(0x429B0D, a28['ld_carrack']))
T['carrack'] = code28
# 2026-12-11 (Pirates64 port review): the ship battle's size/grade sites were never patched, so a Carrack fought at
# grade 27/9 = 3 (drawn at 96% instead of 82%, bigger hit splashes) while everywhere else it is grade 1. The type is
# in [ebp+0x8bc468] (or a register loaded from it); each 'mov eax,0x38E38E39 / imul x' now calls a helper that
# yields edx = 2 (grade 1 after the sar) for type 27. The tavern rumour picture (0x408795) now uses class 9.
code28b = alloc(160)
c28b_src = '''
gb_ecx:
    mov eax, 0x38e38e39
    imul ecx
    cmp ecx, 27
    jne gb_r1
    mov edx, 2
gb_r1:
    ret
gb_edi:
    mov eax, 0x38e38e39
    imul edi
    cmp edi, 27
    jne gb_r2
    mov edx, 2
gb_r2:
    ret
gb_edx:
    cmp edx, 27
    je gb_c3
    mov eax, 0x38e38e39
    imul edx
    ret
gb_c3:
    mov eax, 0x38e38e39
    imul edx
    mov edx, 2
    ret
gb_mem:
    mov eax, 0x38e38e39
    imul dword ptr [ebp+0x8bc468]
    cmp dword ptr [ebp+0x8bc468], 27
    jne gb_r4
    mov edx, 2
gb_r4:
    ret
'''
L28b = ['gb_ecx', 'gb_edi', 'gb_edx', 'gb_mem']
c28b = bytes(ks.asm(c28b_src + ''.join('.long %s\n' % n for n in L28b), code28b)[0])
a28b = dict(zip(L28b, struct.unpack('<4I', c28b[-16:]))); c28b = c28b[:-16]; wr(code28b, c28b)
for a in (0x47BD5D, 0x47C585, 0x47C669, 0x47D107, 0x47DF92):
    put(a, 'b8398ee338f7e9', call5(a, a28b['gb_ecx']) + b'\x90\x90')
put(0x47DB3B, 'b8398ee338f7ef', call5(0x47DB3B, a28b['gb_edi']) + b'\x90\x90')
put(0x47BE1E, 'b8398ee338f7ea', call5(0x47BE1E, a28b['gb_edx']) + b'\x90\x90')
for a in (0x47C956, 0x47CA42):
    put(a, 'b8398ee338f7ad68c48b00', call5(a, a28b['gb_mem']) + b'\x90' * 6)
T['carrack_battle'] = code28b

# ---- Venetian ship names (2026-11-23) ----
# FUN_00413080 (@SHIPNAME): ship name = names[3 * nation + role][index], role = stats +8 (0 merchant, 1 warship,
# 2 pirate/sloop), names from shipnames_enu.txt (15 groups x 64 at 0x8D8918, static ctor 0x6BA680, no room for more);
# nation > 4 is clamped to Spain (0x4130D5). Nation 7 now uses its own three groups in .pmod (index picked/stored
# like vanilla in ship +0x2E). 2026-11-24t: nation 5 (Indians) uses groups 3-5 (Mayan/Aztec names).
VEN_SHIPNAMES = [
    # merchant: Venetian devotional / civic names of the period
    ['Santa Maria della Salute', 'San Marco', 'Madonna di Loreto', 'San Nicolo', 'Santo Spirito', 'Buona Speranza',
     'San Zaccaria', 'Santa Giustina', 'San Giorgio', 'Madonna del Rosario', 'Sant\'Antonio di Padova',
     'San Giovanni Battista', 'Santa Lucia', 'Fortuna', 'Abbondanza', 'Pace e Abbondanza', 'Rialto', 'Stella Maris',
     'Santa Caterina', 'San Francesco', 'Santissima Annunziata', 'San Rocco', 'Madonna dei Miracoli', 'San Teodoro',
     'Santa Barbara', 'San Lorenzo', 'Redentore', 'San Moise', 'Santa Elena', 'Leone d\'Oro'],
    # warships: names of 17th-century Venetian ships of the line
    ['Leon Coronato', 'Costanza Guerriera', 'Giove Fulminante', 'Venere Armata', 'Fede Guerriera', 'Valor Coronato',
     'Aquila Valiera', 'Rosa Moceniga', 'Gloria Veneta', 'San Lorenzo Giustinian', 'Madonna della Salute',
     'Sacra Lega', 'Fortuna Guerriera', 'Nettuno', 'Grand\'Alessandro', 'Profeta Elia', 'Corona', 'Sole d\'Oro',
     'Fama Volante', 'Tigre', 'Drago Volante', 'San Vittorio', 'Redentor del Mondo', 'Speranza', 'Vittoria',
     'Iride', 'San Domenico', 'Stella Maris', 'Abbondanza e Ricchezza', 'San Marco'],
    # pirates / light craft
    ['La Saetta', 'Il Falco', 'Il Corsaro', 'La Fusta', 'Il Lupo di Mare', 'La Vipera', 'Il Fulmine', 'La Strega',
     'Il Diavolo Rosso', 'La Furia', 'Il Serpente', 'La Tempesta', 'Lo Squalo', 'Il Leone Nero', 'La Volpe',
     'Il Dragone', 'La Morte Nera', 'Il Bucaniere', 'La Spada', 'Il Pugnale', 'La Fortuna Nera', 'Il Corvo',
     'La Sirena', 'Il Mastino', 'La Lancia', 'Lo Scorpione', 'Il Tridente', 'La Notte', 'Il Gufo', 'La Vendetta',
     'La Volpe bagnata']]
# Indian ships (nation 5, 2026-11-24t): Nahuatl (Aztec) and Yucatec Maya names - deities, rulers, animals, day signs
IND_SHIPNAMES = [
    # trading canoes: nature, flowers, stars, gentle deities
    ['Xochitl', 'Citlalli', 'Ixchel', 'Itzel', 'Chalchiuhtlicue', 'Meztli', 'Ehecatl', 'Cozamalotl', 'Quetzalli',
     'Xochiquetzal', 'Chicomecoatl', 'Itzamna', 'Yaretzi', 'Atl', 'Tonalli', 'Nahui Atl', 'Cacahuatl', 'Ixtab',
     'Yum Kaax', 'Ek Chuah', 'Sac Nicte', 'Nicte Ha', 'Uayeb', 'Kin', 'Ixik', 'Chel', 'Cuetlachtli', 'Ayotl',
     'Tlazolteotl', 'Xilonen'],
    # war canoes / warships: war gods and rulers
    ['Huitzilopochtli', 'Tezcatlipoca', 'Quetzalcoatl', 'Kukulkan', 'Chaac', 'Tlaloc', 'Mixcoatl', 'Tonatiuh',
     'Cuauhtemoc', 'Moctezuma', 'Itzcoatl', 'Axayacatl', 'Ahuitzotl', 'Tizoc', 'Nezahualcoyotl', 'Pakal',
     'Kinich Ahau', 'Hunahpu', 'Xbalanque', 'Balam', 'Ocelotl', 'Cuauhtli', 'Camaxtli', 'Xipe Totec',
     'Mictlantecuhtli', 'Kawiil', 'Tecun Uman', 'Nachi Cocom', 'Cuitlahuac', 'Tlahuicole'],
    # raiders / light craft: animals, weapons, night and storm
    ['Ah Puch', 'Itzpapalotl', 'Coyotl', 'Tecolotl', 'Ozomatli', 'Cipactli', 'Mazatl', 'Cuetzpalin', 'Zotz',
     'Chicchan', 'Cimi', 'Akbal', 'Etznab', 'Cauac', 'Ik', 'Tepeyollotl', 'Xolotl', 'Tzitzimitl', 'Yohualli',
     'Itztli', 'Macuahuitl', 'Tlacochtli', 'Chimalli', 'Mixtli', 'Tecpatl', 'Coatl', 'Ayotochtli', 'Tochtli',
     'Ocelocoatl', 'Camazotz']]
VEN_SHIPNAMES = VEN_SHIPNAMES + IND_SHIPNAMES        # groups 0-2 Venice (nation 7), 3-5 Indians (nation 5)
VN = max(len(g) for g in VEN_SHIPNAMES)              # group stride; per-group counts in VCNT
vship = alloc(len(VEN_SHIPNAMES) * VN * 12, 4)
vcnt = alloc(4 * len(VEN_SHIPNAMES), 4); wr(vcnt, struct.pack('<%dI' % len(VEN_SHIPNAMES), *[len(g) for g in VEN_SHIPNAMES]))
for gi, grp in enumerate(VEN_SHIPNAMES):
    for k, nm in enumerate(grp):
        b = nm.encode('latin1')
        sa = alloc(8 + len(b) + 1, 4); wr(sa, struct.pack('<II', len(b), len(b)) + b + b'\x00')
        wr(vship + (gi * VN + k) * 12, struct.pack('<III', 0, 0, sa + 8))
code30 = alloc(192)
c30 = bytes(ks.asm('''
    movsx eax, word ptr [esi+0x8142fc]
    cmp eax, 7
    je vn_ven
    cmp eax, 5
    je vn_ind
    cmp eax, 4
    jle vn_back
    xor eax, eax
vn_back:
    jmp 0x4130dc
vn_ind:
    push 3
    jmp vn_role
vn_ven:
    push 0
vn_role:
    movsx edx, dx
    imul edx, edx, 0x44
    mov edx, dword ptr [edx+%d]
    cmp edx, 2
    jbe vn_r
    xor edx, edx
vn_r:
    add edx, dword ptr [esp]
    add esp, 4
    push edi
    mov edi, dword ptr [edx*4+%d]
    movsx ecx, word ptr [esi+0x814326]
    cmp ecx, -1
    jne vn_have
    push edx
    call dword ptr [0x6c0304]
    cdq
    idiv edi
    mov ecx, edx
    pop edx
    mov word ptr [esi+0x814326], cx
vn_have:
    and ecx, 0x3f
vn_wrap:
    cmp ecx, edi
    jb vn_ok
    sub ecx, edi
    jmp vn_wrap
vn_ok:
    pop edi
    imul eax, edx, %d
    add eax, ecx
    lea eax, [eax+eax*2]
    lea esi, [eax*4+%d]
    mov ebx, dword ptr [esi+8]
    mov eax, 0x7267d0
    call 0x412f10
    mov edx, dword ptr [esi]
    mov eax, dword ptr [esi+4]
    pop ebx
    mov dword ptr [0x7267c8], edx
    mov dword ptr [0x7267cc], eax
    pop esi
    ret
''' % (newst + 8, vcnt, VN, vship), code30)[0]); wr(code30, c30)
put(0x4130CE, rd(0x4130CE, 14), jmp5(0x4130CE, code30, 14))
T['ven_shipnames'] = code30

# ---- Randomised evil foreigners (2026-11-23) ----
# Villain 0x29 (vanilla: always Baron Raymondo, 'has information' about every missing relative; spawner FUN_0044C280)
# is now one of a pool of evil foreigners: index = (relatives found [0x869B1C] + town 48 x + y) % N - a different
# villain for each relative, stable across save/load (town 48 = first random settlement, saved). A refresh (hooks:
# FUN_0044C280 entry, periodic tick FUN_00460480) copies the entry's strings into a live block read by the patched
# sites and re-assigns @EVILNAME entry 1 (0x8CB184, string at +8) through the game's string assign 0x412F10.
#   duel skin prefix 0x41A5D0/0x41A7DF, scene model 0x44A566, 128px portrait (6 dword reads 0x42F4A5..), intro line
#   0x44C3AC, capture log lines 0x43C7D3/0x43B68C, his ship's nationality (wrapper on call 0x415290 @0x44C305).
# 'Evil Spaniard'/'Evil Spaniard!' labels (all villains) -> 'Evil Foreigner'; his log icon -> the generic one.
# Two id systems: quest id 0x28 = this villain (spawner FUN_0044C280) but his LOOK id is 0x29 (skin s03, kfm switch
# 0x44A4E0, duel switch ebp-0x28, portrait id 0x38); Mendoza is quest 0x29 / look 0x28 (s04). Fix 2026-11-23b: the
# first version re-pointed the s04 (Mendoza) sites; now the s03 sites. Also per-villain ship type (stack arg of
# 0x415290), hideout town of his own nation (0x44C2DF) and the travel line naming his ship type (0x44C415).
EVIL_POOL = [  # name, nationality noun, skin/portrait number (evil_foreigner_s0N / evilForeigner0N), nation, ship type
    ('Baron Raymondo', 'Spaniard', 3, 0, 16, 'war galleon'), ('Count Ortega', 'Spaniard', 1, 0, 16, 'war galleon'),
    ('Lord Blackmoore', 'Englishman', 2, 1, 15, 'large frigate'),
    ('Vicomte de Sabran', 'Frenchman', 6, 2, 20, 'brig of war'),
    ('Admiral van Hoorn', 'Dutchman', 5, 3, 15, 'large frigate'),
    # 2026-11-23d: more invented villains (skins s07-s14 = s01 recolours, build_venice_assets VILLAIN_SKINS);
    # the first five must keep their order (old-formula fallback for villains spawned before 11-23c is % 5)
    ('Don Esteban de Alcazar', 'Spaniard', 7, 0, 25, 'flag galleon'),
    ('Conde de Villafranca', 'Spaniard', 8, 0, 16, 'war galleon'),
    ('Sir Reginald Ashcombe', 'Englishman', 9, 1, 24, 'ship of the line'),
    ('Lord Harrow', 'Englishman', 10, 1, 15, 'large frigate'),
    ('Comte de Montrevel', 'Frenchman', 11, 2, 15, 'large frigate'),
    ('Chevalier de Rocheblanc', 'Frenchman', 12, 2, 20, 'brig of war'),
    ('Heer Pieter Vos', 'Dutchman', 13, 3, 15, 'large frigate'),
    ('Jonkheer van der Meulen', 'Dutchman', 14, 3, 20, 'brig of war')]
EB = 0x200                                           # block size
def _blk(name, noun, sk, nat, sty, stn):
    b = bytearray(EB)
    def put_s(off, size, s):
        e = s.encode('latin1') + b'\x00'; assert len(e) <= size, s; b[off:off + len(e)] = e
    put_s(0x00, 0x20, 'evil_foreigner_s%02d_' % sk)
    put_s(0x20, 0x20, 'evil_foreigner_s%02d.kfm' % sk)
    put_s(0x40, 0x20, 'evilForeigner%02d_128.dds' % sk)
    put_s(0x60, 0xA0, 'The Evil %s: %s, has information which will be of great value to you. ' % (noun, name))
    put_s(0x100, 0x40, 'Captured the evil %s.' % name)
    put_s(0x140, 0x40, 'you captured the evil %s' % name)
    struct.pack_into('<hhi', b, 0x180, nat, 0, sty)
    put_s(0x190, 0x70, "At the moment he is traveling to @CITYNAME on the %s '@SHIPNAME'.\n" % stn)
    return bytes(b)
EN = len(EVIL_POOL)
epool = alloc(EN * EB, 4); wr(epool, b''.join(_blk(*e) for e in EVIL_POOL))
elive = alloc(EB, 4); wr(elive, _blk(*EVIL_POOL[0]))
enames = alloc(4 * EN, 4)
_np = []
for e in EVIL_POOL:
    nb = e[0].encode('latin1'); a = alloc(8 + len(nb) + 1, 4)
    wr(a, struct.pack('<II', len(nb), len(nb)) + nb + bytes([0])); _np.append(a + 8)
wr(enames, struct.pack('<%dI' % EN, *_np))
s_ef = alloc(16, 4); wr(s_ef, b'Evil Foreigner' + bytes([0]))
s_ef2 = alloc(16, 4); wr(s_ef2, b'Evil Foreigner!' + bytes([0]))
ecache = alloc(4, 4); wr(ecache, struct.pack('<i', -1))
# Rotation per map piece (2026-11-23c): a NEW villain is picked by (relatives*4 + map pieces held for the current
# relative + town 48 x + y) % N, so each piece brings a different villain (4 pieces < 5 villains: all four differ).
# Pieces held: relative map exists ([0x85A3B8] > 0, [0x85A4C8] bit 31 clear) and bit 0x100<<i of [0x85A4C8] clear.
# The pick is stored at spawn in his quest entry (0x85A970 + q*0x20, field +8: unused for type 0x28, saved) as idx+1,
# so the living villain keeps his identity (also if a piece is bought meanwhile) across save/load. A living villain
# with +8 = 0 (spawned by the previous build) gets the old formula (relatives + x + y) % N and keeps who he was.
code33 = alloc(448)
asm33 = '''
ev_ref:
    mov ecx, 0x85a990
ev_q:
    cmp dword ptr [ecx], 0x28
    jne ev_qn
    cmp dword ptr [ecx+0x14], 0x28
    jne ev_qn
    mov eax, dword ptr [ecx+8]
    test eax, eax
    jle ev_old
    cmp eax, %(n)d
    jg ev_old
    lea edx, [eax-1]
    jmp ev_have
ev_old:
    movsx eax, word ptr [0x869b1c]
    add eax, dword ptr [%(cx)d]
    add eax, dword ptr [%(cy)d]
    and eax, 0x7fffffff
    xor edx, edx
    mov ecx, 5
    div ecx
    jmp ev_have
ev_qn:
    add ecx, 0x20
    cmp ecx, 0x85b170
    jb ev_q
    movsx eax, word ptr [0x869b1c]
    shl eax, 2
    cmp dword ptr [0x85a3b8], 0
    jle ev_mod
    mov ecx, dword ptr [0x85a4c8]
    test ecx, ecx
    js ev_mod
    shr ecx, 8
    not ecx
    and ecx, 0xf
ev_bit:
    test ecx, ecx
    je ev_mod
    mov edx, ecx
    and edx, 1
    add eax, edx
    shr ecx, 1
    jmp ev_bit
ev_mod:
    add eax, dword ptr [%(cx)d]
    add eax, dword ptr [%(cy)d]
    and eax, 0x7fffffff
    xor edx, edx
    mov ecx, %(n)d
    div ecx
ev_have:
    cmp edx, dword ptr [%(cache)d]
    je ev_done
    mov dword ptr [%(cache)d], edx
    push edx
    imul esi, edx, %(bs)d
    add esi, %(pool)d
    mov edi, %(live)d
    mov ecx, %(bs)d
    rep movsb
    pop edx
    mov ebx, dword ptr [edx*4+%(names)d]
    mov eax, 0x8cb18c
    call 0x412f10
ev_done:
    ret
ev_intro:
    pushad
    call ev_ref
    popad
    cmp word ptr [0x869b1c], 4
    ret
ev_tick:
    pushad
    call ev_ref
    popad
    push ecx
    push ebx
    push ebp
    push esi
    push edi
    jmp 0x460485
ev_home:
    mov al, byte ptr [ecx+0x860b74]
    cmp al, byte ptr [%(live)d+0x180]
    ret
ev_ship:
    push ecx
    push edx
    push dword ptr [%(live)d+0x184]
    call 0x415290
    add esp, 4
    test eax, eax
    js ev_sx
    imul ecx, eax, 0x45c
    mov dx, word ptr [%(live)d+0x180]
    mov word ptr [ecx+0x8142fc], dx
ev_sx:
    pop edx
    pop ecx
    ret
ev_store:
    mov ebp, eax
    push eax
    push ecx
    mov ecx, ebp
    shl ecx, 5
    mov eax, dword ptr [%(cache)d]
    inc eax
    mov dword ptr [ecx+0x85a978], eax
    pop ecx
    pop eax
    push 0x29
    push ebp
    jmp 0x44c31c
''' % dict(cx=0x860B68 + 48 * 0x20, cy=0x860B6C + 48 * 0x20, n=EN, bs=EB, pool=epool, live=elive, names=enames, cache=ecache)
L33 = ['ev_ref', 'ev_intro', 'ev_tick', 'ev_ship', 'ev_home', 'ev_store']
c33 = bytes(ks.asm(asm33 + ''.join('.long %s\n' % n for n in L33), code33)[0])
a33 = dict(zip(L33, struct.unpack('<6I', c33[-24:]))); c33 = c33[:-24]; wr(code33, c33)
put(0x44C317, bytes.fromhex('6a298be855'), jmp5(0x44C317, a33['ev_store'], 5))   # push 0x29; mov ebp,eax; push ebp
put(0x44C280, rd(0x44C280, 8), call5(0x44C280, a33['ev_intro']) + bytes([0x90]) * 3)
put(0x460480, rd(0x460480, 5), jmp5(0x460480, a33['ev_tick'], 5))
put(0x44C305, rd(0x44C305, 5), call5(0x44C305, a33['ev_ship']))
put(0x44C2DF, bytes.fromhex('8a81740b8600' '84c0'), call5(0x44C2DF, a33['ev_home']) + bytes([0x90]) * 3)
def _imm(site, old, new):                                 # replace one 4-byte operand inside an instruction
    b = bytearray(rd(site, 8)); k = bytes(b).find(struct.pack('<I', old)); assert k > 0, hex(site)
    b[k:k + 4] = struct.pack('<I', new); wr(site, bytes(b))
_imm(0x41A5C9, 0x6FC9F0, elive); _imm(0x41A7D8, 0x6FC9F0, elive)
_imm(0x44A56D, 0x702020, elive + 0x20)
for k in range(6): _imm(0x42F4E4 + (0, 6, 12, 21, 31, 41)[k], 0x6FE798 + 4 * k, elive + 0x40 + 4 * k)
_imm(0x44C415, 0x704A50, elive + 0x190)
_imm(0x44C3AC, 0x704AA0, elive + 0x60)
_imm(0x43C7D3, 0x7000F4, elive + 0x100)
_imm(0x43B68C, 0x700C8C, elive + 0x140)
for site in (0x444D6D, 0x44A484): _imm(site, 0x701BAC, s_ef)
for site in (0x44D09E, 0x4621E3): _imm(site, 0x7042D8, s_ef2)
_imm(0x42B344, 0x6FD420, 0x6FD494)
T['evil_pool'] = code33

# ---- Kidnapper pool: Colonel Mendoza variants (2026-11-23d) ----
# The kidnapper (quest type 0x28 / villain 0x29, look id 0x28, spawner FUN_0044BFE0(kidnap city)) can exist several
# times at once (one per kidnap town, vanilla). Each instance now gets its own identity from MZ_POOL, picked at spawn
# (random, not one already sailing) and stored as idx+1 in his quest field +8 (as for the information villain; +8 = 0
# = old instance = Colonel Mendoza). The single set of 'Mendoza' strings/files the game uses (live block mlive,
# @EVILNAME entry 0 at 0x8CB180) follows the instance in focus: the spawned / reused one in the kidnap dialog
# (0x44C135), otherwise the kidnapper nearest to the player's ship (periodic tick) - the one you can fight.
#   spawn: pick at 0x44C00A, hideout town of his nation 0x44C023, ship type via the call at 0x44C049, store 0x44C05A;
#   reuse check 0x44C09E now scans every kidnapper for this town (vanilla compared the first one only).
#   sites: duel prefix 0x41A5D0/0x41A7DF, scene kfm 0x44A566, 128px portrait 0x42F4A5.., icon 0x42B36C (generic),
#   kidnap line 0x44C174, travel line 0x44C1DD, capture log 0x43C7F4/0x43B6A3; the daughter's rescue line (0x40F537)
#   is generic (the rescued one need not be the one in focus any more).
MZ_POOL = [  # name, nationality noun, skin, nation, ship type, ship type name
    ('Colonel Mendoza', 'Spaniard', 4, 0, 7, 'fast galleon'),
    ('Coronel Ruiz de Castro', 'Spaniard', 15, 0, 7, 'fast galleon'),
    ('Major Thaddeus Crane', 'Englishman', 16, 1, 6, 'frigate'),
    ('Colonel Edmund Grimsby', 'Englishman', 17, 1, 11, 'brig'),
    ('Capitaine Lucien Marchand', 'Frenchman', 18, 2, 6, 'frigate'),
    ('Colonel de Ravignac', 'Frenchman', 19, 2, 11, 'brig'),
    ('Kapitein Joost Brandt', 'Dutchman', 20, 3, 6, 'frigate'),
    ('Kolonel Maarten Dekker', 'Dutchman', 21, 3, 11, 'brig')]
def _mblk(name, noun, sk, nat, sty, stn):
    b = bytearray(EB)
    def put_s(off, size, s):
        e = s.encode('latin1') + bytes([0]); assert len(e) <= size, s; b[off:off + len(e)] = e
    put_s(0x00, 0x20, 'evil_foreigner_s%02d_' % sk)
    put_s(0x20, 0x20, 'evil_foreigner_s%02d.kfm' % sk)
    put_s(0x40, 0x20, 'evilForeigner%02d_128.dds' % sk)
    put_s(0x60, 0xA0, 'My daughter has been kidnapped by the evil %s: %s. ' % (noun.lower(), name))
    put_s(0x100, 0x40, 'Captured the evil %s.' % name)
    put_s(0x140, 0x40, 'you captured the evil %s' % name)
    struct.pack_into('<hhi', b, 0x180, nat, 0, sty)
    put_s(0x190, 0x70, "He is said to be traveling to @CITYNAME on the %s '@SHIPNAME'.'" % stn + chr(10))
    return bytes(b)
MN = len(MZ_POOL)
mpool = alloc(MN * EB, 4); wr(mpool, b''.join(_mblk(*e) for e in MZ_POOL))
mlive = alloc(EB, 4); wr(mlive, _mblk(*MZ_POOL[0]))
mnames = alloc(4 * MN, 4)
_mp = []
for e in MZ_POOL:
    nb = e[0].encode('latin1'); a = alloc(8 + len(nb) + 1, 4)
    wr(a, struct.pack('<II', len(nb), len(nb)) + nb + bytes([0])); _mp.append(a + 8)
wr(mnames, struct.pack('<%dI' % MN, *_mp))
mcache = alloc(4, 4); wr(mcache, struct.pack('<i', -1))
mpend = alloc(4, 4); wr(mpend, struct.pack('<i', 0))
s_resc = alloc(96, 4); wr(s_resc, b"'Father, brave @RANK @PCNAME has rescued me from that vile kidnapper!'\n" + bytes([0]))
code35 = alloc(512)
asm35 = '''
mz_set:
    cmp edx, dword ptr [%(cache)d]
    je mz_r
    mov dword ptr [%(cache)d], edx
    push edx
    imul esi, edx, %(bs)d
    add esi, %(pool)d
    mov edi, %(live)d
    mov ecx, %(bs)d
    rep movsb
    pop edx
    mov ebx, dword ptr [edx*4+%(names)d]
    mov eax, 0x8cb180
    call 0x412f10
mz_r:
    ret
mz_idx:
    mov edx, dword ptr [ecx+8]
    dec edx
    cmp edx, %(n)d
    jb mz_io
    xor edx, edx
mz_io:
    ret
mz_ref:
    mov ecx, 0x85a990
    mov ebp, 0x7fffffff
    xor edi, edi
mz_q:
    cmp dword ptr [ecx], 0x28
    jne mz_n
    cmp dword ptr [ecx+0x14], 0x29
    jne mz_n
    mov eax, dword ptr [ecx+0xc]
    test eax, eax
    jle mz_n
    imul eax, eax, 0x45c
    mov edx, dword ptr [eax+0x814304]
    sub edx, dword ptr [0x814304]
    mov ebx, edx
    sar ebx, 31
    xor edx, ebx
    sub edx, ebx
    mov esi, dword ptr [eax+0x814308]
    sub esi, dword ptr [0x814308]
    mov ebx, esi
    sar ebx, 31
    xor esi, ebx
    sub esi, ebx
    shr edx, 1
    shr esi, 1
    add edx, esi
    cmp edx, ebp
    jae mz_n
    mov ebp, edx
    mov edi, ecx
mz_n:
    add ecx, 0x20
    cmp ecx, 0x85b170
    jb mz_q
    test edi, edi
    je mz_r2
    mov ecx, edi
    call mz_idx
    call mz_set
mz_r2:
    ret
mz_pick:
    pushad
    call dword ptr [0x6c0304]
    and eax, 0x7fffffff
    xor edx, edx
    mov ecx, %(n)d
    div ecx
    mov ebx, %(n)d
mz_try:
    mov ecx, 0x85a990
mz_c:
    cmp dword ptr [ecx], 0x28
    jne mz_cn
    cmp dword ptr [ecx+0x14], 0x29
    jne mz_cn
    mov eax, dword ptr [ecx+8]
    dec eax
    jns mz_cv
    xor eax, eax
mz_cv:
    cmp eax, edx
    je mz_dup
mz_cn:
    add ecx, 0x20
    cmp ecx, 0x85b170
    jb mz_c
    jmp mz_ok
mz_dup:
    inc edx
    cmp edx, %(n)d
    jb mz_d2
    xor edx, edx
mz_d2:
    dec ebx
    jnz mz_try
mz_ok:
    mov dword ptr [%(pend)d], edx
    call mz_set
    popad
    mov esi, dword ptr [esp+0x14]
    xor edi, edi
    jmp 0x44c010
mz_home:
    mov al, byte ptr [ecx+0x860b74]
    cmp al, byte ptr [%(live)d+0x180]
    ret
mz_ship:
    push ecx
    mov ecx, dword ptr [%(live)d+0x184]
    mov dword ptr [esp+8], ecx
    pop ecx
    jmp 0x415290
mz_store:
    mov ebp, eax
    push eax
    push ecx
    mov ecx, ebp
    shl ecx, 5
    mov eax, dword ptr [%(pend)d]
    inc eax
    mov dword ptr [ecx+0x85a978], eax
    pop ecx
    pop eax
    push 0x28
    push ebp
    jmp 0x44c05f
mz_reuse:
    mov esi, dword ptr [esp+0x14]
    mov ecx, 0x85a990
mz_u:
    cmp dword ptr [ecx], 0x28
    jne mz_un
    cmp dword ptr [ecx+0x14], 0x29
    jne mz_un
    cmp dword ptr [ecx+4], esi
    jne mz_un
    mov edi, dword ptr [ecx+0xc]
    jmp 0x44c135
mz_un:
    add ecx, 0x20
    cmp ecx, 0x85b170
    jb mz_u
    jmp 0x44c00a
mz_tick:
    pushad
    call mz_ref
    popad
    jmp %(evtick)d
mz_dlg:
    pushad
    imul eax, edi, 0x45c
    movsx ecx, word ptr [eax+0x8142fe]
    shl ecx, 5
    add ecx, 0x85a970
    call mz_idx
    call mz_set
    popad
    mov eax, dword ptr [0x726638]
    jmp 0x44c13a
''' % dict(n=MN, bs=EB, pool=mpool, live=mlive, names=mnames, cache=mcache, pend=mpend, evtick=a33['ev_tick'])
L35 = ['mz_ref', 'mz_pick', 'mz_home', 'mz_ship', 'mz_store', 'mz_reuse', 'mz_dlg', 'mz_tick']
c35 = bytes(ks.asm(asm35 + ''.join('.long %s\n' % n for n in L35), code35)[0])
a35 = dict(zip(L35, struct.unpack('<%dI' % len(L35), c35[-4 * len(L35):]))); c35 = c35[:-4 * len(L35)]; wr(code35, c35)
put(0x44C00A, bytes.fromhex('8b74241433ff'), jmp5(0x44C00A, a35['mz_pick'], 6))
put(0x44C023, bytes.fromhex('8a81740b860084c0'), call5(0x44C023, a35['mz_home']) + bytes([0x90]) * 3)
put(0x44C049, rd(0x44C049, 5), call5(0x44C049, a35['mz_ship']))
put(0x44C05A, bytes.fromhex('6a288be855'), jmp5(0x44C05A, a35['mz_store'], 5))
put(0x44C09E, rd(0x44C09E, 9), jmp5(0x44C09E, a35['mz_reuse'], 9))
put(0x460480, rd(0x460480, 5), jmp5(0x460480, a35['mz_tick'], 5))   # tick: kidnapper focus, then ev_tick
put(0x44C135, bytes.fromhex('a138667200'), jmp5(0x44C135, a35['mz_dlg'], 5))
_imm(0x41A5D0, 0x6FCA04, mlive); _imm(0x41A7DF, 0x6FCA04, mlive)
# 2026-12-11 (Pirates64 port review): the tavern duel's skin switch (FUN_0041A?, villain look in ebp) was missed: look
# 0x29 (Raymondo's slot) loads s03 at 0x41A3E8 and look 0x28 (kidnapper) jumps to the s04 case at 0x41A437, which the
# Spanish generic foreigner shares. 0x41A3E8 -> elive; the 0x28/0x29/0x2A dispatch (0x41A3B3..0x41A3C3) moves to a
# cave that gives look 0x28 the kidnapper's live prefix and leaves the shared case alone.
_imm(0x41A3E8, 0x6FC9F0, elive)
code35b = alloc(48)
wr(code35b, bytes(ks.asm('''
    cmp ebp, 0x28
    je tv_mz
    cmp ebp, 0x29
    je 0x41a3e8
    cmp ebp, 0x2a
    je 0x41a3c4
    jmp 0x41a445
tv_mz:
    mov ebx, %d
    jmp 0x41a43c
''' % mlive, code35b)[0]))
put(0x41A3B3, rd(0x41A3B3, 17), jmp5(0x41A3B3, code35b, 17))
T['tavern_villain_skins'] = code35b
_imm(0x44A566, 0x702038, mlive + 0x20)
for k in range(6): _imm(0x42F4A5 + (0, 6, 12, 21, 31, 41)[k], 0x6FE7B0 + 4 * k, mlive + 0x40 + 4 * k)
_imm(0x42B36C, 0x6FD404, 0x6FD494)
_imm(0x44C174, 0x704BF8, mlive + 0x60)
_imm(0x44C1DD, 0x704BA8, mlive + 0x190)
_imm(0x43C7F4, 0x7000D0, mlive + 0x100)
_imm(0x43B6A3, 0x700C64, mlive + 0x140)
_imm(0x40F537, 0x6F69A0, s_resc)
T['mz_pool'] = code35

# ---- Fixes 2026-11-23b ----
# Player uniform in Venetian towns: every scene caller of FUN_004BCD90(rank, nation, head) only reads the rank for
# town owners 0-3 and otherwise passes (0, player nationality [0x869AA8]); in a Venetian town (current town
# [0x72C774], owner 7) that pair now becomes (Venice rank [0x869A88 + 7*2], 7) -> PC_<rank>_V with the rank flair.
# Shipwright header '@SHIPTYPE (@NUM tons)' took type % 27 (Carrack 27 -> War Canoe): 0x4D6893 now % 28.
# World-map town info: click ids 0x20B + town were accepted for towns < 44 only (0x448C6E): Bermuda (44) added.
# Ambient flocks (FINDINGS 18): Config.ini keys Max/Freq/StartAt for 'Gullz' (macaw flock near the coast) and
# 'Dolphinz' (open sea) defaulted to 0 = never. Defaults written before the reads at 0x4D1FF9 (Config.ini still
# overrides): rare - 1 in 2500 (parrots) / 1500 (dolphins) sailing ticks, at most 3 parrots / 2 dolphins.
# Venetian daughters: body texture letter came from the owner clamped to 0-3 (0x482D3A, Venice -> Dutch) and the icon
# from 0x6F5FE4[7] = 's' (shared with shipwright/bartender sets): owner 7 now uses 'v' (daug_<look>_v<n>, Pak9).
code34 = alloc(256)
asm34 = '''
un_hook:
    push eax
    mov eax, dword ptr [0x72c774]
    cmp eax, 0x80
    jae un_done
    shl eax, 5
    cmp byte ptr [eax+0x860b74], 7
    jne un_done
    cmp dword ptr [esp+8], 0
    jne un_done
    movsx eax, word ptr [0x869aa8]
    cmp dword ptr [esp+12], eax
    jne un_done
    mov dword ptr [esp+12], 7
    movzx eax, byte ptr [0x869a96]
    cmp eax, 9
    jbe un_r
    mov eax, 9
un_r:
    mov dword ptr [esp+8], eax
un_done:
    pop eax
    sub esp, 0x304
    jmp 0x4bcd96
fl_def:
    mov dword ptr [0x8cab34], 2
    mov dword ptr [0x8cab38], 1500
    mov dword ptr [0x8cab3c], 4
    mov dword ptr [0x8cab40], 3
    mov dword ptr [0x8cab44], 2500
    mov dword ptr [0x8cab48], 1
    push 0x8cab34
    jmp 0x4d1ffe
dau_b:
    cmp byte ptr [eax+0x860b74], 7
    jne db_n
    mov eax, 0x76
    ret
db_n:
    movsx eax, byte ptr [esi+0x6f5fe4]
    ret
dau_i:
    cmp ecx, 7
    jne di_n
    mov edx, 0x76
    ret
di_n:
    movsx edx, byte ptr [ecx+0x6f5fe4]
    ret
'''
L34 = ['un_hook', 'fl_def', 'dau_b', 'dau_i']
c34 = bytes(ks.asm(asm34 + ''.join('.long %s\n' % n for n in L34), code34)[0])
a34 = dict(zip(L34, struct.unpack('<4I', c34[-16:]))); c34 = c34[:-16]; wr(code34, c34)
put(0x4BCD90, bytes.fromhex('81ec04030000'), jmp5(0x4BCD90, a34['un_hook'], 6))
put(0x4D6893, bytes.fromhex('b91b000000'), bytes.fromhex('b91c000000'))
put(0x448C6E, bytes.fromhex('81fe37020000'), bytes.fromhex('81fe38020000'))
put(0x4D1FF9, bytes.fromhex('6834ab8c00'), jmp5(0x4D1FF9, a34['fl_def'], 5))
put(0x482D3A, bytes.fromhex('0fbe86e45f6f00'), call5(0x482D3A, a34['dau_b']) + bytes([0x90]) * 2)
put(0x457122, bytes.fromhex('0fbe91e45f6f00'), call5(0x457122, a34['dau_i']) + bytes([0x90]) * 2)
T['fixes_b'] = code34

# ---- Land battles: per-nation armies, restored artillery, native allies (2026-11-23e, FINDINGS 20/20b) ----
# FUN_00433CF0(town) builds a town attack: models (FUN_00433CF0 body), player army (FUN_00431ED0), defenders, exit
# 0x435120. Units: 32 slots of 0x14C from 0x86E9E8 (side 0 = player, side 1 from 0x86FEA8): +0 type, +2 men,
# +0x10 x, +0x12 y, +0x1C moves left; created by FUN_00431C80(side, type, men, x, y, facing) (cdecl).
#  * models: the exe only loaded the Spanish musk_s/cav_s/art_s/land_battle_cpt_grd_s kfm; the four names now live in
#    .pmod buffers whose nation letter is set at entry from the town owner (s e f d, Pirates/Indians s, Jesuits j,
#    Venice v; j/v sets built by build_venice_assets 'ARMIES').
#  * artillery (type 4, cut): stats/model/help/combat code were all present, the defender builder never made one.
#    At exit (non-native defenders) 1 infantry unit becomes artillery with 4+ defender units, 2 with 8+ (units 1.. =
#    the centre rows by the gate); moves set to its stats value 1.
#  * native allies (Piratepedia: axemen/bowmen 'may fight for you'): attacking a non-native town with favor with the
#    Indians ([0x869A82]) >= 1: 50% one unit; >= 5: one unit + 50% a second. Archers (5) or axemen (7), 6-8 men, placed
#    on a free, passable cell (terrain grid 0x871978[x*16+y] != 2) beside the player's officers (unit 0).
lbuf = {}
for key, s in (('musk', 'musk_s.kfm'), ('cav', 'cav_s.kfm'), ('art', 'art_s.kfm'), ('grd', 'land_battle_cpt_grd_s.kfm')):
    a = alloc(len(s) + 1, 4); wr(a, s.encode() + bytes([0])); lbuf[key] = (a, s.index('_s.') + 1)
ltab = alloc(8, 4); wr(ltab, b'sefdssjv')
loffs = alloc(64, 4)
OFFS = [(0, 2), (0, -2), (-1, 2), (-1, -2), (0, 3), (0, -3), (-1, 3), (-1, -3), (-2, 0), (-2, 1), (-2, -1),
        (1, 2), (1, -2), (-2, 2), (-2, -2), (0, 4), (0, -4), (-3, 0), (-3, 1), (-3, -1), (-1, 4), (-1, -4)]
wr(loffs, b''.join(struct.pack('<bb', dx, dy) for dx, dy in OFFS) + bytes([0x7f, 0x7f]))
code36 = alloc(512)
asm36 = '''
la_entry:
    push eax
    push ecx
    mov eax, dword ptr [esp+12]
    mov cl, 0x73
    cmp eax, 0x80
    jae la_set
    shl eax, 5
    movsx eax, byte ptr [eax+0x860b74]
    cmp eax, 7
    ja la_set
    mov cl, byte ptr [eax+%(ltab)d]
la_set:
    mov byte ptr [%(bm)d], cl
    mov byte ptr [%(bc)d], cl
    mov byte ptr [%(ba)d], cl
    mov byte ptr [%(bg)d], cl
    pop ecx
    pop eax
    sub esp, 0x138
    jmp 0x433cf6
la_post:
    pushad
    cmp byte ptr [0x8ca958], 0
    jne la_done
    xor ecx, ecx
    mov esi, 0x86fea8
    mov edx, 16
la_cnt:
    cmp word ptr [esi+2], 0
    je la_c1
    inc ecx
la_c1:
    add esi, 0x14c
    dec edx
    jnz la_cnt
    xor ebx, ebx
    cmp ecx, 4
    jl la_allies
    inc ebx
    cmp ecx, 8
    jl la_ga
    inc ebx
la_ga:
    mov esi, 0x86fff4
    mov edx, 15
la_cv:
    test ebx, ebx
    je la_allies
    cmp word ptr [esi+2], 0
    je la_cvn
    cmp word ptr [esi], 2
    jne la_cvn
    mov word ptr [esi], 4
    mov word ptr [esi+0x1c], 1
    dec ebx
la_cvn:
    add esi, 0x14c
    dec edx
    jnz la_cv
la_allies:
    movsx eax, word ptr [0x869a82]
    cmp eax, 1
    jl la_done
    mov edi, 1
    cmp eax, 5
    jl la_one
    call dword ptr [0x6c0304]
    test al, 1
    je la_loop
    inc edi
    jmp la_loop
la_one:
    call dword ptr [0x6c0304]
    test al, 1
    je la_done
la_loop:
    call la_place
    dec edi
    jnz la_loop
la_done:
    popad
    mov edx, dword ptr [esp+0x40]
    push edx
    jmp 0x435125
la_place:
    movsx ebx, word ptr [0x86e9f8]
    movsx ebp, word ptr [0x86e9fa]
    mov esi, %(offs)d
la_o:
    movsx eax, byte ptr [esi]
    cmp eax, 0x7f
    je la_fail
    movsx edx, byte ptr [esi+1]
    add esi, 2
    add eax, ebx
    add edx, ebp
    cmp eax, 1
    jl la_o
    cmp eax, 15
    jg la_o
    cmp edx, 0
    jl la_o
    cmp edx, 15
    jg la_o
    mov ecx, eax
    shl ecx, 4
    add ecx, edx
    cmp byte ptr [ecx+0x871978], 2
    je la_o
    push esi
    mov esi, 0x86e9e8
    mov ecx, 32
la_oc:
    cmp word ptr [esi+2], 0
    je la_ocn
    cmp word ptr [esi+0x10], ax
    jne la_ocn
    cmp word ptr [esi+0x12], dx
    je la_occ
la_ocn:
    add esi, 0x14c
    dec ecx
    jnz la_oc
    pop esi
    push eax
    push edx
    call dword ptr [0x6c0304]
    mov ecx, eax
    and ecx, 1
    lea ecx, [ecx*2+5]
    shr eax, 1
    xor edx, edx
    push ecx
    mov ecx, 3
    div ecx
    pop ecx
    add edx, 6
    mov eax, dword ptr [esp+4]
    push 2
    push dword ptr [esp+4]
    push eax
    push edx
    push ecx
    push 0
    call 0x431c80
    add esp, 0x18
    pop edx
    pop eax
    ret
la_occ:
    pop esi
    jmp la_o
la_fail:
    ret
''' % dict(ltab=ltab, offs=loffs, bm=lbuf['musk'][0] + lbuf['musk'][1], bc=lbuf['cav'][0] + lbuf['cav'][1],
           ba=lbuf['art'][0] + lbuf['art'][1], bg=lbuf['grd'][0] + lbuf['grd'][1])
L36 = ['la_entry', 'la_post']
c36 = bytes(ks.asm(asm36 + ''.join('.long %s\n' % n for n in L36), code36)[0])
a36 = dict(zip(L36, struct.unpack('<2I', c36[-8:]))); c36 = c36[:-8]; wr(code36, c36)
put(0x433CF0, bytes.fromhex('81ec38010000'), jmp5(0x433CF0, a36['la_entry'], 6))
put(0x435120, bytes.fromhex('8b54244052'), jmp5(0x435120, a36['la_post'], 5))
_imm(0x43427B, 0x6FF490, lbuf['musk'][0])
_imm(0x4342DE, 0x6FF484, lbuf['cav'][0])
_imm(0x434341, 0x6FF478, lbuf['art'][0])
_imm(0x43446A, 0x6FF434, lbuf['grd'][0])
T['land_armies'] = code36

# ---- Shrunken Head / Golden Cross (2026-11-23f, FINDINGS 21) ----
# Vanilla bug: the monthly offer refresh (0x460D50) tested town type 1 (English) instead of 5 (Indian village) for
# item 10 (Shrunken Head / Carved Shaman Stick); item 11 (Golden Cross / Sacred Relic) correctly uses type 6.
# Fixed in place: sub eax,5; je shrunken; dec eax; je cross (same 8 bytes).
# New: getting either item (or its upgrade) also gives +2 favor with the Indians [0x869A82] and the Jesuits
# [0x869A84]. Item stores: 0x409B3F (criminal's bribe gift), 0x40A135 (traveller), 0x40C2E5 (governor's daughter).
put(0x460D53, bytes.fromhex('48741983e805740b'), bytes.fromhex('83e8057417' '48740b'))
code37 = alloc(128)
asm37 = '''
it_grant:
    pushfd
    cmp eax, 10
    je it_g
    cmp eax, 11
    jne it_r
it_g:
    add word ptr [0x869a82], 2
    add word ptr [0x869a84], 2
it_r:
    popfd
    ret
it_a:
    mov byte ptr [edi+0x869b20], cl
    push eax
    mov eax, edi
    call it_grant
    pop eax
    ret
it_b:
    mov byte ptr [eax+0x869b20], cl
    call it_grant
    ret
it_c:
    mov byte ptr [edi+0x869b20], bl
    push eax
    mov eax, edi
    call it_grant
    pop eax
    ret
'''
L37 = ['it_a', 'it_b', 'it_c']
c37 = bytes(ks.asm(asm37 + ''.join('.long %s\n' % n for n in L37), code37)[0])
a37 = dict(zip(L37, struct.unpack('<3I', c37[-12:]))); c37 = c37[:-12]; wr(code37, c37)
put(0x409B3F, bytes.fromhex('888f209b8600'), call5(0x409B3F, a37['it_a']) + bytes([0x90]))
put(0x40A135, bytes.fromhex('8888209b8600'), call5(0x40A135, a37['it_b']) + bytes([0x90]))
put(0x40C2E5, bytes.fromhex('889f209b8600'), call5(0x40C2E5, a37['it_c']) + bytes([0x90]))
T['items_favor'] = code37

# ---- World events: plague, Silver train, gold discovered (2026-11-24, FINDINGS 22b) ----
# World events table 0x85A8B0 (16 x 12 bytes: +0 type, +2 town, +4 ship or -1, saved) had no creator: the bartender
# rumours (FUN_0044C700, entries 1..15) and the monthly resolver (FUN_00460480 @0x460A9A) only read it, so the
# plague never happened. Restored here, in the monthly section (hook 0x460A9A):
#  * plague: 1 in 6 months (1 in 24 since 2026-11-24v), one at a time, in a European/Venetian major town with people; the rumour (case 4,
#    0x44C964) now sends the Indian medicine man by canoe (mission 4, FUN_0044EB10) from the nearest Indian village
#    (FUN_0045FEE0 mask 0x20) like the immigrant rumour sends its ship; vanilla mission 4 resolution: arrival = plague
#    averted (+800 people), canoe lost = 'Malaria strikes' (-1/3 people). Unheard events resolve with 1 in 5 a month
#    (vanilla 4 in 5, 0x460ABB je->jne), so the plague usually lingers long enough to hear of it.
#  * Silver train (cut: only log 0x41/gossip 'A' text existed): kept in entry 0 (the rumour code's 'none' sentinel;
#    ship 0x7FFF so the resolver and ship deletion never touch it; +6 = months left). 1 in 5 months, if idle, it
#    arrives in Spanish-held Nombre de Dios, Panama or Puerto Bello for 2-4 months (event 0x41 logged: news/gossip).
#    Sacking that town meanwhile (both duel and land battle end at 0x4058E4) adds 15,000-30,000 gold (0x405946).
#  * Gold discovered (cut event 0x0C): 1 in 36 months in Campeche, Vera Cruz, Villa Hermosa, Gran Granada or Santa
#    Marta (not Pirate owned; Indian ports too, 2026-11-24b): wealth +50 (one economy level, max 199) and +600 people; logged (news/gossip).
svtowns = alloc(4, 4); wr(svtowns, bytes([22, 23, 27, 22]))
gdtowns = alloc(8, 4); wr(gdtowns, bytes([2, 42, 43, 11, 35, 2, 2, 2]))
s_silver = alloc(96, 4); wr(s_silver, b'The Silver Train was waiting in the town! Its silver is worth another @NUM gold pieces.' + bytes([10, 0]))
code38 = alloc(1024)
asm38 = '''
we_rand:
    push ecx
    push edx
    call dword ptr [0x6c0304]
    pop edx
    pop ecx
    and eax, 0x7fffffff
    ret
we_month:
    pushad
    call pl_new
    call sv_month
    call gd_month
    popad
    mov ebp, 0x85a8b0
we_tail:
    jmp 0x460a9f
pl_new:
    call we_rand
    xor edx, edx
    mov ecx, 24
    div ecx
    test edx, edx
    jne pl_r
    mov esi, 0x85a8bc
    xor edi, edi
pl_s:
    movsx eax, word ptr [esi]
    cmp eax, 4
    je pl_r
    test eax, eax
    jg pl_n
    test edi, edi
    jne pl_n
    mov edi, esi
pl_n:
    add esi, 12
    cmp esi, 0x85a970
    jb pl_s
    test edi, edi
    je pl_r
    mov ebx, 20
pl_t:
    call we_rand
    xor edx, edx
    mov ecx, 44
    div ecx
    mov eax, edx
    shl eax, 5
    movsx ecx, byte ptr [eax+0x860b74]
    cmp ecx, 3
    jbe pl_own
    cmp ecx, 7
    jne pl_tn
pl_own:
    test dword ptr [eax+0x860b70], 0xc0000000
    jne pl_tn
    cmp byte ptr [eax+0x860b75], 4
    jb pl_tn
    mov word ptr [edi], 4
    mov word ptr [edi+2], dx
    mov word ptr [edi+4], -1
    push edx
    call we_rand
    xor edx, edx
    mov ecx, 3
    div ecx
    add edx, 4
    mov word ptr [edi+6], dx
    pop edx
    push 0
    push 0
    push edx
    push 0x16
    call 0x43a970
    add esp, 16
    ret
pl_tn:
    dec ebx
    jnz pl_t
pl_r:
    ret
sv_month:
    cmp word ptr [0x85a8b0], 0x41
    je sv_have
    mov word ptr [0x85a8b0], 0x41
    mov word ptr [0x85a8b2], -1
    mov word ptr [0x85a8b4], 0x7fff
    mov word ptr [0x85a8b6], 0
sv_have:
    movsx eax, word ptr [0x85a8b2]
    test eax, eax
    js sv_idle
    shl eax, 5
    cmp byte ptr [eax+0x860b74], 0
    jne sv_end
    dec word ptr [0x85a8b6]
    jg sv_r
sv_end:
    mov word ptr [0x85a8b2], -1
    ret
sv_idle:
    call we_rand
    xor edx, edx
    mov ecx, 5
    div ecx
    test edx, edx
    jne sv_r
    call we_rand
    xor edx, edx
    mov ecx, 3
    div ecx
    movzx eax, byte ptr [edx+%(svt)d]
    mov ecx, eax
    shl ecx, 5
    cmp byte ptr [ecx+0x860b74], 0
    jne sv_r
    test dword ptr [ecx+0x860b70], 0x80000000
    jne sv_r
    mov word ptr [0x85a8b2], ax
    push eax
    call we_rand
    xor edx, edx
    mov ecx, 3
    div ecx
    add edx, 2
    mov word ptr [0x85a8b6], dx
    pop eax
    push 0
    push 0
    push eax
    push 0x41
    call 0x43a970
    add esp, 16
    movsx ecx, word ptr [0x85a8b2]
    shl ecx, 5
    test dword ptr [ecx+0x860b70], 0x40000000
    je sv_r
    mov eax, dword ptr [ecx+0x860b7c]
    add eax, 25
    cmp eax, 199
    jle sv_w
    mov eax, 199
sv_w:
    mov dword ptr [ecx+0x860b7c], eax
sv_r:
    ret
gd_month:
    call we_rand
    xor edx, edx
    mov ecx, 36
    div ecx
    test edx, edx
    jne gd_r
    call we_rand
    xor edx, edx
    mov ecx, 5
    div ecx
    movzx eax, byte ptr [edx+%(gdt)d]
    mov ecx, eax
    shl ecx, 5
    movsx edx, byte ptr [ecx+0x860b74]
    cmp edx, 4
    je gd_r
    test dword ptr [ecx+0x860b70], 0x80000000
    jne gd_r
    mov edx, dword ptr [ecx+0x860b7c]
    add edx, 50
    cmp edx, 199
    jle gd_w
    mov edx, 199
gd_w:
    mov dword ptr [ecx+0x860b7c], edx
    movzx edx, byte ptr [ecx+0x860b75]
    add edx, 3
    cmp edx, 255
    jbe gd_p
    mov edx, 255
gd_p:
    mov byte ptr [ecx+0x860b75], dl
    push 0
    push 0
    push eax
    push 0xc
    call 0x43a970
    add esp, 16
gd_r:
    ret
pl_rumour:
    cmp word ptr [edi+0x85a8b4], -1
    jne pr_go
    pushad
    mov ebp, esi
    shl ebp, 5
    push 0x80008000
    push -1
    push 0x20
    push dword ptr [ebp+0x860b6c]
    push dword ptr [ebp+0x860b68]
    mov eax, 0x270f
    call 0x45fee0
    add esp, 0x14
    cmp eax, -1
    je pr_pop
    push 4
    push 4
    push 0
    push esi
    push eax
    call 0x44eb10
    add esp, 0x14
    cmp eax, 0
    jle pr_pop
    shl eax, 5
    mov dword ptr [eax+0x85a974], esi
    mov ax, word ptr [eax+0x85a97c]
    mov word ptr [edi+0x85a8b4], ax
pr_pop:
    popad
pr_go:
    lea edx, [esi+esi*2]
    sub esp, 0xc
    jmp 0x44c96a
sv_sack:
    add esp, 0x14
    push eax
    push ecx
    push edx
    push esi
    cmp word ptr [0x85a8b0], 0x41
    jne sv_s_r
    mov eax, ebp
    sub eax, 0x8dbd08
    xor edx, edx
    mov ecx, 12
    div ecx
    movsx ecx, word ptr [0x85a8b2]
    cmp ecx, eax
    jne sv_s_r
    mov word ptr [0x85a8b2], -1
    call we_rand
    xor edx, edx
    mov ecx, 15001
    div ecx
    lea eax, [edx+15000]
    xor edx, edx
    mov ecx, 100
    div ecx
    imul eax, eax, 100
    add ebx, eax
    push eax
    push %(stxt)d
    mov esi, 0x8e9f58
    call 0x4f60b0
    add esp, 8
sv_s_r:
    pop esi
    pop edx
    pop ecx
    pop eax
    push 0
    jmp 0x40594b
''' % dict(svt=svtowns, gdt=gdtowns, stxt=s_silver)
L38 = ['we_month', 'pl_rumour', 'sv_sack', 'we_tail']
c38 = bytes(ks.asm(asm38 + ''.join('.long %s\n' % n for n in L38), code38)[0])
a38 = dict(zip(L38, struct.unpack('<4I', c38[-16:]))); c38 = c38[:-16]; wr(code38, c38)
put(0x460A9A, bytes.fromhex('bdb0a88500'), jmp5(0x460A9A, a38['we_month'], 5))
put(0x460ABB, bytes.fromhex('0f84'), bytes.fromhex('0f85'))
put(0x44C964, bytes.fromhex('8d147683ec0c'), jmp5(0x44C964, a38['pl_rumour'], 6))
put(0x405946, bytes.fromhex('83c4146a00'), jmp5(0x405946, a38['sv_sack'], 5))
T['world_events'] = code38

# ---- Pirate captain = leader of major Pirate towns (2026-11-24, FINDINGS 23) ----
# Haven leader scene FUN_00453030: actor = table 0x7255C4[ebp] (0-8 famous pirates, 9 first mate, 10 uber villain;
# no famous pirate in town -> 9). In a major Pirate town (current town [0x72C774] < 0x2D, owner 4; Bermuda and
# captured towns) the first mate slot loads pirate_haven_captain.kfm (Pak9) = the unused pirate_captain actor.
s_capt = alloc(32, 4); wr(s_capt, b'pirate_haven_captain.kfm' + bytes([0]))
code39 = alloc(64)
c39 = bytes(ks.asm('''
    mov eax, dword ptr [ebp*4+0x7255c4]
    cmp ebp, 9
    jne hc_r
    push ecx
    mov ecx, dword ptr [0x72c774]
    cmp ecx, 0x2d
    jae hc_p
    shl ecx, 5
    cmp byte ptr [ecx+0x860b74], 4
    jne hc_p
    mov eax, %d
hc_p:
    pop ecx
hc_r:
    ret
''' % s_capt, code39)[0]); wr(code39, c39)
put(0x453252, bytes.fromhex('8b04adc4557200'), call5(0x453252, code39) + bytes([0x90]) * 2)
T['haven_captain'] = code39

# ---- Medicine man escort offered by Indian chiefs (2026-11-24b, FINDINGS 22b) ----
# (2026-11-24e: no offer / declined path now continues into the leader-governor hook hg_ind, which this hook had
# replaced by mistake.)
# Visiting an Indian village (chief scene FUN_0040BA80, hook 0x40BAAD) while an unannounced plague (world event type
# 4, ship -1) is within 160 map units and the village has no mission running: the chief asks the player to escort his
# medicine man. Accept = mission 4 from this village (FUN_0044EB10(village, town, 0 war canoe, -1, 4)), escort flag
# 0x400000 on the canoe (as the Jesuit refugee escort), village mission slot and the plague event linked to it; the
# visit then ends (0x40BDD0). Decline (2026-11-24c) = the canoe still sets out, unescorted, and the visit ends.
# Like the governor/treaty missions, the canoe is hunted by pirates (FUN_0044EB10 4th arg = hunter nation 4; the
# rumour-sent canoe too): if it is sunk the plague strikes. On arrival (0x44DA84) an escorted medicine man also
# gives +2 favor with the Indians and +2 with the cured town's nation.
s_mm1 = alloc(256, 4); wr(s_mm1, b"'A strange sickness has struck the @NATIONALITY city of @CITYNAME. Our medicine man knows this illness "
                                  b"and can cure it, but the journey is dangerous. Will you protect his canoe?'" + bytes([10, 0]))
s_mm2 = alloc(64, 4); wr(s_mm2, b' I will escort him to @CITYNAME.' + bytes([10, 0]))
s_mm3 = alloc(48, 4); wr(s_mm3, b' I cannot help you now, chief.' + bytes([10, 0]))
s_mm4 = alloc(64, 4); wr(s_mm4, b"'The spirits watch over you, @PCNAME.'" + bytes([10, 0]))
s_mm5 = alloc(96, 4); wr(s_mm5, b"'Then he must travel alone. May the spirits protect him from the dangers at sea.'" + bytes([10, 0]))
mchoice = alloc(4, 4)
code40 = alloc(640)
asm40 = '''
mm_chief:
    pushad
    cmp dword ptr [eax], 0
    jne mm_no
    mov esi, 0x85a8bc
mm_s:
    cmp word ptr [esi], 4
    jne mm_n
    cmp word ptr [esi+4], -1
    jne mm_n
    movsx edi, word ptr [esi+2]
    mov eax, ebx
    shl eax, 5
    mov ecx, edi
    shl ecx, 5
    mov edx, dword ptr [eax+0x860b68]
    sub edx, dword ptr [ecx+0x860b68]
    mov ebp, edx
    sar ebp, 31
    xor edx, ebp
    sub edx, ebp
    mov ebp, dword ptr [eax+0x860b6c]
    sub ebp, dword ptr [ecx+0x860b6c]
    mov eax, ebp
    sar eax, 31
    xor ebp, eax
    sub ebp, eax
    add edx, ebp
    cmp edx, 160
    jl mm_found
mm_n:
    add esi, 12
    cmp esi, 0x85a970
    jb mm_s
mm_no:
    popad
    jmp %(hgind)d
mm_found:
    mov dword ptr [esp+4], esi
    lea ebp, [edi+edi*2]
    lea ebp, [ebp*4+0x8dbd08]
    sub esp, 0xc
    mov eax, dword ptr [ebp]
    mov dword ptr [esp], eax
    mov eax, dword ptr [ebp+4]
    mov dword ptr [esp+4], eax
    mov eax, dword ptr [ebp+8]
    mov dword ptr [esp+8], eax
    mov eax, edi
    shl eax, 5
    movsx eax, byte ptr [eax+0x860b74]
    push eax
    push %(t1)d
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 0x14
    sub esp, 0xc
    mov eax, dword ptr [ebp]
    mov dword ptr [esp], eax
    mov eax, dword ptr [ebp+4]
    mov dword ptr [esp+4], eax
    mov eax, dword ptr [ebp+8]
    mov dword ptr [esp+8], eax
    push %(t2)d
    mov esi, 0x8e9f58
    call 0x4f60b0
    add esp, 0x10
    push %(t3)d
    mov esi, 0x8e9f58
    call 0x4f60b0
    add esp, 4
    push 0
    push 0x30
    call 0x4879f0
    add esp, 8
    cmp byte ptr [0x8c827f], 0
    je mm_m1
    push 0x8c8288
    call 0x489130
    add esp, 4
    mov byte ptr [0x8c827f], 0
mm_m1:
    push -1
    push -1
    push -1
    mov eax, 0xe
    call 0x4a2080
    add esp, 0xc
    call 0x4a21c0
    call mm_menu
    mov dword ptr [%(mch)d], eax
    push 4
    push 4
    push 0
    push edi
    push ebx
    call 0x44eb10
    add esp, 0x14
    test eax, eax
    jle mm_no
    mov ecx, ebx
    imul ecx, ecx, 0x94
    mov dword ptr [ecx+0x85bf84], eax
    shl eax, 5
    mov dword ptr [eax+0x85a974], edi
    movsx eax, word ptr [eax+0x85a97c]
    mov esi, dword ptr [esp+4]
    mov word ptr [esi+4], ax
    cmp dword ptr [%(mch)d], 0
    jne mm_alone
    imul eax, eax, 0x45c
    or dword ptr [eax+0x814350], 0x400000
    sub esp, 0xc
    mov eax, dword ptr [0x726638]
    mov dword ptr [esp], eax
    mov eax, dword ptr [0x72663c]
    mov dword ptr [esp+4], eax
    mov eax, dword ptr [0x726640]
    mov dword ptr [esp+8], eax
    push %(t4)d
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 0x10
    jmp mm_fin
mm_alone:
    push %(t5)d
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 4
mm_fin:
    call mm_menu
    popad
    jmp 0x40bdd0
mm_menu:
    mov eax, dword ptr [0x85a268]
    push 0
    push 0
    push -1
    cdq
    push 0
    push 0x40ae00
    push -1
    and edx, 0xf
    add eax, edx
    sar eax, 4
    push 0
    push 0x6f5896
    push eax
    mov eax, dword ptr [0x85a26c]
    cdq
    and edx, 0xf
    add eax, edx
    sar eax, 4
    push eax
    mov dword ptr [0x722734], 0x6f
    call 0x430190
    add esp, 0x28
    ret
mm_done:
    add cl, 4
    mov byte ptr [eax], cl
    test dword ptr [edi+0x814350], 0x400000
    je mm_d
    add word ptr [0x869a82], 2
    movsx ecx, byte ptr [eax-1]
    cmp ecx, 7
    ja mm_d
    add word ptr [ecx*2+0x869a78], 2
mm_d:
    jmp 0x44e8bd
''' % dict(t1=s_mm1, t2=s_mm2, t3=s_mm3, t4=s_mm4, t5=s_mm5, mch=mchoice, hgind=a12['hg_ind'])
L40 = ['mm_chief', 'mm_done']
c40 = bytes(ks.asm(asm40 + ''.join('.long %s\n' % n for n in L40), code40)[0])
a40 = dict(zip(L40, struct.unpack('<2I', c40[-8:]))); c40 = c40[:-8]; wr(code40, c40)
put(0x40BAAD, rd(0x40BAAD, 10), jmp5(0x40BAAD, a40['mm_chief'], 10))
put(0x44DA84, bytes.fromhex('80c1048808'), jmp5(0x44DA84, a40['mm_done'], 5))
T['medicine_man'] = code40

# ---- Lost-city markings from Indian chiefs (2026-11-24e) ----
# Chief visit exit 0x40BDD0 (call 0x487850): a pending piece (lc_pend = village, set by the leader-governor promotion)
# is given like the daughter's gift (FUN_0040BE00 @0x40C01C): FUN_00493440(2, x, y, -1, 0) if a lost-city map
# exists, then FUN_00493440(2, x, y, 1, 0).
code41 = alloc(128)
c41 = bytes(ks.asm("""
    call 0x487850
    mov eax, dword ptr [%(p)d]
    test eax, eax
    js lc_r
    mov dword ptr [%(p)d], -1
    pushad
    shl eax, 5
    mov esi, eax
    cmp dword ptr [0x85a500], 0
    je lc_one
    push 0
    push -1
    push dword ptr [esi+0x860b6c]
    push dword ptr [esi+0x860b68]
    push 2
    call 0x493440
    add esp, 0x14
lc_one:
    push 0
    push 1
    push dword ptr [esi+0x860b6c]
    push dword ptr [esi+0x860b68]
    push 2
    call 0x493440
    add esp, 0x14
    mov byte ptr [0x869b48], 0
    popad
lc_r:
    ret
""" % dict(p=lc_pend), code41)[0]); wr(code41, c41)
put(0x40BDD0, rd(0x40BDD0, 5), call5(0x40BDD0, code41))
T['chief_lostcity'] = code41

# ---- Raids: settlement sieges and famous pirate raids (2026-11-24e, FINDINGS 24b) ----
# Siege code (FUN_00467F90 ~0x46A8xx): a ship with behaviour +2 == 3 within 2000 units of the nearest town whose owner
# its nation is at war with starts a siege timer; when it runs out the town loses 10% wealth and 25% garrison and a
# settlement (type 7) changes owner (log 0x15). Live, but raiders (behaviour 3) were only random ships heading for
# their own home port, so it practically never happened. Now (end of the monthly world events, we_tail):
#  * settlement siege, rare: 1 in 12 months a random European/Venetian settlement (45..127, type 7) is targeted by a
#    nation (0-5 or 7; Pirates and Indians since 2026-11-24f, also from havens/villages) at war with its owner: a Frigate
#    (Pirates: Brig, Indians: War Canoe) from that nation's nearest town, set up like
#    the haven raid at 0x40DA9A (destination, flags |= 0x8000, behaviour 3, +0x322 = 2, home port FUN_0045B5D0).
#  * famous pirate raid: every 10th month (counter: world events entry 0 +8, saved), if none is raiding, a random
#    famous pirate ship (flag 0x4000, TOP10 index +0x330) heads in siege mode for the RICHEST European/Venetian major
#    town at war with the Pirates at least 120 map units away (time to intercept); logged 0x43
#    ('@TOP10 sails out of @CITYNAME near @CITYNAME', news/gossip). When the siege completes (0x46A93F) a famous
#    pirate also takes another third of the wealth, which is added to his plunder, and 'Pirates attack @CITYNAME'
#    (log 6) is recorded.
# 2026-11-24m: ship flag 0x100 = 'docked at destination' (FUN_00467F90 treats the ship as arrived wherever it is;
# only the head-home branch clears it). A raid starting from a docked haven ship therefore never left, and a raid
# ended away from home stayed put: raid start (fp_go) and both ends (fp_end, rd_end) now clear 0x100.
# fam_heal (2026-11-24q/r): a living famous pirate (plunder != 0) whose ship slot (table +0xE) is 0, empty or holds
# another ship gets a new ship at his haven, built like the tavern 'sails out' spawn (0x408A1D): FUN_00415290(type)
# with eax = haven (docked, flags 0x200), +0x2E/+0x38 = identity, gold +0x30 = plunder/10 + 50, flags |= 0x4400.
# Defeated pirates are never rebuilt: every player victory (sink/capture 0x45F3xx/0x45F5xx, duel ~0x47A0xx) sets
# plunder 0x861FF8[id] = 0 and logs 0x30 - vanilla's only defeat marker (the haven search uses plunder != 0 too);
# fam_heal skips plunder 0, and also the 0x6C bits seen on defeated entries in Save1.
# Lafitte's ship 11 vanished in Save1 and a stale/zero index left him without a ship for good.
# Inland towns (city flag 0x40000000: Gran Granada 11, Panama 23, Puerto Principe 29) get no ships, so nothing ever
# restocked them. in_month (2026-11-24j): each month 1 in 24 per inland town, one overland event, told in the tavern:
# troop column +5 garrison (log 0xA), settlers +5 people (3), new governor overland
# wealth +1/4 of the gap to 200 (0x1B), bandits wealth -1/5 people -1/10 (0x19), Indian attack garrison -1/4 (9).
# 2026-11-24k: no mule train: the Silver train (sv_idle) arriving in an inland town (Panama) adds wealth +25.
# 2026-11-24l: trade caravan for the other inland towns (not Panama 23): wealth +25 (log 0x1A).
sr_cnt = alloc(36, 4)           # town count per owner [8] + max (raid attacker weighting)
fp_age = alloc(256, 4)          # months each raider (famous or settlement) has been out (ship index); see 2026-11-24i
code42 = alloc(3072)
asm42 = '''
rd_month:
    pushad
    call pl_tick
    call ty_fix
    call fam_heal
    call in_month
    call st_month
    call fp_month
    popad
    jmp 0x460a9f
rd_rand:
    push ecx
    push edx
    call dword ptr [0x6c0304]
    pop edx
    pop ecx
    and eax, 0x7fffffff
    ret
st_month:
    call sr_pending
    movsx eax, word ptr [0x85a8ba]
    test eax, eax
    jns st_c
    xor eax, eax
st_c:
    inc eax
    mov word ptr [0x85a8ba], ax
    cmp eax, 12
    jb st_r
    mov word ptr [0x85a8ba], 0
    mov esi, 0x85a8bc
    xor edi, edi
st_e:
    movsx eax, word ptr [esi]
    cmp eax, 0x18
    je st_r
    test eax, eax
    jg st_e2
    test edi, edi
    jne st_e2
    mov edi, esi
st_e2:
    add esi, 12
    cmp esi, 0x85a970
    jb st_e
    test edi, edi
    je st_r
    push edi
    mov edi, %(cnt)d
    xor eax, eax
    mov ecx, 8
    rep stosd
    xor ecx, ecx
    xor ebx, ebx
st_k:
    mov eax, ecx
    shl eax, 5
    test dword ptr [eax+0x860b70], 0xc0000000
    jne st_k2
    cmp dword ptr [eax+0x860b68], 0
    jle st_k2
    movsx eax, byte ptr [eax+0x860b74]
    cmp eax, 7
    ja st_k2
    inc dword ptr [eax*4+%(cnt)d]
    mov edx, dword ptr [eax*4+%(cnt)d]
    cmp edx, ebx
    jbe st_k2
    mov ebx, edx
st_k2:
    inc ecx
    cmp ecx, 128
    jb st_k
    mov dword ptr [%(cnt)d+32], ebx
    mov ebx, 60
st_t:
    call rd_rand
    xor edx, edx
    mov ecx, 128
    div ecx
    mov esi, edx
    mov eax, esi
    shl eax, 5
    test dword ptr [eax+0x860b70], 0xc0000000
    jne st_n
    cmp dword ptr [eax+0x860b68], 0
    jle st_n
    movsx ebp, byte ptr [eax+0x860b74]
    cmp ebp, 7
    ja st_n
    call rd_rand
    xor edx, edx
    div dword ptr [%(cnt)d+32]
    cmp edx, dword ptr [ebp*4+%(cnt)d]
    jae st_n
    call st_find
    test edi, edi
    jns st_plan
st_n:
    dec ebx
    jnz st_t
    pop edi
st_r:
    ret
st_plan:
    pop eax
    mov word ptr [eax], 0x18
    mov word ptr [eax+2], di
    mov word ptr [eax+4], 0x7fff
    mov word ptr [eax+8], si
    push eax
    call rd_rand
    xor edx, edx
    mov ecx, 2
    div ecx
    pop eax
    add edx, 2
    mov word ptr [eax+6], dx
    push 0
    push ebp
    push edi
    push 0x18
    call 0x43a970
    add esp, 16
    ret
sr_pending:
    mov ebx, 0x85a8bc
sp_l:
    cmp word ptr [ebx], 0x18
    jne sp_n
    dec word ptr [ebx+6]
    jg sp_n
    mov word ptr [ebx], -1
    movsx esi, word ptr [ebx+8]
    movsx edi, word ptr [ebx+2]
    mov eax, esi
    shl eax, 5
    movsx ebp, byte ptr [eax+0x860b74]
    cmp ebp, 7
    ja sp_n
    mov eax, edi
    shl eax, 5
    movsx edx, byte ptr [eax+0x860b74]
    cmp edx, ebp
    je sp_n
    cmp edx, 7
    ja sp_n
    lea edx, [ebp*8+edx]
    cmp dword ptr [edx*4+0x85a168], 1
    jne sp_n
    mov ecx, edi
    call is_famhaven
    jc sp_n
    mov eax, edi
    shl eax, 5
    movsx ecx, byte ptr [eax+0x860b74]
    call own_count
    cmp eax, 1
    jle sp_n
    push ebx
    call st_launch
    pop ebx
sp_n:
    add ebx, 12
    cmp ebx, 0x85a970
    jb sp_l
    ret
st_find:
    push ebx
    mov eax, esi
    shl eax, 5
    push dword ptr [eax+0x860b68]
    push dword ptr [eax+0x860b6c]
    or edi, 0xffffffff
    mov ebx, 161
    mov ecx, 47
sf_l:
    mov eax, ecx
    shl eax, 5
    test dword ptr [eax+0x860b70], 0xc0000000
    jne sf_n
    cmp dword ptr [eax+0x860b68], 0
    jle sf_n
    mov edx, dword ptr [eax+0x860b80]
    cmp edx, 4
    jb sf_n
    cmp edx, 7
    ja sf_n
    movsx edx, byte ptr [eax+0x860b74]
    cmp edx, ebp
    je sf_n
    cmp edx, 7
    ja sf_n
    lea edx, [ebp*8+edx]
    cmp dword ptr [edx*4+0x85a168], 1
    jne sf_n
    call is_famhaven
    jc sf_n
    push eax
    push ecx
    movsx ecx, byte ptr [eax+0x860b74]
    call own_count
    cmp eax, 1
    pop ecx
    pop eax
    jle sf_n
    mov edx, dword ptr [eax+0x860b68]
    sub edx, dword ptr [esp+4]
    jns sf_a
    neg edx
sf_a:
    mov eax, dword ptr [eax+0x860b6c]
    sub eax, dword ptr [esp]
    jns sf_b
    neg eax
sf_b:
    add eax, edx
    cmp eax, ebx
    jge sf_n
    mov ebx, eax
    mov edi, ecx
sf_n:
    inc ecx
    cmp ecx, 128
    jb sf_l
    add esp, 8
    pop ebx
    ret
raid_win:
    push eax
    push edx
    push ebx
    movzx eax, byte ptr [ecx+0x860b76]
    imul eax, eax, 10
    movsx edx, word ptr [ebp+0x81431e]
    cmp edx, eax
    jg rw_win
    mov eax, edx
    cdq
    mov ebx, 40
    idiv ebx
    movzx edx, byte ptr [ecx+0x860b76]
    sub edx, eax
    jns rw_l1
    xor edx, edx
rw_l1:
    mov byte ptr [ecx+0x860b76], dl
    pop ebx
    pop edx
    pop eax
    clc
    ret
rw_win:
    mov eax, edx
    cdq
    mov ebx, 40
    idiv ebx
    cmp eax, 1
    jge rw_w1
    mov eax, 1
rw_w1:
    cmp eax, 127
    jle rw_w2
    mov eax, 127
rw_w2:
    mov byte ptr [ecx+0x860b76], al
    pop ebx
    pop edx
    pop eax
    stc
    ret
own_count:
    push edx
    push esi
    xor eax, eax
    xor esi, esi
oc_l:
    mov edx, esi
    shl edx, 5
    test dword ptr [edx+0x860b70], 0x80000000
    jne oc_n
    cmp dword ptr [edx+0x860b68], 0
    jle oc_n
    movsx edx, byte ptr [edx+0x860b74]
    cmp edx, ecx
    jne oc_n
    inc eax
oc_n:
    inc esi
    cmp esi, 128
    jb oc_l
    pop esi
    pop edx
    ret
is_famhaven:
    pushad
    mov esi, 1
fx_l:
    imul edi, esi, 0x1c
    cmp dword ptr [edi+0x861ff8], 0
    je fx_n
    test dword ptr [edi+0x861ffc], 0x6c
    jne fx_n
    movsx eax, word ptr [edi+0x862002]
    cmp eax, ecx
    je fx_yes
fx_n:
    inc esi
    cmp esi, 10
    jb fx_l
    popad
    clc
    ret
fx_yes:
    popad
    stc
    ret
st_launch:
    mov edx, 6
    cmp ebp, 4
    jne st_s1
    mov edx, 11
st_s1:
    cmp ebp, 5
    jne st_s2
    xor edx, edx
st_s2:
    cmp ebp, 6
    jne st_s3
    mov edx, 7
st_s3:
    push edx
    push esi
    call 0x414fc0
    add esp, 8
    cmp eax, -1
    je sl_r
    mov ebx, eax
    imul ecx, eax, 0x45c
    mov word ptr [ecx+0x814338], di
    or dword ptr [ecx+0x814350], 0x8000
    mov word ptr [ecx+0x8142fa], 3
    mov word ptr [ecx+0x814322], 2
    push ecx
    mov eax, ebx
    call 0x45b5d0
    pop ecx
    mov word ptr [ecx+0x814336], ax
    mov byte ptr [ebx+%(age)d], 0
sl_r:
    ret
ty_fix:
    mov ecx, 47
tf_l:
    mov eax, ecx
    shl eax, 5
    test dword ptr [eax+0x860b70], 0xc0000000
    jne tf_n
    mov edx, dword ptr [eax+0x860b80]
    cmp edx, 4
    jb tf_n
    cmp edx, 7
    ja tf_n
    movsx edx, byte ptr [eax+0x860b74]
    cmp edx, 4
    jb tf_e
    cmp edx, 6
    jbe tf_set
tf_e:
    mov edx, 7
tf_set:
    mov dword ptr [eax+0x860b80], edx
tf_n:
    inc ecx
    cmp ecx, 128
    jb tf_l
    ret
fam_heal:
    mov esi, 1
fh_l:
    imul edi, esi, 0x1c
    cmp dword ptr [edi+0x861ff8], 0
    je fh_n
    test dword ptr [edi+0x861ffc], 0x6c
    jne fh_n
    movsx eax, word ptr [edi+0x862006]
    test eax, eax
    jle fh_fix
    imul eax, eax, 0x45c
    cmp word ptr [eax+0x8142f8], -1
    je fh_fix
    cmp word ptr [eax+0x814330], si
    je fh_n
fh_fix:
    mov word ptr [edi+0x862006], 0
    movsx ecx, word ptr [edi+0x862004]
    push ecx
    movsx eax, word ptr [edi+0x862002]
    call 0x415290
    add esp, 4
    cmp eax, -1
    je fh_n
    mov word ptr [edi+0x862006], ax
    imul ecx, eax, 0x45c
    mov word ptr [ecx+0x814326], si
    mov word ptr [ecx+0x814330], si
    mov eax, dword ptr [edi+0x861ff8]
    cdq
    push ecx
    mov ecx, 10
    idiv ecx
    pop ecx
    add eax, 50
    mov word ptr [ecx+0x814328], ax
    or dword ptr [ecx+0x814350], 0x4400
fh_n:
    inc esi
    cmp esi, 10
    jb fh_l
    ret
in_month:
    xor esi, esi
in_l:
    mov edi, esi
    shl edi, 5
    mov eax, dword ptr [edi+0x860b70]
    test eax, 0x40000000
    je in_n
    test eax, 0x80000000
    jne in_n
    call rd_rand
    xor edx, edx
    mov ecx, 24
    div ecx
    test edx, edx
    jne in_n
    call rd_rand
    xor edx, edx
    mov ecx, 6
    div ecx
    test edx, edx
    je in_troop
    cmp edx, 1
    je in_settle
    cmp edx, 2
    je in_gov
    cmp edx, 3
    je in_band
    cmp edx, 4
    je in_cara
    movzx eax, byte ptr [edi+0x860b76]
    shr eax, 2
    sub byte ptr [edi+0x860b76], al
    mov ebx, 9
    jmp in_log
in_troop:
    movzx eax, byte ptr [edi+0x860b76]
    add eax, 5
    cmp eax, 127
    jbe in_t1
    mov eax, 127
in_t1:
    mov byte ptr [edi+0x860b76], al
    mov ebx, 0x1c
    jmp in_log
in_settle:
    movzx eax, byte ptr [edi+0x860b75]
    add eax, 5
    cmp eax, 255
    jbe in_s1
    mov eax, 255
in_s1:
    mov byte ptr [edi+0x860b75], al
    mov ebx, 0x1d
    jmp in_log
in_cara:
    cmp esi, 23
    je in_n
    mov eax, dword ptr [edi+0x860b7c]
    add eax, 25
    cmp eax, 199
    jle in_c1
    mov eax, 199
in_c1:
    mov dword ptr [edi+0x860b7c], eax
    mov ebx, 0x1a
    jmp in_log
in_gov:
    mov eax, 200
    sub eax, dword ptr [edi+0x860b7c]
    sar eax, 2
    add dword ptr [edi+0x860b7c], eax
    mov ebx, 0x1b
    jmp in_log
in_band:
    mov eax, dword ptr [edi+0x860b7c]
    xor edx, edx
    mov ecx, 5
    div ecx
    sub dword ptr [edi+0x860b7c], eax
    movzx eax, byte ptr [edi+0x860b75]
    xor edx, edx
    mov ecx, 10
    div ecx
    sub byte ptr [edi+0x860b75], al
    mov ebx, 0x19
in_log:
    push 0
    push 0
    push esi
    push ebx
    call 0x43a970
    add esp, 16
in_n:
    inc esi
    cmp esi, 0x2d
    jb in_l
    ret
pl_tick:
    mov esi, 0x85a8bc
pt_l:
    cmp word ptr [esi], 4
    jne pt_n
    cmp word ptr [esi+6], 0
    jle pt_n
    dec word ptr [esi+6]
pt_n:
    add esi, 12
    cmp esi, 0x85a970
    jb pt_l
    ret
fp_month:
    xor edi, edi
    xor esi, esi
fpm_l:
    cmp esi, 8
    jb fpm_n
    imul ecx, esi, 0x45c
    cmp word ptr [ecx+0x8142f8], -1
    je fpm_n
    test dword ptr [ecx+0x814350], 0x8000
    je fpm_n
    cmp word ptr [ecx+0x8142fa], 3
    jne fpm_n
    push ebp
    mov ebp, ecx
    inc byte ptr [esi+%(age)d]
    call rd_arrive
    test eax, eax
    jne fpm_pop
    cmp byte ptr [esi+%(age)d], 8
    jb fpm_live
    call rd_end
    jmp fpm_pop
fpm_live:
    test dword ptr [ebp+0x814350], 0x4000
    je fpm_pop
    inc edi
fpm_pop:
    pop ebp
fpm_n:
    inc esi
    cmp esi, 256
    jb fpm_l
    test edi, edi
    jne fp_r
    movsx eax, word ptr [0x85a8b8]
    test eax, eax
    jns fp_c
    xor eax, eax
fp_c:
    inc eax
    mov word ptr [0x85a8b8], ax
    cmp eax, 10
    jb fp_r
    mov word ptr [0x85a8b8], 0
    call rd_rand
    mov edi, eax
    mov ebx, 248
fp_s:
    mov eax, edi
    and eax, 0xff
    cmp eax, 8
    jb fp_n
    imul ecx, eax, 0x45c
    cmp word ptr [ecx+0x8142f8], -1
    je fp_n
    test dword ptr [ecx+0x814350], 0x4000
    je fp_n
    cmp word ptr [ecx+0x8142fa], 3
    je fp_n
    jmp fp_go
fp_n:
    inc edi
    dec ebx
    jnz fp_s
fp_r:
    ret
fp_go:
    mov esi, eax
    mov ebp, ecx
    mov eax, dword ptr [ebp+0x814304]
    cdq
    mov ecx, 1000000
    idiv ecx
    mov ebx, eax
    mov eax, dword ptr [ebp+0x814308]
    cdq
    idiv ecx
    mov edx, eax
    push esi
    xor esi, esi
    mov edi, -1
    xor ecx, ecx
fp_t:
    push ecx
    shl ecx, 5
    test dword ptr [ecx+0x860b70], 0xc0000000
    jne fp_tn
    movsx eax, byte ptr [ecx+0x860b74]
    cmp eax, 3
    jbe fp_to
    cmp eax, 7
    jne fp_tn
fp_to:
    cmp dword ptr [eax*4+0x85a168+128], 1
    jne fp_tn
    mov eax, dword ptr [ecx+0x860b68]
    sub eax, ebx
    jns fp_ax
    neg eax
fp_ax:
    push eax
    mov eax, dword ptr [ecx+0x860b6c]
    sub eax, edx
    jns fp_ay
    neg eax
fp_ay:
    add eax, dword ptr [esp]
    add esp, 4
    cmp eax, 120
    jl fp_tn
    mov eax, dword ptr [ecx+0x860b7c]
    cmp eax, esi
    jle fp_tn
    mov esi, eax
    mov edi, dword ptr [esp]
fp_tn:
    pop ecx
    inc ecx
    cmp ecx, 0x2d
    jb fp_t
    mov eax, edi
    pop esi
    test eax, eax
    js fp_r
    mov word ptr [ebp+0x814338], ax
    mov word ptr [ebp+0x8142fa], 3
    or dword ptr [ebp+0x814350], 0x8000
    and dword ptr [ebp+0x814350], 0xfffffc7f
    mov byte ptr [esi+%(age)d], 0
    movsx ecx, word ptr [ebp+0x814338]
    movsx eax, word ptr [ebp+0x814330]
    push 0
    push ecx
    push eax
    push 0x17
    call 0x43a970
    add esp, 16
    ret
fp_sack:
    test dword ptr [ebp+0x814350], 0x4000
    je fs_r
    pushad
    mov eax, dword ptr [edi+0x860b7c]
    xor edx, edx
    mov ecx, 3
    div ecx
    sub dword ptr [edi+0x860b7c], eax
    imul eax, eax, 50
    movsx ecx, word ptr [ebp+0x814330]
    imul ecx, ecx, 0x1c
    add dword ptr [ecx+0x861ff8], eax
    push 0
    push 0
    push esi
    push 6
    call 0x43a970
    add esp, 16
    call fp_end
    popad
fs_r:
    cmp dword ptr [edi+0x860b80], 7
    jne fs_ret
    push eax
    push ecx
    movsx ecx, byte ptr [edi+0x860b74]
    call own_count
    cmp eax, 1
    pop ecx
    pop eax
    jle fs_no
    push ecx
    mov ecx, edi
    call raid_win
    pop ecx
    jc fs_seven
fs_no:
    cmp esp, 0
    ret
fs_seven:
    cmp eax, eax
fs_ret:
    ret
rd_end:
    test dword ptr [ebp+0x814350], 0x4000
    jne fp_end
    mov word ptr [ebp+0x8142fa], 2
    and dword ptr [ebp+0x814350], 0xffff7cff
    mov ax, word ptr [ebp+0x814336]
    mov word ptr [ebp+0x814338], ax
    ret
rd_arrive:
    pushad
    movsx ebx, word ptr [ebp+0x814338]
    test ebx, ebx
    js ra_no
    cmp ebx, 0x80
    jae ra_no
    mov ecx, ebx
    shl ecx, 5
    mov edi, 1000000
    mov eax, dword ptr [ebp+0x814304]
    cdq
    idiv edi
    sub eax, dword ptr [ecx+0x860b68]
    cdq
    xor eax, edx
    sub eax, edx
    mov esi, eax
    mov eax, dword ptr [ebp+0x814308]
    cdq
    idiv edi
    sub eax, dword ptr [ecx+0x860b6c]
    cdq
    xor eax, edx
    sub eax, edx
    add esi, eax
    cmp esi, 4
    jg ra_no
    movsx eax, byte ptr [ecx+0x860b74]
    movsx edx, word ptr [ebp+0x8142fc]
    lea eax, [edx*8+eax]
    cmp dword ptr [eax*4+0x85a168], 1
    jne ra_end
    test dword ptr [ebp+0x814350], 0x4000
    je ra_settle
    mov eax, dword ptr [ecx+0x860b7c]
    xor edx, edx
    mov edi, 3
    div edi
    sub dword ptr [ecx+0x860b7c], eax
    imul eax, eax, 50
    movsx edx, word ptr [ebp+0x814330]
    imul edx, edx, 0x1c
    add dword ptr [edx+0x861ff8], eax
    movzx eax, byte ptr [ecx+0x860b76]
    shr eax, 2
    sub byte ptr [ecx+0x860b76], al
    push 0
    push 0
    push ebx
    push 6
    call 0x43a970
    add esp, 16
    jmp ra_end
ra_settle:
    cmp ebx, 47
    jb ra_end
    mov edx, dword ptr [ecx+0x860b80]
    cmp edx, 4
    jb ra_end
    cmp edx, 7
    ja ra_end
    push ecx
    mov ecx, ebx
    call is_famhaven
    pop ecx
    jc ra_end
    push ecx
    movsx ecx, byte ptr [ecx+0x860b74]
    call own_count
    pop ecx
    cmp eax, 1
    jle ra_end
    call raid_win
    jnc ra_end
    movsx edx, word ptr [ebp+0x8142fc]
    mov byte ptr [ecx+0x860b74], dl
    cmp edx, 4
    jb ra_t7
    cmp edx, 6
    jbe ra_ts
ra_t7:
    mov edx, 7
ra_ts:
    mov dword ptr [ecx+0x860b80], edx
    mov eax, dword ptr [ecx+0x860b70]
    and eax, 0xfff7ffff
    or eax, 0x20000
    mov dword ptr [ecx+0x860b70], eax
    imul eax, ebx, 0x94
    mov word ptr [eax+0x85bf78], 0
    movsx edx, word ptr [ebp+0x8142fc]
    push 0
    push ebx
    push edx
    push 0x15
    call 0x43a970
    add esp, 16
ra_end:
    call rd_end
    mov dword ptr [esp+28], 1
    popad
    ret
ra_no:
    mov dword ptr [esp+28], 0
    popad
    ret
fp_end:
    mov word ptr [ebp+0x8142fa], 2
    and dword ptr [ebp+0x814350], 0xffff7cff
    movsx eax, word ptr [ebp+0x814330]
    imul eax, eax, 0x1c
    movsx eax, word ptr [eax+0x862002]
    mov word ptr [ebp+0x814336], ax
    mov word ptr [ebp+0x814338], ax
    ret
''' % dict(age=fp_age, cnt=sr_cnt)
L42 = ['rd_month', 'fp_sack', 'own_count', 'raid_win']
c42 = bytes(ks.asm(asm42 + ''.join('.long %s\n' % n for n in L42), code42)[0])
a42 = dict(zip(L42, struct.unpack('<4I', c42[-16:]))); c42 = c42[:-16]; wr(code42, c42)
put(a38['we_tail'], rd(a38['we_tail'], 5), jmp5(a38['we_tail'], a42['rd_month'], 5))
put(0x46A93F, bytes.fromhex('83bf800b860007'), call5(0x46A93F, a42['fp_sack']) + bytes([0x90]) * 2)
T['raids'] = code42
# Last town rule (2026-11-24y, user): no nation may lose its last town. Vanilla arrival capture (0x46B142: garrison
# < 5 -> owner = attacker) and major-town invasion (0x44E5C8) also check own_count(owner) > 1, like the raid code.
# raid_win (2026-11-24z): a minor town falls only if the raider's crew (+0x26) beats its soldiers at half strength
# (soldier byte +0xE x 20 men / 2 - peasants); win -> crew/40 units stay as garrison, loss -> raid ends and the town
# loses crew/40 units. Used by the raid arrival (rd_arrive), the vanilla arrival capture (0x46B142) and the siege.
code55 = alloc(128)
c55 = bytes(ks.asm("""
va:
    cmp word ptr [edx+0x85bf78], 5
    jge 0x46af34
    push eax
    push ecx
    mov ecx, dword ptr [esp+0x34]
    push ecx
    movsx ecx, byte ptr [ecx+0x860b74]
    call %(oc)d
    pop ecx
    cmp eax, 1
    jle va_no
    call %(rw)d
    jnc va_no
    pop ecx
    pop eax
    jmp 0x46b150
va_no:
    pop ecx
    pop eax
    jmp 0x46af34
iv:
    cmp word ptr [ebp+0x85bf78], 5
    jge 0x44e67c
    push eax
    push ecx
    mov eax, dword ptr [esp+0x1c]
    shl eax, 5
    movsx ecx, byte ptr [eax+0x860b74]
    call %(oc)d
    cmp eax, 1
    pop ecx
    pop eax
    jle 0x44e67c
    jmp 0x44e5d6
.long va
.long iv
""" % dict(oc=a42['own_count'], rw=a42['raid_win']), code55)[0])
a55 = dict(zip(('va', 'iv'), struct.unpack('<2I', c55[-8:]))); c55 = c55[:-8]; wr(code55, c55)
put(0x46B142, bytes.fromhex('6683ba78bf8500050f8de4fdffff'), jmp5(0x46B142, a55['va'], 14))
put(0x44E5C8, bytes.fromhex('6683bd78bf8500050f8da6000000'), jmp5(0x44E5C8, a55['iv'], 14))
T['last_town'] = code55

# ---- Bermuda (town 44) loose ends (2026-12-11, research/major_town_audit.md section 6) ----
# * monthly economy loop FUN_00428A30 (0x428F5E) stopped at 44 -> 45 (the wealth average before it stays a 44-town
#   reference value: sum vs 0x1130 = 44 x 100);
# * player land totals for score/retirement (unrolled x4 loops 0x43FDA2, 0x454532, 0x456F71 over town array +0x20)
#   add town 44 after the loop; loop 0x440290 ends one town later;
# * world-map label/tween tables (2 blocks at 0x871AA8 / 0x8722FC, 4 arrays of 3 zoom levels x 44) indexed
#   zoom*44 + town, so Bermuda read the next level's town 0: the 8 arrays move to .pmod with 3 x 45 entries
#   (init FUN_00446050 rewritten, index sites 0x447772 / 0x44736E, 8 base addresses); block headers stay;
# * 14 random major picks `mov ecx,0x2c; idiv ecx` -> 45 (all callers re-check owner/size/flags after the pick).
lbl_new = alloc(2 * 4 * 135 * 4, 4)
code56 = alloc(256)
c56 = bytes(ks.asm("""
li:
    push esi
    push edi
    push ebx
    mov edx, 0x871aa8
    mov ebx, %(n)d
li_blk:
    xor esi, esi
li_z:
    imul ecx, esi, 10
    add ecx, 40
    xor edi, edi
li_t:
    imul eax, esi, 45
    add eax, edi
    shl eax, 2
    add eax, ebx
    mov dword ptr [eax], 0
    mov dword ptr [eax+540], 0xfffffff6
    mov dword ptr [eax+1080], ecx
    mov dword ptr [eax+1620], 0
    inc edi
    cmp edi, 45
    jb li_t
    inc esi
    cmp esi, 3
    jb li_z
    mov dword ptr [edx], 0
    mov dword ptr [edx-0x10], 0xb4
    mov dword ptr [edx-0xc], 0x6e
    mov dword ptr [edx-8], 10
    mov dword ptr [edx-4], 2
    add ebx, 2160
    add edx, 0x854
    cmp edx, 0x872b50
    jb li_blk
    pop ebx
    pop edi
    pop esi
    ret
ls1:
    cmp ecx, 0x85da28
    jl 0x43fd80
    add edx, dword ptr [0x85d900]
    jmp 0x43fdaa
ls2:
    cmp ecx, 0x85da28
    jl 0x454510
    add edx, dword ptr [0x85d900]
    jmp 0x45453a
ls3:
    cmp eax, 0x85da28
    jl 0x456f50
    add ecx, dword ptr [0x85d900]
    jmp 0x456f78
.long li
.long ls1
.long ls2
.long ls3
""" % dict(n=lbl_new), code56)[0])
a56 = dict(zip(('li', 'ls1', 'ls2', 'ls3'), struct.unpack('<4I', c56[-16:]))); c56 = c56[:-16]; wr(code56, c56)
put(0x446050, rd(0x446050, 5), jmp5(0x446050, a56['li'], 5))
put(0x428F5E, bytes.fromhex('83fb2c'), bytes.fromhex('83fb2d'))
put(0x43FDA2, bytes.fromhex('81f928da85007cd6'), jmp5(0x43FDA2, a56['ls1'], 8))
put(0x454532, bytes.fromhex('81f928da85007cd6'), jmp5(0x454532, a56['ls2'], 8))
put(0x456F71, bytes.fromhex('3d28da85007cd8'), jmp5(0x456F71, a56['ls3'], 7))
put(0x440290, bytes.fromhex('81fb00d98500'), bytes.fromhex('81fb94d98500'))
for site in (0x447772, 0x44736E):
    put(site, bytes.fromhex('6bc02c'), bytes.fromhex('6bc02d'))
for k, (site, old) in enumerate(((0x447782, 0x871AAC), (0x44778A, 0x871CBC), (0x4477A7, 0x871ECC), (0x4477B2, 0x8720DC))):
    put(site, struct.pack('<I', old), struct.pack('<I', lbl_new + k * 540))
for k, (site, old) in enumerate(((0x447378, 0x872300), (0x44737E, 0x872510), (0x447388, 0x872720), (0x44738E, 0x872930))):
    put(site, struct.pack('<I', old), struct.pack('<I', lbl_new + 2160 + k * 540))
for site in (0x4097A9, 0x40C3E7, 0x413821, 0x4138E6, 0x44C017, 0x44C2D3, 0x44C50B, 0x460163, 0x460C0B, 0x469617,
             0x46B663, 0x470704, 0x471F53, 0x471FA3):
    put(site, bytes.fromhex('b92c000000'), bytes.fromhex('b92d000000'))
T['bermuda_gaps'] = code56

# ---- Village bombardment mission 0x15 restored, both ways (2026-12-11, user design; research/cut_minigames_audit.md) ----
# Cut NPC mission 0x15 "Bombard Indian village": label (FUN_0044CE60) and outcome (FUN_0044D2E0 0x44E48E..) existed,
# nothing created it. Now:
# * Mayor of a European/Venetian settlement (FUN_0040AE10, first visit, instead of the sugar seedlings 1 in 2 when an
#   Indian village lies within 0x9A half-weighted units): pick a village; a Frigate sails from the settlement
#   (FUN_0044EB10(settlement, village, 6, -1, 0x15)). Interceptor: the nearest Indian major port within 160 units
#   sends an Ocean Barque (Frigate when the Indians hold > 3 majors); otherwise 1 in 2 a War Canoe from the village
#   itself, else a pirate Sloop ("privateer") from the nearest Pirate town (canoe if none). Hunter set-up as in
#   FUN_0044EB10's tail (behaviour 2, +8 = mission ship).
# * Reverse (chief, FUN_0040BA80, first visit, 1 in 2 instead of the war canoe raid) when the Indians hold a major
#   port that is not inland: pick a nearby European/Venetian settlement; the war party sails from the Indian major
#   port nearest to it (Ocean Barque / Frigate as above); the settlement's owner sends the hunters (vanilla 4th arg).
# * Outcome: stopped -> village (or settlement) saved + reward flag 0x400 (own text for settlers); arrived ->
#   European/Venetian (owner 7 added): village becomes their settlement (vanilla); Indians: settlement becomes an
#   Indian village (type 5, owner 5). Last-town rule (own_count > 1) applies. Label "Indian war party" for nation 5.
s_bm_in = alloc(192, 4); wr(s_bm_in, b"'The Indians of the nearby villages contest our claim to this land. Our ship stands ready to bombard their village and settle it ourselves.'" + bytes([10, 0]))
s_bm_op = alloc(32, 4); wr(s_bm_op, b' Bombard @CITYNAME.' + bytes([10, 0]))
s_bm_lv = alloc(40, 4); wr(s_bm_lv, b' Leave the Indians in peace.' + bytes([10, 0]))
s_rv_in = alloc(192, 4); wr(s_rv_in, b"'The settlers take more of our land every season. Our brothers in the great city will send a war party across the sea to drive them out.'" + bytes([10, 0]))
s_rv_op = alloc(48, 4); wr(s_rv_op, b' Drive the settlers from @CITYNAME.' + bytes([10, 0]))
s_rv_sv = alloc(112, 4); wr(s_rv_sv, b'The settlers of @CITYNAME have been saved from attack. Your good deed will not go unrewarded.' + bytes([10, 0]))
s_rv_bn = alloc(112, 4); wr(s_rv_bn, b'The Indians have burned the settlement of @CITYNAME and returned the land to their people.' + bytes([10, 0]))
s_rv_lb = alloc(20, 4); wr(s_rv_lb, b'Indian war party' + bytes([0]))
bm_mode = alloc(4, 4)
rv_mode = alloc(4, 4)
code57 = alloc(1600)
c57 = bytes(ks.asm("""
mo:
    pushad
    mov dword ptr [%(bm)d], 0
    mov ebp, dword ptr [esp+0x38]
    movsx eax, byte ptr [ebp+0x860b74]
    cmp eax, 3
    jbe mo_eu
    cmp eax, 7
    jne mo_no
mo_eu:
    call dword ptr [0x6c0304]
    test eax, 1
    jnz mo_no
    xor ebx, ebx
    mov ecx, 47
mo_l:
    mov esi, ecx
    shl esi, 5
    test dword ptr [esi+0x860b70], 0xc0000000
    jne mo_n
    cmp dword ptr [esi+0x860b80], 5
    jne mo_n
    cmp byte ptr [esi+0x860b74], 5
    jne mo_n
    call wdist
    cmp eax, 0x9a
    jge mo_n
    mov dword ptr [esp+ebx*4+0x40], ecx
    inc ebx
    cmp ebx, 4
    jae mo_done
mo_n:
    inc ecx
    cmp ecx, 128
    jb mo_l
mo_done:
    test ebx, ebx
    je mo_no
    mov dword ptr [esp+0x34], ebx
    mov dword ptr [%(bm)d], 1
    push %(bmin)d
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 4
    xor edi, edi
mo_o:
    mov eax, dword ptr [esp+edi*4+0x40]
    push %(bmop)d
    call optline
    inc edi
    cmp edi, ebx
    jb mo_o
    popad
    jmp 0x40b15b
mo_no:
    popad
    push 0x6f87a0
    jmp 0x40b04e
wdist:
    mov eax, dword ptr [esi+0x860b68]
    sub eax, dword ptr [ebp+0x860b68]
    cdq
    xor eax, edx
    sub eax, edx
    mov edi, eax
    mov eax, dword ptr [esi+0x860b6c]
    sub eax, dword ptr [ebp+0x860b6c]
    cdq
    xor eax, edx
    sub eax, edx
    cmp eax, edi
    jge wd1
    xchg eax, edi
wd1:
    shr edi, 1
    add eax, edi
    ret
optline:
    lea eax, [eax+eax*2]
    lea eax, [eax*4+0x8dbd08]
    mov ecx, dword ptr [esp+4]
    sub esp, 12
    mov edx, dword ptr [eax]
    mov dword ptr [esp], edx
    mov edx, dword ptr [eax+4]
    mov dword ptr [esp+4], edx
    mov edx, dword ptr [eax+8]
    mov dword ptr [esp+8], edx
    push ecx
    mov esi, 0x8e9f58
    call 0x4f60b0
    add esp, 16
    ret 4
ml:
    cmp dword ptr [%(bm)d], 0
    je ml_o
    push %(bmlv)d
    jmp 0x40b16c
ml_o:
    push 0x6f8728
    jmp 0x40b16c
ms:
    cmp dword ptr [%(bm)d], 0
    je 0x44eb10
    mov dword ptr [%(bm)d], 0
    mov dword ptr [esp+12], 6
    mov dword ptr [esp+16], -1
    mov dword ptr [esp+20], 0x15
    push dword ptr [esp+20]
    push dword ptr [esp+20]
    push dword ptr [esp+20]
    push dword ptr [esp+20]
    push dword ptr [esp+20]
    call 0x44eb10
    add esp, 20
    cmp eax, -1
    je ms_r
    pushad
    shl eax, 5
    movsx ebp, word ptr [eax+0x85a97c]
    mov edi, dword ptr [esp+0x28]
    mov ebx, 161
    call ind_major
    test esi, esi
    jns ms_sp
    call dword ptr [0x6c0304]
    test eax, 1
    jnz ms_pir
ms_can:
    mov esi, edi
    xor ebx, ebx
    jmp ms_sp
ms_pir:
    call pir_near
    test esi, esi
    js ms_can
    mov ebx, 1
ms_sp:
    push ebx
    push esi
    call 0x414fc0
    add esp, 8
    cmp eax, -1
    je ms_p
    imul ecx, eax, 0x45c
    mov word ptr [ecx+0x8142fa], 2
    mov word ptr [ecx+0x814300], bp
    mov edx, dword ptr [0x85a150]
    mov dword ptr [ecx+0x814340], edx
    mov word ptr [ecx+0x814336], si
    mov word ptr [ecx+0x814338], di
ms_p:
    popad
ms_r:
    ret
ind_major:
    mov eax, edi
    shl eax, 5
    push dword ptr [eax+0x860b68]
    push dword ptr [eax+0x860b6c]
    push 0
    or esi, 0xffffffff
    xor ecx, ecx
im_l:
    mov eax, ecx
    shl eax, 5
    test dword ptr [eax+0x860b70], 0xc0000000
    jne im_n
    cmp byte ptr [eax+0x860b74], 5
    jne im_n
    inc dword ptr [esp]
    mov edx, dword ptr [eax+0x860b68]
    sub edx, dword ptr [esp+8]
    jns im_a
    neg edx
im_a:
    mov eax, dword ptr [eax+0x860b6c]
    sub eax, dword ptr [esp+4]
    jns im_b
    neg eax
im_b:
    add eax, edx
    cmp eax, ebx
    jge im_n
    mov ebx, eax
    mov esi, ecx
im_n:
    inc ecx
    cmp ecx, 45
    jb im_l
    pop edx
    add esp, 8
    mov ebx, 0x15
    cmp edx, 3
    jle im_r
    mov ebx, 6
im_r:
    ret
pir_near:
    mov eax, edi
    shl eax, 5
    push dword ptr [eax+0x860b68]
    push dword ptr [eax+0x860b6c]
    or esi, 0xffffffff
    mov ebx, 0x7fffffff
    xor ecx, ecx
pn_l:
    mov eax, ecx
    shl eax, 5
    test dword ptr [eax+0x860b70], 0xc0000000
    jne pn_n
    cmp dword ptr [eax+0x860b68], 0
    jle pn_n
    cmp byte ptr [eax+0x860b74], 4
    jne pn_n
    mov edx, dword ptr [eax+0x860b68]
    sub edx, dword ptr [esp+4]
    jns pn_a
    neg edx
pn_a:
    mov eax, dword ptr [eax+0x860b6c]
    sub eax, dword ptr [esp]
    jns pn_b
    neg eax
pn_b:
    add eax, edx
    cmp eax, ebx
    jge pn_n
    mov ebx, eax
    mov esi, ecx
pn_n:
    inc ecx
    cmp ecx, 128
    jb pn_l
    add esp, 8
    ret
cv:
    pushad
    mov dword ptr [%(rv)d], 0
    xor ecx, ecx
    xor edx, edx
cv_m:
    mov eax, ecx
    shl eax, 5
    test dword ptr [eax+0x860b70], 0xc0000000
    jne cv_mn
    cmp byte ptr [eax+0x860b74], 5
    jne cv_mn
    inc edx
cv_mn:
    inc ecx
    cmp ecx, 45
    jb cv_m
    test edx, edx
    je cv_no
    call dword ptr [0x6c0304]
    test eax, 1
    jnz cv_no
    mov ebp, ebx
    xor ebx, ebx
    mov ecx, 47
cv_l:
    mov esi, ecx
    shl esi, 5
    test dword ptr [esi+0x860b70], 0xc0000000
    jne cv_n
    cmp dword ptr [esi+0x860b80], 7
    jne cv_n
    movsx eax, byte ptr [esi+0x860b74]
    cmp eax, 3
    jbe cv_ok
    cmp eax, 7
    jne cv_n
cv_ok:
    call wdist
    cmp eax, 0x9a
    jge cv_n
    mov dword ptr [esp+ebx*4+0x40], ecx
    inc ebx
    cmp ebx, 4
    jae cv_done
cv_n:
    inc ecx
    cmp ecx, 128
    jb cv_l
cv_done:
    test ebx, ebx
    je cv_no
    mov dword ptr [esp+0x38], ebx
    mov dword ptr [%(rv)d], 1
    push %(rvin)d
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 4
    xor edi, edi
cv_o:
    mov eax, dword ptr [esp+edi*4+0x40]
    push %(rvop)d
    call optline
    inc edi
    cmp edi, ebx
    jb cv_o
    popad
    jmp 0x40bc10
cv_no:
    popad
    push 0x6f8358
    jmp 0x40bb05
cs:
    cmp dword ptr [%(rv)d], 0
    je 0x44eb10
    mov dword ptr [%(rv)d], 0
    pushad
    mov edi, dword ptr [esp+0x28]
    mov ebx, 0x7fffffff
    call ind_major
    test esi, esi
    js cs_k
    mov dword ptr [esp+0x24], esi
    mov dword ptr [esp+0x2c], ebx
    mov eax, edi
    shl eax, 5
    movsx eax, byte ptr [eax+0x860b74]
    mov dword ptr [esp+0x30], eax
    mov dword ptr [esp+0x34], 0x15
cs_k:
    popad
    jmp 0x44eb10
os:
    cmp word ptr [edi+0x8142fc], 5
    jne os_o
    push %(rvsv)d
    jmp 0x44e4b3
os_o:
    push 0x703798
    jmp 0x44e4b3
ar:
    mov ax, word ptr [edi+0x8142fc]
    push eax
    push ecx
    mov ecx, dword ptr [esp+0x24]
    shl ecx, 5
    movsx ecx, byte ptr [ecx+0x860b74]
    call %(oc)d
    cmp eax, 1
    pop ecx
    pop eax
    jle 0x44e8bd
    cmp ax, 3
    jle 0x44e4fb
    cmp ax, 7
    je 0x44e4fb
    cmp ax, 5
    jne 0x44e8bd
    mov ebx, dword ptr [esp+0x1c]
    lea ecx, [ebx+ebx*2]
    lea edx, [ecx*4+0x8dbd08]
    sub esp, 12
    mov ecx, dword ptr [edx]
    mov dword ptr [esp], ecx
    mov ecx, dword ptr [edx+4]
    mov dword ptr [esp+4], ecx
    mov ecx, dword ptr [edx+8]
    mov dword ptr [esp+8], ecx
    push %(rvbn)d
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 16
    shl ebx, 5
    mov dword ptr [ebx+0x860b80], 5
    mov byte ptr [ebx+0x860b74], 5
    jmp 0x44e8bd
lb:
    mov edx, eax
    shl edx, 5
    movsx edx, word ptr [edx+0x85a97c]
    imul edx, edx, 0x45c
    cmp word ptr [edx+0x8142fc], 5
    jne lb_o
    push %(rvlb)d
    jmp 0x44cfc9
lb_o:
    push 0x7042e8
    jmp 0x44cfc9
.long mo
.long ml
.long ms
.long cv
.long cs
.long os
.long ar
.long lb
""" % dict(bm=bm_mode, rv=rv_mode, bmin=s_bm_in, bmop=s_bm_op, bmlv=s_bm_lv, rvin=s_rv_in, rvop=s_rv_op,
           rvsv=s_rv_sv, rvbn=s_rv_bn, rvlb=s_rv_lb, oc=a42['own_count']), code57)[0])
L57 = ['mo', 'ml', 'ms', 'cv', 'cs', 'os', 'ar', 'lb']
a57 = dict(zip(L57, struct.unpack('<8I', c57[-32:]))); c57 = c57[:-32]; wr(code57, c57)
put(0x40B049, bytes.fromhex('68a0876f00'), jmp5(0x40B049, a57['mo'], 5))
put(0x40B167, bytes.fromhex('6828876f00'), jmp5(0x40B167, a57['ml'], 5))
put(0x40B20E, bytes.fromhex('e8fd380400'), call5(0x40B20E, a57['ms']))
put(0x40BB00, bytes.fromhex('6858836f00'), jmp5(0x40BB00, a57['cv'], 5))
put(0x40BCD6, bytes.fromhex('e8352e0400'), call5(0x40BCD6, a57['cs']))
put(0x44E4AE, bytes.fromhex('6898377000'), jmp5(0x44E4AE, a57['os'], 5))
put(0x44E4EA, bytes.fromhex('668b87fc428100663d03000f8fc2030000'), jmp5(0x44E4EA, a57['ar'], 17))
put(0x44CFC4, bytes.fromhex('68e8427000'), jmp5(0x44CFC4, a57['lb'], 5))
T['village_bombard'] = code57

# ---- Boarding Platform: 9th shipwright upgrade (2026-11-24e, FINDINGS 24c) ----
# Cut upgrade (only upgrade_boardingplatform.dds / ship_upgrade_boarding_platform.dds were shipped). Upgrade index 8,
# ship upgrade bit 0x100 (+0x2C short; vanilla uses bits 0-7, AI ships only get 1 << rand&7).
#  * towns offer (town + 0x85BF74[town]) % 9 instead of & 7 (0x40642F tavern hint, 0x410200, 0x410F99 shipwright,
#    0x4449D5 town info). Price is per ship (FUN_004D8B30), names [UPGRADE]/[UPGRADED] value 8 in Txtv.INI.
#  * icons: the 8 icon textures (0xC0-byte objects from 0x8D74D8, loaded at 0x42B507..0x42B640, drawn by 5 loops that
#    end at 0x8D7AD8) are moved to a 9-slot array in .pmod (vtable 0x6FD14C set before the loads); slot 8 loads
#    upgrade_boardingPlatform.dds (0x42B645 hook).
#  * effect, ship boardings only (duel calls 0x4799A6, 0x47FCAB) when the flagship (ship 0) has it: the enemy crew
#    argument loses 5% (at least 1), and during that duel the pistol's step advance (0x41E725: both fighters start
#    p steps further, p = pistol level) gets one extra step.
icons9 = alloc(9 * 0xC0, 16)
bp_flag = alloc(4, 4)
bp_ret = alloc(4, 4)
s_bpicon = alloc(32, 4); wr(s_bpicon, b'upgrade_boardingPlatform.dds' + bytes([0]))
code43 = alloc(384)
asm43 = '''
m9_edx:
    push eax
    push ecx
    mov eax, edx
    and eax, 0x7fffffff
    xor edx, edx
    mov ecx, 9
    div ecx
    pop ecx
    pop eax
    test edx, edx
    ret
m9_esi:
    push eax
    push ecx
    push edx
    mov eax, esi
    and eax, 0x7fffffff
    xor edx, edx
    mov ecx, 9
    div ecx
    mov esi, edx
    pop edx
    pop ecx
    pop eax
    test esi, esi
    ret
ic_init:
    push eax
    push ecx
    mov eax, %(ic)d
    mov ecx, 9
ic_l:
    mov dword ptr [eax], 0x6fd14c
    inc dword ptr [0x727444]
    add eax, 0xc0
    dec ecx
    jnz ic_l
    pop ecx
    pop eax
    mov ecx, dword ptr [0x8ea008]
    ret
ic_ninth:
    push 0
    push 0
    push 0
    push 0
    push -1
    push 0
    push 0
    push 0
    push 0
    push dword ptr [0x8ea008]
    mov eax, %(bpi)d
    mov ecx, %(ic8)d
    call 0x4bdca0
    jmp 0x46baa0
bp_duel:
    test word ptr [0x814324], 0x100
    je bp_plain
    push eax
    push ecx
    push edx
    mov eax, dword ptr [esp+0x1c]
    cmp eax, 1
    jle bp_k
    mov ecx, 20
    cdq
    idiv ecx
    test eax, eax
    jne bp_s
    mov eax, 1
bp_s:
    sub dword ptr [esp+0x1c], eax
bp_k:
    pop edx
    pop ecx
    pop eax
    pop dword ptr [%(ret)d]
    mov dword ptr [%(flag)d], 1
    call 0x41b1d0
    mov dword ptr [%(flag)d], 0
    push dword ptr [%(ret)d]
    ret
bp_plain:
    jmp 0x41b1d0
bp_step:
    mov dl, byte ptr [0x869b21]
    cmp dword ptr [%(flag)d], 0
    je bp_sr
    inc dl
bp_sr:
    ret
''' % dict(ic=icons9, ic8=icons9 + 8 * 0xC0, bpi=s_bpicon, ret=bp_ret, flag=bp_flag)
L43 = ['m9_edx', 'm9_esi', 'ic_init', 'ic_ninth', 'bp_duel', 'bp_step']
c43 = bytes(ks.asm(asm43 + ''.join('.long %s\n' % n for n in L43), code43)[0])
a43 = dict(zip(L43, struct.unpack('<6I', c43[-24:]))); c43 = c43[:-24]; wr(code43, c43)
for site, reg in ((0x40642F, 'edx'), (0x410200, 'esi'), (0x410F99, 'edx'), (0x4449D5, 'esi')):
    put(site, rd(site, 6), call5(site, a43['m9_' + reg]) + bytes([0x90]))
# tavern rumour (FUN_00406210) has two more '& 7' copies (2026-11-24): the town search loop (0x4063C2, ecx) and the
# '@UPGRADED' line (0x40646F, edx); without them the rumour could name another upgrade than the shipwright sells.
code45 = alloc(32)
c45 = bytes(ks.asm('''
    push eax
    push edx
    mov eax, ecx
    and eax, 0x7fffffff
    xor edx, edx
    mov ecx, 9
    div ecx
    mov ecx, edx
    pop edx
    pop eax
    test ecx, ecx
    ret
''', code45)[0]); wr(code45, c45)
put(0x4063C2, rd(0x4063C2, 6), call5(0x4063C2, code45) + bytes([0x90]))
# shipwright offer button (FUN_004D93F0: switch on 1 << upgrade; > 64 -> default 'button_bronzeCannon.kfm' at
# 0x4D947C, so the Boarding Platform showed the bronze cannon). cl = upgrade: 8 -> button_boardingplatform.kfm (Pak9).
s_bpbtn = alloc(32, 4); wr(s_bpbtn, b'button_boardingplatform.kfm' + bytes([0]))
code46 = alloc(32)
c46 = bytes(ks.asm('''
    mov ebx, 0x70e9c4
    cmp cl, 8
    jne bb_r
    mov ebx, %d
bb_r:
    jmp 0x4d9481
''' % s_bpbtn, code46)[0]); wr(code46, c46)
put(0x4D947C, bytes.fromhex('bbc4e97000'), jmp5(0x4D947C, code46, 5))
T['bp_button'] = code46

# ---- Venice conquest keeps a major town major; Letter of Marque + bounty on the status screen (2026-11-24g) ----
# * Invasion capture (mission 7 arrival, FUN_0044D2E0 0x44E628): vanilla sets a major town's TYPE = the new owner, which
#   for Venice (7) made it a settlement (mayor, settlement model, troop deliveries never landing). Venice keeps the
#   town's European type 0-3; a captured haven/village/mission (4-6) becomes 0 (Venice uses the Spanish scenes).
# * Status screen (0x440E4A): rank byte 1 (Letter of Marque) never showed a bounty; a nation that gave you a letter
#   and is now hostile shows 'Letter of Marque, N,000 gold reward' like the other rows do.
s_lmb = alloc(48, 4); wr(s_lmb, b'Letter of Marque, @NUM,000 gold reward ' + bytes([0]))
code47 = alloc(96)
c47 = bytes(ks.asm("""
cap_type:
    movsx eax, al
    cmp eax, 7
    jne ct_st
    mov eax, dword ptr [esi+0x860b80]
    cmp eax, 3
    jbe ct_st
    xor eax, eax
ct_st:
    mov dword ptr [esi+0x860b80], eax
    jmp 0x44e631
lm_text:
    movsx ecx, word ptr [ebx-0x10]
    test ecx, ecx
    jge lm_plain
    neg ecx
    push ecx
    push %d
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 8
    jmp lm_back
lm_plain:
    push 0x6ffaa8
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 4
lm_back:
    push 0
    jmp 0x440e59
.long cap_type
.long lm_text
""" % s_lmb, code47)[0])
a47 = dict(zip(('cap_type', 'lm_text'), struct.unpack('<2I', c47[-8:]))); c47 = c47[:-8]; wr(code47, c47)
put(0x44E628, bytes.fromhex('0fbec08986800b8600'), jmp5(0x44E628, a47['cap_type'], 9))
put(0x440E4A, rd(0x440E4A, 15), jmp5(0x440E4A, a47['lm_text'], 15))
T['cap_type_lm'] = code47

# ---- Venetian uniform in governor scenes + tavern news from the recent log (2026-11-24h) ----
# * Governor scenes FUN_00482E60 (0x48373E) / FUN_00483B70 (0x483C78): a town owned by nation >= 4 dressed the player
#   as (rank 0, nation [0x869AA8]); un_hook fixed that only when the *current* town was Venetian, so the promotion
#   replayed from the status screen (which lends the promotion town nation 7 for the scene) showed no rank markings.
#   A Venetian scene town now passes Venice's rank (byte 0x869A96, max 9) and nation 7.
# * Tavern 'latest happenings' (FUN_00406F60 0x407111) used only the newest log entry (skipping one '#' visit), so
#   world events (Silver train, treasure fleet, smuggler, famous pirate raids, plague, gold, wars ...) were drowned by
#   the player's own entries. The bartender now tells the newest of the last 12 entries that is world news.
code48 = alloc(224)
c48 = bytes(ks.asm("""
gv_a:
    cmp al, 7
    movsx eax, byte ptr [0x869a73]
    movsx ecx, word ptr [0x869aa8]
    jne gv_a_back
    push eax
    push 7
    movzx eax, byte ptr [0x869a96]
    cmp eax, 9
    jbe gv_a_ok
    mov eax, 9
gv_a_ok:
    push eax
    mov ebx, dword ptr [edi*4+0x8bebc8]
    call 0x4bcd90
    jmp 0x483aab
gv_a_back:
    jmp 0x48374c
gv_b:
    cmp cl, 7
    movsx eax, byte ptr [0x869a73]
    movsx ecx, word ptr [0x869aa8]
    jne gv_b_back
    push eax
    push 7
    movzx eax, byte ptr [0x869a96]
    cmp eax, 9
    jbe gv_b_ok
    mov eax, 9
gv_b_ok:
    push eax
    call 0x4bcd90
    pop esi
    pop ebx
    ret
gv_b_back:
    jmp 0x483c86
tn:
    push eax
    push edx
    mov edx, edi
    mov ecx, 12
tn_loop:
    test edx, edx
    js tn_van
    imul eax, edx, 0x1c
    movzx eax, byte ptr [eax+0x862d10]
    cmp eax, 0x40
    jb tn_low
    cmp eax, 0x43
    jbe tn_hit
    jmp tn_next
tn_low:
    cmp eax, 0x20
    jae tn_next
    bt dword ptr [tn_mask], eax
    jc tn_hit
tn_next:
    dec edx
    dec ecx
    jnz tn_loop
tn_van:
    pop edx
    pop eax
    mov ecx, edi
    imul ecx, ecx, 0x1c
    cmp byte ptr [ecx+0x862d10], 0x23
    jne tn_back
    dec edi
    jmp tn_back
tn_hit:
    mov edi, edx
    pop edx
    pop eax
    imul ecx, edi, 0x1c
tn_back:
    jmp 0x407120
tn_mask:
.long %d
.long gv_a
.long gv_b
.long tn
""" % 0x3fff97d8, code48)[0])
a48 = dict(zip(('gv_a', 'gv_b', 'tn'), struct.unpack('<3I', c48[-12:]))); c48 = c48[:-12]; wr(code48, c48)
put(0x48373E, bytes.fromhex('0fbe05739a86000fbf0da89a8600'), jmp5(0x48373E, a48['gv_a'], 14))
put(0x483C78, bytes.fromhex('0fbe05739a86000fbf0da89a8600'), jmp5(0x483C78, a48['gv_b'], 14))
put(0x407111, bytes.fromhex('8bcf6bc91c80b9102d86002375014f'), jmp5(0x407111, a48['tn'], 15))
T['venice_uniform_tavern_news'] = code48

# ---- Warnings before world events; raiders resolve on arrival; absent pirates (2026-11-24i) ----
# New log codes (unused 0x16-0x18 of the 3..0x45 text switches; logbook FUN_0043B8E0 @0x43B931, tavern gossip
# FUN_0043AA10 @0x43AA5B), told by the bartender (tavern news mask):
#   0x16 (town)              strange fever reported: the plague (world event 4) now waits 3-5 months after it
#                            (entry +6 = months of grace, pl_tick; resolver 0x460AC1 skips it meanwhile), time to bring
#                            an Indian medicine man (chief escort) before it can strike
#   0x17 (famous id, town)   a famous pirate sails to raid a town (replaces 0x43 at raid start)
#   0x18 (town, nation)      raiders sail against a settlement
# Haven visit (FUN_0040A670 search 0x40A6A1) and haven menu (FUN_00410D30 search 0x4113E8, 2026-11-24n): a famous
# pirate is home only if his ship is not out raiding and is within 8 map units of his haven (unspawned ships count
# as home); fp_away is shared, so the menu ('Talk to the Captain') and the dialogue agree.
s_w16a = alloc(48, 4); wr(s_w16a, b'a strange fever is spreading in @CITYNAME' + bytes([0]))
s_w17a = alloc(48, 4); wr(s_w17a, b'@TOP10 is sailing to raid @CITYNAME' + bytes([0]))
s_w18a = alloc(64, 4); wr(s_w18a, b'@NATIONALITY raiders are gathering to strike @CITYNAME' + bytes([0]))
s_w16b = alloc(40, 4); wr(s_w16b, b'Strange fever reported in @CITYNAME.' + bytes([0]))
s_w17b = alloc(40, 4); wr(s_w17b, b'@TOP10 sails to raid @CITYNAME.' + bytes([0]))
s_w18b = alloc(56, 4); wr(s_w18b, b'@NATIONALITY raiders gather to strike @CITYNAME.' + bytes([0]))
s_w19a = alloc(48, 4); wr(s_w19a, b'bandits have raided the road to @CITYNAME' + bytes([0]))
s_w1aa = alloc(48, 4); wr(s_w1aa, b'a trade caravan has reached @CITYNAME' + bytes([0]))
s_w1ba = alloc(48, 4); wr(s_w1ba, b'a new Governor came overland to @CITYNAME' + bytes([0]))
s_w19b = alloc(40, 4); wr(s_w19b, b'Bandits raid the road to @CITYNAME.' + bytes([0]))
s_w1ab = alloc(40, 4); wr(s_w1ab, b'Trade caravan reaches @CITYNAME.' + bytes([0]))
s_w1bb = alloc(48, 4); wr(s_w1bb, b'New Governor arrives overland in @CITYNAME.' + bytes([0]))
s_w1ca = alloc(56, 4); wr(s_w1ca, b'a troop column has marched overland into @CITYNAME' + bytes([0]))
s_w1da = alloc(48, 4); wr(s_w1da, b'settlers have come overland to @CITYNAME' + bytes([0]))
s_w1cb = alloc(48, 4); wr(s_w1cb, b'Troop column marches into @CITYNAME.' + bytes([0]))
s_w1db = alloc(48, 4); wr(s_w1db, b'Settlers arrive overland in @CITYNAME.' + bytes([0]))
s_gwar = alloc(40, 4); wr(s_gwar, b'@NATION is at war with @NATION' + bytes([0]))
s_gpea = alloc(56, 4); wr(s_gpea, b'@NATION and @NATION have signed a peace treaty' + bytes([0]))
code49 = alloc(1536)
def one_town(pre, a, strs, end):
    pr = '    mov esi, 0x8e9f58\n    call 0x4f60b0\n'
    return ''.join(pre + '_%s:\n' % k + _w_city(a) + '    push %s\n' % st + pr + '    add esp, 16\n    jmp %s\n' % end
                   for k, st in zip(('19', '1a', '1b', '1c', '1d'), strs))
def _w_city(reg, table=0x8dbd08):   # push a 3-dword @CITYNAME/@TOP10 record (town/identity in reg); clobbers ecx, edx
    return ('    sub esp, 12\n    lea ecx, [%s+%s*2]\n    lea ecx, [ecx*4+%#x]\n    mov edx, dword ptr [ecx]\n'
            '    mov dword ptr [esp], edx\n    mov edx, dword ptr [ecx+4]\n    mov dword ptr [esp+4], edx\n'
            '    mov edx, dword ptr [ecx+8]\n    mov dword ptr [esp+8], edx\n') % (reg, reg, table)
def texts(pre, a, b, strs, end):
    pr = '    mov esi, 0x8e9f58\n    call 0x4f60b0\n'
    return (pre + '_16:\n' + _w_city(a) + '    push %s\n' % strs[0] + pr + '    add esp, 16\n    jmp %s\n' % end +
            pre + '_17:\n' + _w_city(b) + _w_city(a, 0x8cb100) + '    push %s\n' % strs[1] + pr +
            '    add esp, 28\n    jmp %s\n' % end +
            pre + '_18:\n' + _w_city(a) + '    push %s\n    push %s\n' % (b, strs[2]) + pr +
            '    add esp, 20\n    jmp %s\n' % end)
asm49 = """
gs_sw:
    movsx ecx, byte ptr [ecx+0x862d10]
    cmp ecx, 0x16
    je gs_16
    cmp ecx, 0x17
    je gs_17
    cmp ecx, 0x18
    je gs_18
    cmp ecx, 0x19
    je gs_19
    cmp ecx, 0x1a
    je gs_1a
    cmp ecx, 0x1b
    je gs_1b
    cmp ecx, 0x1c
    je gs_1c
    cmp ecx, 0x1d
    je gs_1d
    cmp ecx, 0x10
    je gs_war
    cmp ecx, 0x12
    je gs_pea
    add ecx, -3
    jmp 0x43aa65
""" + texts('gs', 'esi', 'eax', (s_w16a, s_w17a, s_w18a), '0x43b740') + one_town('gs', 'esi', (s_w19a, s_w1aa, s_w1ba, s_w1ca, s_w1da), '0x43b740') + """
ds_sw:
    movsx eax, byte ptr [ebx+0x862d10]
    add esp, 0xc
    cmp eax, 0x16
    je ds_16
    cmp eax, 0x17
    je ds_17
    cmp eax, 0x18
    je ds_18
    cmp eax, 0x19
    je ds_19
    cmp eax, 0x1a
    je ds_1a
    cmp eax, 0x1b
    je ds_1b
    cmp eax, 0x1c
    je ds_1c
    cmp eax, 0x1d
    je ds_1d
    add eax, -3
    jmp 0x43b93e
ds_17:
    mov eax, dword ptr [ebx+0x862d18]
    jmp ds_17b
ds_18:
    mov eax, dword ptr [ebx+0x862d18]
    jmp ds_18b
""" + texts('ds', 'edi', 'eax', (s_w16b, s_w17b, s_w18b), '0x43c8a5').replace('ds_17:', 'ds_17b:').replace('ds_18:', 'ds_18b:') + one_town('ds', 'edi', (s_w19b, s_w1ab, s_w1bb, s_w1cb, s_w1db), '0x43c8a5') + """
pg:
    cmp word ptr [ebp+4], -1
    jne pg_skip
    cmp word ptr [ebp], 4
    jne pg_go
    cmp word ptr [ebp+6], 0
    jg pg_skip
pg_go:
    jmp 0x460acc
pg_skip:
    jmp 0x460be6
gs_war:
    push """ + str(s_gwar) + """
    jmp gs_pair
gs_pea:
    push """ + str(s_gpea) + """
gs_pair:
    mov eax, esi
    and eax, 0xf
    mov ecx, esi
    sar ecx, 4
    and ecx, 0xf
    pop edx
    push eax
    push ecx
    push edx
    mov esi, 0x8e9f58
    call 0x4f60b0
    add esp, 12
    jmp 0x43b740
hv:
    cmp edx, dword ptr [esp+0x94]
    jne hv_back
    call fp_away
    jc hv_back
    mov esi, ecx
hv_back:
    jmp 0x40a6ac
mh:
    movsx edi, word ptr [eax]
    cmp edi, esi
    jne mh_back
    call fp_away
    jc mh_back
    mov dword ptr [esp+0x1c], ecx
    mov dword ptr [esp+0x14], edx
mh_back:
    jmp 0x4113f7
fp_away:
    pushad
    movsx edx, word ptr [eax+4]
    test edx, edx
    jle fa_home
    imul edx, edx, 0x45c
    cmp word ptr [edx+0x8142f8], -1
    je fa_home
    cmp word ptr [edx+0x814330], cx
    jne fa_home
    test dword ptr [edx+0x814350], 0x8000
    jne fa_away
    movsx ebx, word ptr [eax]
    shl ebx, 5
    mov edi, edx
    mov ecx, 1000000
    mov eax, dword ptr [edi+0x814304]
    cdq
    idiv ecx
    sub eax, dword ptr [ebx+0x860b68]
    cdq
    xor eax, edx
    sub eax, edx
    mov esi, eax
    mov eax, dword ptr [edi+0x814308]
    cdq
    idiv ecx
    sub eax, dword ptr [ebx+0x860b6c]
    cdq
    xor eax, edx
    sub eax, edx
    add eax, esi
    cmp eax, 8
    jg fa_away
fa_home:
    popad
    clc
    ret
fa_away:
    popad
    stc
    ret
"""
L49 = ['gs_sw', 'ds_sw', 'pg', 'hv', 'mh']
c49 = bytes(ks.asm(asm49 + ''.join('.long %s\n' % n for n in L49), code49)[0])
a49 = dict(zip(L49, struct.unpack('<5I', c49[-20:]))); c49 = c49[:-20]; wr(code49, c49)
put(0x43AA5B, bytes.fromhex('0fbe89102d860083c1fd'), jmp5(0x43AA5B, a49['gs_sw'], 10))
put(0x43B931, bytes.fromhex('0fbe83102d860083c0fd83c40c'), jmp5(0x43B931, a49['ds_sw'], 13))
put(0x460AC1, bytes.fromhex('66837d04ff0f851a010000'), jmp5(0x460AC1, a49['pg'], 11))
put(0x40A6A1, bytes.fromhex('3b94249400000075028bf1'), jmp5(0x40A6A1, a49['hv'], 11))
put(0x4113E8, bytes.fromhex('0fbf383bfe7508894c241c89542414'), jmp5(0x4113E8, a49['mh'], 15))   # haven menu (FUN_00410D30)
T['warnings_haven'] = code49

# Haven raid (FUN_0040A670 @0x40AB1F: FUN_0044EB10(haven, target, 1, OWNER, 6)): the 4th argument is the hunter
# nation (FINDINGS 24d) and vanilla passes the haven's own nation, so Pirate hunters spawn at the Pirate town nearest
# the target and chase the raider - for a target next to the haven (Sydneystown -> Florida Keys) they spawn on top
# of it and the raid vanished at once (2026-11-24n). The target's owner now sends the hunters (defenders intercept).
code50 = alloc(32)
c50 = bytes(ks.asm("""
    mov edx, dword ptr [esp+eax*4+0x18]
    mov ecx, edx
    shl ecx, 5
    movsx ecx, byte ptr [ecx+0x860b74]
    jmp 0x40ab11
""", code50)[0]); wr(code50, c50)
put(0x40AB06, bytes.fromhex('0fbe8d740b86008b548418'), jmp5(0x40AB06, code50, 11))
T['haven_raid_hunters'] = code50

# AI route failure (FUN_00467F90 @0x46B51A): the pathfinder FUN_004750C0 floods from the destination through cells
# with piratemap == 0 (pure water, no 0x74DE48 bit 2) until it touches the ship's cell; no route -> the ship is
# deleted (FUN_00414C00), famous ships (0x400) are teleported. A port whose only water neighbour is a land-locked
# inlet (random haven Sydneystown, cell (228,178): inlet (229,178), open water from (227,180)) therefore lost every
# ship it launched at once - the player's haven raid never appeared (2026-11-24o). Now a non-famous ship that is
# not yet in open water (nav grid 0x72CD80 < 2) moves to the nearest open-water cell (nav >= 2, piratemap 0) within
# 8 cells and routes from there next tick (2026-11-24q: first the route is retried with a band of 90, see code52;
# 2026-11-24s: famous ships are relocated to open water too, and only teleported if there is none within 8 cells). A ship in open water whose route still fails (destination is such a port)
# is put into the port like the famous ships if within 12 cells of it, else deleted as before (no loop).
# Exit-cell check over Save1: only minor towns 65 (Sydneystown), 87 and 98 are cut off; all major ports connect.
pf_slack = alloc(4, 4)
code51 = alloc(512)
c51 = bytes(ks.asm("""
    pushad
    mov dword ptr [%(sl)d], 90
    mov eax, dword ptr [ebp+0x81430c]
    push dword ptr [esp+0x48]
    push dword ptr [esp+0x44]
    push ebx
    push edi
    push dword ptr [esp+0xac]
    call 0x4750c0
    add esp, 0x14
    mov dword ptr [%(sl)d], 0
    cmp eax, -1
    je pf_still
    mov dword ptr [ebp+0x81433c], eax
    popad
    jmp 0x46b553
pf_still:
    popad
    pushad
    mov ecx, 1000000
    mov eax, dword ptr [ebp+0x814304]
    cdq
    idiv ecx
    mov esi, eax
    mov eax, dword ptr [ebp+0x814308]
    cdq
    idiv ecx
    mov edi, eax
    cmp esi, 0
    jl pf_del
    cmp esi, 461
    jg pf_del
    cmp edi, 0
    jl pf_del
    cmp edi, 292
    jg pf_del
    imul eax, esi, 293
    add eax, edi
    cmp byte ptr [eax+0x72cd80], 2
    jge pf_del
    mov ebx, 1
pf_r:
    mov ecx, ebx
    neg ecx
pf_x:
    mov edx, ebx
    neg edx
pf_y:
    push edx
    add edx, edi
    lea eax, [esi+ecx]
    cmp eax, 0
    jl pf_ny
    cmp eax, 461
    jg pf_ny
    cmp edx, 0
    jl pf_ny
    cmp edx, 292
    jg pf_ny
    imul eax, eax, 293
    add eax, edx
    cmp byte ptr [eax+0x72cd80], 2
    jl pf_ny
    cmp byte ptr [eax+0x7b10a0], 0
    jne pf_ny
    test byte ptr [eax+0x74de48], 2
    jne pf_ny
    lea eax, [esi+ecx]
    imul eax, eax, 1000000
    add eax, 500000
    mov dword ptr [ebp+0x814304], eax
    imul edx, edx, 1000000
    add edx, 500000
    mov dword ptr [ebp+0x814308], edx
    pop edx
    mov dword ptr [ebp+0x81433c], 0
    popad
    jmp 0x46b553
pf_ny:
    pop edx
    inc edx
    cmp edx, ebx
    jle pf_y
    inc ecx
    cmp ecx, ebx
    jle pf_x
    inc ebx
    cmp ebx, 8
    jle pf_r
pf_del:
    test dword ptr [esp+28], 0x400
    je pf_near
    popad
    jmp 0x46b523
pf_near:
    mov eax, dword ptr [esp]
    sub eax, esi
    cdq
    xor eax, edx
    sub eax, edx
    mov ecx, eax
    mov eax, dword ptr [esp+0x10]
    sub eax, edi
    cdq
    xor eax, edx
    sub eax, edx
    add eax, ecx
    cmp eax, 12
    jg pf_kill
    popad
    jmp 0x46b523
pf_kill:
    popad
    jmp 0x46b634
""" % dict(sl=pf_slack), code51)[0]); wr(code51, c51)
# pathfinder search band (FUN_004750C0 0x475477: edi = slack 20/30/40, budget = distance/2 + slack, narrowed to
# closest + slack): raised to [pf_slack] while code51 retries a failed route (Florida Keys -> Santiago from the Cuban
# north-coast shallows needs ~60; the 1024-entry flood queue holds).
code52 = alloc(48)
c52 = bytes(ks.asm("""
    mov ecx, dword ptr [%d]
    cmp edi, ecx
    jge sk
    mov edi, ecx
    mov dword ptr [esp+0x14], edi
sk:
    mov ecx, dword ptr [esp+0x48]
    mov eax, ebx
    jmp 0x47547d
""" % pf_slack, code52)[0]); wr(code52, c52)
put(0x475477, bytes.fromhex('8b4c24488bc3'), jmp5(0x475477, code52, 6))
put(0x46B51A, bytes.fromhex('f6c4040f8411010000'), jmp5(0x46B51A, code51, 9))
T['route_fail_relocate'] = code51

# Hunter with nothing to hunt (FUN_00467F90 @0x46AE0B): a behaviour-2 ship that finds no ship of a nation at war
# with it anywhere has its slot wiped directly (type = -1, the famous table keeps pointing at it). Vanilla Pirates
# are always at war with the four Europeans, but since the Pirates joined diplomacy (12e) they can be at peace with
# nearly everyone (Save1: war only with the Dutch, 0 ships, and Jesuits, 1 ship), so famous pirates leaving port were
# wiped (Lafitte twice, 2026-11-24s). Famous ships (0x4000) now head home instead (flag 0x80, destination = home,
# like the haven's '(at sea)' recall), with the same register set-up as the head-home branch at 0x46ADE4.
code53 = alloc(96)
c53 = bytes(ks.asm("""
    test dword ptr [ebp+0x814350], 0x4000
    jne nt_home
    mov word ptr [ebp+0x8142f8], 0xffff
    jmp 0x46ae14
nt_home:
    or dword ptr [ebp+0x814350], 0x80
    movsx eax, word ptr [ebp+0x814336]
    mov word ptr [ebp+0x814338], ax
    shl eax, 5
    mov edi, dword ptr [eax+0x860b68]
    mov ebx, dword ptr [eax+0x860b6c]
    or esi, 0xffffffff
    jmp 0x46ae14
""", code53)[0]); wr(code53, c53)
put(0x46AE0B, bytes.fromhex('66c785f8428100ffff'), jmp5(0x46AE0B, code53, 9))
T['famous_no_target_home'] = code53

# Barmaid news (2026-11-24t): the bartender never tells world events (the tavern intro line does, 0x407111, but it is
# easy to miss). The barmaid (FUN_00406F60 0x4083A8, before her 1/3 special-ship tip and her random topics) now first
# tells the newest world-news log entry among the last 12 that she has not told yet ("'Have you heard - <gossip
# text, FUN_0043AA10>?' the barmaid whispers."), then marks it told (bm_told = index + 1, reset when the log is
# shorter, e.g. after loading). Same news codes as the tavern intro (mask 0xFFF97D8 + 0x40-0x43).
s_bm1 = alloc(24, 4); wr(s_bm1, b"'Have you heard - " + bytes([0]))
s_bm2 = alloc(32, 4); wr(s_bm2, b"?' the barmaid whispers." + bytes([10, 0]))
# 2026-11-24v: priority instead of newest (one barmaid talk per visit): rank 0 plague/fever, 1 raids, 2 wars/treaties/
# captures/amnesty, 3 Silver train/famous pirate sails out/gold, 4 inland news; ties -> newest. No treasure fleet
# (she tips it herself), no pirate/Indian town attacks (too common). Told entries are remembered in a 1024-bit set
# (log index & 0x3FF), cleared when the log gets shorter (load / new game).
BM_RANK = {4: 0, 0x16: 0, 0x17: 1, 0x18: 1,          # 2026-11-24w: wars/treaties/captures dropped (the game notifies)
           0x41: 3, 0x43: 3, 0xC: 3, 0x19: 4, 0x1A: 4, 0x1B: 4, 0x1C: 4, 0x1D: 4}
bm_rank = alloc(0x50, 4); wr(bm_rank, bytes(BM_RANK.get(c, 0xFF) for c in range(0x50)))
bm_bits = alloc(128, 4)
bm_cnt = alloc(4, 4)
code54 = alloc(256)
c54 = bytes(ks.asm("""
    mov dword ptr [esp+0x18], ebp
    pushad
    mov ecx, dword ptr [0x85a100]
    cmp ecx, dword ptr [%(cnt)d]
    jae bm_c
    push ecx
    mov edi, %(bits)d
    xor eax, eax
    mov ecx, 32
    rep stosd
    pop ecx
bm_c:
    mov dword ptr [%(cnt)d], ecx
    lea edx, [ecx-1]
    mov ebx, 12
    or esi, 0xffffffff
    mov edi, 0x100
bm_l:
    test edx, edx
    js bm_done
    imul eax, edx, 0x1c
    movzx eax, byte ptr [eax+0x862d10]
    cmp eax, 0x50
    jae bm_next
    movzx eax, byte ptr [eax+%(rank)d]
    cmp eax, 0xff
    je bm_next
    mov ecx, edx
    and ecx, 0x3ff
    bt dword ptr [%(bits)d], ecx
    jc bm_next
    cmp eax, edi
    jge bm_next
    mov edi, eax
    mov esi, edx
bm_next:
    dec edx
    dec ebx
    jnz bm_l
bm_done:
    cmp esi, -1
    jne bm_hit
    popad
    call dword ptr [0x6c0304]
    jmp 0x4083b2
bm_hit:
    mov ecx, esi
    and ecx, 0x3ff
    bts dword ptr [%(bits)d], ecx
    push esi
    push %(s1)d
    mov esi, 0x8e9f58
    call 0x4f6090
    add esp, 4
    pop ecx
    call 0x43aa10
    push %(s2)d
    mov esi, 0x8e9f58
    call 0x4f60b0
    add esp, 4
    or dword ptr [0x72c650], 2
    popad
    jmp 0x408d27
""" % dict(cnt=bm_cnt, bits=bm_bits, rank=bm_rank, s1=s_bm1, s2=s_bm2), code54)[0]); wr(code54, c54)
put(0x4083A8, bytes.fromhex('896c2418ff1504036c00'), jmp5(0x4083A8, code54, 10))
T['barmaid_news'] = code54
put(0x40646F, rd(0x40646F, 6), call5(0x40646F, a43['m9_edx']) + bytes([0x90]))
T['upgrade_mod9_tavern'] = code45
put(0x42B507, bytes.fromhex('8b0d08a08e00'), call5(0x42B507, a43['ic_init']) + bytes([0x90]))
for k, site in enumerate((0x42B525, 0x42B54D, 0x42B574, 0x42B59C, 0x42B5C4, 0x42B5EB, 0x42B613, 0x42B63B)):
    _imm(site, 0x8D74D8 + k * 0xC0, icons9 + k * 0xC0)
put(0x42B645, rd(0x42B645, 5), call5(0x42B645, a43['ic_ninth']))
for site, end_site in ((0x43F5B0, 0x43F61A), (0x44B1D9, 0x44B2BD), (0x47B87C, 0x47B8F6), (0x4D6F9D, 0x4D7094),
                       (0x4DFC79, 0x4DFCE5)):
    _imm(site, 0x8D74D8, icons9)
    _imm(end_site, 0x8D7AD8, icons9 + 9 * 0xC0)
for site in (0x4799A6, 0x47FCAB):
    put(site, rd(site, 5), call5(site, a43['bp_duel']))
put(0x41E725, bytes.fromhex('8a15219b8600'), call5(0x41E725, a43['bp_step']) + bytes([0x90]))
T['boarding_platform'] = code43

# ---- Waterfall landmark (2026-11-24e, FINDINGS 24d) ----
# Cut: waterfall.nif (animated planes + billboard spray) and its treasure-map icon were shipped, nothing referenced
# them. Land landmarks are procedural (draw function FUN_00465DB0, only while walking ashore, 0x85A164 bit 0x80):
# a land cell (0x7B10A0 > 5) with (y*3 + x*2) % 5 == 0 gets type (y*5 + x*7) % 9 + 0x13, drawn by the switch at
# 0x4665BE with model 0x8DC980 + type*0xC0. The waterfall uses cells the landmark rule never takes, so treasure-map
# landmarks are untouched: deep inland (0x7B10A0 == 9), (y*3 + x*2) % 5 == 2 and (x*7 + y*11) % 13 == 0.
#  * model: .pmod object (vtable 0x6FD14C) loaded with the land objects (after projected.nif, call at 0x46BD1E).
#  * draw: switch dispatch hook 0x4665C5 (type 0 = no landmark) -> FUN_004BBC10(obj, x*1000, y*1000, yaw, 0, 0, 0,
#    -1, anim time [0x8C8494]) like the temple, yaw by cell.
#  * not a treasure-map landmark (the 16 treasure-map icons are a separate fixed set).
wf_obj = alloc(0xC0, 16)
wf_tmp = alloc(4, 4)
s_wf = alloc(16, 4); wr(s_wf, b'waterfall.nif' + bytes([0]))
code44 = alloc(384)
asm44 = '''
wf_load:
    pop dword ptr [%(tmp)d]
    call 0x4bdca0
    push dword ptr [%(tmp)d]
    pushad
    mov dword ptr [%(obj)d], 0x6fd14c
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
    mov eax, %(str)d
    mov ecx, %(obj)d
    call 0x4bdca0
    popad
    ret
wf_sw:
    cmp eax, 0xb
    ja wf_chk
    jmp dword ptr [eax*4+0x466ec4]
wf_chk:
    cmp eax, -0x10
    jne wf_end
    test byte ptr [0x85a164], 0x80
    je wf_end
    pushad
    mov esi, dword ptr [ebx]
    mov edi, dword ptr [ebp]
    imul eax, esi, 0x125
    add eax, edi
    cmp byte ptr [eax+0x7b10a0], 9
    jne wf_pop
    lea eax, [edi+edi*2]
    lea eax, [eax+esi*2]
    cdq
    mov ecx, 5
    idiv ecx
    cmp edx, 2
    jne wf_pop
    imul eax, esi, 7
    imul ecx, edi, 11
    add eax, ecx
    cdq
    mov ecx, 13
    idiv ecx
    test edx, edx
    jne wf_pop
    push 1
    sub esp, 8
    imul eax, edi, 1000
    mov dword ptr [%(tmp)d], eax
    fild dword ptr [%(tmp)d]
    fstp dword ptr [esp+4]
    imul eax, esi, 1000
    mov dword ptr [%(tmp)d], eax
    fild dword ptr [%(tmp)d]
    fstp dword ptr [esp]
    mov ebp, edi
    mov edi, dword ptr [0x72cd78]
    mov al, 1
    call 0x4e7510
    call 0x5f0ddc
    mov edi, ebp
    mov ebx, eax
    push dword ptr [0x8c8494]
    push -1
    push 0
    push 0
    lea eax, [esi+edi*2]
    and eax, 7
    shl eax, 13
    push eax
    push ebx
    imul eax, edi, 1000
    push eax
    imul eax, esi, 1000
    push eax
    push %(obj)d
    call 0x4bbc10
wf_pop:
    popad
wf_end:
    jmp 0x466ea0
''' % dict(tmp=wf_tmp, obj=wf_obj, str=s_wf)
L44 = ['wf_load', 'wf_sw']
c44 = bytes(ks.asm(asm44 + ''.join('.long %s\n' % n for n in L44), code44)[0])
a44 = dict(zip(L44, struct.unpack('<2I', c44[-8:]))); c44 = c44[:-8]; wr(code44, c44)
put(0x46BD1E, rd(0x46BD1E, 5), call5(0x46BD1E, a44['wf_load']))
put(0x4665C5, bytes.fromhex('83f80b0f87d2080000'), jmp5(0x4665C5, a44['wf_sw'], 9))
T['waterfall'] = code44
# Jesuit leader with nothing to offer (mission slot busy 0x40B5A0 / no refugee destinations 0x40B8DD) used to return
# without any window ('stall'); now both show a line through the game's own message path (0x40B37F).
s_abbot = alloc(160, 4)
wr(s_abbot, b"'Peace be with you, my son. The brothers have no tasks for you at the moment, but the Lord's work never ends.'" + bytes([0]))
code32 = alloc(16)
wr(code32, bytes(ks.asm('push %d; jmp 0x40b37f' % s_abbot, code32)[0]))
for site, op in ((0x40B5A0, bytes([0x0F, 0x85])), (0x40B8DD, bytes([0x0F, 0x84]))):
    assert rd(site, 2) == op
    wr(site, op + struct.pack('<i', code32 - (site + 6)))
# Venetian town labels at sea (switch on owner 0..6 at 0x465069; owner 7 kept a stale edi = black): pinkish crimson
# RGB(220,30,100) (England is 194,26,26).
code31 = alloc(32)
c31 = bytes(ks.asm('''
    cmp eax, 7
    jne c31_v
    mov edi, 0xffdc1e64
    jmp 0x4650a2
c31_v:
    cmp eax, 6
    ja 0x4650a2
    jmp 0x46506e
''', code31)[0]); wr(code31, c31)
put(0x465069, rd(0x465069, 5), jmp5(0x465069, code31, 5))
# FUN_0045B770 gets a hull CLASS from 0x46194F / 0x4678A4 (helpers above give 9 for the Carrack, kept by K9 inside),
# but the ship screen (0x47BD03) passes the raw ship TYPE: convert it to the class first (27 -> 9, else % 9).
code29 = alloc(48)
c29 = bytes(ks.asm('''
    push eax
    push edx
    mov eax, ecx
    cmp eax, 27
    jne cv_n
    mov ecx, 9
    jmp cv_d
cv_n:
    cdq
    mov ecx, 9
    idiv ecx
    mov ecx, edx
cv_d:
    pop edx
    pop eax
    xchg ecx, dword ptr [esp]
    push ecx
    jmp 0x45b770
''', code29)[0]); wr(code29, c29)
put(0x47BD02, rd(0x47BD02, 6), call5(0x47BD02, code29) + bytes([0x90]))
# The sailing view only plays town music for variants <= 14 (0x463B12 cmp edi,0xE): Venetian 15/16/17 were silent at
# sea (towns too). Bound -> 17.
put(0x463B12, '83ff0e', bytes.fromhex('83ff11'))
# Sailing music near a Venetian SETTLEMENT (type-7 branch 0x4658DE: variant = owner + 7 = 14) -> Venetian settlement
# variant 16 (town screens / towns / poor towns are mapped in patch_venice.py).
code27 = alloc(32)
c27 = bytes(ks.asm('''
    add eax, 7
    cmp eax, 14
    jne mu_s
    mov eax, 16
mu_s:
    mov dword ptr [0x8c8200], eax
    ret
''', code27)[0]); wr(code27, c27)
put(0x4658DE, rd(0x4658DE, 8), call5(0x4658DE, code27) + bytes([0x90]) * 3)

# ---- Side missions for all 8 owners (town-event tick FUN_004600D0 + tavern rumours FUN_0044C700) ----
# * Major towns per owner are counted into a global int[8] (vanilla: stack int[5]; owners 5-7 smashed the return
#   address -> the old patch_indian_town_crash fix simply skipped them and disabled invasions of their towns).
# * Invasion of a town: Europeans and Venice keep the vanilla 'owner has more than 2 major towns' rule; Pirate/
#   Indian/Jesuit towns can always be invaded; any owner 0-7 may invade if really at war (war table checked, since
#   FUN_0044EA50 falls back to 4 when it finds no enemy); invasion ship by invader (INVTY).
# * Source settlement for immigrants/governor/troops (FUN_0045FEE0 type 7 = European settlement) maps to the owner's
#   own type for Pirates/Indians/Jesuits (haven 4 / village 5 / mission 6).
# * Mission ships: Pirates Brigantine, Indians War Canoe, Jesuits Mail Runner (immigrants/governor/troops), and the
#   ship flies the target town's flag (fallback source 'Europe' slot 46 is Spanish). Pirate attacks on Pirate towns
#   and Indian attacks on Indian towns are skipped.
gcnt = alloc(32, 4)
invty = alloc(32, 4)                # invasion ship by invader: Spa War Galleon, Eng/Fre/Dut/Pir Frigate, Ind Ocean Barque (Frigate with > 3 major towns, 2026-11-24aa), Jes Fast Galleon, Ven War Galleon
wr(invty, struct.pack('<8I', 0x10, 6, 6, 6, 6, 0x15, 7, 0x10))
code26 = alloc(768)
asm26 = """
cnt:
    pushad
    xor eax, eax
    mov edi, GCNT
    mov ecx, 8
    rep stosd
    mov esi, 0x860b74
cn_l:
    movsx eax, byte ptr [esi]
    cmp eax, 7
    ja cn_n
    inc dword ptr [eax*4+GCNT]
cn_n:
    add esi, 0x20
    cmp esi, 0x861114
    jb cn_l
    popad
    jmp 0x460157
inv:
    cmp eax, 7
    ja 0x4602bd
    je inv_c
    cmp eax, 4
    jae 0x460216
inv_c:
    cmp dword ptr [eax*4+GCNT], 2
    jle 0x4602bd
    jmp 0x460216
inv_en:
    cmp eax, 7
    ja 0x4602bd
    movsx ecx, byte ptr [esi+0x860b74]
    shl ecx, 3
    add ecx, eax
    cmp dword ptr [ecx*4+0x85a168], 1
    jne 0x4602bd
    jmp 0x460228
inv_ty:
    movsx ecx, byte ptr [ecx+0x860b74]
    and ecx, 7
    cmp ecx, 5
    jne it_tab
    push eax
    push edx
    xor eax, eax
    xor edx, edx
it_l:
    push edx
    shl edx, 5
    test dword ptr [edx+0x860b70], 0x80000000
    jne it_n
    cmp byte ptr [edx+0x860b74], 5
    jne it_n
    inc eax
it_n:
    pop edx
    inc edx
    cmp edx, 45
    jb it_l
    mov ecx, 0x15
    cmp eax, 3
    jle it_k
    mov ecx, 6
it_k:
    pop edx
    pop eax
    jmp it_go
it_tab:
    mov ecx, dword ptr [ecx*4+INVTY]
it_go:
    push 7
    push -1
    push ecx
    jmp 0x460285
fee0:
    cmp dword ptr [esp+0x10], 7
    jne fe_go
    cmp dword ptr [esp+0xc], 0x10
    jne fe_5
    mov dword ptr [esp+0x10], 4
    jmp fe_own
fe_5:
    cmp dword ptr [esp+0xc], 0x20
    jne fe_6
    mov dword ptr [esp+0x10], 5
    jmp fe_own
fe_6:
    cmp dword ptr [esp+0xc], 0x40
    jne fe_go
    mov dword ptr [esp+0x10], 6
    jmp fe_own
fe_go:
    push ecx
    push ebx
    push ebp
    mov ebp, dword ptr [esp+0x14]
    jmp 0x45fee7
fe_own:
    push ebx
    push esi
    push edi
    push ebp
    mov edi, eax
    or ebp, -1
    mov esi, 0x2d
fo_l:
    mov ecx, esi
    shl ecx, 5
    movsx edx, byte ptr [ecx+0x860b74]
    cmp edx, dword ptr [esp+0x20]
    jne fo_n
    cmp dword ptr [ecx+0x860b80], edx
    jne fo_n
    mov edx, dword ptr [esp+0x24]
    test dword ptr [ecx+0x860b70], edx
    jne fo_n
    mov eax, dword ptr [ecx+0x860b68]
    sub eax, dword ptr [esp+0x14]
    jns fo_x
    neg eax
fo_x:
    mov edx, dword ptr [ecx+0x860b6c]
    sub edx, dword ptr [esp+0x18]
    jns fo_y
    neg edx
fo_y:
    cmp eax, edx
    jle fo_a
    lea eax, [edx+eax*2]
    jmp fo_b
fo_a:
    lea eax, [eax+edx*2]
fo_b:
    cdq
    sub eax, edx
    sar eax, 1
    cmp eax, edi
    jge fo_n
    mov edi, eax
    mov ebp, esi
fo_n:
    inc esi
    cmp esi, 0x80
    jb fo_l
    mov eax, ebp
    pop ebp
    pop edi
    pop esi
    pop ebx
    ret
ms_p:
    mov ecx, dword ptr [esp+8]
    shl ecx, 5
    movsx ecx, byte ptr [ecx+0x860b74]
    mov edx, dword ptr [esp+0x14]
    cmp edx, 6
    jne ms_p9
    cmp ecx, 4
    je ms_none
ms_p9:
    cmp edx, 9
    jne ms_r
    cmp ecx, 5
    je ms_none
    jmp ms_r
ms_none:
    or eax, -1
    ret
ms_r:
    mov edx, dword ptr [esp+0x14]
    cmp edx, 3
    je ms_t
    cmp edx, 5
    je ms_t
    cmp edx, 10
    jne 0x44eb10
ms_t:
    mov ecx, dword ptr [esp+8]
    shl ecx, 5
    movsx ecx, byte ptr [ecx+0x860b74]
    cmp ecx, 4
    jne ms_t5
    mov dword ptr [esp+0xc], 2
ms_t5:
    cmp ecx, 5
    jne ms_t6
    mov dword ptr [esp+0xc], 0
ms_t6:
    cmp ecx, 6
    jne ms_call
    mov dword ptr [esp+0xc], 0x12
ms_call:
    push dword ptr [esp+0x14]
    push dword ptr [esp+0x14]
    push dword ptr [esp+0x14]
    push dword ptr [esp+0x14]
    push dword ptr [esp+0x14]
    call 0x44eb10
    add esp, 0x14
    cmp eax, -1
    je ms_out
    mov ecx, dword ptr [esp+8]
    shl ecx, 5
    movsx ecx, byte ptr [ecx+0x860b74]
    mov edx, eax
    shl edx, 5
    mov edx, dword ptr [edx+0x85a97c]
    imul edx, edx, 0x45c
    mov word ptr [edx+0x8142fc], cx
ms_out:
    ret
""".replace('GCNT', str(gcnt)).replace('INVTY', str(invty))
L26 = ['cnt', 'inv', 'inv_en', 'inv_ty', 'fee0', 'ms_p', 'ms_r']
c26 = bytes(ks.asm(asm26 + ''.join('.long %s' % n + chr(10) for n in L26), code26)[0])
a26 = dict(zip(L26, struct.unpack('<%dI' % len(L26), c26[-4 * len(L26):]))); c26 = c26[:-4 * len(L26)]; wr(code26, c26)
put(0x4600EF, rd(0x4600EF, 5), jmp5(0x4600EF, a26['cnt'], 5))
assert rd(0x46020B, 1) == b'\xe9'                  # patch_indian_town_crash cave jump
wr(0x46020B, jmp5(0x46020B, a26['inv'], 11))
put(0x46021F, rd(0x46021F, 9), jmp5(0x46021F, a26['inv_en'], 9))
put(0x460270, rd(0x460270, 0x15), jmp5(0x460270, a26['inv_ty'], 0x15))
put(0x45FEE0, bytes.fromhex('5153558b6c2414'), jmp5(0x45FEE0, a26['fee0'], 7))
put(0x46043C, rd(0x46043C, 5), call5(0x46043C, a26['ms_p']))
for site in (0x44CA2C, 0x44CB13, 0x44CC07):
    put(site, rd(site, 5), call5(site, a26['ms_r']))
T['missions'] = code26
# Ship placement after loading a game in port (FUN_0045C070): searches outward from the town CELL along the exit
# direction, rings of 1000 (1 cell) first, rejecting only land; Bermuda's first south cell is shallows next to the
# model -> stuck. Bermuda starts at the 2-cell ring (open water), like the normal departure (cityloc + dir*2000).
code25 = alloc(32)
c25 = bytes(ks.asm('''
    mov dword ptr [esp+0x24], eax
    cmp edi, 0x580
    jne 0x45c0b0
    mov ebp, 1000
    jmp 0x45c0b0
''', code25)[0]); wr(code25, c25)
put(0x45C09F, rd(0x45C09F, 6), jmp5(0x45C09F, code25, 6))
# Bermuda faces south: the new-game angle pass (0x404220 loop, FUN_004131d0 for entries >= 44) picks north (first
# open-water neighbour); the drawn angle and the ship exit direction (per-city word +0x82) are both set to south
# right after that pass (call 0x428a30 @0x404512). The exit cell (389,281) is shallows (1), open water beyond.
code23 = alloc(32)
c23 = bytes(ks.asm('''
    mov dword ptr [0x85b438], %d
    mov word ptr [%d], 4
    jmp 0x428a30
''' % (BERM_ANGLE, 0x85BFF6 + 44 * 0x94), code23)[0]); wr(code23, c23)
put(0x404512, rd(0x404512, 5), call5(0x404512, code23))
# Pirate captain's raid suggestions list towns within 0x9A (half-weighted cells) of the haven; nothing in range =
# no dialog at all. Bermuda (remote) gets 260 (Bahamas, Florida, northern Lesser Antilles).
code24 = alloc(48)
c24 = bytes(ks.asm('''
    cmp ebp, 0x580
    jne r_v
    cmp eax, 260
    jge 0x40a96d
    jmp 0x40a8fb
r_v:
    cmp eax, 0x9a
    jge 0x40a96d
    jmp 0x40a8fb
''', code24)[0]); wr(code24, c24)
put(0x40A8F4, rd(0x40A8F4, 7), jmp5(0x40A8F4, code24, 7))
# @UNIQUES (text.ini [UNIQUES], 44 entries, unchecked __VAR index) must never get city 44: town-visit intro keeps
# its 0x2C bound (0x411660 not bumped); the world-map town info (FUN_00444830, reachable for 44 via 0x447228) gets
# an extra city < 0x2C guard on both calls.
code22 = alloc(64)
asm22 = '''
uq1:
    test eax, 0x20000
    jne 0x444a44
    cmp edi, 0x2c
    jae 0x444a44
    jmp 0x4448a0
uq2:
    test dword ptr [ebp+0x860b70], 0x20000
    jne 0x4449cd
    cmp edi, 0x2c
    jae 0x4449cd
    jmp 0x4449ba
'''
L22 = ['uq1', 'uq2']
c22 = bytes(ks.asm(asm22 + ''.join('.long %s' % n + chr(10) for n in L22), code22)[0])
a22 = dict(zip(L22, struct.unpack('<2I', c22[-8:]))); c22 = c22[:-8]; wr(code22, c22)
put(0x444895, rd(0x444895, 11), jmp5(0x444895, a22['uq1'], 11))
put(0x4449AE, rd(0x4449AE, 12), jmp5(0x4449AE, a22['uq2'], 12))

# Boarding start past the third deck's stairs (2026-12-12): two pistols + the Boarding Platform start the duel three
# steps in (deckPos -3, 0x72CCF0), one past the third deck's stairs: the player's push takes the fight down them only
# from the advance position (0x72CCCC = -2), so the opponent stood in the air over the stairwell on the raised deck
# and the stairs never came. On deck 3 (location 0x72CB4C == 2) with deckPos < advance, start below the stairs, where
# that push leaves the fighters: raised flag 0x20 cleared (0x72CD1C / 0x72CD68), deckPos = retreat (0x72CCD0) - 2,
# x = 30 / -70 + deckPos * step (0x723874), camera aim/target x (0x85A128 / 0x85A138) 0 as on the lower deck.
# Hook at 0x41E791 (both the pistol and no-pistol paths), eax/ecx free there.
code_st = alloc(128)
c_st = bytes(ks.asm('''
    cmp dword ptr [0x72cb4c], 2
    jne st_done
    mov eax, dword ptr [0x72ccf0]
    cmp eax, dword ptr [0x72cccc]
    jge st_done
    mov eax, dword ptr [0x72ccd0]
    sub eax, 2
    mov dword ptr [0x72ccf0], eax
    mov dword ptr [0x72cd3c], eax
    and dword ptr [0x72cd1c], 0xffffffdf
    and dword ptr [0x72cd68], 0xffffffdf
    imul eax, dword ptr [0x723874]
    lea ecx, [eax + 0x1e]
    mov dword ptr [0x72cce4], ecx
    lea ecx, [eax - 0x46]
    mov dword ptr [0x72cd30], ecx
    mov dword ptr [0x85a128], 0
    mov dword ptr [0x85a138], 0
st_done:
    mov dword ptr [esp + 0x154], ebx
    jmp 0x41e798
''', code_st)[0]); wr(code_st, c_st)
put(0x41E791, '899c2454010000', jmp5(0x41E791, code_st, 7))

# Bartender crash (2026-12-13, GitHub issue #1): the delivery-rumour search FUN_0044C700 (entries 1..15, unrolled five
# a pass) takes any entry with type > 0, including a planned minor-town raid (type 0x18, ship 0x7FFF, see 'st_plan').
# 0x18 is outside the switch (types 3..11), so it went straight to the tail, which marks the entry's ship as rumoured:
# ship 0x7FFF -> 0x814350 + 0x7FFF*0x45C, far outside the ship table -> access violation in the tavern. The search
# now skips type 0x18 (the five 'mov ax, [esi+k]; test ax, ax; jle' checks call tf_<k>, which also report <= 0 for
# 0x18), and the tail skips ship 0x7FFF as well as <= 0 (tf_ship).
code_tf = alloc(160)
TF_OFFS = (0, 0xc, 0x18, 0x24, 0x30)
asm_tf = ''.join('''
tf_%d:
    mov ax, word ptr [esi + %d]
    cmp ax, 0x18
    je tf_no
    test ax, ax
    ret
''' % (k, k) for k in TF_OFFS) + '''
tf_ship:
    mov di, word ptr [edi + 0x85a8b4]
    cmp di, 0x7fff
    je tf_no
    test di, di
    ret
tf_no:
    push eax
    xor eax, eax
    pop eax
    ret
'''
L_TF = ['tf_%d' % k for k in TF_OFFS] + ['tf_ship']
c_tf = bytes(ks.asm(asm_tf + ''.join('.long %s\n' % n for n in L_TF), code_tf)[0])
a_tf = dict(zip(L_TF, struct.unpack('<%dI' % len(L_TF), c_tf[-4 * len(L_TF):]))); c_tf = c_tf[:-4 * len(L_TF)]
wr(code_tf, c_tf)
def _jle8(site, to): return bytes([0x7E, (to - (site + 2)) & 0xFF])
for site, k, old, skip in ((0x44C720, 0, '668b0666' '85c07e5e', 0x44C786), (0x44C786, 0xc, '668b460c6685c07e5e', 0x44C7ED),
                           (0x44C7ED, 0x18, '668b46186685c07e5b', 0x44C851), (0x44C851, 0x24, '668b46246685c07e5e', 0x44C8B8),
                           (0x44C8B8, 0x30, '668b46306685c07e5e', 0x44C91F)):
    n = len(bytes.fromhex(old))
    new = bytes([0xE8]) + struct.pack('<i', a_tf['tf_%d' % k] - (site + 5)) + _jle8(site + 5, skip)
    put(site, old, new + bytes([0x90]) * (n - len(new)))
put(0x44CE00, '668bbfb4a885006685ff7e1d',
    bytes([0xE8]) + struct.pack('<i', a_tf['tf_ship'] - (0x44CE00 + 5)) + _jle8(0x44CE05, 0x44CE29) + bytes([0x90]) * 5)

# Small flag icons (map labels, routes, battle title, log; 32x32 at 0x8D7AD8 + nation*0xC0): only 7 flags, slot 7
# held the log's fame marker (eventFlag_Fame), so Venice (owner 7) showed crossed swords. Slot 7 now loads Venice's
# small flag (Pak9 flag_venetian.dds); the fame marker moves to the spare mapIcon model at 0x8D41D8 (loaded a second
# time by vanilla, never drawn) and the log's one fame draw (0x43D91D) points there.
s_venicon = alloc(len(b'flag_venetian.dds') + 1, 4); wr(s_venicon, b'flag_venetian.dds\0')
_imm(0x42ADFF, 0x6FD6E4, s_venicon)                        # slot 7 load: eventFlag_Fame.dds -> flag_venetian.dds
_imm(0x42ACC2, 0x6FD77C, 0x6FD6E4)                         # spare model: mapIcon.dds -> eventFlag_Fame.dds
_imm(0x43D91D, 0x8D8018, 0x8D41D8)                         # log fame marker: slot 7 -> spare model

open(dst, 'wb').write(d)
print('.pmod at %#x;' % SEC, ', '.join('%s %#x' % kv for kv in T.items()))
