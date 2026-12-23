#!/usr/bin/env python3
# Analiza logu Olimexa (tech_raw.py): ramki B2/B3 z czasem, katalog typow, korelacja ze zdarzeniami chmury.
# Uzycie: e2e_analyze.py log [events.tsv] [--all] [--from EPOCH --to EPOCH]
import sys,re,collections,time
import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from tech_rs_local import Framer,crc16
def load(path):
    # format 1 (tech-l7-dbg): [b2raw]/[b3raw] surowy hex, czas = zegar hosta (ziarno ~0,3 s)
    # format 2 (tech-l7-tim): [f]: <2|3> <ms ESP> <hex ramki>, czas = zegar ESP dopasowany do hosta (ziarno ~1 ms)
    fr={'b2':Framer(),'b3':Framer()}; out=[]; tim=[]
    for ln in open(path,errors='replace'):
        m=re.match(r'(\d+\.\d+) \S+ \[.\]\[(b2raw|b3raw):\d+\]: (.*)',ln)
        if m:
            ts=float(m.group(1)); line=m.group(2)[:2]
            hx=re.sub(r'\(\d+\)\s*$','',m.group(3)).replace('.',' ')
            try: data=bytes(int(x,16) for x in hx.split())
            except ValueError: continue
            for f in fr[line].feed(data): out.append((ts,line,f))
            continue
        m=re.match(r'(\d+\.\d+) \S+ \[.\]\[f:\d+\]: ([23]) (\d+)\.(\d) ([0-9A-Fa-f.]+)',ln)
        if m:
            try: f=bytes(int(x,16) for x in m.group(5).split('.') if x)
            except ValueError: continue
            tim.append((float(m.group(1)),'b'+m.group(2),int(m.group(3))/1000+int(m.group(4))/10000,f))
    if tim:
        seg=[]; cur=[]
        for r in tim:
            if cur and r[2]<cur[-1][2]-1: seg.append(cur); cur=[]
            cur.append(r)
        seg.append(cur)
        for sg in seg:
            off=min(h-e for h,l,e,f in sg)
            out+=[(off+e,l,f) for h,l,e,f in sg]
        out.sort(key=lambda x:x[0])
    return out,fr
def body(f): return f[4:]
def txt(f):
    i=f.find(b'<')
    return f[i:].decode('ascii','replace') if i>=0 else ''
if __name__=='__main__':
    a=[x for x in sys.argv[1:] if not x.startswith('--')]
    frames,fr=load(a[0])
    t0=frames[0][0]
    print('ramek: b2=%d b3=%d, zle: b2=%d b3=%d, czas %.0f s'%(sum(1 for x in frames if x[1]=='b2'),sum(1 for x in frames if x[1]=='b3'),fr['b2'].bad,fr['b3'].bad,frames[-1][0]-t0))
    for line in ('b2','b3'):
        c=collections.Counter(); first={}; last={}
        for ts,l,f in frames:
            if l!=line: continue
            k=f.hex(' '); c[k]+=1; first.setdefault(k,ts); last[k]=ts
        print('\n=== %s: %d roznych ramek ==='%(line,len(c)))
        for k,n in c.most_common(60 if '--all' not in sys.argv else 100000):
            f=bytes.fromhex(k)
            print('x%-5d t+%-6.0f..%-6.0f %s %s'%(n,first[k]-t0,last[k]-t0,k[:200],txt(f)[:160]))

def short(line,f):
    # naglowek: 02 26 ff f4 | [17 88 00] | typ... ; zwroc zwiezly opis
    b=f[4:]
    if line=='b3' and b[:3]==b'\x17\x88\x00': b=b[3:]; pre=''
    elif line=='b2' and b[:3]==b'\x04\x00\x00': b=b[3:]; pre=''
    else: pre='?hdr '
    # b: [06 04 00 AA 03|00 ff ff 00 00] lub [04 02 01 ff ff] + [04 00 00|17 88 00] + ladunek
    if b[:3]==b'\x06\x04\x00': ack=b[3:5]; rest=b[9:]; kind='L'
    elif b[:3]==b'\x04\x02\x01': ack=b''; rest=b[5:]; kind='S'
    else: return pre+'RAW '+b.hex(' ')
    rest=rest[3:]
    a='' if ack in (b'\x00\x00',b'') else ' ACK=%02x'%ack[0]
    t=txt(f)
    if rest==b'\x02\x03\x02\x00\x00': p='idle'
    elif rest==b'\x02\x03\x01\x00\x00': p='PING(03 01)'
    elif rest[:3]==b'\x08\x01\x01': p='ZAPOWIEDZ cmd=%02x len=%02x  [%s]'%(rest[6],rest[8],rest.hex(' '))
    elif t: p='DANE(%02x) %s'%(rest[0],t)
    else: p='DANE(%02x) %s'%(rest[0],rest.hex(' '))
    return pre+kind+a+' '+p
def seq(frames,t_from,t_to,ev=()):
    t0=frames[0][0]; idle=0; evs=sorted(ev)
    for ts,l,f in frames:
        if ts<t_from or ts>t_to: continue
        while evs and evs[0][0]<=ts:
            print('   >>>>>> CHMURA %s  %s'%(time.strftime('%H:%M:%S',time.localtime(evs[0][0])),evs[0][1])); evs.pop(0)
        s=short(l,f)
        if s.endswith(' idle') and 'ACK' not in s: idle+=1; continue
        if idle: print('        ... %d x idle'%idle); idle=0
        print('%s %7.1f %s %s'%(time.strftime('%H:%M:%S',time.localtime(ts)),ts-t0,l.upper(),s))
if __name__=='__main__' and '--seq' in sys.argv:
    i=sys.argv.index('--seq'); t0=frames[0][0]
    ev=[]
    if len(a)>1:
        for ln in open(a[1]):
            p=ln.rstrip('\n').split('\t',1)
            if len(p)==2: ev.append((float(p[0]),p[1]))
    print('\n=== SEKWENCJA ===')
    seq(frames,t0+float(sys.argv[i+1]),t0+float(sys.argv[i+2]),ev)

def is_periodic(s):
    return (' idle' in s and 'ACK=' not in s) or 'cmd=50' in s or 'DANE(06) 06 03 01 03 1e' in s or 'DANE(09) 09 03 01 06 2b' in s or s.endswith('ACK=04 idle') or s.endswith('ACK=07 idle')
def load_events(path):
    ev=[]
    for ln in open(path,errors='replace'):
        p=ln.rstrip('\n').split('\t')
        if len(p)>=2:
            try: ev.append((float(p[0]),' | '.join(x for x in p[1:] if x)))
            except ValueError: pass
    return ev
if __name__=='__main__' and '--events' in sys.argv:
    # dla kazdego zdarzenia chmury: nieokresowe ramki obu linii do nastepnego zdarzenia (max WIN s)
    WIN=float(sys.argv[sys.argv.index('--events')+1])
    ev=[e for e in load_events(a[1]) if not e[1].startswith('CLOUD')]
    cl=[e for e in load_events(a[1]) if e[1].startswith('CLOUD')]
    for i,(te,name) in enumerate(ev):
        tn=min(te+WIN, ev[i+1][0] if i+1<len(ev) else te+WIN)
        print('\n##### %s  %s'%(time.strftime('%H:%M:%S',time.localtime(te)),name[:230]))
        for ts,l,f in frames:
            if ts<te-0.4 or ts>tn: continue
            s=short(l,f)
            if is_periodic(s) or s.endswith('PING(03 01)'): continue
            print('   +%5.1fs %s %s'%(ts-te,l.upper(),s[:330]))
        for tc,c in cl:
            if te<=tc<=tn: print('   +%5.1fs CHMURA %s'%(tc-te,c[:330]))
if __name__=='__main__' and '--cyc' in sys.argv:
    # statystyka okresowosci: odstepy miedzy kolejnymi wystapieniami kazdego rodzaju ramki
    import statistics
    last={}; gaps=collections.defaultdict(list); n=collections.Counter()
    for ts,l,f in frames:
        s=short(l,f)
        k=l+' '+re.sub(r'<(\w+)\|.*','<\\1|...>',re.sub(r'ACK=\w\w ','ACK ',s))[:70]
        n[k]+=1
        if k in last and ts-last[k]>0.05: gaps[k].append(ts-last[k])
        last[k]=ts
    print('\n=== OKRESOWOSC (rodzaj: liczba, mediana odstepu, min, max) ===')
    for k,c in n.most_common(40):
        g=gaps[k]
        print('%-78s x%-6d %s'%(k,c,'med=%.1fs min=%.1f max=%.1f'%(statistics.median(g),min(g),max(g)) if g else ''))

if __name__=='__main__' and '--turn' in sys.argv:
    # czasy odpowiedzi: poczatek ramki na jednej linii minus koniec poprzedniej ramki na drugiej linii
    import statistics
    dur=lambda f:(len(f)+4)*10/9600.0
    prev=None; g=collections.defaultdict(list); same=collections.Counter()
    for ts,l,f in frames:
        st=ts-dur(f)
        if prev:
            if prev[1]!=l: g[prev[1]+'->'+l].append((st-prev[0])*1000)
            else: same[l]+=1
        prev=(ts,l,f)
    print('\n=== CZASY ODPOWIEDZI (ms): koniec ramki linii X -> poczatek nastepnej ramki linii Y ===')
    for k,v in g.items():
        v.sort(); q=lambda p:v[int(len(v)*p)]
        print('%s n=%d  p1=%.1f p10=%.1f med=%.1f p90=%.1f p99=%.1f max=%.1f'%(k,len(v),q(.01),q(.1),q(.5),q(.9),q(.99),v[-1]))
    print('dwie ramki pod rzad na tej samej linii:',dict(same))
    cyc=[frames[i+1][0]-frames[i][0] for i in range(len(frames)-1) if frames[i][1]=='b2' and frames[i+1][1]=='b3']
