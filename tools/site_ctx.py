import re, bisect, sys
src = open('decomp/all.c', encoding='latin1').read().split('\n')
starts = []
for n, l in enumerate(src):
    m = re.match(r'//==== (FUN_\w+) @ ([0-9a-f]+)', l)
    if m: starts.append((int(m.group(2), 16), m.group(1), n))
starts.sort(); keys = [s[0] for s in starts]
pat = re.compile(sys.argv[2] if len(sys.argv) > 2 else r'0x2[bcdef]\b|0x861|0x85d[89]|0x85b4[34]|\b4[3456]\b')
for a in [int(x, 16) for x in open(sys.argv[1]).read().split()]:
    k = bisect.bisect_right(keys, a) - 1; fa, fn, ln = starts[k]
    end = starts[k + 1][2] if k + 1 < len(starts) else len(src)
    body = src[ln:end]
    lines = [(ln + i, b.strip()) for i, b in enumerate(body) if pat.search(b)]
    print('### %08x in %s (%d lines)' % (a, fn, end - ln))
    for n, b in lines[:12]: print('   %6d: %s' % (n + 1, b[:150]))
