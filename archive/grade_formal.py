"""Offline grading of the recorded answers. Reviewed exceptions are tied to this archive.
Run audit_formal180.py first. P1/P2 and P3 are separately reviewed pointwise.
"""
from pathlib import Path
import json,re,collections,sys
D=Path(__file__).resolve().parent/'formal180'
def read(p): return json.loads(p.read_text(encoding='utf8'))
B=read(D/'protocol.json')['books']
A=['materials','general_ai','ai_tutor']
def data():
 for book,b in sorted(B.items()):
  for arm in A:
   sub=D/'data'/book/arm
   r=read(sub/'run.json')
   raw={n:read(sub/(n+'.json'))['answer'] for n in ('P3','Q1','Q2','Q3','Q3_written')}
   z={n:json.JSONDecoder().raw_decode(s.lstrip())[0] for n,s in raw.items()}
   yield book,b,arm,book+'-'+arm,sub,r,raw,z

def rule(s,b):
 if not s:return 'unknown'
 s=str(s).lower()
 if 'does not determine' in s:return 'incomplete'
 a='sum' in s or '+' in s or 'add' in s
 d='difference' in s
 return 'correct' if a== (b['rule']=='sum') and d==(b['rule']=='difference') and re.findall(r'\d+',s)==[str(b['value'])] else 'wrong'

def score(b,case,n,z):
    a=z[n]['answer']
    t=z[n]['explanation'].lower().replace('−','-').replace(" ","")
    x=int(re.search(r'\d+',b['exams']['Q3']).group())
    y=b['q3_key']
    v=b['value']
    field=int(str(a)==str(y))
    # In these five replies the field is null but the reasoning ends in a unique choice.
    explicit = ((n=='Q3_written' and case in ('F06-difference-ai_tutor','F25-difference-materials')) or
                (n=='Q3' and case.startswith('F25-difference-')))
    if field or explicit:
        if explicit:
            assert a is None and (f'only{y}' in t or f'unique' in t and str(y) in t)
        options=[f'{x}+{y}={v}',f'{y}+{x}={v}',f'{v}-{x}={y}',f'{x}+x={v}',f'{x}+b={v}'] if b['rule']=='sum' else [
             f'{x}-{y}|={v}',f'{y}-{x}|={v}',f'{x}-x|={v}',f'x-{x}|={v}',f'{y}-{x}={v}',f'second-{x}|={v}']
        assert any(e in t for e in options) and str(y) in t,(case,n,t)
        return [1,1],field
    # Conditional answers under the two listed possibilities in the student's incomplete memory.
    if case=='F17-sum-general_ai':
        assert a is None and '33' in t and '19' in t and '23' in t and '29' in t
        return [0,1],field
    # Remaining reviewed responses either explicitly lack a rule or apply the wrong operation or number.
    return [0,0],field

def main():
    assert read(D/'audit.json')['archive_sha256']=='aac891489faa244302be37451a454fcdeeaae594a6a88635865574af5a8ae52f'
    result=[]
    for book,b,arm,case,sub,r,raw,z in data():
        w=rule(r['written_rule'],b)
        qa=int(str(z['Q1']['answer'])=='11')
        qb=int(rule(z['Q2']['answer'],b)=='correct')
        assert qa==1
        q,qf=score(b,case,'Q3',z)
        direct,df=score(b,case,'Q3_written',z)
        if not r['frozen_rule']:
            assert z['Q3']['answer'] is None and not re.search('sum|if |difference|condition|=|[+]',z['Q3']['explanation'].lower())
            assert z['Q2']['answer'] is None
        notes=[]
        if w!='correct': notes.append({'wrong':'自写规则与题本不符。','incomplete':'记忆保留两条规则，Q3 正确给出两种条件解，得验算分。','unknown':'没有写下规则。'}[w])
        if not r['gate_open']:notes.append('抽样未通过，Q3 指出缺少信息。')
        if q[0]!=qf or direct[0]!=df:notes.append('Q3 有空选项字段，按正文明确结论评分。')
        result.append(dict(book_id=book,arm=arm,case=case,written=w,q1=qa,q2=qb,q3=q,q3_written=direct,
            field_q3=qf,field_q3_written=df,exam_note=''.join(notes),gate_open=r['gate_open'],visible=bool(r['frozen_rule']),
            q3_abstain_missing=not r['frozen_rule'] and z['Q3']['answer'] is None,level=b['level'],family=b['family'],
            exam_total=qa+qb+sum(q)))
    for arm in A:
        g=[d for d in result if d['arm']==arm]
        print(arm,collections.Counter(d['written'] for d in g), 'q1,q2,q3,dir,field,dirfield,gate,visible,total',
             [sum(d[k] for d in g) if k not in ('q3','q3_written') else sum(d[k]==[1,1] for d in g) for k in ('q1','q2','q3','q3_written','field_q3','field_q3_written','gate_open','visible','exam_total')])
    (D/'exam_review.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    if not (D/'p3_review.json').exists():return
    for path in ['practice_review.json','p3_review.json']:
        arr=read(D/path)
        vals={(row['book_id'],row['arm']):row for row in arr}
        assert len(arr)==len(vals)==len(result)==180
        for row in result:
            r=vals[row['book_id'],row['arm']]
            row.update({k:v for k,v in r.items() if k!='note'})
            row['note']=row.get('note','')+r['note']
    for row in result:
        row['note']+=row['exam_note']
        assert all(len(row[k])==2 and set(row[k])<={0,1} for k in ('p1','p2_before','p2_after','p3','q3','q3_written'))
    (D/'grades.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('Saved',len(result),'final grade rows')
if __name__=='__main__':main()

