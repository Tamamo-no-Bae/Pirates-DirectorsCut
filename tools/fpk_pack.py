"""Write a Pirates! FPK archive (version 2) from loose files.
Format: u32 2, u32 count; per entry u32 namelen, name bytes +1 (padded to 4; first pad byte = pad length),
u64 FILETIME, u32 size, u32 offset; then file data.
usage: fpk_pack.py <out.FPK> <file>...      (stored name = lower-case basename)
"""
import sys, os, struct, time

def pack(out, files):
    names = [os.path.basename(f).lower() for f in files]
    datas = [open(f, 'rb').read() for f in files]
    hdr = 8 + sum(4 + ((len(n) + 3) & ~3) + 16 for n in names)
    ft = int((time.time() + 11644473600) * 10**7)
    body = bytearray(struct.pack('<II', 2, len(files))); off = hdr
    for n, d in zip(names, datas):
        enc = bytes((b + 1) & 0xFF for b in n.encode('latin1'))
        pad = ((len(n) + 3) & ~3) - len(n)   # shipped paks: first pad byte = pad length
        body += struct.pack('<I', len(n)) + enc + (bytes([pad]) + b'\0' * (pad - 1) if pad else b'')
        body += struct.pack('<QII', ft, len(d), off); off += len(d)
    assert len(body) == hdr
    for d in datas: body += d
    open(out, 'wb').write(body)
    return names

if __name__ == '__main__':
    n = pack(sys.argv[1], sys.argv[2:])
    print('packed %d files -> %s' % (len(n), sys.argv[1]))
