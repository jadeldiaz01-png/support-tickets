"""Loopback lab only: real Chrome and Keycloak, synthetic realm, no app data."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError, HTTPError
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

PORT=18443
DRIVER=19517
STAGE="bootstrap"
def stage(value):
 global STAGE
 STAGE=value
 print("ST_OIDC_STAGE="+value,flush=True)
ISSUER=f"http://127.0.0.1:{PORT}/realms/lab-browser"
CALLBACK=f"http://127.0.0.1:{PORT}/lab-browser-return"
IMAGE="quay.io/keycloak/keycloak@sha256:75b5c435a83b530caba5923922f93d47b2e3f8b4ad9e79200581122996653e55"
CLIENT="lab-browser"
USERS={"tenant-a":"alpha", "tenant-b":"beta"}
class NoRedirect(HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):
  return None
opener=build_opener(ProxyHandler({}),NoRedirect())

def call(url,data=None,headers=None,method=None):
 with opener.open(Request(url,data=data,headers=headers or {},method=method),timeout=20) as resp:
  return json.load(resp)

def docker(*args,check=True):
 return subprocess.run(["docker",*args],check=check,capture_output=True,text=True,timeout=100).stdout.strip()

def wait_json(url,timeout):
 deadline=time.monotonic()+timeout
 last="none"
 while time.monotonic()<deadline:
  try:
   return call(url)
  except HTTPError as exc:
   last=f"http-{exc.code}"
  except (OSError,URLError,ValueError) as exc:
   last=type(exc).__name__
  time.sleep(1)
 print("ST_OIDC_LAST_READINESS="+last,flush=True)
 raise RuntimeError("readiness timed out")

def wd(path,body=None,method=None):
 return call(f"http://127.0.0.1:{DRIVER}"+path,
  json.dumps(body).encode() if body is not None else None,
  {"Content-Type":"application/json"},method)["value"]

def find(session, element):
 deadline=time.monotonic()+15
 while time.monotonic()<deadline:
  try:
   v=wd(session+"/element",{"using":"css selector","value":element})
   return v["element-6066-11e4-a52e-4f735466cecf"]
  except HTTPError:
   time.sleep(0.3)
 raise RuntimeError("login form did not render")

def login(user,password,expected,phase):
 stage(phase+"_webdriver")
 key=secrets.token_urlsafe(48)
 ch=base64.urlsafe_b64encode(hashlib.sha256(key.encode("ascii")).digest()).rstrip(b"=").decode()
 state=secrets.token_urlsafe(24)
 client=wd("/session",{"capabilities":{"alwaysMatch":{"browserName":"chrome",
  "acceptInsecureCerts":False,"goog:chromeOptions":{"args":["--headless","--disable-gpu","--disable-background-networking","--no-first-run"]}}}})
 session="/session/"+client["sessionId"]
 try:
  stage(phase+"_authorization_form")
  wd(session+"/url",{"url":ISSUER+"/protocol/openid-connect/auth?"+urlencode({
   "client_id":CLIENT,"redirect_uri":CALLBACK,"response_type":"code","scope":"openid profile",
   "state":state,"code_challenge":ch,"code_challenge_method":"S256"})})
  for css,value in [("#username",user),("#password",password)]:
   wd(session+"/element/"+find(session,css)+"/value",{"text":value})
  wd(session+"/element/"+find(session,"#kc-login")+"/click",{})
  stage(phase+"_callback")
  end=time.monotonic()+15
  while time.monotonic()<end:
   u=urlsplit(wd(session+"/url"))
   got=parse_qs(u.query)
   if f"{u.scheme}://{u.netloc}{u.path}"==CALLBACK:
    break
   time.sleep(.3)
  else:
   execution=got.get("execution",[""])[0].lower().replace("_","-")
   label=("profile_required" if "profile" in execution else
     "required_action" if "/login-actions/required-action" in u.path else
     "login_action" if "/login-actions/" in u.path else "other")
   print("ST_OIDC_CALLBACK_LOCATION="+label,flush=True)
   raise RuntimeError("OIDC callback did not arrive")
  if got.get("state")!=[state] or not got.get("code") or got.get("error"):
   raise RuntimeError("invalid OIDC callback")
  stage(phase+"_token_exchange")
  token=call(ISSUER+"/protocol/openid-connect/token",urlencode({
   "grant_type":"authorization_code","client_id":CLIENT,
   "redirect_uri":CALLBACK,"code_verifier":key,"code":got["code"][0]}).encode(),
   {"Content-Type":"application/x-www-form-urlencoded"})
  stage(phase+"_userinfo")
  ident=call(ISSUER+"/protocol/openid-connect/userinfo",
    headers={"Authorization":"Bearer "+token["access_token"]})
  if ident.get("tenant_id")!=expected or ident.get("preferred_username")!=user:
   raise RuntimeError("unexpected fixture identity")
  if not ident.get("sub"):
   raise RuntimeError("missing fixture subject")
  return ident["sub"]
 finally:
  wd(session,method="DELETE")

def main():
 if os.geteuid()==0 or not shutil.which("chromedriver"):
  raise RuntimeError("nonroot ChromeDriver required")
 stage("registry_pull")
 docker("pull","--platform","linux/amd64",IMAGE)
 stage("fixture_generation")
 with tempfile.TemporaryDirectory() as d:
  p=Path(d)/"lab-browser-realm.json"
  passwords={u:secrets.token_urlsafe(28) for u in USERS}
  p.write_text(json.dumps({"realm":"lab-browser","enabled":True,"sslRequired":"none",
    "registrationAllowed":False,"clients":[{"clientId":CLIENT,"enabled":True,"publicClient":True,
     "standardFlowEnabled":True,"directAccessGrantsEnabled":False,"redirectUris":[CALLBACK],
     "attributes":{"pkce.code.challenge.method":"S256"},
     "protocolMappers":[{"name":"tenant-id","protocol":"openid-connect","protocolMapper":"oidc-usermodel-attribute-mapper",
      "config":{"user.attribute":"tenant_id","claim.name":"tenant_id","jsonType.label":"String","userinfo.token.claim":"true"}}]}],
    "users":[{"username":u,"enabled":True,"firstName":"Demo","lastName":v.capitalize(),
      "email":u+"@example.invalid","emailVerified":True,"requiredActions":[],"attributes":{"tenant_id":[v]},
      "credentials":[{"type":"password","value":passwords[u],"temporary":False}]} for u,v in USERS.items()]}))
  p.chmod(0o644) # container's nonroot UID can read, parent directory private
  name="st-browser-idp-"+secrets.token_hex(5)
  with open(Path(d)/"driver.log","w") as log:
   proc=subprocess.Popen(["chromedriver",f"--port={DRIVER}"],stdout=log,stderr=log)
   try:
    stage("webdriver_readiness")
    wait_json(f"http://127.0.0.1:{DRIVER}/status",15)
    stage("keycloak_container_start")
    docker("run","-d","--name",name,"-p",f"127.0.0.1:{PORT}:8080",
      "-v",str(p)+":/opt/keycloak/data/import/lab-browser-realm.json:ro",IMAGE,"start-dev","--import-realm")
    stage("keycloak_initial_readiness")
    wait_json(ISSUER+"/.well-known/openid-configuration",130)
    before={u:login(u,passwords[u],v,"before") for u,v in USERS.items()}
    if len(set(before.values()))!=2:
     raise RuntimeError("expected distinct subjects")
    started=docker("inspect","--format","{{.State.StartedAt}}",name)
    stage("keycloak_restart")
    docker("restart",name)
    stage("keycloak_post_restart_readiness")
    wait_json(ISSUER+"/.well-known/openid-configuration",130)
    if started==docker("inspect","--format","{{.State.StartedAt}}",name):
     raise RuntimeError("Keycloak restart not established")
    after={u:login(u,passwords[u],v,"after") for u,v in USERS.items()}
    if after!=before:
     raise RuntimeError("unexpected identity change after restart")
    print("ST_BROWSER_KEYCLOAK_SYNTHETIC_PASS=true identities=2 fresh_logins=4")
    print("ST_FULL_GUEST_REBOOT=false ST_APP_INTEGRATION=false PRODUCTION_AUTHORIZED=false")
   except Exception:
    print("ST_OIDC_CONTAINER_STATE="+docker("inspect","--format","{{.State.Status}}:{{.State.ExitCode}}",name,check=False))
    logs=subprocess.run(["docker","logs","--tail","120",name],capture_output=True,text=True,timeout=15)
    msg=(logs.stdout+logs.stderr).lower()
    for label in ["permission denied","address already in use","import completed","error importing","failed to start","started in","cannot import"]:
     print("ST_OIDC_IDP_SIGNAL",label,msg.count(label),flush=True)
    raise
   finally:
    try:
     docker("rm","-f",name,check=False)
    finally:
     proc.terminate()
     try: proc.wait(timeout=5)
     except subprocess.TimeoutExpired:
      proc.kill();proc.wait()
if __name__=="__main__":
 try:
  main()
 except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
  print("ST_BROWSER_KEYCLOAK_SYNTHETIC_PASS=false stage="+STAGE+" class="+type(exc).__name__)
  sys.exit(1)
