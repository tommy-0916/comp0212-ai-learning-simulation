"""Generate original, data-linked figures with no network or model calls."""
from pathlib import Path
import csv, json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,FancyArrowPatch
from matplotlib.colors import ListedColormap
import numpy as np
D=Path(__file__).resolve().parent/'formal180'
OUT=D/'figures'
OUT.mkdir(exist_ok=True)
def rows(path):
    with open(D/path,encoding='utf-8-sig') as f:return list(csv.DictReader(f))
navy,teal,orange,muted,light="#163950","#087E76","#AF5224","#496576","#DFE9ED"
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'text.color':navy,'axes.labelcolor':navy,
    'xtick.color':muted,'ytick.color':navy,'axes.edgecolor':light,'axes.spines.top':False,'axes.spines.right':False,
    'xtick.major.size':0,'ytick.major.size':0,'axes.axisbelow':True})
def finish(name):
    plt.savefig(OUT/(name+'.png'),bbox_inches='tight',dpi=330,pad_inches=.05,facecolor='white')
    plt.close()
def node(ax,x,y,w,h,head,body,c=navy):
    ax.add_patch(Rectangle((x,y),w,h,ec=c,lw=1,fc='#F4F9FA' if c==navy else '#EFF8F5'))
    ax.text(x+w/2,y+.66*h,head,ha='center',va='center',fontsize=9.6,fontweight='bold',color=c)
    ax.text(x+w/2,y+.29*h,body,ha='center',va='center',fontsize=8.5,color=navy)
def arrow(ax,x,y,u,v):
    ax.add_patch(FancyArrowPatch((x,y),(u,v),arrowstyle='-|>',color=muted,mutation_scale=11,lw=1.1))
fig,ax=plt.subplots(figsize=(6.6,3.6))
ax.set(xlim=(0,10),ylim=(0,6.4));ax.axis('off')
node(ax,2.15,5.3,5.7,1,'One draft per workbook','P1 example and P2 first attempt')
for x,title,desc in [(0.06,'Self-review','No extra advice'),(3.46,'General AI','Free-text advice'),(6.86,'Tutor hint','One guiding question')]:
    node(ax,x,3.55,3.08,1,title,desc)
    arrow(ax,5,5.29,x+1.54,4.56)
    arrow(ax,x+1.54,3.54,5,2.84)
node(ax,1.9,1.8,6.2,1.04,'Revise P2 and solve P3 independently','Write one rule before seeing the P3 solution',teal)
for x,title,desc in [(.05,'Direct transfer test','Q3 reads the written rule'),(5.17,'Exam after the ODE draw','Q1–Q3 read the rule only if U < K')]:
    node(ax,x,.05,4.78,1,title,desc,teal)
    arrow(ax,5,1.79,x+2.39,1.06)
finish('design')
data=[r for r in rows('empirical/adjusted.csv') if r['sample']=='ITT' and r['comparison'].endswith(' - Control') and r['outcome'] in ('exam','practice')]
assert len(data)==4
fig,ax=plt.subplots(figsize=(6.2,2.26))
for d,y in zip(data,[3.3,2.3,1,0]):
    l,m,h=[float(d[z])*100 for z in ('ci95_low','estimate','ci95_high')]
    c=teal if d['outcome']=='practice' else orange
    ax.errorbar(m,y,xerr=[[m-l],[h-m]],fmt='o',ms=5.6,capsize=3,color=c,lw=1.7)
    ax.text(h+1.1,y,f'{m:+.2f}',va='center',fontweight='bold',color=c,fontsize=9)
ax.axvline(0,ls='--',lw=1,c=muted)
ax.axhline(1.65,color=light,lw=.8)
ax.set(xticks=range(-10,51,10),xlim=(-12,54),ylim=(-.55,3.85),xlabel='Adjusted difference from control (percentage points)')
ax.set_yticks([3.3,2.3,1,0],['Practice, Base','Practice, Tutor','Exam, Base','Exam, Tutor'])
ax.spines['left'].set_visible(False)
ax.grid(axis='x',color=light,lw=.6)
finish('classroom')
panels=rows('analysis/paired_intervals.csv')
fig,ax=plt.subplots(figsize=(6.1,2.58))
for group,base in enumerate(['written','q3']):
    records=[x for x in panels if x['outcome']==base]
    for ix,d in enumerate(records):
        y=(2-ix)*1.23+.21*(-1 if group else 1)
        l,m,h=[float(d[z]) for z in ('low','difference','high')]
        ax.errorbar(m,y,xerr=[[m-l],[h-m]],fmt=('o','s')[group],ms=5.2,capsize=3,
            color=(teal,orange)[group],lw=1.7,label=('Written rule','Q3 after draw')[group] if ix==0 else None)
ax.axvline(0,ls='--',lw=1,c=muted)
ax.set(xticks=range(-10,16,5),xlim=(-11,16),ylim=(-.63,3.09),xlabel='Difference in success rates (percentage points)')
ax.set_yticks([2.46,1.23,0],['General AI vs self','Tutor vs self','Tutor vs general AI'])
ax.grid(axis='x',color=light,lw=.6);ax.spines['left'].set_visible(False)
ax.legend(frameon=False,ncol=2,loc='lower center',bbox_to_anchor=(.5,.99))
finish('paired')
dis=rows('analysis/discordant.csv')
names=['Self-review','General AI','Tutor hint']
a=['materials','general_ai','ai_tutor']
fig,ax=plt.subplots(figsize=(6.55,2.47))
matrix=[]
for m in ['written','q3']:
    for cond in a:matrix.append([int(d[cond+'_'+m]) if m=='written' or int(d['gate']) else -1 for d in dis])
ax.imshow(matrix,cmap=ListedColormap(['#E1E8EB','#F7DCCA','#A9DCD3']),interpolation='nearest',aspect='auto',vmin=-1,vmax=1)
for i,row in enumerate(matrix):
    for j,v in enumerate(row):
        ax.text(j,i,{-1:'–',0:'0',1:'1'}[v],ha='center',va='center',fontweight='bold',color=navy if v!=-1 else muted)
ax.set_yticks(range(6),['Rule   '+x for x in names]+['Q3   '+x for x in names])
ax.set_xticks(range(len(dis)),[d['book'][1:3]+d['book'][4].upper() for d in dis],fontsize=8.8)
ax.xaxis.tick_top()
for x in np.arange(.5,len(dis)-.5):ax.axvline(x,color='white',lw=1.4)
for y in np.arange(.5,5):ax.axhline(y,color='white',lw=4 if y==2.5 else 1.2)
for s in ax.spines.values():s.set_visible(False)
finish('cases')
fig,(ax,bx)=plt.subplots(1,2,figsize=(6.5,2.8),gridspec_kw={'wspace':.36})
x=np.linspace(0,10,301)
for rate,colour in zip([.1,.25,.5,1],[muted,teal,orange,navy]):
    ax.plot(x,(1-np.exp(-x*rate))*100,color=colour,label=str(rate),lw=2 if rate==.25 else 1.25)
ax.axvline(3,color='#78919C',lw=.85,linestyle='--')
ax.plot(3,100*(1-np.exp(-.75)),'o',color=teal,ms=5)
ax.set(ylabel='Access probability (%)',xlabel='Practice units',xlim=(0,10),ylim=(0,102),xticks=[0,3,6,10])
ax.legend(frameon=False,ncol=2,loc='lower right',fontsize=7.7,handlelength=1.3,columnspacing=.8)
ax.grid(axis='y',color=light,lw=.65)
ax.set_title('A   Access from a zero start',loc='left',fontsize=9.2,fontweight='bold')
gate=1-np.exp(-.75)
dist={0:1.}
for i in sorted({d['book'][:3] for d in dis}):
    delta=sum(int(d['ai_tutor_written'])-int(d['materials_written']) for d in dis if d['book'][:3]==i)
    nd={}
    for j,p in dist.items():
        nd[j]=nd.get(j,0)+p*(1-gate)
        nd[j+delta]=nd.get(j+delta,0)+p*gate
    dist=nd
assert abs(sum(dist.values())-1)<1e-9
xx=sorted(dist)
bx.bar(xx,[100*dist[i] for i in xx],color=[(orange if i<0 else teal if i>0 else '#A4B7C3') for i in xx],width=.79)
bx.set(xticks=xx,ylim=(0,32),xlabel='Extra Q3 successes out of 60',ylabel='Probability (%)')
bx.grid(axis='y',color=light,lw=.65)
bx.set_title('B   Tutor minus self-review',loc='left',fontsize=9.2,fontweight='bold')
finish('replay')
print('Exact P(tutor > self):',sum(v for k,v in dist.items() if k>0))

