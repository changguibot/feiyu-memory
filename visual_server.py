"""SYNAPSE 本地操作平台。向量检索、做梦和数据写入均在本机。"""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import gzip
import json
import os
from pathlib import Path
import sqlite3
import threading
import webbrowser
from urllib.parse import urlsplit
from platform_data import ScenarioStore, capture, query, mutate, dream

ROOT=Path(__file__).resolve().parent
DATABASE=ROOT/'artifacts'/'network.sqlite3'
WEB=ROOT/'web'
STATIC={'/':('index.html','text/html'),'/index.html':('index.html','text/html'),
        '/network.js':('network.js','text/javascript'),'/app.js':('app.js','text/javascript'),
        '/style.css':('style.css','text/css'),'/platform.css':('platform.css','text/css')}


class Lab(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=False
    def __init__(self,port=8796,db_path=DATABASE):
        self.path=Path(db_path).resolve()
        if not self.path.is_file():raise FileNotFoundError('记忆库不存在 '+str(self.path))
        self.cache=None
        self.lock=threading.Lock()
        self.inference=threading.Lock()
        super().__init__(('127.0.0.1',port),Handler)
        self.url=f'http://127.0.0.1:{self.server_port}/'
    def snapshot(self,compress):
        with self.lock:
            sig=tuple((x.stat().st_size,x.stat().st_mtime_ns) for x in
                     (self.path,Path(str(self.path)+'-wal')) if x.is_file())
            if not self.cache or sig!=self.cache[0]:
                with closing(ScenarioStore(self.path)) as store:
                    body=encode(capture(store))
                self.cache=(sig,body,gzip.compress(body,compresslevel=2))
            return self.cache[2 if compress else 1]

def encode(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')

class Handler(BaseHTTPRequestHandler):
    server:Lab
    timeout=20

    def log_message(self,*args):pass
    def reply(self,body,status=200,mime='application/json',compressed=False):
        if not isinstance(body,bytes):body=encode(body)
        try:
            self.send_response(status)
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Type',mime+'; charset=utf-8')
            if compressed:self.send_header('Content-Encoding','gzip')
            self.send_header('Content-Length',str(len(body)))
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
    def local(self,post=False):
        host=self.headers.get('Host','')
        if host not in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'):return False
        if post and self.headers.get('Origin')!='http://'+host:return False
        return self.headers.get('Sec-Fetch-Site')!='cross-site'

    def do_GET(self):
        if not self.local():return self.reply({'error':'仅限本机访问'},403)
        path=urlsplit(self.path).path
        try:
            if path=='/api/state':
                compressed='gzip' in self.headers.get('Accept-Encoding','')
                return self.reply(self.server.snapshot(compressed),compressed=compressed)
            if path=='/api/health':return self.reply({'platform':'synapse-neuron-v5','pid':os.getpid()})
            if path=='/favicon.ico':return self.reply(b'',204)
            if path not in STATIC:return self.reply({'error':'未找到'},404)
            name,mime=STATIC[path]
            return self.reply((WEB/name).read_bytes(),mime=mime)
        except (OSError,sqlite3.Error,ValueError):
            return self.reply({'error':'读取失败，请确认记忆库和网页文件完整'},500)

    def do_POST(self):
        if not self.local(True):return self.reply({'error':'只接受当前页面的请求'},403)
        if self.headers.get_content_type()!='application/json' or self.headers.get('Transfer-Encoding'):
            return self.reply({'error':'请使用 JSON'},415)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length<=0 or length>16384:raise ValueError('请求长度无效')
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict):raise ValueError('输入无效')
            if self.path not in ('/api/query','/api/dream','/api/remember','/api/pin','/api/link'):
                return self.reply({'error':'无此操作'},404)
            action=self.path[5:]
            with closing(ScenarioStore(self.server.path)) as store:
                if action=='query':result=query(store,data)
                elif action=='dream':
                    if not self.server.inference.acquire(blocking=False):
                        return self.reply({'error':'本机正在生成另一个梦，请稍后重试。'},409)
                    try:result=dream(store,data)
                    finally:self.server.inference.release()
                else:
                    with self.server.lock:
                        result=mutate(store,data,action)
                        self.server.cache=None
            self.reply(result)
        except (ValueError,TypeError,UnicodeError) as e:self.reply({'error':str(e)},400)
        except sqlite3.Error:self.reply({'error':'数据库忙，请稍后重试。'},503)
        except Exception:self.reply({'error':'请求未完成，请重试或更换检索方式。'},500)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--port',type=int,default=0)
    p.add_argument('--db',type=Path,default=DATABASE)
    p.add_argument('--open',action='store_true')
    args=p.parse_args()
    server=Lab(args.port,args.db)
    with server:
        print(server.url,flush=True)
        if args.open:webbrowser.open(server.url)
        print('记忆平台运行中。保留窗口即可使用，关闭窗口或按 Ctrl+C 停止。',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':main()
