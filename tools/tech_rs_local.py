#!/usr/bin/env python3
"""Lokalny odczyt portu RS modulu TECH (ST-505/ST-509 <-> L-7), bez chmury.
Warstwa fizyczna: 9600 8N1, polaryzacja ODWROCONA (adapter FT232 z invert_RXD w EEPROM albo inwerter).
Ramka: 02 26 | adres 2B (FF F4 = modul Ethernet) | dane | 02 18 | CRC16-MCRF4XX (BE) liczone z ramki bez 02 18.
Dane tekstowe: <NAZWA|wersja|flaga|rekord|rekord...>, rekord = pola po przecinku.
  LISTWY, typ 101 (strefa):  id_strefy,99,101,indeks,temp_akt*10,temp_zad*10,...
  LISTWY, typ 102 (tryb):    id_trybu,id_strefy,102,tryb,czas,temp_zad*10,0
Uzycie:
  tech_rs_local.py live /dev/ttyUSB0          # odczyt na zywo
  tech_rs_local.py file zrzut.bin             # analiza zrzutu .bin
  tech_rs_local.py tsv  zrzut.tsv             # analiza zrzutu z czasem (ts<TAB>hex)
"""
import sys,time,re,collections
def crc16(d):
    c=0xFFFF
    for b in d:
        c^=b
        for _ in range(8): c=(c>>1)^0x8408 if c&1 else c>>1
    return c
class Framer:
    def __init__(self): self.buf=bytearray(); self.bad=0
    def feed(self,data):
        self.buf+=data; out=[]
        while True:
            i=self.buf.find(b'\x02\x26')
            if i<0:
                del self.buf[:max(0,len(self.buf)-1)]; break
            if i: del self.buf[:i]
            j=2;found=False
            while True:
                j=self.buf.find(b'\x02\x18',j)
                if j<0 or j+4>len(self.buf): break
                c=crc16(self.buf[:j])
                if self.buf[j+2:j+4]==c.to_bytes(2,'big'):
                    out.append(bytes(self.buf[:j])); del self.buf[:j+4]; found=True; break
                j+=1
            if not found:
                if len(self.buf)>700: self.bad+=1; del self.buf[:2]; continue
                break
        return out
NAMES={}
def parse_text(frame):
    """zwraca liste (nazwa, [rekordy jako listy pol])"""
    res=[]
    for m in re.finditer(rb'<([A-Za-z0-9_]+)\|([^>]*)>',frame):
        parts=m.group(2).decode('ascii','replace').split('|')
        res.append((m.group(1).decode(),parts[:2],[p.split(',') for p in parts[2:]]))
    return res
class State:
    def __init__(self): self.zones={}; self.modes={}
    def update(self,frame):
        ch=[]
        for name,hdr,recs in parse_text(frame):
            if name!='LISTWY': continue
            for r in recs:
                try:
                    if len(r)>=6 and r[2]=='101':
                        z=self.zones.setdefault(r[0],{}); new={'idx':r[3],'cur':int(r[4])/10,'set':int(r[5])/10,'raw':r}
                        if {k:z.get(k) for k in ('cur','set')}!={k:new[k] for k in ('cur','set')}: ch.append(('strefa',r[0],new['cur'],new['set']))
                        z.update(new)
                    elif len(r)>=6 and r[2]=='102':
                        new={'zone':r[1],'mode':r[3],'time':r[4],'set':int(r[5])/10}
                        if self.modes.get(r[0])!=new: ch.append(('tryb',r[0],r[1],new['set'],r[3],r[4]))
                        self.modes[r[0]]=new
                except ValueError: pass
        return ch
    def table(self):
        return '  '.join('%s: %.1f/%.1f'%(NAMES.get(k,k),v['cur'],v['set']) for k,v in sorted(self.zones.items()))
if __name__=='__main__':
    mode=sys.argv[1]; fr=Framer(); st=State(); n=0; kinds=collections.Counter()
    def handle(ts,frames):
        global n
        for f in frames:
            n+=1
            for name,hdr,recs in parse_text(f): kinds[name]+=1
            for c in st.update(f): print(time.strftime('%H:%M:%S',time.localtime(ts)),c, '|', st.table(),flush=True)
    if mode=='live':
        import serial
        s=serial.Serial(sys.argv[2],9600,timeout=0.1)
        while True: handle(time.time(),fr.feed(s.read(4096)))
    elif mode=='file':
        handle(0,fr.feed(open(sys.argv[2],'rb').read()))
    elif mode=='tsv':
        for l in open(sys.argv[2]):
            p=l.rstrip('\n').split('\t')
            if len(p)==2: handle(float(p[0]),fr.feed(bytes.fromhex(p[1])))
    print('ramek OK:',n,'odrzuconych:',fr.bad,'rekordy tekstowe:',dict(kinds))
    print('STAN:',st.table())
