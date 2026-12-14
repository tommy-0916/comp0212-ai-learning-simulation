"""Matched, level-stratified cluster bootstrap on the 30 numerical families."""
from pathlib import Path
import numpy as np
import json,collections,csv,itertools
from math import comb
D=Path(__file__).resolve().parent/'formal180'
OUT=D/'analysis'
OUT.mkdir(exist_ok=True)
A=('materials','general_ai','ai_tutor')
def get(p): return json.loads((D/p).read_text(encoding='utf-8'))
S=get("grades.json")
assert len(S)==180
B=get("protocol.json")['books']
F=sorted({b['family'] for b in B.values()})
cases=sorted(B)
assert len(F)==30 and [B[c]['level'] for c in cases]==sum(([name]*20 for name in ('easy','medium','hard')),[])
def save(name,rows):
    with (OUT/name).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
z={(s['book_id'],s['arm']):s for s in S}
r={}
for key,s in z.items():
    r[key]=dict(p1=s['p1']==[1,1],draft=s['p2_before']==[1,1],draft_choice=s['p2_before'][0],
      revised=s['p2_after']==[1,1],revised_choice=s['p2_after'][0],p3=s['p3']==[1,1],
      written=s['written']=='correct',direct=s['q3_written']==[1,1],direct_points=sum(s['q3_written']),
      gate=s['gate_open'],visible=s['visible'],q1=s['q1'],q2=s['q2'],q3=s['q3']==[1,1],q3_points=sum(s['q3']),
      total=s['exam_total'],field_direct=s['field_q3_written'],field_q3=s['field_q3'],
      is_wrong=s['written']=='wrong',unknown=s['written']=='unknown',incomplete=s['written']=='incomplete')
assert len(r)==180
assert all(len({r[b,a]['draft'] for a in A})==len({r[b,a]['gate'] for a in A})==1 for b in cases)
save('by_trajectory.csv',[dict(book=b,family=B[b]['family'],level=B[b]['level'],arm=a,**{k:int(v) for k,v in r[b,a].items()}) for b in cases for a in A])
groups={'all':cases,'excluding_two_retry_books':[b for b in cases if b not in ('F02-sum','F28-sum')],
    'excluding_two_retry_families':[b for b in cases if b[:3] not in ('F02','F28')]}
for level in ['easy','medium','hard']:
    groups[level]=[b for b in cases if B[b]['level']==level]
for kind in ['difference','sum']:
    groups[kind]=[b for b in cases if B[b]['rule']==kind]
for flag in ('draft','draft_choice','gate'):
    for val in (0,1):
        groups[flag+str(val)]=[b for b in cases if r[b,A[0]][flag]==val]
audit=get("audit.json")
flagged={p.split('/')[1] for k in ('non_json_replies','schema_deviations','duplicate_json_keys') for p in audit[k]}
groups['excluding_format_books']=[b for b in cases if b not in flagged]
summ=[]
for n,books in groups.items():
    for a in A:
        m=dict(subset=n,arm=a,books=len(books),**{key:sum(int(r[b,a][key]) for b in books) for key in next(iter(r.values()))})
        summ.append(m)
        if n=='all':print(m)
save('counts.csv',summ)
rng=np.random.default_rng(212180)
draw=np.concatenate([rng.integers(i,i+10,(100000,10),dtype=np.int16) for i in (0,10,20)],axis=1)
def exact_p(arr):
    sums=collections.Counter({0:1})
    for v in arr:
        if not v:continue
        new=collections.Counter()
        for k,n in sums.items():
            new[k+int(v)]+=n
            new[k-int(v)]+=n
        sums=new
    return sum(n for k,n in sums.items() if abs(k)>=abs(arr.sum()))/sum(sums.values())
ci=[]
for metric in ('written','direct','q3','total','revised','p3','field_direct','field_q3','q2'):
    for a,h in [(A[1],A[0]),(A[2],A[0]),(A[2],A[1])]:
        scale=1 if metric=='total' else 100
        delta=np.array([int(r[b,a][metric])-int(r[b,h][metric]) for b in cases])
        clusters=delta.reshape((30,2)).sum(1)
        sims=clusters[draw].sum(axis=1)*scale/60
        lo,hi=np.quantile(sims,[.025,.975])
        item=dict(outcome=metric,arm=a,reference=h,unit='marks / 4' if metric=='total' else 'pp',wins=int(sum(delta>0)),losses=int(sum(delta<0)),
                  ties=int(sum(delta==0)),nonzero_clusters=int(sum(clusters!=0)),difference=round(delta.mean()*scale,7),
                  low=round(lo,7),high=round(hi,7),two_sided_family_sign_p=round(exact_p(clusters),7))
        ci.append(item)
        if metric in ('written','q3','total'):print(item)
save('paired_intervals.csv',ci)
dis=[]
for b in cases:
    wr=[int(r[b,a]['written']) for a in A]
    qq=[int(r[b,a]['q3']) for a in A]
    if len(set(wr))>1 or wr!=qq and any(qq):
        dis.append(dict(book=b,gate=int(r[b,A[0]]['gate']),**{a+'_written':v for a,v in zip(A,wr)},**{a+'_q3':v for a,v in zip(A,qq)}))
save('discordant.csv',dis)
assert all(t['written']==t['direct'] and t['q3']==(t['gate'] and t['direct']) for t in r.values())
(OUT/'method.json').write_text(json.dumps(dict(resamples=100000,seed=212180,strata=3,clusters_per_stratum=10,books_per_cluster=2,
    bootstrap="Stratified percentile bootstrap of paired family differences, 95%. Treat outcomes and actual gates as fixed by family.",
    sign_check="Two-sided sensitivity only. Flip both books of a family together under exchangeability of the two labels within each family. Unadjusted.",
    identities_checked="Across these 180 records, written correct == full direct Q3. Full gated Q3 == gate and full direct Q3. These were graded separately.",
    flagged_books=sorted(flagged)),indent=2)+'\n',encoding='utf8')

