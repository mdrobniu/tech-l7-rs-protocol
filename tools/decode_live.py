#!/usr/bin/env python3
# Dekoder NA ZYWO: sledzi surowy log Olimexa (tech_raw.py, firmware tech-l7-tim) i dopisuje czytelne linie do pliku.
# Uzycie: decode_live.py <surowy.log> <zdekodowany.log> [--tail] [--ramki]
#   --tail  = zacznij od konca surowego logu (bez dekodowania historii);  --ramki = pokazuj tez pojedyncze ramki lacza
# Jedna linia = jedna ZLOZONA wiadomosc (zapowiedz + fragmenty + koniec). B2 = sterownik -> modul, B3 = modul -> sterownik.
import sys,re,time,os
RAW,OUT=sys.argv[1],sys.argv[2]; TAIL='--tail' in sys.argv; FRAMES='--ramki' in sys.argv
# nazwy stref - zmien na wlasne / zone names - change to your own
ZN={1109:'1',1114:'2',1119:'3',1124:'4',1129:'5',1134:'6',1139:'7',1144:'8'}
TRYB={'1':'harmonogram lokalny','2':'harmonogram globalny','3':'stala temperatura','4':'czasowa'}
WM={'0':'normalny','1':'urlopowy','2':'ekonomiczny','3':'komfortowy'}
def zn(i):
    try: return ZN.get(int(i),i)
    except ValueError: return i
def t10(s):
    try:
        v=int(s); return 'brak czujnika' if v<=-1000 else '%.1f C'%(v/10)
    except ValueError: return s
def hm(s):
    try:
        v=int(s); return '--' if v>1440 else '%02d:%02d'%(v//60,v%60)
    except ValueError: return s
def flags(s):
    try: v=int(s)
    except ValueError: return s
    r=[n for b,n in ((1,'GRZEJE'),(8,'tryb chlodzenia'),(16,'grzanie wylaczone w menu')) if v&b]
    if v&~25: r.append('nieznane bity %d'%(v&~25))
    return ', '.join(r) if r else 'nie grzeje'
def hexname(h):
    try: return bytes.fromhex(h).decode('utf-8','replace')
    except ValueError: return h
def sched(p):
    # p = [dni, obnizona_A, (start,stop,temp)x3, obnizona_B, (start,stop,temp)x3]
    try:
        d=int(p[0]); dni=''.join(n for b,n in ((2,'pn '),(4,'wt '),(8,'sr '),(16,'cz '),(32,'pt '),(64,'so '),(1,'nd ')) if d&b).strip()
        def grp(q): return ', '.join('%s-%s %s'%(hm(q[i]),hm(q[i+1]),t10(q[i+2])) for i in range(1,10,3) if int(q[i])<=1440) or 'brak przedzialow'
        return 'dni A: %s | A: poza przedzialami %s; %s | B: poza przedzialami %s; %s'%(dni or 'zadne',t10(p[1]),grp(p[1:11]),t10(p[11]),grp(p[11:21]))
    except (ValueError,IndexError): return ','.join(p)
def human(line,typ,d):
    out=[]
    if typ!=0x49:
        if d[:3]==b'\x06\x2b\x00': return ['identyfikator modulu "%s"'%d[3:].decode('ascii','replace')]
        if d==b'\x03\x1e\x00\x01': return ['potwierdzenie modulu (sterownik moze wyslac nastepna wiadomosc)']
        if d[:3]==b'\x0a\x16\x00' and len(d)>=7:
            v=int.from_bytes(d[3:7],'little'); return ['CZAS dla sterownika: %s (czas lokalny)'%time.strftime('%Y-%m-%d %H:%M:%S',time.gmtime(v))]
        if d==b'\x03\x01\x00\x00': return ['sterownik: wejscie w menu "Modul internetowy" na listwie (?)']
        return ['dane binarne: '+d.hex(' ')]
    t=d.decode('ascii','replace'); parts=t.strip('<>').split('|'); k=parts[0]
    if k=='PW': return ['ZADANIE PELNEJ SYNCHRONIZACJI']
    if k=='INIT': return ['sterownik zaczyna pelny zrzut danych: '+t]
    if k=='X':
        for rec in parts[2:]:
            p=rec.split(',')
            if parts[1]=='0.0.1' and len(p)==2: out.append('KOMENDA menu: pozycja %s = %s'%(p[0],p[1]))
            elif len(p)==2 and p[1] in ('-1','-2'): out.append('KOMENDA strefa %s: %s'%(zn(p[0]),'WYLACZ' if p[1]=='-1' else 'WLACZ'))
            elif len(p)==3: out.append('KOMENDA nazwa strefy %s = "%s", ikona %s'%(zn(int(p[0])-1) if p[0].isdigit() else p[0],hexname(p[1]),p[2]))
            elif len(p)==5: out.append('KOMENDA tryb strefy %s: %s, czas %s min, nastawa %s, nr harm. %s'%(zn(int(p[0])-2) if p[0].isdigit() else p[0],TRYB.get(p[1],p[1]),p[2],t10(p[3]),p[4]))
            elif len(p)>=22: out.append('KOMENDA harmonogram %s: %s'%(p[0],sched(p[1:])))
            else: out.append('KOMENDA '+rec)
        return out
    for rec in parts[3:]:
        p=rec.split(',')
        try:
            if k=='LISTWY' and len(p)>7 and p[2]=='101':
                out.append('strefa %s: temp %s, nastawa %s, %s%s'%(zn(p[0]),t10(p[4]),t10(p[5]),flags(p[6]),', STREFA WYLACZONA' if p[7]=='-1' else ''))
            elif k=='LISTWY' and len(p)>6 and p[2]=='102':
                out.append('tryb strefy %s: %s, %s, nastawa %s, nr harm. %s'%(zn(p[1]),TRYB.get(p[3],p[3]),'bez limitu' if p[4]=='6100' else 'pozostalo %s min'%p[4],t10(p[5]),p[6]))
            elif k=='LISTWY' and len(p)>24 and p[2]=='103':
                out.append('harmonogram %s (%s, nr %s): %s'%(p[0],'globalny' if p[1]=='99' else 'strefy '+str(zn(p[1])),p[3],sched(p[4:])))
            elif k=='LISTWY' and len(p)>=5 and p[2]=='200': out.append('nazwa strefy %s = "%s", ikona %s'%(zn(p[1]),hexname(p[3]),p[4]))
            elif k=='LISTWY' and len(p)>=7 and p[2]=='108': out.append('tryb pracy sterownika: %s'%WM.get(p[6].split('^')[0],p[6]))
            elif k=='MI' and len(p)>=12 and p[2] in ('1','2','3'): out.append('menu %s = %s (zakres %s..%s, domyslnie %s)%s'%(p[0],p[7],p[8],p[9],p[10],'' if p[3]=='1' else ' [ukryte]'))
            elif k=='MI' and len(p)>=9 and p[2]=='10': out.append('menu %s (przelacznik) = %s%s'%(p[0],'ZAL' if p[7]=='1' else 'WYL','' if p[3]=='1' else ' [ukryte]'))
            elif k=='MI' and len(p)>=9 and p[2] in ('11','111'): out.append('menu %s (lista) = opcja %s%s'%(p[0],p[7],'' if p[3]=='1' else ' [ukryte]'))
            elif k=='MI' and p[2]=='0': out.append('menu grupa %s: %s'%(p[0],'widoczna' if p[3]=='1' else 'ukryta'))
            elif k=='SU' and p[0]=='1154': out.append('sterownik %s, wersja %s'%(p[8] if len(p)>8 else '',p[4]))
            elif k=='SU' and p[0]=='1000': out.append('wyjscie STYK beznapieciowy: %s'%('ZALACZONY' if p[4]=='1' else 'wylaczony'))
            elif k=='SU' and p[0]=='1002': out.append('wyjscie POMPA: %s'%('ZALACZONA' if p[4]=='1' else 'wylaczona'))
            else: out.append('rekord '+rec)
        except (ValueError,IndexError): out.append('rekord '+rec)
    return out
def parse(line,f):
    # -> (krotki, ack(licznik,flaga)|None, ladunek) albo None
    b=f[4:]
    if line=='B3' and b[:3]==b'\x17\x88\x00': b=b[3:]
    elif line=='B2' and b[:3]==b'\x04\x00\x00': b=b[3:]
    else: return None
    if b[:2]==b'\x06\x04': sh=False; ack=(int.from_bytes(b[2:4],'big'),b[4]) if b[4] else None; b=b[9:]
    elif b[:5]==b'\x04\x02\x01\xff\xff': sh=True; ack=None; b=b[5:]
    else: return None
    n=int.from_bytes(b[2:4],'big'); return sh,ack,b[4:4+n]
RX=re.compile(r'(\d+\.\d+) \S+ \[.\]\[f:\d+\]: ([23]) (\d+\.\d) ([0-9A-Fa-f.]+)')
out=open(OUT,'a'); pos=0; st={'B2':None,'B3':None}; ids=0; last={'B2':0,'B3':0}; quiet={'B2':False,'B3':False}
def w(s): out.write(s+'\n')
def stamp(h): return '%s.%03d'%(time.strftime('%H:%M:%S',time.localtime(h)),int(h*1000)%1000)
if TAIL:
    try: pos=os.path.getsize(RAW)
    except OSError: pos=0
    w('=== %s dekoder uruchomiony ponownie (nowy format: zlozone wiadomosci) ==='%time.strftime('%H:%M:%S'))
first=TAIL
while True:
    try: sz=os.path.getsize(RAW)
    except OSError: time.sleep(1); continue
    if sz<pos: pos=0
    if sz==pos:
        now=time.time()
        for l in ('B2','B3'):
            if last[l] and now-last[l]>3 and not quiet[l]: w('!!! %s CISZA na linii %s od %s'%(stamp(now),l,stamp(last[l]))); quiet[l]=True
        out.flush(); time.sleep(0.3); continue
    with open(RAW,'rb') as fh:
        fh.seek(pos); chunk=fh.read()
    nl=chunk.rfind(b'\n')
    if nl<0: time.sleep(0.2); continue
    pos+=nl+1
    lines=chunk[:nl].decode('utf-8','replace').split('\n')
    if first: lines=lines[1:]; first=False
    for ln in lines:
        m=RX.match(ln)
        if not m:
            if 'ESPHome' in ln or 'Rebooting' in ln or 'rst:' in ln: w('--- '+ln[:140])
            continue
        host=float(m.group(1)); line='B'+m.group(2)
        try: f=bytes(int(x,16) for x in m.group(4).split('.') if x)
        except ValueError: continue
        if quiet[line]: w('!!! %s linia %s znowu nadaje (cisza %.1f s)'%(stamp(host),line,host-last[line])); quiet[line]=False
        elif last[line] and host-last[line]>1.0: w('!!! %s przerwa %.1f s na linii %s'%(stamp(host),host-last[line],line))
        last[line]=host
        q=parse(line,f)
        if not q: w('%s %s NIEZNANA RAMKA %s'%(stamp(host),line,f.hex(' '))); continue
        sh,ack,pl=q
        if FRAMES and pl!=b'\x03\x02': w('%s %s   ramka %s%s%s'%(stamp(host),line,'[krotka] ' if sh else '','potw(%d,%d) '%ack if ack else '',pl.hex(' ')[:90]))
        if pl[:2]==b'\x01\x01' and len(pl)==8: st[line]=[pl[5],int.from_bytes(pl[6:8],'big'),b'',host]
        elif pl[:2]==b'\x03\x01' and len(pl)>2:
            if st[line]: st[line][2]+=pl[2:]
            else: w('%s %s DANE BEZ ZAPOWIEDZI %s'%(stamp(host),line,pl.hex(' ')))
        elif pl==b'\x03\x01':
            if not st[line]: continue
            typ,ln_,d,t0=st[line]; st[line]=None; d=d[:ln_]
            if line=='B3' and typ==0x50 and d[:3]==b'\x06\x2b\x00':
                ids+=1
                if ids%30!=1: continue            # identyfikator co 10 s - pokazuj co 5 minut
            h=human(line,typ,d)
            if line=='B3' and typ==0x50 and d==b'\x03\x1e\x00\x01': continue      # potwierdzenia pomijamy (jest po kazdej wiadomosci)
            raw=d.decode('ascii','replace') if typ==0x49 else ''
            w('%s %s %s'%(stamp(t0),'STEROWNIK' if line=='B2' else 'MODUL    ',raw if raw else h[0]))
            if raw:
                for x in h: w('             - '+x)
        elif pl!=b'\x03\x02': w('%s %s NIEZNANY LADUNEK %s'%(stamp(host),line,pl.hex(' ')))
    out.flush()
