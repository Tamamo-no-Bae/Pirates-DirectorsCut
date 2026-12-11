import sys,os,glob,re
sys.path.insert(0,os.path.dirname(__file__)); import fpk
from PIL import Image
src,out,rx=sys.argv[1],sys.argv[2],sys.argv[3]
pat=re.compile(rx,re.I); os.makedirs(out,exist_ok=True)
for p in glob.glob(os.path.join(src,'*.FPK')):
    d,es=fpk.entries(p)
    for n,sz,off in es:
        if pat.search(n):
            o=os.path.join(out,n); open(o,'wb').write(d[off:off+sz])
            if n.lower().endswith('.dds'):
                try: Image.open(o).save(o[:-4]+'.png')
                except Exception as e: print(n,e)
