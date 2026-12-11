import sys,struct,os
def entries(path):
    f=open(path,'rb'); d=f.read()
    ver,cnt=struct.unpack_from('<II',d,0); p=8; out=[]
    for i in range(cnt):
        n,=struct.unpack_from('<I',d,p); p+=4
        name=bytes(b-1 for b in d[p:p+n]).decode('latin1'); p+=(n+3)&~3
        ft,sz,off=struct.unpack_from('<QII',d,p); p+=16
        out.append((name,sz,off))
    return d,out
if __name__=='__main__':
    mode=sys.argv[1]
    for path in sys.argv[3:] if mode=='x' else sys.argv[2:]:
        d,es=entries(path)
        for name,sz,off in es:
            if mode=='l': print('%s\t%s\t%d'%(os.path.basename(path),name,sz))
            else:
                o=os.path.join(sys.argv[2],os.path.basename(path),name)
                os.makedirs(os.path.dirname(o),exist_ok=True); open(o,'wb').write(d[off:off+sz])
