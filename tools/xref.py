# find code references (imm32) to a VA; usage: xref.py exe hexva...
import sys,struct
d=open(sys.argv[1],'rb').read()
text=d[0x1000:0x1000+0x2bf000]
for a in sys.argv[2:]:
    va=int(a,16); pat=struct.pack('<I',va); i=0; hits=[]
    while True:
        i=text.find(pat,i)
        if i<0: break
        hits.append(hex(0x401000+i)); i+=1
    print(a,hits[:20])
