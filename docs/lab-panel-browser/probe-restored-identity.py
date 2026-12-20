import base64, hashlib, secrets, re, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from html.parser import HTMLParser
import httpx
p=Path(sys.argv[1])
class Form(HTMLParser):
    action=None
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=='form' and a.get('id')=='kc-form-login': self.action=a['action']
s=(p/'frontend-secrets.toml').read_text()
secret=re.search(r'^client_secret="([a-f0-9]+)"$',s,re.M).group(1)
pw=(p/'fixture-password.txt').read_text()
kc='https://localhost:18443/realms/support-staging'
today=datetime.now(timezone.utc).date()
api='http://127.0.0.1:18080/v1/dashboards/tickets/summary'
for name, expected in [('lead-a',2),('lead-b',3),('agent-a',None)]:
    with httpx.Client(verify=str(p/'cert.pem'),trust_env=False,timeout=8) as c:
        disc=c.get(kc+'/.well-known/openid-configuration').json()
        assert disc['issuer']==kc
        v=secrets.token_urlsafe(48)
        state=secrets.token_urlsafe(20)
        redirect='https://localhost:18502/oauth2callback'
        page=c.get(disc['authorization_endpoint'],params=dict(response_type='code',client_id='support-dashboard-staging',redirect_uri=redirect,scope='openid',state=state,code_challenge_method='S256',code_challenge=base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b'=').decode()))
        assert page.status_code==200
        f=Form(); f.feed(page.text)
        assert urlsplit(f.action).netloc=='localhost:18443'
        submit=c.post(f.action,data=dict(username=name,password=pw,credentialId=''))
        assert submit.status_code==302 and submit.headers['location'].split('?')[0]==redirect
        a=parse_qs(urlsplit(submit.headers['location']).query)
        assert a['state']==[state]
        tok=c.post(disc['token_endpoint'],data=dict(grant_type='authorization_code',client_id='support-dashboard-staging',client_secret=secret,redirect_uri=redirect,code=a['code'][0],code_verifier=v))
        assert tok.status_code==200
        params=dict(start=str(today-timedelta(days=7)),end=str(today))
        response=c.get(api,params=params,headers={'Authorization':'Bearer '+tok.json()['access_token']})
        if expected is None: assert response.status_code==403
        else:
            assert response.status_code==200
            assert response.json()['total_created']==expected
        assert c.get(api,params=params).status_code==401
    print('RESTORED_FRESH_LOGIN_'+name.upper().replace('-','_')+'=PASS',flush=True)
