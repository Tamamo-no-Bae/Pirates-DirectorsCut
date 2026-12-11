"""Append a new section to a PE (used for Venice/extended-nation tables and code).
usage: pe_addsection.py <in.exe> <out.exe> [name=.pmod] [size=0x20000]
Prints the new section's VA. Idempotent: if the section already exists it is left as is.
"""
import sys, struct

def add_section(d, name=b'.pmod', vsize=0x20000, chars=0xE0000060, no_data=False):
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    nsec = struct.unpack_from('<H', d, pe + 6)[0]
    opt = pe + 24; optsz = struct.unpack_from('<H', d, pe + 20)[0]
    sec_align, file_align = struct.unpack_from('<II', d, opt + 32)
    size_hdrs = struct.unpack_from('<I', d, opt + 60)[0]
    sh = opt + optsz
    secs = [d[sh + 40 * i: sh + 40 * i + 40] for i in range(nsec)]
    for s in secs:
        if s[:8].rstrip(b'\0') == name:
            return struct.unpack_from('<I', s, 12)[0] + struct.unpack_from('<I', d, opt + 28)[0]   # VA
    assert sh + 40 * (nsec + 1) <= size_hdrs, 'no room for another section header'
    # drop a trailing Authenticode certificate (invalid after patching anyway) so the section is last
    sec_dir = opt + 96 + 8 * 4
    cert_off, cert_sz = struct.unpack_from('<II', d, sec_dir)
    if cert_off and cert_off + cert_sz == len(d):
        del d[cert_off:]; struct.pack_into('<II', d, sec_dir, 0, 0)
    last = secs[-1]
    lva, lvs, lraw, lrp = struct.unpack_from('<IIII', last, 8)
    va = (lva + max(lvs, lraw) + sec_align - 1) // sec_align * sec_align
    rp = (len(d) + file_align - 1) // file_align * file_align
    raw = 0 if no_data else (vsize + file_align - 1) // file_align * file_align   # no_data: uninitialised filler
    hdr = name.ljust(8, b'\0') + struct.pack('<IIIIIIHHI', vsize, va, raw, rp, 0, 0, 0, 0, chars)
    d[sh + 40 * nsec: sh + 40 * nsec + 40] = hdr
    struct.pack_into('<H', d, pe + 6, nsec + 1)
    struct.pack_into('<I', d, opt + 56, (va + vsize + sec_align - 1) // sec_align * sec_align)   # SizeOfImage
    d.extend(b'\0' * (rp - len(d))); d.extend(b'\0' * raw)
    return va + struct.unpack_from('<I', d, opt + 28)[0]          # + ImageBase

if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    name = (sys.argv[3] if len(sys.argv) > 3 else '.pmod').encode()
    size = int(sys.argv[4], 0) if len(sys.argv) > 4 else 0x20000
    d = bytearray(open(src, 'rb').read())
    va = add_section(d, name, size)
    open(dst, 'wb').write(d)
    print('section %s at VA %#x' % (name.decode(), va))
