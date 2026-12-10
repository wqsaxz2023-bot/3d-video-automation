from pathlib import Path
import json
B=Path('$HOME/Documents/ClaudeCodeProjects/双桶_小衣服搬家记')
V=B/'06_视频片段/动画重制_v3'
A=B/'07_后期/监督版/角色对白/VoxCPM2_六角色_20261111_试看版/dialogue'
NEW=B/'07_后期/动画重制_v3/新增对白'
# Preliminary source selection; run only after visual acceptance of each range.
shotspec=[
 ('01_basket',V/'批次B/B01_basket_v1.mp4',.5,4.5),
 ('02_map',V/'试片/T01_map_v1.mp4',.5,3.5),
 ('03_question',V/'批次B/B02_bib_reaction_v1.mp4',0,2.75),
 ('04_rescue',V/'批次C/C01_rescue_v1.mp4',0,5),
 ('05_steps',V/'批次D/D02_steps_close_v1.mp4',2.5,7.5),
 ('06_lower_wait',V/'批次C/C05_lower_entry_v2.mp4',0,2),
 ('07_upper',V/'批次D/D01_upper_settle_v1.mp4',0,5),
 ('08_lower_jump',V/'批次C/C05_lower_entry_v2.mp4',3.75,5.75),
 ('08_bubbles',V/'批次B/B05_bubble_team_v1.mp4',.5,4.5),
 ('09_dry',V/'批次C/C03_dry_wind_v1.mp4',0,5),
 ('10_shoe',B/'06_视频片段/搬家记/S01_v2.mp4',.5,3.5),
 ('11_final',V/'修复/C06_final_productlocked_v1.mp4',.25,4.5),
]
shots=[];starts={};cursor=0
for sid,source,begin,end in shotspec:
    starts[sid]=cursor
    shots.append(dict(id=sid,source=str(source),**{'in':begin,'out':end}))
    if sid=='08_lower_jump': shots[-1]['crop']='440:782:210:170'
    cursor+=round((end-begin)*24)/24
linespec=[
 ('D01','01_basket',.20,'又……要跟臭球鞋一起洗啦……','zuozuo'),
 ('D02','02_map',.20,'嘘，我有张秘密地图。','xinxin'),
 ('V31','03_question',.10,'两间房，住得下我们四个？','jinjin'),
 ('V32','04_rescue',-.10,'等等，我回来接你！','youyou'),
 ('V34','04_rescue',1.45,'抓稳，别着急。','jinjin'),
 ('D09','05_steps',.30,'那是……小房子？','zuozuo'),
 ('D11','07_upper',.15,'贴身的，住楼上。','xinxin'),
 ('D12','07_upper',2.35,'嗯……这才像话。','jinjin'),
 ('V33','06_lower_wait',.15,'我们俩住一间呀！','youyou'),
 ('D13','08_lower_jump',.05,'袜子，住下边！','youyou'),
 ('D15','08_bubbles',.05,'开工咯，把脏东西赶跑！','foreman'),
 ('D16','08_bubbles',2.30,'再见啦，小灰灰。','zuozuo'),
 ('D19','09_dry',.50,'哇，好干净！','zuozuo'),
 ('D21','10_shoe',.10,'我也想……单独洗！','shoe'),
 ('D22','11_final',.15,'你有你的大房间呀。','xinxin'),
 ('D24','11_final',2.20,'小件分开洗。','xinxin'),
 ('D25','11_final',2.20,'小件分开洗。','jinjin'),
 ('D26','11_final',2.20,'小件分开洗。','zuozuo'),
 ('D27','11_final',2.20,'小件分开洗。','youyou'),
]
lines=[]
for ident,shot,offset,text,voice in linespec:
    row=dict(id=ident,start=round(starts[shot]+offset,6),source=str((NEW if ident.startswith('V') else A)/(ident+'.wav')),text=text,voice=voice,tempo=1,caption_y=1715)
    if ident in ['D24','D25','D26','D27']:
        seconds={'D24':1.410,'D25':1.620,'D26':1.460,'D27':1.240}[ident]
        row.update(caption_group='final_chorus',gain_db=0 if ident=='D24' else -20,tempo=seconds/1.410)
    lines.append(row)
catalog=json.loads(Path('/private/tmp/xiaoyifu_v3_audio_catalog.json').read_text())
fx_by_id={x['id']:x for x in catalog['sfx_inventory']}
fxspec=[
 (2,'01_basket',.55,-6), (4,'02_map',.65,-3),
 (6,'04_rescue',1.20,-5), (22,'04_rescue',1.85,-3), (8,'04_rescue',3.50,-5),
 (19,'05_steps',1.75,-4), (14,'06_lower_wait',0,-8),
 (20,'07_upper',2.0,-5), (23,'08_lower_jump',1.25,-3),
 (25,'08_bubbles',1.9,-5), (26,'08_bubbles',2.5,-5), (29,'08_bubbles',3.4,-5),
 (34,'09_dry',0,-5), (35,'09_dry',1.75,-9),
 (39,'11_final',2.75,-5),
]
sfx=[dict(source=fx_by_id[i]['source'],start=round(starts[shot]+t,6),gain_db=g,event_id=i) for i,shot,t,g in fxspec]
plan=dict(duration=round(cursor,6),shots=shots,lines=lines,sfx=sfx,music_source=str(B/'07_后期/监督版/音乐音效_v2/BGM.wav'),status='source_ranges_visually_reviewed',editorial_note='Actual cloth animation. Upper threshold and second sock entry omitted by explicit cuts; native C05 teleport frames excluded. C06 rigid product restoration preserves moving cloth foreground. D01 has minor internal steel texture drift, without exterior geometric changes.')
Path('/private/tmp/xiaoyifu_v3_edit.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2))
print(json.dumps({'duration':cursor,'shots':len(shots),'lines':len(lines),'plan':'/private/tmp/xiaoyifu_v3_edit.json'},ensure_ascii=False))
