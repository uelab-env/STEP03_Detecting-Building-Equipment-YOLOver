#!/usr/bin/env python3
"""京橋２丁目だけで、以前・従来手法の再実行・今回を比べる（集計値だけ）"""
import pandas as pd, numpy as np
R='/home/un_ishimura/03_SIP_gyomu/C_業務モデル/'
SETS={'以前':R+'03_Results_Analysis/past_results/中央区/261010_中央区_yolo',
      '再実行(竣工年なし)':'/tmp/claude-1000/-home-un-ishimura/8ad70f68-baf9-4ca2-9441-8e7f69be35d6/scratchpad/baseline2/02_SelectedBuildingModels/baseline',
      '今回':R+'03_G_Regional_BuildingList/02_SelectedBuildingModels/261010_中央区_yolo_竣工年'}
LAB={'Insulation':{1:'NoIns1',2:'Ins1',3:'Ins2',4:'InsL'},'Lighting':{1:'従来',2:'LED'},'HSCOP':{1:'L1',2:'L2',3:'L3',4:'L4'}}
COLS=['central','Plant','HVAC','Insulation','Lighting','HSCOP','HEX','VWV','NaturalVentilation','CO2control']
pd.set_option('display.width',250); pd.set_option('display.max_rows',400)
rows=[]; D={}
for y in [2022,2030]:
    for name,d in SETS.items():
        df=pd.read_csv(f'{d}/00_TokyoChuo_Buildings_Year{y}_withAddress.csv',low_memory=False)
        df=df[(df.大字名=='京橋')&(df.字丁目名=='２丁目')].copy()
        df['TFA']=pd.to_numeric(df.TFA); df['central']=np.where(df.Plant.isin(['EHP','GHP']),'個別','中央')
        D[(y,name)]=df
        for c in COLS:
            ga=df.groupby(c).TFA.sum()/df.TFA.sum()*100; gn=df.groupby(c).size()
            for k in gn.index: rows.append([y,c,LAB.get(c,{}).get(k,k),name,gn[k],ga[k]])
o=pd.DataFrame(rows,columns=['年','項目','値','版','棟数','面積%'])
p=o.pivot_table(index=['年','項目','値'],columns='版',values=['棟数','面積%'],fill_value=0)
p=p[[('棟数',n) for n in SETS]+[('面積%',n) for n in SETS]]
print(p.round(1).to_string())
print('棟数',{k:len(v) for k,v in D.items()},' 延床(万m2)',{k:round(v.TFA.sum()/1e4,2) for k,v in D.items()})
# 建物ごとに以前と同じ値になった割合（2022）
a=D[(2022,'以前')].set_index('RegionBuilding'); b=D[(2022,'今回')].set_index('RegionBuilding'); c=D[(2022,'再実行(竣工年なし)')].set_index('RegionBuilding')
for col in ['Plant','HVAC','Insulation','Lighting','HSCOP','HEX']:
    print(f'{col}: 以前と同じ値の棟 今回 {(a[col]==b.loc[a.index,col]).mean()*100:.0f}% / 再実行 {(a[col]==c.loc[a.index,col]).mean()*100:.0f}%')
# 今回の竣工期別
n=D[(2022,'今回')]
for col in ['central','Insulation','Lighting','HSCOP']:
    t=pd.crosstab(n.ConstructionPeriod,n[col]).reindex(['~1989','1990s','2000s','2010~']); print(col); print(t.to_string())
# YOLO 判定別の件数
print('PlantYOLO', n.PlantYOLO.fillna('なし').value_counts().to_dict())
