#!/usr/bin/env python3
# Automat "modul" (slave na B3): z ramek sterownika (B2) wytwarza odpowiedzi i porownuje bajt w bajt z prawdziwym modulem.
# Wiadomosci inicjowane przez modul (zegar 10 s, komendy z chmury, czas) sa brane z nagrania w chwili, gdy modul je zapowiada;
# cala reszta (naglowki, zgody, potwierdzenia, "koniec", automatyczne 03 1e 00 01) pochodzi z automatu.
# Uzycie: tech_link_sim.py <log tech_raw z firmware tech-l7-tim> [-v]
import sys,collections
import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import e2e_analyze as A
PRE=bytes.fromhex('02 26 ff f4 17 88 00'); A2=bytes.fromhex('04 00')
FRAG=134   # najwiecej bajtow danych w jednej ramce DANE (zaobserwowane: 134 z 157)
def build(short,ack,payload):
    # ack = (liczba odebranych bajtow narastajaco, flaga: 1 = czesc, 3 = komplet) albo None
    h=bytes.fromhex('04 02 01 ff ff') if short else bytes([6,4])+(ack[0].to_bytes(2,'big')+bytes([ack[1]]) if ack else b'\x00\x00\x00')+bytes.fromhex('ff ff 00 00')
    p=payload+b'\x00'*((-len(payload))%4)
    return PRE+h+A2+len(payload).to_bytes(2,'big')+p
def parse(f,ctrl):
    # zwraca (short, (licznik,flaga)|None, payload)
    b=f[7:]
    if b[:2]==b'\x06\x04': short=False; ack=(int.from_bytes(b[2:4],'big'),b[4]) if b[4] else None; b=b[9:]
    elif b[:5]==bytes.fromhex('04 02 01 ff ff'): short=True; ack=None; b=b[5:]
    else: return None
    n=int.from_bytes(b[2:4],'big'); return short,ack,b[4:4+n]
IDLE=b'\x03\x02'; END=b'\x03\x01'
class Module:
    def __init__(self,auto_ack=False):
        self.auto_ack=auto_ack; self.q=collections.deque(); self.tx=None; self.st='idle'; self.sent=0
        self.rxlen=0; self.rxcnt=0; self.rxbuf=b''; self.received=[]
    def send(self,typ,data): self.q.append((typ,data))
    def reply(self,cf):
        short,ack,pl=parse(cf,True)
        ann = pl[:2]==b'\x01\x01' and len(pl)==8
        data= pl[:2]==b'\x03\x01' and len(pl)>2
        end = pl==END
        # --- odbior ---
        rshort=False; rack=None
        if ann: self.rxlen=int.from_bytes(pl[6:8],'big'); self.rxcnt=0; self.rxbuf=b''; self.rxtyp=pl[5]; rshort=True
        elif data:
            self.rxbuf+=pl[2:]; self.rxcnt+=len(pl)-2
            rack=(self.rxcnt, 3 if self.rxcnt>=self.rxlen else 1)
        elif end and self.rxbuf:
            self.received.append((self.rxtyp,self.rxbuf)); self.rxbuf=b''
            if self.auto_ack: self.send(0x50,bytes.fromhex('03 1e 00 01'))
        # --- nadawanie ---
        out=IDLE
        if self.st=='ann':
            if short: self.sent=min(FRAG,len(self.tx[1])); out=b'\x03\x01'+self.tx[1][:self.sent]; self.st='data'
        elif self.st=='data':
            if ack and ack[0]==self.sent:
                if self.sent>=len(self.tx[1]): out=END; self.st='idle'; self.tx=None
                else:
                    n=min(FRAG,len(self.tx[1])-self.sent); out=b'\x03\x01'+self.tx[1][self.sent:self.sent+n]; self.sent+=n
        if self.st=='idle' and out==IDLE and self.q:
            self.tx=self.q.popleft(); out=bytes([1,1,0,0,0,self.tx[0]])+len(self.tx[1]).to_bytes(2,'big'); self.st='ann'
        return build(rshort,rack,out)
if __name__=='__main__':
    fr,_=A.load(sys.argv[1]); v='-v' in sys.argv
    m=Module(); ok=bad=inj=0; i=0; shown=0
    ex=open(sys.argv[sys.argv.index('--export')+1],'w') if '--export' in sys.argv else None
    # pary (ramka B2, nastepna ramka B3)
    while i<len(fr)-1:
        if not(fr[i][1]=='b2' and fr[i+1][1]=='b3'): i+=1; continue
        cf=fr[i][2]; real=fr[i+1][2]; ts=fr[i][0]; t00=fr[0][0]
        rp=parse(real,False)
        # wstrzykniecie: modul naprawde zapowiada cos, czego automat nie ma w kolejce
        if rp and rp[2][:2]==b'\x01\x01' and len(rp[2])==8 and m.st=='idle' and not m.q:
            tot=int.from_bytes(rp[2][6:8],'big'); buf=b''
            for j in range(i+2,min(i+40,len(fr))):
                if fr[j][1]=='b3':
                    q=parse(fr[j][2],False)
                    if q and q[2][:2]==b'\x03\x01' and len(q[2])>2:
                        buf+=q[2][2:]
                        if len(buf)>=tot: break
            if len(buf)>=tot:
                m.send(rp[2][5],buf[:tot]); inj+=1
                if ex: ex.write('Q %d %02x %s\n'%(int((ts-t00)*1000),rp[2][5],buf[:tot].hex()))
        if ex: ex.write('X %d %s %s\n'%(int((ts-t00)*1000),cf.hex(),real.hex()))
        mine=m.reply(cf)
        if mine==real: ok+=1
        else:
            bad+=1
            if shown<12:
                shown+=1; print('ROZNICA t=%.3f\n  sterownik: %s\n  modul    : %s\n  automat  : %s'%(fr[i][0]-fr[0][0],cf.hex(' ')[:150],real.hex(' ')[:150],mine.hex(' ')[:150]))
        i+=1
    print('wymian: %d, zgodnych bajt w bajt: %d, roznych: %d, wiadomosci wzietych z nagrania: %d'%(ok+bad,ok,bad,inj))
