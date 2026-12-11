# print decompiled function(s) containing given VA(s) (nearest preceding entry)
import sys,re,bisect
src=open('decomp/all.c',encoding='utf-8').read()
hdr=[(int(m.group(1),16),m.start()) for m in re.finditer(r'^//==== \S+ @ ([0-9a-f]+)',src,re.M)]
hdr.sort(); ents=[h[0] for h in hdr]
for a in sys.argv[1:]:
    va=int(a,16); i=bisect.bisect_right(ents,va)-1
    s=hdr[i][1]; e=hdr[i+1][1] if i+1<len(hdr) else len(src)
    # find by file order instead
    j=src.find('\n//==== ',s+1); print(src[s: j if j>0 else len(src)])
