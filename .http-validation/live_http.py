import contextlib
import http.server
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import threading
import time

import httpx

ROOT = Path.cwd().parents[1]
EVIDENCE = Path('/Users/alenag./.no-mistakes/evidence/01MAZXC3V6Z02EQCKHM3AFZMWG')
PROJECT = Path.cwd()
TRANSCRIPT = EVIDENCE / 'live-http.jsonl'
children = []
servers = []
handles = []
results = []

def emit(record):
    with TRANSCRIPT.open('a') as f:
        f.write(json.dumps(record) + '\n')

def check(condition, detail):
    if not condition:
        raise AssertionError(detail)

def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]

# Hold the synthetic database address reserved without a listener. No real DB is touched.
dead_db = socket.socket()
dead_db.bind(('127.0.0.1', 0))

def config(settings):
    env = {k:v for k,v in os.environ.items() if not k.startswith('MY_SERVICE_')}
    env.update({'MY_SERVICE_DATABASE_URL': f'postgresql+psycopg://nobody:disposable@127.0.0.1:{dead_db.getsockname()[1]}/disposable', 'MY_SERVICE_DATABASE_CONNECT_TIMEOUT': '1', 'MY_SERVICE_LOG_FORMAT': 'json'})
    env.update({f'MY_SERVICE_{k}':str(v) for k,v in settings.items()})
    return env

def start(name, settings=None, root_path=''):
    port = free_port()
    logfile = (EVIDENCE / f'server-{name}.log').open('w')
    handles.append(logfile)
    cmd = [sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(port), '--no-access-log']
    if root_path:
        cmd += ['--root-path', root_path]
    proc = subprocess.Popen(cmd, env=config(settings or {}), stdout=logfile, stderr=subprocess.STDOUT)
    children.append((name, proc))
    base = f'http://127.0.0.1:{port}'
    for _ in range(100):
        if proc.poll() is not None:
            raise RuntimeError(f'{name} exited {proc.returncode}')
        try:
            response = httpx.get(base + '/health/live', timeout=.2)
            if response.status_code == 200:
                emit({'event':'started', 'name':name, 'command':cmd, 'settings':settings, 'root_path':root_path, 'base':base})
                return base
        except httpx.HTTPError:
            pass
        time.sleep(.05)
    raise RuntimeError(f'{name} never became ready')

def request(base, method, path, **kwargs):
    response = httpx.request(method, base + path, timeout=5, **kwargs)
    body = response.text
    emit({'method':method, 'url':base+path, 'request_headers':kwargs.get('headers', {}), 'request_bytes':kwargs.get('body_size'), 'status':response.status_code, 'headers':dict(response.headers), 'body':body[:1600]})
    return response

API = {'default-src': {"'none'"}, 'frame-ancestors': {"'none'"}, 'base-uri': {"'none'"}, 'form-action': {"'none'"}}

def directives(value):
    return {parts[0]:set(parts[1:]) for item in value.split(';') if (parts:=item.split())}

def secured(response, docs=False):
    for name, value in [('x-content-type-options','nosniff'), ('x-frame-options','DENY'), ('referrer-policy','no-referrer')]:
        check(response.headers.get(name)==value, f'{name}: {dict(response.headers)}')
    policy = directives(response.headers.get('content-security-policy', ''))
    if not docs:
        check(policy == API, f'API policy: {policy}')
    else:
        check(policy['default-src']=={"'none'"} and policy['frame-ancestors']=={"'none'"} and policy['base-uri']=={"'none'"}, f'docs restrictions: {policy}')
        for directive, sources in {'script-src':{"'self'", "'unsafe-inline'", 'https://cdn.jsdelivr.net'}, 'style-src':{"'self'", "'unsafe-inline'", 'https://cdn.jsdelivr.net', 'https://fonts.googleapis.com'}, 'connect-src':{"'self'"}, 'font-src':{'https://fonts.gstatic.com'}, 'worker-src':{'blob:'}}.items():
            check(sources == policy.get(directive), f'{directive}: {policy}')

def preflight(origin, method='POST', headers='authorization,content-type,x-request-id'):
    return {'Origin':origin, 'Access-Control-Request-Method':method, 'Access-Control-Request-Headers':headers}

def scenario(name, work):
    try:
        work()
        result = {'scenario':name, 'result':'pass'}
    except Exception as e:
        result = {'scenario':name, 'result':'fail', 'error':repr(e)}
    results.append(result)
    emit(result)
    print(json.dumps(result), flush=True)

class Frontend(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        data = b'<!doctype html><html><head><title>CORS browser verification</title></head><body><h1>CORS browser verification</h1><p>Disposable localhost client for the generated service.</p><pre id="results">Ready</pre></body></html>'
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.end_headers()
        self.wfile.write(data)
    def log_message(self, *args): pass

class Proxy(http.server.BaseHTTPRequestHandler):
    upstream = ''
    def do_GET(self):
        target = self.path[4:] if self.path.startswith('/api/') else self.path
        response = httpx.get(self.upstream + target)
        self.send_response(response.status_code)
        for key,value in response.headers.items():
            if key not in {'transfer-encoding', 'connection', 'content-length'}:
                self.send_header(key, value)
        self.send_header('Content-Length', str(len(response.content)))
        self.end_headers()
        self.wfile.write(response.content)
    def log_message(self, *args): pass

def web(handler):
    server = http.server.ThreadingHTTPServer(('127.0.0.1',0), handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    servers.append((server,thread))
    return f'http://127.0.0.1:{server.server_port}'

try:
    default = start('default')
    frontend = web(Frontend)
    origins = f' {frontend}, https://admin.example.test '
    allowed = start('allowed', {'CORS_ALLOWED_ORIGINS': origins})
    prefixed = start('prefix', {'CORS_ALLOWED_ORIGINS': frontend}, root_path='/api')
    Proxy.upstream = prefixed
    proxy = web(Proxy)

    def defaults():
        for method,path,status,kwargs in [
            ('GET','/health/live',200,{}), ('GET','/missing',404,{}), ('GET','/orders/not-a-uuid',422,{}),
            ('OPTIONS','/health/live',405,{'headers':preflight(frontend)})]:
            r=request(default,method,path,**kwargs)
            check(r.status_code==status, f'{path}: {r.status_code}')
            check('access-control-allow-origin' not in r.headers, 'default CORS enabled')
            check('strict-transport-security' not in r.headers, 'local HSTS enabled')
            secured(r)
        r=request(default,'GET','/health/live',headers={'Origin':frontend})
        check('access-control-allow-origin' not in r.headers,'default simple CORS enabled')
        # A valid JSON object padded beyond the removed 1 MiB limit still reaches validation.
        payload = b' ' * (2*1024*1024) + b'{}'
        for chunked in [False, True]:
            data = iter([payload[:1048576],payload[1048576:]]) if chunked else payload
            r=request(default,'POST','/orders',content=data,headers={'Content-Type':'application/json'})
            check(r.status_code==422 and r.json()['detail']=='The request is not valid.',f'large body rejected: {r.status_code}')
            emit({'large_body_bytes':len(payload),'transfer':'chunked' if chunked else 'content-length','status':r.status_code})
            secured(r)
    scenario('Default CORS stays disabled; strict headers and normal large-body validation remain', defaults)

    def permissions():
        for origin in [frontend, 'https://admin.example.test']:
            r=request(allowed,'OPTIONS','/orders',headers=preflight(origin))
            check(r.status_code==200 and r.headers['access-control-allow-origin']==origin,'allowed preflight')
            check(set(r.headers['access-control-allow-methods'].split(', '))=={'GET','POST','PUT','PATCH','DELETE'},'default methods')
            check({'authorization','content-type','x-request-id'} <= set(r.headers['access-control-allow-headers'].lower().split(', ')),'allowed headers')
            check(r.headers['access-control-max-age']=='600' and 'access-control-allow-credentials' not in r.headers,'default credentials/age')
            secured(r)
        for origin,method,headers in [('https://evil.example.test','POST','content-type'),(frontend,'TRACE','content-type'),(frontend,'POST','x-forbidden')]:
            r=request(allowed,'OPTIONS','/orders',headers=preflight(origin,method,headers))
            check(r.status_code==400,'disallowed preflight succeeded')
            if origin.startswith('https://evil'):
                check('access-control-allow-origin' not in r.headers,'disallowed origin reflected')
            secured(r)
        for origin in [frontend,'https://evil.example.test']:
            r=request(allowed,'GET','/health/live',headers={'Origin':origin})
            check(r.status_code==200,'simple status')
            check(r.headers.get('access-control-allow-origin')==(frontend if origin==frontend else None),'simple origin')
            if origin==frontend:
                check(r.headers['access-control-expose-headers']=='X-Request-ID' and 'Origin' in r.headers['vary'] and r.headers['x-request-id'],'exposure and vary')
        custom=start('custom', {'CORS_ALLOWED_ORIGINS':frontend,'CORS_ALLOW_CREDENTIALS':'true','CORS_ALLOWED_METHODS':'GET','CORS_ALLOWED_HEADERS':'X-Client','CORS_EXPOSE_HEADERS':'X-Request-ID,Content-Type','CORS_MAX_AGE':'37'})
        r=request(custom,'OPTIONS','/health/live',headers=preflight(frontend,'GET','x-client'))
        check(r.status_code==200 and r.headers['access-control-allow-credentials']=='true' and r.headers['access-control-max-age']=='37' and r.headers['access-control-allow-methods']=='GET','custom preflight')
        check(request(custom,'OPTIONS','/health/live',headers=preflight(frontend)).status_code==400,'custom forbidden method/header')
        r=request(custom,'GET','/health/live',headers={'Origin':frontend,'Cookie':'synthetic=value'})
        check(r.headers['access-control-allow-credentials']=='true' and r.headers['access-control-expose-headers']=='X-Request-ID, Content-Type','custom simple')
        wildcard=start('wildcard', {'CORS_ALLOWED_ORIGINS':'*'})
        for method,kwargs in [('GET',{'headers':{'Origin':'https://arbitrary.example.test'}}),('OPTIONS',{'headers':preflight('https://arbitrary.example.test')})]:
            r=request(wildcard,method,'/health/live',**kwargs)
            check(r.status_code==200 and r.headers['access-control-allow-origin']=='*' and 'access-control-allow-credentials' not in r.headers,'wildcard contract')
    scenario('Configured local service honors CORS allowlists, custom permissions, credentials and public wildcard',permissions)

    def invalid():
        for name,settings,needle in [
            ('wildcard-credentials',{'CORS_ALLOWED_ORIGINS':'*','CORS_ALLOW_CREDENTIALS':'true'},'CORS credentials need listed origins'),
            ('origin-with-path',{'CORS_ALLOWED_ORIGINS':'https://app.example.test/path'},'is not an origin'),
            ('origin-trailing-slash',{'CORS_ALLOWED_ORIGINS':'https://app.example.test/'},'is not an origin'),
            ('negative-cache',{'CORS_MAX_AGE':'-1'},'greater than or equal to 0'),
            ('zero-hsts',{'HSTS_MAX_AGE':'0'},'greater than 0')]:
            cmd=[sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(free_port())]
            p=subprocess.run(cmd,env=config(settings),capture_output=True,text=True,timeout=10)
            (EVIDENCE/f'startup-{name}.log').write_text(p.stdout+p.stderr)
            check(p.returncode!=0 and needle in p.stderr,f'{name} did not fail clearly: {p.returncode}')
            emit({'invalid_configuration':settings,'exit_status':p.returncode,'diagnostic':p.stderr[-1600:]})
    scenario('Unsafe or invalid environment configuration refuses to start with a clear diagnostic',invalid)

    def errors():
        for debug in [False, True]:
            base=start(f'errors-debug-{debug}',{'CORS_ALLOWED_ORIGINS':frontend,'DEBUG':str(debug).lower()})
            for origin in [frontend,'https://evil.example.test']:
                for path,status in [('/missing',404),('/orders/invalid',422),('/health/ready',503),('/orders/00000000-0000-0000-0000-000000000001',500)]:
                    r=request(base,'GET',path,headers={'Origin':origin})
                    check(r.status_code==status, f'{path}: {r.status_code}')
                    check(r.headers.get('access-control-allow-origin')==(frontend if origin==frontend else None),'error CORS')
                    secured(r)
                    if status!=500 or not debug:
                        check(r.headers['content-type']=='application/problem+json','problem content type')
                    if status==500 and not debug:
                        check(r.json()['detail']=='The service failed to handle the request.','generic outage error')
    scenario('Allowed origins can read real database-outage 500s and handled errors in normal and debug modes',errors)

    def hsts():
        for name,settings,value in [
            ('local',{'ENVIRONMENT':'Local'},None),('test',{'ENVIRONMENT':'test'},None),
            ('production',{'ENVIRONMENT':'production'},'max-age=31536000'),('staging',{'ENVIRONMENT':'staging'},'max-age=31536000'),
            ('forced-on',{'HSTS_ENABLED':'true','HSTS_MAX_AGE':'60'},'max-age=60'),
            ('forced-off',{'ENVIRONMENT':'production','HSTS_ENABLED':'false'},None)]:
            base=start(f'hsts-{name}',settings)
            for path in ['/health/live','/missing']:
                r=request(base,'GET',path)
                check(r.headers.get('strict-transport-security')==value,f'HSTS {name}')
                secured(r)
    scenario('Local HSTS stays off; deployment environments and explicit overrides emit the configured lifetime',hsts)

    def docs(base,prefix):
        for path in ['/docs','/redoc','/docs/oauth2-redirect']:
            r=request(base,'GET',prefix+path)
            check(r.status_code==200 and 'text/html' in r.headers['content-type'],'docs HTML')
            secured(r,docs=True)
        for path,status in [('/openapi.json',200),('/docs-not-a-page',404),('/redoc-not-a-page',404),('/docs/oauth2-redirect-not-a-page',404)]:
            r=request(base,'GET',prefix+path)
            check(r.status_code==status,'docs boundary status')
            secured(r)
    scenario('Direct documentation receives a usable CSP while schema and lookalike URLs stay restrictive',lambda:docs(default,''))
    scenario('A stripping localhost proxy and Uvicorn /api root path preserve documentation CSP boundaries',lambda:docs(proxy,'/api'))

    endpoints={'default':default,'allowed':allowed,'frontend':frontend,'prefixed':prefixed,'proxy':proxy}
    (ROOT/'.http-validation/endpoints.json').write_text(json.dumps(endpoints))
    (EVIDENCE/'http-results.json').write_text(json.dumps(results,indent=2))
    print('READY_FOR_BROWSER '+json.dumps(endpoints),flush=True)
    for line in sys.stdin:
        if line.strip()=='stop': break
finally:
    for server,thread in servers:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    for name,proc in children:
        if proc.poll() is None: proc.terminate()
    for name,proc in children:
        try: code=proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            code=proc.wait(timeout=5)
        emit({'event':'stopped','server':name,'exit_status':code})
        print(f'STOPPED {name} exit={code}',flush=True)
    for handle in handles: handle.close()
    dead_db.close()
