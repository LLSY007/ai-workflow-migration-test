"""Loopback-only classroom receipt exercise. Python 3.9+. No internet connection."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import hashlib,json,secrets,datetime,time
from urllib.parse import unquote
base=Path(__file__).resolve().parent
host='127.0.0.1:18763'
filename='演练班-成果汇总.pdf'
expected=(base/filename).read_bytes()
digest=hashlib.sha256(expected).hexdigest()
receipt=base/'本机演练回执.json'
pending={}
run_id=secrets.token_hex(4)
class Handler(BaseHTTPRequestHandler):
 def reply(self,code,data,typ='application/json'):
  if typ=='application/json':data=json.dumps(data,ensure_ascii=False).encode()
  self.send_response(code)
  for k,v in [('Content-Type',typ+'; charset=utf-8'),('Cache-Control','no-store'),('Content-Length',str(len(data))),('X-Frame-Options','DENY'),('X-Content-Type-Options','nosniff')]:self.send_header(k,v)
  self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.headers.get('Host')!=host:return self.reply(403,{})
  if self.path=='/collect':return self.reply(200,(base/'form.html').read_bytes().replace(b'__RUN_ID__',run_id.encode()),'text/html')
  if self.path=='/status':return self.reply(200,json.loads(receipt.read_text(encoding='utf8')) if receipt.exists() else {})
  return self.reply(404,{})
 def do_POST(self):
  if self.headers.get('Host')!=host or self.headers.get('Origin')!='http://'+host:return self.reply(403,{})
  if self.path not in ('/upload','/submit'):return self.reply(404,{})
  if receipt.exists():return self.reply(409,{'error':'本机已有回执，请查询记录，勿重复提交'})
  size=int(self.headers.get('Content-Length','0'))
  if not 0<size<=2*1024*1024:return self.reply(413,{'error':'大小不符'})
  data=self.rfile.read(size)
  if self.path=='/upload':
   if unquote(self.headers.get('X-Filename',''))!=filename or data!=expected:return self.reply(400,{'error':'演练文件名或内容不符'})
   key=secrets.token_hex(12);pending[key]=time.monotonic()+3
   return self.reply(200,{'key':key,'filename':filename})
  try:obj=json.loads(data)
  except ValueError:return self.reply(400,{'error':'格式错误'})
  if not isinstance(obj,dict) or not isinstance(obj.get('key'),str) or obj['key'] not in pending or pending[obj['key']]>time.monotonic():return self.reply(400,{'error':'附件未就绪'})
  if obj.get('group')!='演练班' or obj.get('name')!='样例负责人':return self.reply(400,{'error':'请检查填写内容'})
  record=dict(状态='本机演练提交成功',编号='DEMO-'+secrets.token_hex(5).upper(),时间=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),班级=obj['group'],提交人=obj['name'],文件=filename,SHA256=digest)
  try:
   with receipt.open('x',encoding='utf8') as f:json.dump(record,f,ensure_ascii=False,indent=2)
  except FileExistsError:return self.reply(409,{'error':'已存在，请查询记录'})
  pending.clear()
  return self.reply(200,record)
if __name__=='__main__':
 import signal
 stop=False
 def end(*args):
  global stop
  stop=True
 for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,end)
 Handler.timeout=8
 with HTTPServer(('127.0.0.1',18763),Handler) as srv:
  print('本机演练 http://'+host+'/collect 服务识别码',run_id,'Ctrl+C 结束，30分钟自动停止',flush=True)
  srv.timeout=.4
  deadline=time.monotonic()+1800
  while not stop and time.monotonic()<deadline:srv.handle_request()
