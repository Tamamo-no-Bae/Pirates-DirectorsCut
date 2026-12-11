import sys,capstone
d=open(sys.argv[1],'rb').read()
va=int(sys.argv[2],16); n=int(sys.argv[3],16)
off=va-0x400000
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
for i in md.disasm(d[off:off+n],va):
    print('%08x  %-8s %s'%(i.address,i.mnemonic,i.op_str))
