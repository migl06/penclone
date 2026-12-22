"""How much of the white between letters belongs to the whole word (#161)?

    python3 research/gap_variation.py PROFILE [CONDITION,...]

Held-out lines, 2 folds x 5 seeds, real and generated through the same cuts. min: smallest white between two letters; area: mean white
over the shared height (x-heights). icc: share of the variance that belongs to the word, words with at least 3 gaps. The last lines test the
writer's share against gaps dealt out at random and give a bootstrap interval over words. Only aggregate numbers are printed.
"""
import multiprocessing as mp
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'pipeline')]
import numpy as np  # noqa: E402
import harness as H  # noqa: E402
import line_defects as D  # noqa: E402
import run_experiments as E  # noqa: E402


def gaps(L):
    at={(x['word'],x['ci']):x for x in L};out={}
    for a in L:
        b=at.get((a['word'],a['ci']+1))
        if b is None or not(a['char'].isalpha() and b['char'].isalpha()) or (a['join_out'] is not None and b['join_in'] is not None):continue
        g=D.neighbour_gaps([a,b]);
        if not g or g[0][3] is None:continue
        rb,lb=a['profile'][1],b['profile'][0];k=np.isfinite(rb)&np.isfinite(lb)
        area=float(np.clip(lb[k]-rb[k],0,None).mean())/D.XH_EM if k.sum()>=3 else np.nan
        out.setdefault(str(a['word']),[]).append((g[0][3],area,a['char']+b['char']))
    return out
def job(x):
    cid,f,s=x;W=D.W;E.W=W;te=sorted(W.fold(f)[1]);
    if cid=='writer': t,man,pages=W.train(f),H.sub_manifest(W.man,set(te)),W.pages
    else:
        c=E.CONDITIONS[cid];t=W.train(f,*H.train_args(c))
        st=dict(c['style']);
        pages,man,_=H.render([W.man['lines'][i]['text'] for i in te],E.glyphs_for(W,c,t,f),t['layout'],str(s),st,c['ms'],t['xh_pt'],W.man,legacy=not c.get('app'))
    return cid,[ (f,s,k,v) for k,v in gaps(D.judge(pages,man,t,None)[0]).items()]
def stats(ws):
    ws=[np.array([(a,b) for a,b,_ in v[3]]) for v in ws]; o={}
    al=np.concatenate(ws)
    for i,n in((0,'min'),(1,'area')):
        a=al[:,i];a=a[np.isfinite(a)]
        z=[w[:,i][np.isfinite(w[:,i])] for w in ws];z=[w for w in z if len(w)>=3]
        N=sum(map(len,z));within=sum(((w-w.mean())**2).sum() for w in z)/(N-len(z));m=np.array([w.mean() for w in z]);tot=np.concatenate(z).var(ddof=1)
        d=np.concatenate([w-np.median(w) for w in z])
        o[n]=dict(n=len(a),med=round(np.median(a),3),sd=round(a.std(),3),within=round(within**.5,3),icc=round(1-within/tot,3),q=np.percentile(a,[2.5,10,50,90,97.5]).round(2).tolist(),dev=np.percentile(d,[2.5,10,90,97.5]).round(2).tolist(),nb=round(np.corrcoef(np.concatenate([w[:-1] for w in z]),np.concatenate([w[1:] for w in z]))[0,1],2))
    return o
def pairs(ws):
    o={}
    for i,n in((0,'min'),(1,'area')):
        by={};a=[]
        for v in ws:
            for g in v[3]:
                if np.isfinite(g[i]):by.setdefault(g[2].lower(),[]).append(g[i]);a.append(g[i])
        z=[np.array(x) for x in by.values() if len(x)>=4]
        N=sum(map(len,z));w=(sum(((x-x.mean())**2).sum() for x in z)/(N-len(z)))**.5
        t=np.concatenate(z).std(ddof=1);o[n]=dict(pairs=len(z),n=N,within_pair=round(float(w),3),total=round(float(t),3),explained=round(float(1-(w/t)**2),3))
    return o
if __name__=='__main__':
    D.W=H.Writer(sys.argv[1]);C=(sys.argv[2] if len(sys.argv)>2 else 'M1').split(',')
    ks={(f,*H.train_args(E.CONDITIONS[c])) for c in C for f in(0,1)}|{(f,True,None) for f in(0,1)}
    E.W=D.W
    with mp.get_context('fork').Pool(4) as p:
        p.starmap(D.W.train,sorted(ks,key=str),chunksize=1)
        r=p.map(job,[('writer',f,0) for f in(0,1)]+[(c,f,s) for c in C for f in(0,1) for s in range(1,6)],chunksize=1)
    for c in ['writer']+C:
        w=[x for cid,v in r if cid==c for x in v];s=stats(w);s['pairs']=pairs(w);print(c);[print('  ',k,v) for k,v in s.items()]
    ws=[v for cid,x in r if cid=='writer' for v in x];rng=np.random.default_rng(0)
    for i,n in((0,'min'),(1,'area')):
        z=[np.array([g[i] for g in v[3] if np.isfinite(g[i])]) for v in ws];z=[w for w in z if len(w)>=3]
        def icc(z):
            N=sum(map(len,z));return 1-sum(((w-w.mean())**2).sum() for w in z)/(N-len(z))/np.concatenate(z).var(ddof=1)
        a=np.concatenate(z);cut=np.cumsum([len(w) for w in z])[:-1]
        p=np.array([icc(np.split(rng.permutation(a),cut)) for _ in range(4000)])
        bt=[icc([z[j] for j in rng.integers(len(z),size=len(z))]) for _ in range(2000)]
        print('PERM',n,len(z),round(icc(z),3),'p',(p>=icc(z)).mean(),'boot',np.percentile(bt,[2.5,97.5]).round(3))
