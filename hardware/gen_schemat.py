#!/usr/bin/env python3
# Rysuje schematy polaczenia RJ12 (sterownik L-7) <-> Olimex ESP32-POE-ISO: Etap A (nasluch), Etap B (zamiana modulu), arkusz laczony.
# Uzycie: gen_schemat.py <katalog_wyjsciowy> <nazwa_A> <nazwa_B> <nazwa_lacznie> [--kolory]
#   --kolory dopisuje kolory zyl konkretnego kabla (tylko kopia lokalna, nie do repozytorium).
import sys

W, H = 1040, 700
F = 'DejaVu Sans,Segoe UI,Arial,sans-serif'
C_B2, C_B3, C_GND, C_33, C_TX, C_12 = '#117a11', '#c06000', '#444', '#c0143c', '#6a2fb5', '#c00'
# wspolrzedne
XL, XR = 200, 840                      # krawedzie zlacz: gniazdo RJ12 / Olimex
Y12, Y33, YB2, YB3, YTX, YG = 122, 130, 210, 310, 430, 500
XC, XBAR, XB, XR1, XRES, XTAP = 330, 348, 430, 450, 560, 720


def esc(s): return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


class Svg:
    def __init__(self): self.o = []
    def line(self, x1, y1, x2, y2, col, w=2.5, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        self.o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="{w}" stroke-linecap="round"{d}/>')
    def dot(self, x, y, col): self.o.append(f'<circle cx="{x}" cy="{y}" r="4.5" fill="{col}"/>')
    def text(self, x, y, s, size=12, col='#111', anchor='start', bold=False):
        b = ' font-weight="bold"' if bold else ''
        self.o.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{col}" text-anchor="{anchor}"{b}>{esc(s)}</text>')
    def rect(self, x, y, w, h, fill, stroke, sw=2, rx=0):
        self.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
    def res_h(self, x, y, label, col):          # rezystor poziomy: korpus x..x+60 na linii y
        self.rect(x, y - 10, 60, 20, '#fff', '#111')
        self.text(x + 30, y - 16, label, 12, '#111', 'middle', True)
    def res_v(self, x, y, label, side='right'):  # rezystor pionowy: korpus y..y+40 na linii x
        self.rect(x - 10, y, 20, 40, '#fff', '#111')
        if side == 'right': self.text(x + 16, y + 24, label, 12, '#111', 'start', True)
        else: self.text(x - 16, y + 24, label, 12, '#111', 'end', True)
    def gnd(self, x, y):                         # symbol masy, gorny koniec w (x,y)
        for i, hw in enumerate((14, 9, 4)): self.line(x - hw, y + i * 5, x + hw, y + i * 5, C_GND, 2.5)
    def out(self, w=W, h=H, inner=False, y=0):
        head = (f'<svg x="0" y="{y}" width="{w}" height="{h}" viewBox="0 0 {w} {h}">' if inner else
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="{F}">')
        return head + '\n' + '\n'.join(self.o) + '\n</svg>\n'


def base(title, title_col, left_title, pins_l, pins_r):
    s = Svg()
    s.rect(0, 0, W, H, '#fafafa', 'none', 0)
    s.text(W / 2, 40, title, 19, title_col, 'middle', True)
    s.rect(30, 66, XL - 30, 478, '#eef3ff', '#3355aa', 2, 8)
    s.text(115, 88, left_title, 13, '#3355aa', 'middle', True)
    s.rect(XR, 66, 170, 478, '#eafbea', '#2a8a2a', 2, 8)
    s.text(XR + 85, 88, 'Olimex ESP32-POE-ISO', 12, '#2a8a2a', 'middle', True)
    for y, name, sub, col in pins_l:
        s.text(44, y + 1, name, 13, col, 'start', True)
        if sub: s.text(44, y + 16, sub, 10.5, col)
    for y, name, sub, col in pins_r:
        s.text(XR + 14, y + 1, name, 13, col, 'start', True)
        if sub: s.text(XR + 14, y + 16, sub, 10.5, '#555')
    return s


def notes(s, lines):
    s.rect(30, 560, W - 60, 124, '#fff', '#bbb', 1.5, 8)
    for i, (t, col, bold) in enumerate(lines): s.text(46, 584 + i * 22, t, 12.5, col, 'start', bold)


def common_rx(s):
    # masa
    s.line(XL, YG, XR, YG, C_GND, 3)
    # B2 -> R2 -> GPIO32
    s.line(XL, YB2, XRES, YB2, C_B2); s.res_h(XRES, YB2, 'R2  1 k', C_B2); s.line(XRES + 60, YB2, XR, YB2, C_B2)
    # B3 -> R5 -> wezel dzielnika -> GPIO33, R6 do masy
    s.line(XL, YB3, XRES, YB3, C_B3); s.res_h(XRES, YB3, 'R5  10 k', C_B3); s.line(XRES + 60, YB3, XR, YB3, C_B3)
    s.dot(XTAP, YB3, C_B3)
    s.line(XTAP, YB3, XTAP, 330, C_B3); s.res_v(XTAP, 330, 'R6  5,1 k'); s.line(XTAP, 370, XTAP, 388, C_GND); s.gnd(XTAP, 388)
    s.text(XTAP + 20, 400, 'masa', 10.5, C_GND)


def stage_a(kolory):
    k = (lambda t: t) if kolory else (lambda t: '')
    s = base('ETAP A – NASŁUCH  (moduł wpięty, Olimex tylko czyta)', '#2a8a2a', 'RJ12 sterownika L-7',
             [(Y12, '+12 V (T1/B1)', k('brak w kablu 3-żyłowym'), C_12), (YB2, 'B2', k('zielony') or 'sterownik → moduł', C_B2),
              (YB3, 'B3', k('niebieski') or 'moduł → sterownik', C_B3), (YG, 'masa (T2/T3)', k('pomarańczowy'), C_GND)],
             [(YB2, 'GPIO32', 'odbiór B2', '#111'), (YB3, 'GPIO33', 'podgląd B3', '#111'), (YG, 'GND', '', '#111')])
    s.line(XL, Y12, 232, Y12, C_12); s.line(226, Y12 - 7, 240, Y12 + 7, C_12, 3); s.line(226, Y12 + 7, 240, Y12 - 7, C_12, 3)
    s.text(250, Y12 + 4, 'NIE PODŁĄCZAĆ do Olimexa', 12, C_12, 'start', True)
    common_rx(s)
    notes(s, [('Lutujesz tylko: masę, B2 → R2 → GPIO32, B3 → R5/R6 → GPIO33.', '#111', True),
              ('Bez R1 i bez tranzystora. Nadawanie wyłączone w firmware. Moduł zostaje wpięty i dalej steruje.', '#111', False),
              ('Masa: T2 lub T3 gniazda RJ12 (zmierzone 0 V względem masy modułu).', '#111', False),
              ('Symbol z trzema kreskami pod R6 = połączenie z tą samą masą.', '#555', False)])
    return s


def stage_b(kolory):
    k = (lambda t: t) if kolory else (lambda t: '')
    s = base('ETAP B – ZAMIANA MODUŁU  (moduł odłączony, Olimex czyta i nadaje)', '#b05a00', 'RJ12 sterownika L-7',
             [(Y12, '+12 V (T1/B1)', k('brak w kablu 3-żyłowym'), C_12), (YB2, 'B2', k('zielony') or 'sterownik → Olimex', C_B2),
              (YB3, 'B3', k('niebieski') or 'Olimex → sterownik', C_B3), (YG, 'masa (T2/T3)', k('pomarańczowy'), C_GND)],
             [(YB2, 'GPIO32', 'odbiór B2', '#111'), (YB3, 'GPIO33', 'podgląd B3', '#111'),
              (YTX, 'GPIO4', 'nadawanie, EXT1 pin 9', C_TX), (YG, 'GND', 'EXT1 pin 3', '#111')])
    s.line(XL, Y12, 232, Y12, C_12); s.line(226, Y12 - 7, 240, Y12 + 7, C_12, 3); s.line(226, Y12 + 7, 240, Y12 - 7, C_12, 3)
    s.text(250, Y12 + 4, 'NIE PODŁĄCZAĆ', 12, C_12, 'start', True)
    common_rx(s)
    # R1: sciaganie B2 do masy (sterownik podaje napiecie przy nadawaniu, w spoczynku linia ma byc przy 0 V)
    s.dot(XR1, YB2, C_B2); s.line(XR1, YB2, XR1, 224, C_B2); s.res_v(XR1, 224, 'R1  10 k', 'left'); s.line(XR1, 264, XR1, 278, C_GND); s.gnd(XR1, 278)
    s.text(XR1 + 20, 290, 'masa', 10.5, C_GND)
    # T1: kolektor do B3, emiter do masy, baza przez R3 z GPIO4, R4 baza-masa
    s.dot(XC, YB3, C_B3); s.line(XC, YB3, XC, 408, C_B3); s.line(XC, 408, XBAR, 422, C_B3)
    s.line(XBAR, 412, XBAR, 448, '#111', 4)
    s.line(XBAR, 438, XC, 452, C_GND); s.line(XC, 452, XC, YG, C_GND); s.dot(XC, YG, C_GND)
    s.o.append(f'<polygon points="{XC},{452} {XC + 11},{450} {XC + 6},{441}" fill="{C_GND}"/>')
    s.o.append(f'<circle cx="{XC + 9}" cy="430" r="30" fill="none" stroke="#111" stroke-width="1.5"/>')
    s.line(XBAR, YTX, XRES, YTX, C_TX); s.res_h(XRES, YTX, 'R3  10 k', C_TX); s.line(XRES + 60, YTX, XR, YTX, C_TX)
    s.dot(XB, YTX, C_TX); s.line(XB, YTX, XB, 446, C_TX); s.res_v(XB, 446, 'R4  100 k'); s.line(XB, 486, XB, YG, C_GND); s.dot(XB, YG, C_GND)
    s.text(XC - 8, 396, 'C', 11, '#111', 'end', True); s.text(XC - 8, 472, 'E', 11, '#111', 'end', True); s.text(XBAR + 22, 424, 'B', 11, '#111', 'start', True)
    s.text(292, 426, 'T1  NPN', 12, '#111', 'end', True); s.text(292, 442, '2N5249', 11, '#111', 'end'); s.text(292, 456, 'lub 2N3904', 11, '#111', 'end')
    notes(s, [('Dochodzi względem Etapu A: R1 (B2 do masy – NIE do +3,3 V) oraz nadajnik T1 z R3 i R4 na GPIO4.', '#b05a00', True),
              ('Nóżki TO-92: 2N3904 = E-B-C, 2N5249 (CDIL) = E-C-B. Sprawdź miernikiem przed lutowaniem.', C_12, True),
              ('Masa: T2 lub T3 gniazda RJ12. Symbol z trzema kreskami pod R1 i R6 = ta sama masa.', '#111', False),
              ('W spoczynku GPIO4 ma 3,3 V, T1 przewodzi i B3 jest przy masie (ok. 0,3 V). Bez Olimexa B3 ma ok. 7,5 V.', '#111', False),
              ('Nadawanie włączać dopiero, gdy moduł jest odłączony od linii.', '#111', False)])
    return s


def main():
    out, na, nb, nc = sys.argv[1:5]; kol = '--kolory' in sys.argv
    a, b = stage_a(kol), stage_b(kol)
    open(f'{out}/{na}', 'w').write(a.out()); open(f'{out}/{nb}', 'w').write(b.out())
    comb = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {2 * H}" width="{W}" height="{2 * H}" font-family="{F}">\n'
            + a.out(inner=True) + b.out(inner=True, y=H) + '</svg>\n')
    open(f'{out}/{nc}', 'w').write(comb)


main()
