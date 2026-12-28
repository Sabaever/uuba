#!/usr/bin/env python3
"""Named, MFA-protected staff access; not a customer role escalation."""
from pathlib import Path
import ast
root=Path("/app")
appfile=root/"app.py"
app=appfile.read_text(encoding="utf-8")
assert "# UUBA NAMED STAFF MFA V1" not in app
backend=r'''
# UUBA NAMED STAFF MFA V1
import base64 as _StaffB64, hmac as _StaffHmac, hashlib as _StaffHash, secrets as _StaffSecrets
import struct as _StaffStruct, time as _StaffTime, re as _StaffRe
from urllib.parse import quote as _StaffQuote
from sqlalchemy import text as _StaffSql
from fastapi import Request as _StaffRequest, HTTPException as _StaffError
from fastapi.responses import FileResponse as _StaffFile, StreamingResponse as _StaffStream
import io as _StaffIO
from datetime import datetime as _StaffDT, timezone as _StaffTZ
def _staff_schema(con):
    con.execute(_StaffSql("""CREATE TABLE IF NOT EXISTS uuba_named_staff(
      user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
      staff_name VARCHAR(160) NOT NULL,
      role VARCHAR(30) NOT NULL CHECK(role IN ('admin','reviewer')),
      mfa_secret_enc TEXT,
      mfa_verified BOOLEAN NOT NULL DEFAULT FALSE,
      enabled BOOLEAN NOT NULL DEFAULT FALSE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )"""))
    con.execute(_StaffSql("""CREATE TABLE IF NOT EXISTS uuba_named_staff_sessions(
      token_hash VARCHAR(64) PRIMARY KEY,
      user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      expires_at TIMESTAMPTZ NOT NULL
    )"""))
    con.execute(_StaffSql("""CREATE TABLE IF NOT EXISTS uuba_named_staff_audit(
      id BIGSERIAL PRIMARY KEY,
      staff_user_id BIGINT,
      action VARCHAR(50) NOT NULL,
      document_id BIGINT,
      case_id BIGINT,
      occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )"""))
    con.execute(_StaffSql("""CREATE TABLE IF NOT EXISTS uuba_named_staff_attempts(
      user_id BIGINT NOT NULL,
      bucket BIGINT NOT NULL,
      attempts INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY(user_id,bucket)
    )"""))
def _staff_totp(key, interval):
    digest=_StaffHmac.new(_StaffB64.b32decode(key),_StaffStruct.pack(">Q",interval),_StaffHash.sha1).digest()
    position=digest[-1]&15
    return str((_StaffStruct.unpack(">I",digest[position:position+4])[0]&0x7fffffff)%1000000).zfill(6)
def _staff_verify(secret,code):
    if not isinstance(code,str) or not _StaffRe.fullmatch(r"[0-9]{6}",code): return False
    now=int(_StaffTime.time())//30
    return any(_StaffHmac.compare_digest(_staff_totp(secret,now+step),code) for step in (-1,0,1))
def _staff_limit(con,userid):
    bucket=int(_StaffTime.time())//900
    attempts=con.execute(_StaffSql("""INSERT INTO uuba_named_staff_attempts(user_id,bucket,attempts)
      VALUES(:user,:bucket,1) ON CONFLICT(user_id,bucket) DO UPDATE
      SET attempts=uuba_named_staff_attempts.attempts+1 RETURNING attempts"""),
      {"user":userid,"bucket":bucket}).scalar()
    if int(attempts)>8: raise _StaffError(429,"Too many verification attempts. Try later.")
def _staff_throttle(userid):
    # Commit a failure attempt before checking MFA, even if verification later
    # fails. This prevents incorrect codes from rolling back the rate counter.
    with _grant_engine().begin() as limit_con:
        _staff_schema(limit_con)
        _staff_limit(limit_con,userid)

def _staff_user(request):
    return current_user(request)
def _staff_auth(request,roles=("admin","reviewer")):
    u=_staff_user(request)
    provided=request.headers.get("x-uuba-staff-session","").strip()
    if not provided or len(provided)<32: raise _StaffError(401,"Staff MFA verification required")
    digest=_StaffHash.sha256(provided.encode()).hexdigest()
    with _grant_engine().begin() as con:
        _staff_schema(con)
        r=con.execute(_StaffSql("""SELECT a.user_id,a.staff_name,a.role FROM uuba_named_staff a
          JOIN uuba_named_staff_sessions s ON s.user_id=a.user_id
          WHERE a.user_id=:uid AND s.token_hash=:token AND s.expires_at>NOW()
          AND a.enabled=TRUE AND a.mfa_verified=TRUE"""),
          {"uid":u["id"],"token":digest}).first()
        if not r or r.role not in roles: raise _StaffError(403,"Named staff authorisation required")
        return {"id":int(r.user_id),"name":r.staff_name,"role":r.role}
def _staff_audit(con,uid,action,document=None,case=None):
    con.execute(_StaffSql("""INSERT INTO uuba_named_staff_audit
      (staff_user_id,action,document_id,case_id) VALUES(:uid,:action,:doc,:case)"""),
      {"uid":uid,"action":action,"doc":document,"case":case})

@app.get("/staff-admin")
def uuba_named_staff_page(request:_StaffRequest):
    current_user(request)
    return _StaffFile(ROOT/"staff-admin.html",headers={"Cache-Control":"no-store"})

@app.post("/api/admin/staff/provision")
async def uuba_named_staff_provision(request:_StaffRequest):
    # Existing high-privilege admin token is required to invite a real Uuba user.
    _admin(request)
    try: data=await request.json()
    except Exception: raise _StaffError(400,"Invalid request")
    email=str(data.get("email","")).strip().lower()
    name=str(data.get("name","")).strip()
    role=str(data.get("role","reviewer"))
    if not _StaffRe.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email) or len(email)>320 or not 2<=len(name)<=160 or role not in ("admin","reviewer"):
        raise _StaffError(422,"Valid existing account email, staff name and role required")
    with _grant_engine().begin() as con:
        _staff_schema(con)
        u=con.execute(_StaffSql("SELECT id FROM users WHERE LOWER(email)=:email AND deleted_at IS NULL"),{"email":email}).first()
        if not u: raise _StaffError(404,"Staff member must create and verify a Uuba customer login first")
        con.execute(_StaffSql("""INSERT INTO uuba_named_staff(user_id,staff_name,role,enabled,mfa_verified)
          VALUES(:uid,:name,:role,FALSE,FALSE) ON CONFLICT(user_id) DO UPDATE
          SET staff_name=excluded.staff_name,role=excluded.role,enabled=FALSE,mfa_verified=FALSE,
          mfa_secret_enc=NULL,updated_at=NOW()"""),{"uid":u.id,"name":name,"role":role})
        con.execute(_StaffSql("DELETE FROM uuba_named_staff_sessions WHERE user_id=:uid"),{"uid":u.id})
        _staff_audit(con,int(u.id),"staff_provision_pending")
    return {"ok":True,"state":"pending_mfa","message":"Staff assignment prepared. Sign in as that person at /staff-admin and activate MFA. No privilege is active yet."}

@app.get("/api/staff/profile")
def uuba_named_staff_profile(request:_StaffRequest):
    u=_staff_user(request)
    with _grant_engine().begin() as con:
        _staff_schema(con)
        record=con.execute(_StaffSql("SELECT staff_name,role,enabled,mfa_verified FROM uuba_named_staff WHERE user_id=:u"),{"u":u["id"]}).first()
    if not record:return {"assigned":False}
    return {"assigned":True,"name":record.staff_name,"role":record.role,"enabled":record.enabled,"mfa_verified":record.mfa_verified}

@app.post("/api/staff/mfa/begin")
def uuba_named_staff_begin(request:_StaffRequest):
    u=current_user(request,True)
    with _grant_engine().begin() as con:
        _staff_schema(con)
        r=con.execute(_StaffSql("SELECT role,mfa_verified FROM uuba_named_staff WHERE user_id=:uid"),{"uid":u["id"]}).first()
        if not r:raise _StaffError(403,"This account has not been assigned a staff role")
        if r.mfa_verified:raise _StaffError(409,"MFA has already been configured")
        secret=_StaffB64.b32encode(_StaffSecrets.token_bytes(20)).decode().rstrip("=")
        con.execute(_StaffSql("UPDATE uuba_named_staff SET mfa_secret_enc=:secret WHERE user_id=:uid"),
            {"secret":fernet.encrypt(secret.encode()).decode(),"uid":u["id"]})
        _staff_audit(con,u["id"],"staff_mfa_started")
    uri="otpauth://totp/Uuba:"+_StaffQuote(u["email"],safe="")+"?secret="+secret+"&issuer=Uuba&algorithm=SHA1&digits=6&period=30"
    return {"secret":secret,"uri":uri,"instruction":"Add this secret to your authenticator app, then verify a six-digit code. Keep the secret private."}

@app.post("/api/staff/mfa/confirm")
async def uuba_named_staff_confirm(request:_StaffRequest):
    u=current_user(request,True)
    try: data=await request.json()
    except Exception: raise _StaffError(400,"Invalid code")
    _staff_throttle(u["id"])
    with _grant_engine().begin() as con:
        _staff_schema(con)
        row=con.execute(_StaffSql("SELECT mfa_secret_enc,mfa_verified FROM uuba_named_staff WHERE user_id=:u"),{"u":u["id"]}).first()
        if not row or row.mfa_verified or not row.mfa_secret_enc:raise _StaffError(403,"No pending MFA setup")
        secret=fernet.decrypt(row.mfa_secret_enc.encode()).decode()
        if not _staff_verify(secret,data.get("code")):raise _StaffError(401,"Incorrect authenticator code")
        con.execute(_StaffSql("UPDATE uuba_named_staff SET enabled=TRUE,mfa_verified=TRUE,updated_at=NOW() WHERE user_id=:u"),{"u":u["id"]})
        _staff_audit(con,u["id"],"staff_mfa_activated")
    return {"ok":True,"message":"Named staff MFA activated"}

@app.post("/api/staff/mfa/login")
async def uuba_named_staff_login(request:_StaffRequest):
    u=current_user(request,True)
    try: data=await request.json()
    except Exception: raise _StaffError(400,"Invalid code")
    _staff_throttle(u["id"])
    with _grant_engine().begin() as con:
        _staff_schema(con)
        r=con.execute(_StaffSql("SELECT mfa_secret_enc FROM uuba_named_staff WHERE user_id=:u AND enabled=TRUE AND mfa_verified=TRUE"),{"u":u["id"]}).first()
        if not r or not _staff_verify(fernet.decrypt(r.mfa_secret_enc.encode()).decode(),data.get("code")):
            raise _StaffError(401,"Staff sign-in not accepted")
        token=_StaffSecrets.token_urlsafe(40)
        hashed=_StaffHash.sha256(token.encode()).hexdigest()
        con.execute(_StaffSql("DELETE FROM uuba_named_staff_sessions WHERE user_id=:u OR expires_at<NOW()"),{"u":u["id"]})
        con.execute(_StaffSql("INSERT INTO uuba_named_staff_sessions(token_hash,user_id,expires_at) VALUES(:hash,:u,NOW()+INTERVAL '20 minutes')"),{"hash":hashed,"u":u["id"]})
        _staff_audit(con,u["id"],"staff_mfa_login")
    return {"session":token,"expires_in_minutes":20}

@app.get("/api/staff/review-evidence")
def uuba_staff_evidence_list(request:_StaffRequest):
    staff=_staff_auth(request)
    with _grant_engine().begin() as con:
        _grant_schema(con)
        _staff_schema(con)
        rows=con.execute(_StaffSql("""SELECT g.case_id,g.document_id,g.expires_at,d.original_name_enc,d.content_type
          FROM uuba_review_document_grants g
          JOIN documents d ON d.id=g.document_id AND d.user_id=g.user_id AND d.case_id=g.case_id
          JOIN cases c ON c.id=g.case_id AND c.user_id=g.user_id
          WHERE g.expires_at>NOW() ORDER BY g.granted_at DESC LIMIT 200""")).fetchall()
        _staff_audit(con,staff["id"],"evidence_list")
    return {"items":[{"case_id":int(r.case_id),"id":int(r.document_id),
       "name":dec(r.original_name_enc) or "Document","type":r.content_type,
       "expires":str(r.expires_at)} for r in rows],"staff":staff["name"]}

@app.get("/api/staff/review-evidence/{document_id}/download")
def uuba_staff_evidence_download(document_id:int,request:_StaffRequest):
    staff=_staff_auth(request)
    with _grant_engine().begin() as con:
        _grant_schema(con)
        _staff_schema(con)
        row=con.execute(_StaffSql("""SELECT d.user_id,d.case_id,d.stored_key,d.original_name_enc
          FROM uuba_review_document_grants g
          JOIN documents d ON d.id=g.document_id AND d.user_id=g.user_id AND d.case_id=g.case_id
          JOIN cases c ON c.id=g.case_id AND c.user_id=g.user_id
          WHERE g.document_id=:id AND g.expires_at>NOW()"""),{"id":document_id}).first()
        if row:_staff_audit(con,staff["id"],"evidence_download_attempt",document_id,int(row.case_id))
        else:_staff_audit(con,staff["id"],"evidence_download_denied",document_id)
    if not row:raise _StaffError(404,"Document not shared or permission expired")
    try: file_bytes=fernet.decrypt(read_blob(row.stored_key))
    except Exception:raise _StaffError(410,"Document is not currently available")
    with _grant_engine().begin() as con:
        _staff_audit(con,staff["id"],"evidence_download_success",document_id,int(row.case_id))
    filename=_StaffQuote((dec(row.original_name_enc) or "document").replace("\r","").replace("\n","")[:180],safe="")
    return _StaffStream(_StaffIO.BytesIO(file_bytes),media_type="application/octet-stream",
        headers={"Content-Disposition":"attachment; filename=\"evidence\"; filename*=UTF-8''"+filename,
                 "Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})

@app.get("/staff-provision")
def uuba_staff_provision_page():
    # Contains no customer data. API requires the existing owner Admin token.
    return _StaffFile(ROOT/"staff-provision.html",headers={"Cache-Control":"no-store"})

@app.get("/api/admin/staff/roster")
def uuba_staff_roster(request:_StaffRequest):
    _admin(request)
    with _grant_engine().begin() as con:
        _staff_schema(con)
        rows=con.execute(_StaffSql("""SELECT s.user_id,s.staff_name,s.role,s.enabled,s.mfa_verified,u.email
           FROM uuba_named_staff s JOIN users u ON u.id=s.user_id ORDER BY s.created_at DESC LIMIT 100""")).fetchall()
    return {"items":[{"id":int(r.user_id),"name":r.staff_name,"role":r.role,"enabled":r.enabled,
                      "mfa_verified":r.mfa_verified,"email":r.email} for r in rows]}

@app.post("/api/admin/staff/disable")
async def uuba_staff_disable(request:_StaffRequest):
    _admin(request)
    try: data=await request.json()
    except Exception: raise _StaffError(400,"Invalid request")
    email=str(data.get("email","")).strip().lower()
    if not _StaffRe.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email):
        raise _StaffError(422,"Valid staff email required")
    with _grant_engine().begin() as con:
        _staff_schema(con)
        row=con.execute(_StaffSql("""SELECT s.user_id FROM uuba_named_staff s JOIN users u ON u.id=s.user_id
            WHERE LOWER(u.email)=:email"""),{"email":email}).first()
        if not row: raise _StaffError(404,"No matching staff assignment")
        con.execute(_StaffSql("UPDATE uuba_named_staff SET enabled=FALSE,updated_at=NOW() WHERE user_id=:u"),{"u":row.user_id})
        con.execute(_StaffSql("DELETE FROM uuba_named_staff_sessions WHERE user_id=:u"),{"u":row.user_id})
        _staff_audit(con,int(row.user_id),"staff_disabled")
    return {"ok":True,"state":"disabled"}
# Independently verify the TOTP implementation against RFC 6238 test fixture.
@app.on_event("startup")
def _uuba_staff_mfa_selftest():
    import logging as _StaffLogging
    log=_StaffLogging.getLogger("uvicorn.error")
    try:
        assert _staff_totp("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ",1)=="287082"
        assert not _staff_verify("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ","0000000")
        with _grant_engine().begin() as connection:
            _staff_schema(connection)
            connection.execute(_StaffSql("EXPLAIN SELECT s.user_id FROM uuba_named_staff s JOIN users u ON u.id=s.user_id WHERE LOWER(u.email)='test@example.invalid'")).fetchall()
        log.info("Uuba named staff MFA/TOTP and staff schema self-test PASSED")
    except Exception as exc:
        log.error("Uuba named staff MFA self-test FAILED: %s",type(exc).__name__)
'''
ast.parse(app+"\n"+backend)
appfile.write_text(app+"\n"+backend,encoding="utf-8")
page=r'''<!doctype html><html lang="en-GB"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Named Staff Login | Uúba</title>
<style>body{font:16px/1.55 system-ui,sans-serif;background:#f5fafb;color:#153b4e;margin:0}main{max-width:740px;margin:30px auto;background:#fff;border:1px solid #dce8e9;border-radius:18px;padding:25px}button{background:#087e84;color:white;border:0;border-radius:8px;padding:11px 17px;margin:7px 7px 7px 0;cursor:pointer}input{font:inherit;padding:10px;max-width:100%}section{margin:22px 0;padding:15px;border:1px solid #dde9ed;border-radius:12px}#status{font-weight:650}li{margin:12px 0}</style></head><body><main><p><a href="/admin">← Admin</a></p>
<h1>Uúba — named staff access</h1><p>Sign in to your own Uúba account first. Staff rights are not active until the business owner assigns your account and you verify a separate authenticator. This protects customer evidence.</p>
<section><h2>Account status</h2><p id="profile">Checking signed-in account…</p>
<button type="button" id="begin">Set up authenticator</button><p id="secret" style="overflow-wrap:anywhere"></p></section>
<section><h2>Verify two-factor code</h2>
<label>Six-digit code from authenticator <input id="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6"></label>
<div><button id="confirm" type="button">Confirm first-time setup</button><button id="login" type="button">Unlock staff workspace</button></div><p id="status" aria-live="polite"></p></section>
<section><h2>Customer-authorised files</h2><p>Only documents expressly shared by their case holder appear here. Every access is attributed to your staff account. Access ends after 20 minutes.</p><button id="load" type="button">List authorised evidence</button><div id="files"></div></section>
</main><script>
(async()=>{const profile=document.getElementById('profile'),status=document.getElementById('status'),list=document.getElementById('files');let csrf='',session='';
async function req(path,opt={}){const r=await fetch(path,{credentials:'same-origin',cache:'no-store',...opt});if(!r.ok){let d=await r.json().catch(()=>({}));throw Error(d.detail||'Request failed')}return r}
async function api(path,opt){return (await req(path,opt)).json()}
try{const me=await api('/api/me');csrf=me.csrf;const p=await api('/api/staff/profile');profile.textContent=p.assigned?'Assigned to '+p.name+' ('+p.role+'). '+(p.mfa_verified?'MFA ready.':'MFA setup required.'):'No staff role assigned to this Uúba account.'}catch(e){profile.textContent=e.message}
function post(path,data){return api(path,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(data)})}
document.getElementById('begin').onclick=async()=>{try{const d=await post('/api/staff/mfa/begin',{});document.getElementById('secret').textContent='Add this secret to your authenticator app (keep private): '+d.secret;status.textContent='Enter the new 6-digit code and press Confirm.'}catch(e){status.textContent=e.message}};
document.getElementById('confirm').onclick=async()=>{try{let d=await post('/api/staff/mfa/confirm',{code:document.getElementById('code').value});status.textContent=d.message;document.getElementById('secret').textContent=''}catch(e){status.textContent=e.message}};
document.getElementById('login').onclick=async()=>{try{let d=await post('/api/staff/mfa/login',{code:document.getElementById('code').value});session=d.session;document.getElementById('code').value='';status.textContent='Verified. Staff access valid for 20 minutes.'}catch(e){status.textContent=e.message}};
async function staff(path){return req(path,{headers:{'X-Uuba-Staff-Session':session}})}
document.getElementById('load').onclick=async()=>{list.replaceChildren();try{const d=await (await staff('/api/staff/review-evidence')).json();status.textContent=d.items.length+' authorised document(s)';for(let item of d.items){const p=document.createElement('p'),b=document.createElement('button');p.textContent='Case '+item.case_id+' — '+item.name+' (access until '+item.expires+')';b.textContent='Download';b.onclick=async()=>{try{const resp=await staff('/api/staff/review-evidence/'+item.id+'/download');const blob=await resp.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=item.name||'document';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);status.textContent='Download logged.'}catch(e){status.textContent=e.message}};p.append(' ',b);list.append(p)}}catch(e){status.textContent=e.message}};
})();
</script></body></html>'''
(root/"staff-admin.html").write_text(page,encoding="utf-8")

provision=r'''<!doctype html><html lang="en-GB"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Provision Staff | Uúba</title>
<style>body{font:16px/1.5 system-ui,sans-serif;background:#f5fafb;color:#153b4e;margin:0}main{max-width:750px;margin:28px auto;padding:26px;background:white;border:1px solid #dee9eb;border-radius:18px}
label{display:block;margin:12px 0}input,select{font:inherit;padding:10px;width:100%;max-width:540px}button{background:#087e84;color:white;font:inherit;padding:11px 16px;border:0;border-radius:9px;margin:8px 10px 10px 0}#msg{min-height:30px;font-weight:600}</style></head><body><main>
<p><a href="/admin-evidence">← Admin evidence</a></p>
<h1>Invite a named Uúba administrator</h1>
<p>Only the business owner can grant staff roles. Do not share the existing owner Admin token. The staff member must first register a personal Uúba account. Staff access stays disabled until they configure and verify an authenticator.</p>
<label>Owner's existing Admin access token <input id="token" type="password" autocomplete="off"></label>
<label>Full name <input id="name" value="Hirra Murtza" maxlength="160"></label>
<label>Personal Uúba account email <input id="email" type="email" autocomplete="email" value="hirra@live.co.uk" placeholder="Staff member's verified email"></label>
<label>Role <select id="role"><option value="admin" selected>Administrator</option><option value="reviewer">Case reviewer (documents only)</option></select></label>
<button type="button" id="invite">Prepare staff access</button><button type="button" id="list">View staff assignments</button>
<p id="msg" role="status" aria-live="polite"></p><div id="roster"></div>
<p><strong>Next:</strong> Hirra signs in at <a href="/staff-admin">Named Staff Login</a> to configure MFA. No administrator privilege is active before verification.</p>
</main><script>
(function(){const $=id=>document.getElementById(id);const msg=$('msg');let token='';
async function call(path,method='GET',data=null){const response=await fetch(path,{method,credentials:'omit',cache:'no-store',headers:{'Authorization':'Bearer '+token,...(data?{'Content-Type':'application/json'}:{})},...(data?{body:JSON.stringify(data)}:{})});const result=await response.json().catch(()=>({}));if(!response.ok)throw Error(result.detail||'Request failed');return result}
$('invite').onclick=async()=>{token=$('token').value.trim();if(!token){msg.textContent='Owner Admin token required';return}msg.textContent='Checking account and preparing invitation…';try{const d=await call('/api/admin/staff/provision','POST',{name:$('name').value,email:$('email').value,role:$('role').value});msg.textContent=d.message}catch(e){msg.textContent=e.message}};
$('list').onclick=async()=>{token=$('token').value.trim();$('roster').replaceChildren();try{const d=await call('/api/admin/staff/roster');msg.textContent=d.items.length+' staff assignment(s)';for(const x of d.items){const p=document.createElement('p');p.textContent=x.name+' — '+x.email+' — '+x.role+' — '+(x.enabled&&x.mfa_verified?'Active with MFA':'Inactive / pending MFA');$('roster').appendChild(p)}}catch(e){msg.textContent=e.message}};
})();
</script></body></html>'''
(root/"staff-provision.html").write_text(provision,encoding="utf-8")

admin=root/"admin-evidence.html"
admin.write_text('''<!doctype html><html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Secure Evidence Access — Uúba</title>
<style>body{font:16px/1.55 system-ui,sans-serif;background:#f5fafb;color:#17384c;margin:0}main{max-width:720px;margin:35px auto;padding:28px;background:#fff;border:1px solid #d9e7ea;border-radius:16px}a{color:#086b76;font-weight:700}</style></head>
<body><main><h1>Secure customer evidence access</h1>
<p>Customer evidence can only be accessed by a named Uúba staff member after signing in with their personal account and completing multi-factor verification. Access also requires explicit document-specific permission from the case holder.</p>
<p><a href="/staff-admin">Open named staff login</a></p>
<p><a href="/staff-provision">Owner: invite or provision an administrator</a></p>
<p>The previous shared Admin token cannot be used to download customer evidence.</p></main></body></html>''',encoding="utf-8")
print("Uuba named staff MFA module installed; individual permissions inactive until authorised enrolment")
