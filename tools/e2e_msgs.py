#!/usr/bin/env python3
# Sklada wiadomosci z fragmentow (ZAPOWIEDZ + DANE... + KONIEC) na obu liniach i zestawia je ze zdarzeniami testu.
# Uzycie: e2e_msgs.py <log> [events.tsv] [--win S] [--all] [--from 'tekst zdarzenia'] [--to 'tekst']
#   bez events: lista wszystkich wiadomosci. Pomija potwierdzenia 03 1e i identyfikator 06 2b (chyba ze --all).
import sys
import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import e2e_analyze as A, tech_link_sim as S
INCOMPLETE=[]; ORPHAN=[]
def messages(path):
    fr,_=A.load(path); msgs=[]; st={'b2':None,'b3':None}
    for ts,l,f in fr:
        q=S.parse(f,l=='b2')
        if not q: continue
        pl=q[2]
        if pl[:2]==b'\x01\x01' and len(pl)==8: st[l]=[pl[5],int.from_bytes(pl[6:8],'big'),b'',ts]
        elif pl[:2]==b'\x03\x01' and len(pl)>2 and st[l]: st[l][2]+=pl[2:]
        elif pl==b'\x03\x01' and st[l]:
            if len(st[l][2])<st[l][1]: INCOMPLETE.append((st[l][3],l,st[l][1],len(st[l][2])))   # w logu brakuje ramki danych
            msgs.append((st[l][3],ts,l,st[l][0],st[l][2][:st[l][1]])); st[l]=None
        elif pl==b'\x03\x01': ORPHAN.append((ts,l))                                          # KONIEC bez ZAPOWIEDZI = w logu brakuje zapowiedzi
    return msgs,fr
def show(d,typ):
    if typ==0x49: return d.decode('ascii','replace')
    return 'BIN '+d.hex(' ')
if __name__=='__main__':
    a=sys.argv; msgs,fr=messages(a[1]); full='--all' in a
    win=float(a[a.index('--win')+1]) if '--win' in a else 24
    evf=a[2] if len(a)>2 and not a[2].startswith('--') else None
    keep=[m for m in msgs if full or not(m[2]=='b3' and m[3]==0x50 and m[4][:2] in (b'\x03\x1e',b'\x06\x2b'))]
    if not evf:
        import time
        for s,e,l,t,d in keep: print(time.strftime('%H:%M:%S',time.localtime(s)),l.upper(),show(d,t))
        sys.exit()
    evs=[]
    for ln in open(evf,errors='replace'):
        p=ln.rstrip('\n').split('\t')
        if len(p)>=2 and not p[1].startswith('CLOUD'): evs.append((float(p[0]),p[1],p[2] if len(p)>2 else '',p[4] if len(p)>4 else ''))
    f0=a[a.index('--from')+1] if '--from' in a else None; t1=a[a.index('--to')+1] if '--to' in a else None; on=f0 is None
    import time
    for i,(t,name,code,resp) in enumerate(evs):
        if f0 and f0 in name: on=True
        if t1 and t1 in name: on=False
        if not on: continue
        end=min(t+win, evs[i+1][0]-0.3) if i+1<len(evs) else t+win
        print('##### %s %s | %s %s'%(time.strftime('%H:%M:%S',time.localtime(t)),name,code,resp[:60] if str(code)!='200' else ''))
        for s,e,l,ty,d in keep:
            if t-0.2<=s<end: print('   +%5.1fs %s %s'%(s-t,l.upper(),show(d,ty)))
