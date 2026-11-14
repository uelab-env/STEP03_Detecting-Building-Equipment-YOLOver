#!/usr/bin/env python3
"""以前の結果・従来手法の再実行・竣工年あり の3つを、ストック全体（延床面積の重み）で比べる。集計値だけを出す"""
import pandas as pd, numpy as np
R='/home/un_ishimura/03_SIP_gyomu/C_業務モデル/'
SETS={'以前(past_results)':R+'03_Results_Analysis/past_results/中央区/261010_中央区_yolo',
      '従来手法の再実行':'/tmp/claude-1000/-home-un-ishimura/8ad70f68-baf9-4ca2-9441-8e7f69be35d6/scratchpad/baseline2/02_SelectedBuildingModels/baseline',
      '竣工年あり(今回)':R+'03_G_Regional_BuildingList/02_SelectedBuildingModels/261010_中央区_yolo_竣工年'}
KY=R+'03_G_Regional_BuildingList/02_SelectedBuildingModels/261010_京橋二丁目_yolo_竣工年'
LAB={'Insulation':{1:'NoIns1',2:'Ins1',3:'Ins2',4:'InsL'},'Lighting':{1:'従来',2:'LED'},'HSCOP':{1:'L1',2:'L2',3:'L3',4:'L4'}}
COLS=['Plant','HVAC','Insulation','Lighting','HSCOP','HEX','VWV','NaturalVentilation','CO2control']
out=[]
for y in [2022,2030,2050]:
    for name,d in SETS.items():
        df=pd.read_csv(f'{d}/00_TokyoChuo_Buildings_Year{y}_withAddress.csv',low_memory=False)
        df['TFA']=pd.to_numeric(df.TFA)
        df['central']=np.where(df.Plant.isin(['EHP','GHP']),'個別','中央')
        for scope,s in [('全用途',df),('事務所',df[df.Building=='Office'])]:
            tot=s.TFA.sum()
            for c in COLS+['central']:
                g=s.groupby(c).TFA.sum()/tot*100
                for k,v in g.items():
                    out.append([y,scope,c,LAB.get(c,{}).get(k,k),name,v])
o=pd.DataFrame(out,columns=['年','範囲','項目','値','版','割合'])
p=o.pivot_table(index=['年','範囲','項目','値'],columns='版',values='割合',fill_value=0)[list(SETS)]
p['今回−以前']=p['竣工年あり(今回)']-p['以前(past_results)']
p['再実行−以前(乱数の差)']=p['従来手法の再実行']-p['以前(past_results)']
pd.set_option('display.width',220); pd.set_option('display.max_rows',500)
p.round(1).to_csv('/tmp/claude-1000/-home-un-ishimura/8ad70f68-baf9-4ca2-9441-8e7f69be35d6/scratchpad/stock_compare.csv',encoding='utf-8-sig')
show=p[(p.index.get_level_values('項目').isin(['central','Plant','Insulation','Lighting','HSCOP','HEX','VWV','NaturalVentilation','CO2control','HVAC']))]
print(show.round(1).to_string())
# 全体の延床面積
for name,d in SETS.items():
    df=pd.read_csv(f'{d}/00_TokyoChuo_Buildings_Year2022_withAddress.csv',low_memory=False); print(name,'棟数',len(df),'延床合計(万m2)',round(pd.to_numeric(df.TFA).sum()/1e4,1))
# 京橋二丁目の整合確認
for y in [2022]:
    b=pd.read_csv(f'{KY}/00_TokyoChuo_Buildings_Year{y}.csv',index_col=0); h=pd.read_csv(f'{KY}/00_TokyoChuoDHW_Buildings_Year{y}.csv',index_col=0)
    w=pd.read_csv(f'{KY}/00_TokyoChuo_Buildings_Year{y}_withAddress.csv',index_col=0)
    ok=(b.loc[h.index,'RegionBuilding'].values==h.RegionBuilding.values).all() and (b.loc[h.index,'NoBuilding'].values==h.NoBuilding.values).all()
    print('京橋二丁目',y,'建物',len(b),'DHW',len(h),'DHW行番号→建物の対応一致',ok,'withAddressの町丁目',w.groupby(['大字名','字丁目名']).size().to_dict())
    print('  竣工期',w.ConstructionPeriod.value_counts().to_dict(),' 用途',w.Building.value_counts().to_dict())
