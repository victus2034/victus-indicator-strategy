# separate recount: own candles, own lines, own walk; only the csv files and the index list are shared
import csv,gzip,datetime as dt,glob,os,sys
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from research.nse_weekly_invest import members
D=os.path.join(os.path.dirname(os.path.abspath(__file__)),'out','nse_weekly_invest','')
def load(f):
    rows=[]
    for r in csv.DictReader(gzip.open(f,'rt')):
        try:o,h,l,c,a=[float(r[k]) for k in('Open','High','Low','Close','Adj Close')]
        except ValueError: continue
        if min(o,h,l,c)<=0 or c!=c or (float(r['Volume'] or 0)==0 and h==l): continue
        rows.append([r['date'],o,h,l,c,a/c])
    return rows
def scale(rows,day,k):
    i=[r[0] for r in rows].index(day); k=k or rows[i][1]/rows[i-1][4]
    for r in rows[:i]:
        for j in(1,2,3,4): r[j]*=k
def weeks(rows):
    W=[];key=None
    for i,r in enumerate(rows):
        k=dt.date.fromisoformat(r[0]).isocalendar()[:2]
        if k!=key: W.append([r[1],r[2],r[3],r[4],i,i]);key=k
        else:
            w=W[-1];w[1]=max(w[1],r[2]);w[2]=min(w[2],r[3]);w[3]=r[4];w[5]=i
    return W
def signals(W):
    """resistance lines bar by bar"""
    hi=[w[1] for w in W]; cl=[w[3] for w in W]; live=[]; swings=[]; br={};near={};now={}
    for b in range(len(W)):
        p=b-10; fresh=None; gone=[]
        if p>=10 and all(hi[p]>hi[j] for j in range(p-10,p+11) if j!=p):
            prev=next((s for s in reversed(swings) if hi[s]>hi[p]),None)
            if prev is not None:
                lo=max(prev,b-499)
                x=min(range(lo,p),key=lambda k:((hi[p]-hi[k])/(p-k),k))
                m=(hi[p]-hi[x])/(p-x); y=lambda t,x=x,m=m:hi[x]+m*(t-x)
                dead=any(cl[t]>y(t) for t in range(p+1,b))
                gone=[q for q in live if q[0]==x]; live=[q for q in live if q[0]!=x]
                live.append([x,y,dead,b]); 
                if len(live)>6: gone.append(live[0]); live=live[1:]
            swings.append(p); swings=swings[-30:]
        for q in live+gone:
            if q[2]: continue
            v=q[1](b)
            if cl[b]>v:
                if q in gone: 
                    if q[3]<b: pass
                    else: continue
                q[2]=True
                if q[3]<b:
                    now[b]=W[b-1][2]
                    if W[b][0]<v: br[b]=max(br.get(b,0),v)
            elif v>0 and (v/cl[b]-1)*100<=2: near[b]=W[b][2]
    return br,near,now
def go(rows,W,sig,T,name):
    out=[];free=0
    for b in sorted(sig):
        d=rows[W[b][5]][0]
        if d<'2022-01-01' or b<free or b+1>=len(W) or name not in members(d): continue
        k=W[b+1][4];e=rows[k][1];sl=sig[b]
        if sl>=e: continue
        tp=e+T*(e-sl); px=None
        for i in range(k,len(rows)):
            _,o,h,l,c,f=rows[i]
            if l<=sl: px=min(o,sl) if i>k else sl;break
            if h>=tp: px=max(o,tp);break
        cost=.0025 if px else .00125
        g=(px or c)*f/rows[k][5]/e*(1-cost)-1
        out.append(g/((e-sl)/e))
        free=next(n for n,w in enumerate(W) if w[4]<=i<=w[5]) if px else 10**9
    return out
if __name__=='__main__':
    tot={}
    for f in sorted(glob.glob(D+'*.NS.csv.gz')):
        n=os.path.basename(f)[:-10]
        if n=='NIFTYBEES': continue
        r=load(f)
        if n=='TMPV': scale(r,'2025-10-14',None)
        if n=='TRENT': scale(r,'2026-01-01',2/3)
        W=weeks(r); S=dict(zip(('break','near','now'),signals(W)))
        for k in S:
            for T in(2,5,6): tot.setdefault((k,T),[]).extend(go(r,W,S[k],T,n))
    for k,v in tot.items(): print(k,len(v),round(sum(v),1),round(sum(v)/len(v),2))
