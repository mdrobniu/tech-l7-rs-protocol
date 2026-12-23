#!/usr/bin/env python3
# Pelny spis: kazda ramka (obie linie), kazda wiadomosc, kazdy rekord i kazda sekwencja wymiany -- z calego logu.
# Uzycie: e2e_census.py <log> [<log> ...]
import sys,re,collections,time
import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import e2e_analyze as A, tech_link_sim as S
def crc(d):
    c=0xffff
    for b in d:
        c^=b
        for _ in range(8): c=(c>>1)^0x8408 if c&1 else c>>1
    return c
def kind(pl):
    if pl==b'\x03\x02': return 'JALOWA'
    if pl==b'\x03\x01': return 'KONIEC'
    if pl[:2]==b'\x01\x01' and len(pl)==8: return 'ZAPOWIEDZ typ=%02x'%pl[5]
    if pl[:2]==b'\x03\x01': return 'DANE'
    return 'INNA '+pl[:6].hex(' ')
for path in sys.argv[1:]:
    fr,_=A.load(path); print('=====',path,'ramek:',len(fr),time.strftime('%d.%m %H:%M',time.localtime(fr[0][0])),'-',time.strftime('%d.%m %H:%M',time.localtime(fr[-1][0])))
    fc=collections.Counter(); bad=collections.Counter(); unk=[]; seqs=collections.Counter(); cur=[]; msgs=[]; st={'b2':None,'b3':None}
    addr=collections.Counter(); gaps=[]; last=None; turn=collections.Counter(); prev=None
    for ts,l,f in fr:
        if last and ts-last>1.0: gaps.append((last,ts-last))
        last=ts
        turn[(prev,l)]+=1; prev=l
        addr[(l,f[:7].hex(' '))]+=1
        q=S.parse(f,l=='b2')
        if not q: bad[(l,'nieznany naglowek '+f[7:12].hex(' '))]+=1; unk.append((ts,l,f)); continue
        short,ack,pl=q; k=kind(pl)
        hdr='KROTKI(zgoda)' if short else ('POTW flaga=%02x'%ack[1] if ack else 'zwykly')
        fc[(l,hdr,k)]+=1
        if k.startswith('INNA'): unk.append((ts,l,f))
        # sekwencje wymiany: ciag niejalowych zdarzen miedzy okresami samych jalowych ramek
        ev=None
        if k!='JALOWA' or hdr!='zwykly': ev='%s:%s%s'%(l.upper(),'' if hdr=='zwykly' else hdr.split('(')[0].split(' flaga')[0]+('=%02x'%ack[1] if ack else '')+'+', 'DANE' if k=='DANE' else k.split(' typ')[0])
        if ev: cur.append(ev); idle=0
        else:
            idle=idle+1 if cur else 0
            if cur and idle>=4: seqs[' '.join(cur)]+=1; cur=[]
        if k.startswith('ZAPOWIEDZ'): st[l]=[pl[5],int.from_bytes(pl[6:8],'big'),b'',ts]
        elif k=='DANE' and st[l]: st[l][2]+=pl[2:]
        elif k=='KONIEC' and st[l]: msgs.append((st[l][3],l,st[l][0],st[l][2][:st[l][1]],len(st[l][2])>=st[l][1])); st[l]=None
    print('--- adresy naglowka:'); [print('   %s %s x%d'%(k[0],k[1],v)) for k,v in sorted(addr.items())]
    print('--- kolejnosc linii (kto po kim):',dict(turn))
    print('--- przerwy w ramkach > 1 s:',len(gaps),[(time.strftime('%H:%M:%S',time.localtime(a)),round(g,1)) for a,g in gaps[:10]])
    print('--- ramki wg rodzaju (linia, naglowek, tresc):')
    for k,v in sorted(fc.items(),key=lambda x:-x[1]): print('   %8d  %s  %-16s %s'%(v,k[0].upper(),k[1],k[2]))
    print('--- ramki nierozpoznane: %d'%len(unk)); [print('     ',time.strftime('%H:%M:%S',time.localtime(t)),l,f.hex(' ')[:120]) for t,l,f in unk[:10]]
    print('--- wiadomosci: %d (niepelne w logu: %d)'%(len(msgs),sum(1 for m in msgs if not m[4])))
    mc=collections.Counter(); rec=collections.Counter(); unkm=[]; mlen=collections.defaultdict(list)
    for ts,l,ty,d,ok in msgs:
        if not ok: mc[(l,'NIEPELNA (strata zapisu)')]+=1; continue
        if ty==0x49:
            t=d.decode('ascii','replace'); m=re.match(r'<([A-Z]+)\|?([0-9.]*)',t); key='tekst <%s%s>'%(m.group(1),'|'+m.group(2) if m and m.group(2) else '') if m else 'tekst ?'
            if not m: unkm.append((ts,l,d))
            mc[(l,key)]+=1; mlen[(l,key)].append(len(d))
            if m and m.group(1) in('LISTWY','MI','SU'):
                for r in t.strip('<>').split('|')[3:]:
                    f=r.split(',')
                    rec[(m.group(1), f[2] if m.group(1)=='LISTWY' and len(f)>2 else ('typ %s'%f[2] if len(f)>2 else '?'), len(f))]+=1
            elif m and m.group(1)=='X':
                for r in t.strip('<>').split('|')[2:]: rec[('X '+m.group(2),'pol',len(r.split(',')))]+=1
        else:
            key='binarna typ=%02x %s (%d B)'%(ty,d[:3].hex(' '),len(d)); mc[(l,key)]+=1
    for k,v in sorted(mc.items(),key=lambda x:-x[1]):
        L=mlen.get(k); print('   %6d  %s  %s%s'%(v,k[0].upper(),k[1],'  dl. %d-%d B'%(min(L),max(L)) if L else ''))
    print('--- rekordy w wiadomosciach (rodzaj, typ rekordu, liczba pol):')
    for k,v in sorted(rec.items(),key=lambda x:(x[0][0],-x[1])): print('   %6d  %-8s %-10s pol=%d'%(v,k[0],k[1],k[2]))
    print('--- sekwencje wymiany (rozne: %d):'%len(seqs))
    tot=sum(seqs.values())
    for k,v in sorted(seqs.items(),key=lambda x:-x[1])[:28]: print('   %6d (%4.1f%%)  %s'%(v,100*v/tot,k[:230]))
    rare=[(k,v) for k,v in seqs.items() if v<=2]; print('   rzadkie (<=2 razy): %d sekwencji, lacznie %d wystapien'%(len(rare),sum(v for k,v in rare)))
