"""4:3 pillarbox on wide screens (use with patch_borderless + Config.ini FullScreen = 0,
WindowWidth/WindowHeight = a 4:3 size such as 1440x1080).

The game keeps rendering a 4:3 borderless window, so UI, mouse and 3D stay vanilla.
Hooks:
  * CreateWindowExA call in FUN_004F48A0 (0x4F4986): centre the game window on the
    screen. If the screen is bigger than the window, first create a black, non-activating
    full-screen backdrop window (class "PirBackdrop", DefWindowProcA) and make it the
    game window's OWNER (hWndParent), so both stay together in Z-order / Alt+Tab.
  * Backdrop WndProc bd_proc (2026-11-23): WM_MOUSEACTIVATE -> MA_NOACTIVATEANDEAT, so clicking the
    side bars no longer takes focus from the game (it froze for a moment).
  * MoveWindow call in the resolution-change path FUN_004D3AB0 (0x4D3C3B): centre too.
GetSystemMetrics is not imported -> GetModuleHandleA("user32.dll") + GetProcAddress.
Code lives in the zero slack at the end of .text (VA 0x6BFC90+); .text VirtualSize is
raised to cover it (raw data already includes it).
usage: patch_pillarbox.py <in.exe> <out.exe>   (in may equal out)
"""
import sys, struct, keystone
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
off = lambda va: va - 0x400000
BASE = 0x6BFC90
S_USER32, S_GSM, S_CLS, S_EMPTY = BASE, BASE + 0x10, BASE + 0x24, BASE + 0x30
strings = {S_USER32: b'user32.dll\0', S_GSM: b'GetSystemMetrics\0', S_CLS: b'PirBackdrop\0', S_EMPTY: b'\0'}
CODE = BASE + 0x31                 # right after the strings (bd_proc needs the room; patch_venice uses 0x6BFE10+)
IAT = dict(GetModuleHandleA=0x6C0170, GetProcAddress=0x6C00B8, RegisterClassExA=0x6C03E8,
           CreateWindowExA=0x6C03EC, DefWindowProcA=0x6C03F0, MoveWindow=0x6C03D4, GetStockObject=0x6C0020)
asm = f"""
get_screen:                       ; out: esi = screen cx, edi = screen cy (clobbers eax,ebx,ecx,edx)
    push {S_USER32}
    call dword ptr [{IAT['GetModuleHandleA']}]
    push {S_GSM}
    push eax
    call dword ptr [{IAT['GetProcAddress']}]
    mov ebx, eax
    push 0
    call ebx
    mov esi, eax
    push 1
    call ebx
    mov edi, eax
    ret

create_hook:                      ; replaces call [CreateWindowExA]; args at [esp+4]
    pushad                        ; args now at [esp+0x24]
    call get_screen
    mov eax, esi
    sub eax, dword ptr [esp+0x24+0x18]
    sar eax, 1
    jns cx_ok
    xor eax, eax
cx_ok:
    mov dword ptr [esp+0x24+0x10], eax
    mov eax, edi
    sub eax, dword ptr [esp+0x24+0x1c]
    sar eax, 1
    jns cy_ok
    xor eax, eax
cy_ok:
    mov dword ptr [esp+0x24+0x14], eax
    cmp esi, dword ptr [esp+0x24+0x18]
    jg make_backdrop
    cmp edi, dword ptr [esp+0x24+0x1c]
    jle create_done
make_backdrop:
    sub esp, 0x30                 ; WNDCLASSEXA
    mov dword ptr [esp], 0x30
    mov dword ptr [esp+4], 0
    mov eax, bd_proc
    mov dword ptr [esp+8], eax
    mov dword ptr [esp+0xc], 0
    mov dword ptr [esp+0x10], 0
    mov dword ptr [esp+0x14], 0x400000
    mov dword ptr [esp+0x18], 0
    mov dword ptr [esp+0x1c], 0
    push 4                        ; BLACK_BRUSH
    call dword ptr [{IAT['GetStockObject']}]
    mov dword ptr [esp+0x20], eax
    mov dword ptr [esp+0x24], 0
    mov dword ptr [esp+0x28], {S_CLS}
    mov dword ptr [esp+0x2c], 0
    push esp
    call dword ptr [{IAT['RegisterClassExA']}]
    add esp, 0x30
    push 0
    push 0x400000
    push 0
    push 0
    push edi
    push esi
    push 0
    push 0
    push 0x90000000               ; WS_POPUP | WS_VISIBLE
    push {S_EMPTY}
    push {S_CLS}
    push 0x08000000               ; WS_EX_NOACTIVATE
    call dword ptr [{IAT['CreateWindowExA']}]
    mov dword ptr [esp+0x24+0x20], eax   ; hWndParent = backdrop (owner)
create_done:
    popad
    jmp dword ptr [{IAT['CreateWindowExA']}]

bd_proc:                          ; backdrop WndProc: clicks on the side bars are eaten without activating it
    cmp dword ptr [esp+8], 0x21   ; WM_MOUSEACTIVATE -> MA_NOACTIVATEANDEAT (the game kept losing focus)
    jne bd_def
    mov eax, 4
    ret 16
bd_def:
    jmp dword ptr [{IAT['DefWindowProcA']}]

move_hook:                        ; replaces call [MoveWindow]; args hwnd,x,y,w,h,repaint
    pushad
    call get_screen
    mov eax, esi
    sub eax, dword ptr [esp+0x24+0xc]
    sar eax, 1
    jns mx_ok
    xor eax, eax
mx_ok:
    mov dword ptr [esp+0x24+4], eax
    mov eax, edi
    sub eax, dword ptr [esp+0x24+0x10]
    sar eax, 1
    jns my_ok
    xor eax, eax
my_ok:
    mov dword ptr [esp+0x24+8], eax
    popad
    jmp dword ptr [{IAT['MoveWindow']}]
"""
asm = chr(10).join(l.split(';')[0].rstrip() for l in asm.splitlines())   # keystone: ';' separates statements
ks = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_32)
enc, _ = ks.asm(asm, CODE)
code = bytes(enc)
# label addresses: assemble prefixes to find offsets
def label_addr(name):
    pre = asm.split(name + ':')[0]
    return CODE + len(bytes(ks.asm(pre, CODE)[0] or b''))
CREATE, MOVE = label_addr('create_hook'), label_addr('move_hook')
end = CODE + len(code)
assert end <= 0x6C0000, hex(end)
assert set(d[off(BASE):off(end)]) <= {0}, 'slack not empty'
for va, s in strings.items(): d[off(va):off(va)+len(s)] = s
d[off(CODE):off(CODE)+len(code)] = code
for site, tgt, iat in ((0x4F4986, CREATE, IAT['CreateWindowExA']), (0x4D3C3B, MOVE, IAT['MoveWindow'])):
    o = off(site)
    assert d[o:o+6] == b'\xff\x15' + struct.pack('<I', iat), 'unexpected bytes at %x' % site
    d[o:o+6] = b'\xe8' + struct.pack('<i', tgt - (site + 5)) + b'\x90'
# raise .text VirtualSize to the full raw size
pe = struct.unpack_from('<I', d, 0x3c)[0]; sec = pe + 24 + struct.unpack_from('<H', d, pe + 20)[0]
assert d[sec:sec+5] == b'.text'
vs, raw = struct.unpack_from('<I', d, sec + 8)[0], struct.unpack_from('<I', d, sec + 16)[0]
struct.pack_into('<I', d, sec + 8, max(vs, raw))
open(dst, 'wb').write(d)
print('pillarbox: code %#x-%#x, create_hook %#x, move_hook %#x, .text vsize %#x -> %#x -> %s'
      % (CODE, end, CREATE, MOVE, vs, max(vs, raw), dst))
