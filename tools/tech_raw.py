#!/usr/bin/env python3
# Surowy czytnik logu USB Olimexa. Zapisuje KAZDA linie z timestampem (ms) do pliku i/lub stdout.
# Uzycie: python3 tech_raw.py <sekundy> [plik_wyjsciowy] [baud]
import serial,sys,time,re
dur=float(sys.argv[1]) if len(sys.argv)>1 else 30
out=open(sys.argv[2],"w") if len(sys.argv)>2 else None
baud=int(sys.argv[3]) if len(sys.argv)>3 else 115200
s=serial.Serial("/dev/ttyUSB0",baud,timeout=0.05)
buf=b""; t0=time.time()
ANSI=re.compile(r"\x1b\[[0-9;]*m")
while time.time()-t0<dur:
    d=s.read(4096)
    if not d: continue
    buf+=d
    while b"\n" in buf:
        ln,buf=buf.split(b"\n",1)
        txt=ANSI.sub("",ln.decode("utf-8","replace")).rstrip()
        if not txt: continue
        line=f"{time.time():.3f} {time.strftime('%H:%M:%S')} {txt}"
        if out: out.write(line+"\n"); out.flush()
        else: print(line)
s.close()
if out: out.close()
