"""Serwer podgladu z obsluga Range (przewijanie wideo w Chrome). python3 range_server.py <katalog> <port>"""
import os,sys,re,http.server,socketserver
class H(http.server.SimpleHTTPRequestHandler):
    def send_head(self):
        path=self.translate_path(self.path)
        if os.path.isdir(path) or not os.path.isfile(path): return super().send_head()
        rng=self.headers.get('Range'); size=os.path.getsize(path); ctype=self.guess_type(path)
        f=open(path,'rb')
        m=re.match(r'bytes=(\d*)-(\d*)',rng or '')
        if not m:
            self.send_response(200); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(size))
            self.send_header('Accept-Ranges','bytes'); self.send_header('Cache-Control','no-cache'); self.end_headers(); return f
        a,b=m.groups()
        if a=='': a=max(0,size-int(b)); b=size-1
        else: a=int(a); b=int(b) if b else size-1
        b=min(b,size-1)
        if a>=size: self.send_error(416); f.close(); return None
        self.send_response(206); self.send_header('Content-Type',ctype); self.send_header('Accept-Ranges','bytes')
        self.send_header('Content-Range',f'bytes {a}-{b}/{size}'); self.send_header('Content-Length',str(b-a+1)); self.send_header('Cache-Control','no-cache'); self.end_headers()
        f.seek(a); self._left=b-a+1; return f
    def copyfile(self,src,dst):
        left=getattr(self,'_left',None)
        if left is None: return super().copyfile(src,dst)
        try:
            while left>0:
                buf=src.read(min(1<<20,left))
                if not buf: break
                dst.write(buf); left-=len(buf)
        except (BrokenPipeError,ConnectionResetError): pass
        self._left=None
    def log_message(self,*a): pass
os.chdir(sys.argv[1])
class S(socketserver.ThreadingMixIn,http.server.HTTPServer): daemon_threads=True; allow_reuse_address=True
S(('127.0.0.1',int(sys.argv[2])),H).serve_forever()
