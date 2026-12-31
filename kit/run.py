"""Local signature reconciliation. No network or external submission."""
import argparse,csv,json,hashlib,math,sys,re
from io import BytesIO
from pathlib import Path
from PIL import Image
from pypdf import PdfReader,PdfWriter
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
args=argparse.ArgumentParser()
args.add_argument('folder',type=Path)
args.add_argument('--version',required=True)
args.add_argument('--font')
args.add_argument('--index',type=int,default=0)
args.add_argument('--final',action='store_true')
a=args.parse_args()
root=a.folder.resolve()
def check(test,msg):
 if not test: raise SystemExit(msg)
def rows(file):
 with (root/file).open(encoding='utf-8-sig',newline='') as f:
  return [{k:(v or '').strip() for k,v in r.items()} for r in csv.DictReader(f)]
def safe(x):
 check(x and not re.search(r'[\\/:*?"<>|\x00-\x1f]',x) and x not in ('.','..'),'文件名或版本不合法')
 return x
cfg=json.loads((root/'任务.json').read_text(encoding='utf-8-sig'))
title=safe(cfg['班级']+'-'+cfg['材料名'])
check(cfg['班级'] and cfg['材料名'] and cfg['声明'],'请填写班级、材料名和声明')
members=rows('名单.csv')
ids=[m['编号'] for m in members]
check(ids and all(ids) and len(ids)==len(set(ids)) and all(m['姓名'] for m in members),'名单为空、编号重复或缺姓名')
names={m['编号']:m['姓名'] for m in members}
hits={k:[] for k in ids}
selected={}; issues=[]; seen={}; duplicates=0; events=rows('记录.csv')
# With an original ledger, reconcile by source before rendering.
original=root/'原始提交.csv'
if original.exists():
 source_rows=rows('原始提交.csv')
 source={r['来源']:r for r in source_rows}
 check(len(source)==len(source_rows) and all(source),'原始来源缺失或重复，请先核对来源')
 used=set()
 for i,r in enumerate(events,2):
  key=r['来源']
  check(key in source and key not in used,f'记录行{i} 来源不在原表或重复')
  used.add(key)
  old=source[key]
  check(all(r[c]==old[c] for c in ('编号','姓名','本次同意')),f'记录行{i} 身份或同意与原表不一致，暂停出稿和催交')
  if old['图片代号']:
   check(Path(r['图片']).stem==old['图片代号'],f'记录行{i} 图片代号与原表不一致，暂停出稿')
  if cfg.get('演练') is True:
   check(r['图片']=='附件/'+old['图片代号']+'.png',f'记录行{i} 演练图片路径不符')
 check(used==set(source),'漏记原始来源 '+str(sorted(set(source)-used))+'，暂停出稿和催交')
for i,r in enumerate(events,2):
 k=r['编号'];tag='记录行'+str(i)
 if r['处置']=='排除' and r['说明']: continue
 if k not in names or names[k]!=r['姓名']:
  if k in names:hits[k].append(i)
  issues.append(tag+' 身份待核');continue
 hits[k].append(i)
 if r['处置'] in ('重复','被替换'):
  if not r['说明']:issues.append(tag+' 缺少处置依据')
  if r['处置']=='被替换':continue
  duplicates+=1
  continue
 if r['处置']!='采用' or r['本次同意']!='是' or not r['来源']:
  issues.append(tag+' 待核对来源、处置或同意');continue
 try:
  file=(root/r['图片']).resolve()
  check(file.is_relative_to((root/'附件').resolve()),tag+' 图片须在附件目录中')
  data=file.read_bytes()
  im=Image.open(BytesIO(data));im.load()
  if im.getexif().get(274,1)!=1:raise ValueError('先核对EXIF方向')
  digest=hashlib.sha256(data).hexdigest()
  box=[float(x) for x in (r['显示框'] or '0 0 1 1').split()]
  l,t,u,b=box;angle=int(r['逆时针度数'] or 0)
  if not(0<=l<u<=1 and 0<=t<b<=1 and angle in (0,90,180,270)):raise ValueError('显示框或方向有误')
 except Exception as e:
  issues.append(tag+' 附件错误 '+str(e));continue
 if digest in seen and seen[digest]!=k:
  issues.append(tag+' 与其他编号图片完全相同');selected[seen[digest]]=None;selected[k]=None;continue
 seen[digest]=k
 if k in selected:issues.append(tag+' 同一编号多条采用');selected[k]=None;continue
 selected[k]=(ImageReader(BytesIO(data)),box,angle)
ok=[k for k in ids if selected.get(k)]
missing=[k for k in ids if not hits[k]]
pending=[k for k in ids if hits[k] and k not in ok]
outside=[r['来源']+' '+r['姓名'] for r in events if r['处置']=='排除' and r['说明'] and r['编号'] not in names and r['姓名'] not in names.values()]
summary=dict(被替换=sum(r['处置']=='被替换' for r in events),排除=sum(r['处置']=='排除' for r in events),名单外排除=outside,应签=len(ids),原始行=len(events),采用=len(ok),标记重复=duplicates,没有对应记录=[k+' '+names[k] for k in missing],有记录待核=[k+' '+names[k] for k in pending],异常=issues)
print(json.dumps(summary,ensure_ascii=False))
if a.final:check(len(ok)==len(ids) and not issues and cfg.get('负责人已核对') is True and cfg.get('演练') is False,'停止生成正式版。请先收齐、处理异常并由负责人核对')
body=PdfReader(root/'正文.pdf')
check(len(body.pages)>0,'缺少正文')
fonts=[('/System/Library/Fonts/Supplemental/Songti.ttc',6),('C:/Windows/Fonts/simsun.ttc',0),('/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',0)]
if a.font:fonts.insert(0,(a.font,a.index))
for folder in ['/usr/share/fonts','/usr/local/share/fonts',str(Path.home()/'.local/share/fonts')]:
 for file in sorted(Path(folder).rglob('*')):
  if file.suffix.lower() in ('.ttf','.ttc') and re.search('droid|fallback|notosans(sc|cjk)|wqy|dejavusans|liberationsans|arphic|uming|ukai',file.name,re.I):fonts.append((str(file),0))
fonts.extend([('/System/Library/Fonts/Supplemental/Arial.ttf',0),('C:/Windows/Fonts/arial.ttf',0)])
need=set(title+cfg['声明']+cfg['日期']+''.join(ids+list(names.values()))+'0123456789 /-应签人采用份其余演练样张核对稿学生签字栏')-set(chr(10))
face={}
for j,(file,index) in enumerate(dict.fromkeys(fonts)):
 if not need:break
 if not Path(file).is_file():continue
 key='Face'+str(j)
 try:f=TTFont(key,file,subfontIndex=index)
 except Exception as e:
  print('跳过不兼容字体',file,str(e));continue
 use={ch for ch in need if f.face.charToGlyph.get(ord(ch))}
 if use:
  fm.registerFont(f);face.update(dict.fromkeys(use,key));need-=use;print('使用字体',file,index)
check(not need,'缺字 '+repr(sorted(need))+'，请用 --font 指定含 glyf 轮廓的中文 TTF/TTC，CFF 不支持。数字可补装 DejaVu Sans。')
def runs(v):
 import itertools
 for key,chars in itertools.groupby(v,key=face.__getitem__):yield key,''.join(chars)
def widthof(v,z):return sum(fm.stringWidth(t,k,z) for k,t in runs(v))
buf=BytesIO();c=canvas.Canvas(buf,pagesize=(595,842))
def label(x,y,v,size=11,width=498):
 z=min(size,size*width/max(1,widthof(v,size)))
 check(z>=7,'文字太长，请调整布局：'+v)
 for k,t in runs(v):
  c.setFont(k,z);c.drawString(x,y,t);x+=fm.stringWidth(t,k,z)
for page in range(math.ceil(len(ids)/33)):
 label(49,789,title,16,405)
 label(466,789,('演练样张' if cfg.get('演练') else '核对稿') if not a.final else '学生签字栏',11,85)
 y=756;line=''
 for ch in cfg['声明']:
  if ch=='\n' or widthof(line+ch,11.5)>490:
   label(49,y,line,11.5);line='';y-=17
  if ch!='\n':line+=ch
 label(49,y,line,11.5);check(y>=693,'声明超过四行，需调整签字页布局')
 label(49,662,('学生签字栏' if a.final else f'应签 {len(ids)} 人    采用 {len(ok)} 份    其余 {len(ids)-len(ok)} 人')+'    '+cfg['日期'],10,425)
 label(495,662,f'{page+1} / {math.ceil(len(ids)/33)}',10)
 c.setLineWidth(.45);c.setStrokeColorRGB(.6,.63,.65)
 for i,k in enumerate(ids[page*33:(page+1)*33]):
  x=49+i%3*166;y=647-(i//3+1)*53
  c.rect(x,y,166,53);label(x+4,y+33,k,8,57);label(x+4,y+16,names[k],8.5,57)
  if not selected.get(k):continue
  img,(l,t,u,b),angle=selected[k];W,H=img.getSize()
  w,h=W*(u-l),H*(b-t);scale=min(98/(h if angle%180 else w),42/(w if angle%180 else h))
  c.saveState();c.translate(x+112,y+26);c.rotate(angle);c.scale(scale,scale)
  path=c.beginPath();path.rect(-w/2,-h/2,w,h);c.clipPath(path,stroke=0)
  c.drawImage(img,-W*(l+u)/2,-H*(1-(t+b)/2),W,H,mask='auto');c.restoreState()
 c.showPage()
c.save()
out=PdfWriter()
for doc in [body,PdfReader(BytesIO(buf.getvalue()))]:
 for pg in doc.pages:out.add_page(pg)
res=BytesIO();out.write(res);res.seek(0)
verify=PdfReader(res)
check(len(verify.pages)==len(body.pages)+math.ceil(len(ids)/33),'页数异常')
check(sum(len(verify.pages[i].images) for i in range(len(body.pages),len(verify.pages)))==len(ok),'图片数量异常，请检查重复图片')
dest=root/'结果'/safe(a.version)
check(not dest.exists(),'该版本已存在，请更换版本号')
dest.mkdir(parents=True)
(dest/(title+('' if a.final else '-核对稿')+'.pdf')).write_bytes(res.getvalue())
(dest/'核对.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
with (dest/'逐人核对.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['编号','姓名','状态','对应记录行'])
 for k in ids:w.writerow([k,names[k],'采用' if k in ok else '待核' if hits[k] else '未匹配',' '.join(map(str,hits[k]))])
