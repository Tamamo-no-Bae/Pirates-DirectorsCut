# list assets whose basename never appears in exe or any nif/kfm/kf/txt/ini/xml/csv
import sys,os,glob,re
sys.path.insert(0,os.path.dirname(__file__)); import fpk
src=sys.argv[1]; exe=sys.argv[2]
corpus=set(); allnames=[]
def addstrs(b):
    for m in re.finditer(rb'[\x20-\x7e]{4,}',b): corpus.add(m.group().lower())
addstrs(open(exe,'rb').read())
for p in sorted(glob.glob(os.path.join(src,'*.FPK'))):
    d,es=fpk.entries(p)
    for n,sz,off in es:
        allnames.append((os.path.basename(p),n,sz))
        if n.lower().rsplit('.',1)[-1] in ('nif','kfm','kf','txt','ini','xml','csv','dta','dat','lst'):
            addstrs(d[off:off+sz])
    del d
blob=b'\n'.join(corpus).decode('latin1')
for pak,n,sz in allnames:
    ln=n.lower(); stem=ln.rsplit('.',1)[0]
    if ln in blob: continue
    if stem in blob: continue
    print('%s\t%s\t%d'%(pak,n,sz))
