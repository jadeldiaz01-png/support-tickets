from pathlib import Path
from lab_bao_gate import BaoFixture, serve_guard
from contextlib import ExitStack
from datetime import datetime, timezone, timedelta
import base64, hashlib, json, os, re, secrets, shutil, socket, subprocess, sys, time, uuid
from urllib.parse import parse_qs, urlparse, urljoin
import httpx, jwt, psycopg
from psycopg import sql
os.umask(0o077)
src=Path(os.environ['ST_SOURCE'])
lab=Path(__file__).parent
pgbin=Path(os.environ['ST_PGBIN'])
share=Path(os.environ['ST_PGSHARE'])
opa=Path(os.environ['ST_OPA'])
tar=Path(os.environ['ST_KEYCLOAK_TAR'])
py=sys.executable
procs=[]
logs=[]
bao_handles=[]
def emit(k,v='PASS'):
    print(f'{k}={v}',flush=True)
def status(r,n,label):
    if r.status_code!=n:
        raise RuntimeError(f'{label}: expected {n}, observed {r.status_code}')
def run(args,name,cwd=src,env=None,input=None):
    with (lab/(name+'.log')).open('wb') as f:
        res=subprocess.run(args,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT,input=input,timeout=130)
    if res.returncode:
        raise RuntimeError(f'{name}_exit_{res.returncode}')
def spawn(args,name,cwd=src,env=None):
    f=(lab/(name+'.log')).open('ab')
    logs.append(f)
    p=subprocess.Popen(args,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT)
    procs.append(p)
    return p
def stop(p):
    if p.poll() is None:
        p.terminate()
        try: p.wait(timeout=8)
        except subprocess.TimeoutExpired: p.kill(); p.wait(timeout=5)
def available(*ports):
    with ExitStack() as s:
        return [s.enter_context(socket.socket()).getsockname()[1] for _ in ()] if False else reserve(s,ports)
def reserve(s,ports):
    out=[]
    for port in ports:
        sock=s.enter_context(socket.socket())
        sock.bind(('127.0.0.1',port))
        out.append(sock.getsockname()[1])
    return out
def wait(url,p,client,seconds=80):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if p.poll() is not None: raise RuntimeError(f'service_exited_{p.returncode}')
        try:
            r=client.get(url,timeout=1)
            if r.status_code==200: return r
        except httpx.HTTPError: pass
        time.sleep(.35)
    raise RuntimeError('service_readiness_timeout')
def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def git(*args):
    return subprocess.check_output(['git',*args],cwd=src,text=True).strip()
def main():
    assert git('rev-parse','HEAD')=='a8e0a537b39d0b699c75e40ebc1db6e917d3907e'
    assert not git('status','--porcelain','-uno')
    assert digest(opa)=='23c654cdb52fc80c3f30e85c0c884a15f78a10173d0a5a060aa25eac15f48fbb'
    assert digest(tar)=='dd124787283918bc597628887168333465ee2a811a389e0003569e52be7e487f'
    emit('PINNED_SOURCE_AND_LOCAL_BINARIES')
    pgport,idport,opaport,apiport,guardport=available(0,18443,0,18880,18080)
    pgpass,ownerpass,apipass,idpass,secret,password=(secrets.token_hex(25) for _ in range(6))
    ids=[uuid.uuid4() for i in range(3)]
    ta,tb=uuid.uuid4(),uuid.uuid4()
    accounts=[('lead-a',ta,'SUPERVISOR'),('lead-b',tb,'SUPERVISOR'),('agent-a',ta,'SUPPORT_AGENT')]
    (lab/'pgpw').write_text(pgpass+'\n')
    pe=dict(os.environ)
    run([pgbin/'initdb','-L',share,'-D',lab/'pgdata','-U','postgres','--encoding=UTF8','--locale=C','--auth-local=peer','--auth-host=scram-sha-256','--pwfile',lab/'pgpw'],'pg-init',env=pe)
    pgproc=spawn([pgbin/'postgres','-D',lab/'pgdata','-h','127.0.0.1','-k','', '-p',str(pgport)],'postgres',env=pe)
    def pgconnect(db='postgres',role='postgres',pw=pgpass):
        return psycopg.connect(host='127.0.0.1',port=pgport,dbname=db,user=role,password=pw,autocommit=True,connect_timeout=2)
    for _ in range(50):
        try:
            conn=pgconnect(); break
        except psycopg.OperationalError: time.sleep(.2)
    else: raise RuntimeError('postgres_unavailable')
    with conn as c:
        emit('POSTGRES',c.execute('show server_version').fetchone()[0].split()[0])
        for role,pw in [('support_stage_migrator',ownerpass),('support_stage_runtime',apipass),('idp_user',idpass)]:
            c.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOBYPASSRLS NOINHERIT').format(sql.Identifier(role),sql.Literal(pw)))
        c.execute('CREATE DATABASE support_stage OWNER support_stage_migrator')
        c.execute('CREATE DATABASE idp OWNER idp_user')
        c.execute('REVOKE ALL ON DATABASE support_stage FROM PUBLIC')
        c.execute('GRANT CONNECT ON DATABASE support_stage TO support_stage_runtime')
    with pgconnect('support_stage') as c:
        c.execute('REVOKE ALL ON SCHEMA public FROM PUBLIC')
        c.execute('GRANT USAGE ON SCHEMA public TO support_stage_runtime')
    def dsn(user,pw):
        return f'postgresql+psycopg://{user}:{pw}@127.0.0.1:{pgport}/support_stage'
    env={**os.environ,'DATABASE_URL_OWNER':dsn('support_stage_migrator',ownerpass),'DATABASE_URL':dsn('support_stage_runtime',apipass)}
    run([py,'-m','alembic','upgrade','head'],'migration',env=env)
    run([pgbin/'psql','-X','-h','127.0.0.1','-p',str(pgport),'-U','support_stage_migrator','-d','support_stage','-f',src/'ops/private-staging/support-api-grants.sql'],'grants',env={**pe,'PGPASSWORD':ownerpass})
    emit('EXACT_MIGRATION_AND_STAGING_GRANTS')
    fixture=json.loads((src/'examples/support-dashboard-staging-fixture.json').read_text())
    tickets={}
    with pgconnect('support_stage') as c:
        assert c.execute("select version_num from alembic_version").fetchone()==('0006_tenant_fks',)
        for t,slug,k in [(ta,'synthetic-a','tenant_a'),(tb,'synthetic-b','tenant_b')]:
            c.execute('insert into tenants(id,slug) values (%s,%s)',(t,slug))
            tickets[t]=[]
            for item in fixture[k]:
                tid=uuid.uuid4()
                tickets[t].append(tid)
                c.execute('insert into tickets(id,tenant_id,idempotency_key,subject,status,priority,created_at) values (%s,%s,%s,%s,%s,%s,%s::timestamptz)',(tid,t,str(tid),'synthetic ticket',item['status'],item['priority'],(datetime.now(timezone.utc).date()-timedelta(days=2)).isoformat()+'T12:00:00Z'))
        for uid,(_,t,role) in zip(ids,accounts):
            c.execute('insert into users (id,tenant_id,external_subject,role) values (%s,%s,%s,%s)',(uid,t,str(uid),role))
    cert,key=lab/'cert.pem',lab/'key.pem'
    run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost,IP:127.0.0.1','-keyout',key,'-out',cert],'cert')
    kc=lab/'keycloak-26.8.2'
    tar_env={**os.environ}
    run(['tar','-xzf',tar,'-C',lab],'keycloak-extract')
    imports=kc/'data/import'; imports.mkdir(parents=True)
    realm=json.loads((src/'ops/private-staging/support-staging-realm.json').read_text())
    realm['clients'][0]['secret']=secret
    realm['users']=[{'id':str(uid),'username':name,'firstName':'Synthetic','lastName':'Operator','email':name+'@example.invalid','emailVerified':True,'enabled':True,'credentials':[{'type':'password','value':password,'temporary':False}],'attributes':{'tenant_id':[str(t)],'support_role':[role]}} for uid,(name,t,role) in zip(ids,accounts)]
    (imports/'support-staging-realm.json').write_text(json.dumps(realm))
    issuer=f'https://localhost:{idport}/realms/support-staging'
    issuer_net=f'https://127.0.0.1:{idport}/realms/support-staging'
    kc_cmd=[kc/'bin/kc.sh','start','--import-realm','--db=postgres',f'--https-port={idport}',f'--hostname=https://localhost:{idport}','--http-host=127.0.0.1',f'--https-certificate-file={cert}',f'--https-certificate-key-file={key}']
    kc_env={**os.environ,'KC_DB_URL':f'jdbc:postgresql://127.0.0.1:{pgport}/idp','KC_DB_USERNAME':'idp_user','KC_DB_PASSWORD':idpass,'JAVA_OPTS_APPEND':'-Xms128m -Xmx700m'}
    kp=spawn(kc_cmd,'keycloak',cwd=kc,env=kc_env)
    opacmd=[opa,'run','--server','--addr',f'127.0.0.1:{opaport}','--config-file',src/'ops/private-staging/opa-config.yaml',src/'policy/support.rego']
    op=spawn(opacmd,'opa')
    with httpx.Client(trust_env=False) as local:
        wait(f'http://127.0.0.1:{opaport}/health',op,local)
        with httpx.Client(verify=str(cert),trust_env=False) as tls:
            discovery=wait(issuer_net+'/.well-known/openid-configuration',kp,tls,110).json()
        assert discovery['issuer']==issuer
        stop(kp)
        recovered=lab/'pg-recovered'
        run([pgbin/'pg_basebackup','-h','127.0.0.1','-p',str(pgport),'-U','postgres','-D',recovered,'-X','stream','--checkpoint=fast'],'basebackup',env={**pe,'PGPASSWORD':pgpass})
        run([pgbin/'pg_verifybackup','--exit-on-error',recovered],'baseverify',env=pe)
        emit('PHYSICAL_BACKUP_MANIFEST_VERIFIED')
        stop(pgproc)
        shutil.rmtree(lab/'pgdata')
        emit('ORIGINAL_DATABASE_REMOVED_BEFORE_RESTORE')
        restored=spawn([pgbin/'postgres','-D',recovered,'-h','127.0.0.1','-k','', '-p',str(pgport)],'postgres-restored',env=pe)
        for _ in range(50):
            try:
                with pgconnect('support_stage') as c:
                    rows=c.execute('select tenant_id,count(*) from tickets group by tenant_id').fetchall()
                    assert dict(rows)=={ta:2,tb:3}
                with pgconnect('idp') as c:
                    assert c.execute("select count(*) from user_entity where username in ('lead-a','lead-b','agent-a')").fetchone()==(3,)
                break
            except psycopg.OperationalError: time.sleep(.2)
        else: raise RuntimeError('restored_db_unavailable')
        emit('RESTORED_TWO_TENANTS_FIVE_TICKETS_THREE_IDENTITIES')
        kp=spawn([a for a in kc_cmd if a!='--import-realm']+['--optimized'],'keycloak-restored',cwd=kc,env=kc_env)
        with httpx.Client(verify=str(cert),trust_env=False) as tls:
            discovery=wait(issuer_net+'/.well-known/openid-configuration',kp,tls,90).json()
        assert discovery['issuer']==issuer
        emit('KEYCLOAK_DISCOVERY_AFTER_PHYSICAL_RESTORE')
        newenv={**env,'SUPPORT_ENV':'staging','SUPPORT_AUTH_MODE':'oidc','SUPPORT_POLICY_MODE':'opa','SUPPORT_OIDC_ISSUER':issuer,'SUPPORT_OIDC_AUDIENCE':'support-api-staging','SUPPORT_OIDC_JWKS_URL':discovery['jwks_uri'],'SSL_CERT_FILE':str(cert),'SUPPORT_OPA_DECISION_URL':f'http://127.0.0.1:{opaport}/v1/data/support/authz/allow','NO_PROXY':'127.0.0.1,localhost'}
        ap=spawn([py,'-m','uvicorn','api.main:app','--host','127.0.0.1','--port',str(apiport),'--no-access-log'],'api-restored',env=newenv)
        wait(f'http://127.0.0.1:{apiport}/health/ready',ap,local)
        emit('EXACT_API_READY_WITH_RESTORED_DATABASE')
        bao=BaoFixture(lab,Path(os.environ['ST_BAO']),cert,key)
        bao_handles.append((bao,None,None))
        assert not bao.access()
        assert bao.request('PUT','/v1/sys/unseal',{'key':bao.share})[0]==200
        assert bao.access()
        bao.write_control()
        guard,thread=serve_guard(guardport,apiport,bao.access)
        bao_handles[-1]=(bao,guard,thread)
        emit('OPENBAO_LAB_GATE_ACTIVE')
        auth=dict(redirect_uri='https://localhost:18502/oauth2callback',cookie_secret=secrets.token_hex(32),client_id='support-dashboard-staging',client_secret=secret,server_metadata_url=issuer+'/.well-known/openid-configuration')
        (lab/'frontend-secrets.toml').write_text('[auth]'+chr(10)+chr(10).join(k+'='+json.dumps(v) for k,v in auth.items())+chr(10)+'expose_tokens=["access"]'+chr(10)+'[auth.client_kwargs]'+chr(10)+'code_challenge_method="S256"'+chr(10))
        (lab/'fixture-password.txt').write_text(password)
        pube=subprocess.check_output(['openssl','x509','-in',cert,'-pubkey','-noout'])
        der=subprocess.check_output(['openssl','pkey','-pubin','-outform','DER'],input=pube)
        (lab/'spki.txt').write_text(base64.b64encode(hashlib.sha256(der).digest()).decode())
        panelpy=Path(os.environ['ST_PANEL_PY'])
        clean_env={k:v for k,v in os.environ.items() if 'proxy' not in k.lower()}
        pproc=spawn([panelpy,'-B','-m','streamlit','run',src/'streamlit_app.py','--server.address=127.0.0.1','--server.port=18502','--server.headless=true',f'--server.sslCertFile={cert}',f'--server.sslKeyFile={key}',f'--secrets.files={lab/"frontend-secrets.toml"}'],'panel-restored',env={**clean_env,'SUPPORT_FRONTEND_ENV':'staging','SUPPORT_API_BASE_URL':f'http://127.0.0.1:{guardport}','STREAMLIT_BROWSER_GATHER_USAGE_STATS':'false','SSL_CERT_FILE':str(cert),'REQUESTS_CA_BUNDLE':str(cert)})
        with httpx.Client(verify=str(cert),trust_env=False) as tls:
            wait('https://localhost:18502/_stcore/health',pproc,tls,20)
        emit('EXACT_PANEL_TLS_READY')
        try:
            run([os.environ['ST_PLAYWRIGHT_PY'],lab/'browser-bao.py',lab],'browser',cwd=lab,env={**clean_env,'ST_CHROMIUM':os.environ['ST_CHROMIUM']})
        except RuntimeError:
            for line in (lab/'browser.log').read_text().splitlines():
                if re.fullmatch(r'SUPPORT_FULL_BROWSER_FAILED=[A-Za-z0-9_:-]+',line): print(line,flush=True)
            raise
        for line in (lab/'browser.log').read_text().splitlines():
            if re.fullmatch(r'(SUPPORT_FULL_BROWSER_[A-Z_]+|ST_BROWSER_BAO_SAME_SESSION_SEAL_RECOVERY_[A-Z_]+)=PASS',line): print(line,flush=True)
        emit('REAL_BROWSER_AFTER_PHYSICAL_RESTORE')
        assert not git('status','--porcelain','-uno')
        emit('TRACKED_SOURCE_UNCHANGED')
try:
    main()
except Exception as exc:
    print('ST_PANEL_LAB_FAILURE_CLASS='+type(exc).__name__,flush=True)
    raise SystemExit(1) from None
finally:
    for bao,guard,thread in bao_handles:
        if guard:
            guard.shutdown(); guard.server_close(); thread.join(5)
        bao.close()
    for p in reversed(procs): stop(p)
    for f in logs: f.close()
    for name in ('keycloak-26.8.2','pgdata','pg-recovered','tokens'):
        shutil.rmtree(lab/name,ignore_errors=True)
    for name in ('pgpw','key.pem','cert.pem','frontend-secrets.toml','fixture-password.txt','spki.txt'):
        (lab/name).unlink(missing_ok=True)
    emit('EPHEMERAL_SERVICES_STOPPED')
