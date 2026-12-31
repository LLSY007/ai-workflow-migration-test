"""V2.2 read-only local checks. No HTTP requests."""
import sys,json,hashlib,socket,re,argparse,datetime,importlib.metadata as meta
from pathlib import Path
base=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=argparse.ArgumentParser()
p.add_argument('--verify-receipt',type=Path)
p.add_argument('--zip',type=Path)
a=p.parse_args()
if a.zip:print(a.zip.name,a.zip.stat().st_size,sha(a.zip))
manifest=json.loads((base/'SHA256SUMS.json').read_text(encoding='utf8'))
bad=[k for k,h in manifest.items() if not (base/k).is_file() or sha(base/k)!=h]
if bad and (not a.verify_receipt or '报送演练/演练班-成果汇总.pdf' in bad):sys.exit('缺失或变动，请核对原包 '+str(bad))
if a.verify_receipt:
 f=a.verify_receipt
 if not f.is_file():sys.exit('回执缺失，状态待核，禁止重交')
 r=json.loads(f.read_text(encoding='utf-8-sig'))
 name='演练班-成果汇总.pdf'
 fields=dict(状态='本机演练提交成功',文件=name,班级='演练班',提交人='样例负责人',SHA256=sha(base/'报送演练'/name))
 try:
  good=all(r.get(k)==v for k,v in fields.items()) and re.fullmatch('DEMO-[A-F0-9]{10}',r['编号']) and datetime.datetime.fromisoformat(r['时间']).tzinfo
 except (KeyError,TypeError,ValueError,AttributeError):good=False
 if not good:sys.exit('回执不一致，待核，禁止重交')
 print('演练字段及附件哈希一致，仍须对照交接单核对编号和时间。禁止重交',r['编号'],r['时间'])
 sys.exit()
print('原包文件一致',len(manifest),'Python',sys.version.split()[0])
if sys.version_info<(3,9):sys.exit('请使用 Python 3.9+')
for lib in ['reportlab','Pillow','pypdf']:
 try:print(lib,meta.version(lib))
 except meta.PackageNotFoundError:print(lib,'缺失，请按 requirements.txt 准备第一关')
if (base/'报送演练/本机演练回执.json').exists():sys.exit('已有回执，只查证')
with socket.socket() as s:
 if sys.platform!='win32':s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
 try:s.bind(('127.0.0.1',18763))
 except OSError as e:sys.exit('端口不可绑定，第二关暂停，勿操作其他进程 '+str(e))
print('端口可用，浏览器访问仍须独立验证')
