#!/usr/bin/env python3
# Dekoder ramek portu RS modulu TECH (9600 8N1, linia odwrocona): 02 26 <adres 2B> <pary 2B rejestr, 2B wartosc>... 02 18 <CRC16-MCRF4XX>
import sys,collections
def crc16(d):
    c=0xFFFF
    for b in d:
        c^=b
        for _ in range(8): c=(c>>1)^0x8408 if c&1 else c>>1
    return c
def frames(buf):
    i=0
    while True:
        i=buf.find(b'\x02\x26',i)
        if i<0: return
        j=i+2
        while True:
            j=buf.find(b'\x02\x18',j)
            if j<0 or j-i>600: break
            if j+4<=len(buf):
                body=buf[i:j+2];t=buf[j+2:j+4];c=crc16(buf[i:j])
                if t in (c.to_bytes(2,'big'),c.to_bytes(2,'little')):
                    yield i,body,t,True; break
            j+=1
        else: pass
        if j<0 or j-i>600:
            yield i,buf[i:i+40],b'',False; i+=2
        else: i=j+4
if __name__=='__main__':
    buf=open(sys.argv[1],'rb').read()
    ok=bad=0;c=collections.Counter()
    for pos,body,t,good in frames(buf):
        if good: ok+=1;c[body+t]+=1
        else: bad+=1
    print('bajtow',len(buf),'ramek CRC_OK',ok,'bez CRC',bad,'unikalnych',len(c))
    for f,n in c.most_common(40): print(' x%-4d %s'%(n,f.hex(' ')))
