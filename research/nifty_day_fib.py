"""Research only (lakky, 2026-12-31): the day fib of lakky's Nifty 15m chart ("Shiva SD v12.16", not in any repo).

Worked out from their screenshot: the swing starts at the day's first extreme (first candle green = low, red =
high) and runs with the price; it is fixed once a closed candle has pulled back 0.30% from its extreme. If the
start is taken out before that, it flips. Matches 6 of 6 readable days of 18-28 Dec 2026 to the paisa (T below);
17 Dec has the same candles, but Yahoo's opening high is ~10 points above TradingView's.
"""
import csv
from pathlib import Path
from collections import OrderedDict
D=OrderedDict()
for r in csv.DictReader(open(Path(__file__).parent / 'out/nifty_day_fib/nifty_15m.csv')):
    D.setdefault(r['ist'][:10],[]).append([r['ist'][11:]]+[float(r[k]) for k in 'ohlc'])
# screenshot: (start, end) prices + end time; 17 from box edges only
T={'2026-12-17':(None,None),'2026-12-18':(25713.8,25543.4),'2026-12-21':(25759.5,25551.1),'2026-12-22':(25609.05,25247.95),'2026-12-23':(25354.9,25471.95),'2026-12-24':(25496.1,25285.25),'2026-12-28':(25163.55,25373.55)}
def run(b,mode,x):
    d=1 if b[0][4]>=b[0][1] else -1
    O,Oi=(b[0][3] if d>0 else b[0][2]),0
    E,Ei=(b[0][2] if d>0 else b[0][3]),0
    for i in range(1,len(b)):
        t,o,h,l,c=b[i]
        if (l<O if d>0 else h>O):      # origin taken out before it froze: flip, start at old extreme
            d=-d; O,Oi=E,Ei; E,Ei=(h if d>0 else l),i; continue
        if (h>E if d>0 else l<E): E,Ei=(h if d>0 else l),i
        else:
            ok = (i-Ei>=x) if mode=='bars' else ((E-l)/E*100>=x if d>0 else (h-E)/E*100>=x) if mode=='pct' else ((E-l) if d>0 else (h-E))/abs(E-O)>=x
            if ok: return O,E,b[Oi][0],b[Ei][0],t
    return O,E,b[Oi][0],b[Ei][0],None
if __name__=='__main__':
  for mode,xs in (('bars',range(1,14)),('pct',[.15,.2,.25,.27,.28,.29,.3,.31,.32,.35,.4]),('frac',[.2,.3,.34,.45,.5,.55,.66])):
    for x in xs:
        res={k:run(D[k],mode,x) for k in T}
        print(mode,x,''.join('Y' if res[k][:2]==T[k] else '.' for k in T if T[k][0]), res['2026-12-17'])
