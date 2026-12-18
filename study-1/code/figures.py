"""Plot only the two registered portfolio series and their disclosed split."""
from pathlib import Path
import datetime as dt, json, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from matplotlib import dates as mdates
from matplotlib.lines import Line2D
r=Path(sys.argv[1])/'results'
figs=r/'figures';figs.mkdir(exist_ok=True)
def load(k):return np.load(r/'tables'/f'{k}.npy')
nav=load('nav_series_2m')
reserve=load('floor_nav_series_2m')
split=28383
assert nav.shape==reserve.shape==(30504,)
d=np.datetime64('2023-06-23T00','h')+np.arange(len(nav))
ink='#132F40';muted='#465F6E';blue='#005981';rust='#B14523';green='#00695D'
plt.rcParams.update({'font.family':'DejaVu Sans','axes.spines.top':False,'axes.spines.left':False,
                     'axes.spines.right':False,'axes.edgecolor':'#A5B6BC','text.color':ink,
                     'axes.labelcolor':ink,'xtick.color':muted,'ytick.color':muted,'xtick.major.size':0,
                     'ytick.major.size':0,'path.simplify':False,'axes.axisbelow':True})
def base(tag,title,explain):
    fig=plt.figure(figsize=(11.5,5.55),dpi=152,facecolor='#FAFBFA')
    ax=fig.add_axes([.09,.205,.78,.515],facecolor='#FAFBFA')
    fig.text(.078,.91,tag,fontsize=9.4,color=green,fontweight='bold')
    fig.text(.078,.811,title,fontsize=20.4,fontweight='bold')
    fig.text(.078,.753,explain,fontsize=10.4,color=muted)
    ax.grid(axis='y',color='#D7E1E3',lw=.8)
    ax.tick_params(pad=9,labelsize=9.5)
    return fig,ax
def line(ax,x,y,name,color,dash,val,offset=0):
    ax.plot(x,y,color=color,lw=1.6,linestyle=dash,solid_capstyle='round')
    ax.plot(x[-1],y[-1],marker='o',ms=4,color=color,clip_on=False)
    ax.annotate(name+'\n'+val,(x[-1],y[-1]),xytext=(10,offset),textcoords='offset points',
                fontsize=10,color=color,va='center',fontweight='bold',annotation_clip=False)
def finish(fig,f,caption):
    fig.add_artist(Line2D([.078,.955],[.096,.096],color='#C8D6D9',lw=.8,transform=fig.transFigure))
    fig.text(.078,.043,caption,fontsize=9.1,color=muted)
    fig.savefig(figs/f,metadata={'Software':'OpenBasis Study 1'})
    plt.close(fig)
fig,ax=base('OPENBASIS    /    STUDY 1                                         01     FULL HISTORY',
            'What one dollar became after modeled costs',
            'Hourly marked equity per initial dollar     ·     23 Jun 2023 to 14 Dec 2026 UTC')
ax.axvspan(d[split-1],d[-1],color='#E1EAE6',zorder=-2)
ax.axvline(d[split-1],lw=.95,color=green,ls=':')
ax.annotate('Added period',xy=(d[split-1],1.302),xytext=(-9,0),textcoords='offset points',ha='right',va='center',color=green,fontsize=9)
line(ax,d,nav/2000000,'Baseline',blue,'-',f'${nav[-1]/2e6:.3f}')
line(ax,d,reserve/2000000,'Reserve',rust,(0,(4,2)),f'${reserve[-1]/2e6:.3f}')
ax.set(xlim=(d[0],d[-1]),ylim=(.99,1.32),yticks=np.arange(1,1.301,.05))
ax.yaxis.set_major_formatter(FuncFormatter(lambda x,_:f'${x:.2f}'))
ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1,7]));ax.xaxis.set_major_formatter(mdates.DateFormatter('%b %Y'))
finish(fig,'one-dollar.png','The reserve holds all capital in modeled Aave USDC. Daily depth and open interest stop on 3 Apr 2026 and are carried forward.')
fig,ax=base('OPENBASIS    /    STUDY 1                                         02     ADDITIONAL 2,121 HOURS',
            'The reserve pulled ahead in the added period',
            'Cumulative change from each balance at 17 Sep 2026, 14:00 UTC     ·     No portfolio reset')
xx=d[split-1:]
for series,tag,co,sty in [(nav,'Baseline',blue,'-'),(reserve,'Reserve',rust,(0,(4,2)))]:
    yy=(series[split-1:]/series[split-1]-1)*100
    line(ax,xx,yy,tag,co,sty,f'{yy[-1]:+.3f}%')
ax.axhline(0,color=muted,lw=.9)
ax.set_xlim(xx[0],xx[-1])
ax.yaxis.set_major_formatter(FuncFormatter(lambda x,_:f'{x:.2f}%'))
ax.set_xticks(np.array(['2026-09-18','2026-10-01','2026-10-15','2026-11-01','2026-11-15','2026-12-01','2026-12-14'],dtype='datetime64[D]'))
ax.xaxis.set_major_formatter(mdates.DateFormatter('%d %b'))
finish(fig,'extension.png','Returns cover 17 Sep to 14 Dec 2026. All added hours use the last observed depth and open-interest inputs from April.')
