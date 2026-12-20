"""Disposable loopback proof only; never connect to a configured secrets server."""
import http.client
import json
import socket
import ssl
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit

SUMMARY = "/v1/dashboards/tickets/summary"
READY = "/health/ready"
MAX = 65536

class BaoFixture:
    def __init__(self, lab, binary, cert, key):
        self.path = lab
        self.cert = cert
        with socket.socket() as s:
            s.bind(("127.0.0.1",0))
            self.port = s.getsockname()[1]
        config = lab / "bao-ephemeral.hcl"
        config.write_text(f'''ui = false
disable_mlock = true
storage "inmem" {{}}
listener "tcp" {{
  address = "127.0.0.1:{self.port}"
  tls_cert_file = "{cert}"
  tls_key_file = "{key}"
}}
api_addr = "https://127.0.0.1:{self.port}"
''')
        self.proc = subprocess.Popen([str(binary),"server","-config="+str(config)],
            env={"PATH":"/usr/bin:/bin","HOME":str(lab)},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            end=time.monotonic()+25
            while time.monotonic()<end and self.proc.poll() is None:
                try:
                    if self.request("GET","/v1/sys/health")[0] in (501,503):
                        break
                except (OSError,http.client.HTTPException):
                    pass
                time.sleep(.25)
            else:
                raise RuntimeError("OpenBao fixture readiness")
            status, result=self.request("PUT","/v1/sys/init",{"secret_shares":1,"secret_threshold":1})
            if status!=200: raise RuntimeError("OpenBao fixture init")
            self.share=result["keys_base64"][0]
            self.token=result["root_token"]
        except BaseException:
            self.close()
            raise
    def request(self, method, path, payload=None, token=None):
        return bao_request(self.port,self.cert,method,path,payload,token)
    def access(self):
        try:
            status,data=self.request("GET","/v1/sys/health")
            return (status==200 and data.get("initialized") is True and data.get("sealed") is False
                    and data.get("standby") is False)
        except (OSError,ValueError,http.client.HTTPException,AttributeError):
            return False
    def write_control(self):
        fn=self.path/"bao-fixture-control.json"
        with fn.open("x") as file:
            fn.chmod(0o600)
            json.dump({"port":self.port,"share":self.share,"token":self.token},file)
    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=7)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=3)
        (self.path/"bao-fixture-control.json").unlink(missing_ok=True)

def bao_request(port, cert, method, path, payload=None, token=None):
    if type(port) is not int or not 0<port<65536:
        raise ValueError("fixture port invalid")
    c=http.client.HTTPSConnection("127.0.0.1",port,context=ssl.create_default_context(cafile=str(cert)),timeout=2)
    headers={"Content-Type":"application/json"}
    if token: headers["X-Vault-Token"]=token
    try:
        c.request(method,path,None if payload is None else json.dumps(payload),headers)
        r=c.getresponse()
        body=r.read(8193)
        if len(body)>8192: raise ValueError("unexpected fixture response")
        return r.status,json.loads(body) if body else {}
    finally:
        c.close()

def serve_guard(port, upstream_port, can_read):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def answer(self,status,data):
            self.send_response(status)
            self.send_header("Content-Type","application/json")
            self.send_header("Cache-Control","private, no-store")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def unavailable(self):
            self.answer(503,b'{"detail":"LAB_SOURCE_UNAVAILABLE"}')
        def do_GET(self):
            u=urlsplit(self.path)
            if u.scheme or u.netloc or u.path not in (READY,SUMMARY):
                return self.answer(404,b'{}')
            gated=u.path==SUMMARY
            if gated and can_read() is not True:
                return self.unavailable()
            conn=http.client.HTTPConnection("127.0.0.1",upstream_port,timeout=4)
            try:
                headers={"Accept":"application/json"}
                if gated and self.headers.get("Authorization"):
                    headers["Authorization"]=self.headers["Authorization"]
                conn.request("GET",self.path,headers=headers)
                response=conn.getresponse()
                data=response.read(MAX+1)
                status=response.status
                if len(data)>MAX or not 200<=status<600 or 300<=status<400:
                    return self.unavailable()
                if gated and can_read() is not True:
                    return self.unavailable()
                self.answer(status,data)
            except (OSError,ValueError,http.client.HTTPException):
                self.unavailable()
            finally:
                conn.close()
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    thread=Thread(target=server.serve_forever,daemon=True)
    thread.start()
    return server,thread
