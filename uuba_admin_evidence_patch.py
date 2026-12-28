#!/usr/bin/env python3
"""Uuba case-scoped evidence sharing, opt-in and audited."""
from pathlib import Path
import ast
root=Path("/app")
appfile=root/"app.py"
app=appfile.read_text(encoding="utf-8")
assert "# UUBA OPT IN CASE REVIEW EVIDENCE V1" not in app

backend=r'''
# UUBA OPT IN CASE REVIEW EVIDENCE V1
import hashlib as _GrantHash
import io as _GrantIO
import json as _GrantJson
from datetime import datetime as _GrantDT, timedelta as _GrantDelta, timezone as _GrantTZ
from urllib.parse import quote as _GrantQuote
from fastapi import Request as _GrantRequest, HTTPException as _GrantError
from fastapi.responses import HTMLResponse as _GrantHTML, FileResponse as _GrantFile, StreamingResponse as _GrantStream
from sqlalchemy import text as _GrantSQL

def _grant_schema(con):
    con.execute(_GrantSQL("""CREATE TABLE IF NOT EXISTS uuba_review_document_grants(
      user_id BIGINT NOT NULL,
      case_id BIGINT NOT NULL,
      document_id BIGINT NOT NULL,
      granted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
      expires_at TIMESTAMPTZ NOT NULL,
      PRIMARY KEY(user_id,case_id,document_id)
    )"""))
    con.execute(_GrantSQL("""CREATE TABLE IF NOT EXISTS uuba_review_document_audit(
      id BIGSERIAL PRIMARY KEY,
      action VARCHAR(40) NOT NULL,
      case_id BIGINT NOT NULL,
      document_id BIGINT,
      actor_type VARCHAR(20) NOT NULL,
      actor_tag VARCHAR(64) NOT NULL,
      occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )"""))

def _grant_engine():
    if _SecRateEngine is None:
        raise _GrantError(503,"Review document sharing is temporarily unavailable")
    return _SecRateEngine

def _grant_log(con,action,user_id,case_id,document_id=None,actor_type="customer",actor_tag=None):
    if actor_tag is None:
        actor_tag=str(user_id) if actor_type=="customer" else "staff"
    con.execute(_GrantSQL("""INSERT INTO uuba_review_document_audit
      (action,case_id,document_id,actor_type,actor_tag)
      VALUES(:action,:case,:document,:actor,:tag)"""),
      {"action":action,"case":case_id,"document":document_id,"actor":actor_type,"tag":actor_tag})

def _grant_admin(request):
    # Same required server-side credential as Uuba's existing admin APIs.
    _admin(request)
    supplied=request.headers.get("authorization","").removeprefix("Bearer ").strip()
    # Only a non-reversible short fingerprint appears in audit records.
    return _GrantHash.sha256(supplied.encode()).hexdigest()[:16]

def _grant_valid_docs(user_id,case_id):
    con=db()
    try:
        rows=con.execute("SELECT id,original_name_enc,content_type,created_at FROM documents WHERE user_id=? AND case_id=? ORDER BY id",(user_id,case_id)).fetchall()
        return [{"id":int(r["id"]),"name":dec(r["original_name_enc"]) or "Document","type":r["content_type"],"created_at":r["created_at"],"size":None} for r in rows]
    finally:
        con.close()

@app.get("/share-evidence",response_class=_GrantHTML)
def uuba_review_evidence_customer_page(request:_GrantRequest):
    current_user(request)
    return _GrantFile(ROOT/"share-evidence.html",headers={"Cache-Control":"no-store"})

@app.get("/admin-evidence",response_class=_GrantHTML)
def uuba_review_evidence_admin_page():
    # Page contains no customer data; all data and downloads require admin token.
    return _GrantFile(ROOT/"admin-evidence.html",headers={"Cache-Control":"no-store"})

@app.get("/api/cases/{case_id}/review-evidence")
def uuba_grant_read(case_id:int,request:_GrantRequest):
    u=current_user(request)
    get_case_owned(u["id"],case_id)
    docs=_grant_valid_docs(u["id"],case_id)
    with _grant_engine().begin() as con:
        _grant_schema(con)
        active=con.execute(_GrantSQL("""SELECT document_id,expires_at FROM uuba_review_document_grants
             WHERE user_id=:user AND case_id=:case AND expires_at>NOW()"""),
             {"user":u["id"],"case":case_id}).fetchall()
    return {"documents":docs,"shared":[{"id":int(row.document_id),"expires_at":row.expires_at.isoformat()} for row in active],
            "notice":"Only explicitly selected documents can be downloaded by authorised case reviewers, for up to 30 days."}

@app.post("/api/cases/{case_id}/review-evidence")
async def uuba_grant_update(case_id:int,request:_GrantRequest):
    u=current_user(request,True) # Existing CSRF/session enforcement.
    get_case_owned(u["id"],case_id)
    check_rate(request,u["id"],20)
    try:
        payload=await request.json()
    except Exception:
        raise _GrantError(400,"Invalid request")
    if not isinstance(payload,dict) or not isinstance(payload.get("document_ids"),list):
        raise _GrantError(422,"Choose documents to share, or an empty selection to revoke access")
    ids=payload["document_ids"]
    if len(ids)>200 or any(type(i) is not int or i<1 for i in ids) or len(set(ids))!=len(ids):
        raise _GrantError(422,"Invalid document selection")
    valid={d["id"] for d in _grant_valid_docs(u["id"],case_id)}
    if not set(ids).issubset(valid):
        raise _GrantError(403,"A selected document is not owned by this case")
    with _grant_engine().begin() as con:
        _grant_schema(con)
        old={int(row[0]) for row in con.execute(_GrantSQL(
             "SELECT document_id FROM uuba_review_document_grants WHERE user_id=:user AND case_id=:case"),
             {"user":u["id"],"case":case_id})}
        con.execute(_GrantSQL("DELETE FROM uuba_review_document_grants WHERE user_id=:user AND case_id=:case"),
                    {"user":u["id"],"case":case_id})
        for document_id in ids:
            con.execute(_GrantSQL("""INSERT INTO uuba_review_document_grants
               (user_id,case_id,document_id,expires_at)
               VALUES(:user,:case,:doc,NOW()+INTERVAL '30 days')"""),
               {"user":u["id"],"case":case_id,"doc":document_id})
        for document_id in sorted(old-set(ids)):
            _grant_log(con,"revoke",u["id"],case_id,document_id)
        for document_id in ids:
            _grant_log(con,"grant_or_renew",u["id"],case_id,document_id)
    return {"ok":True,"shared_count":len(ids),"expires_in_days":30 if ids else 0}

@app.get("/api/admin/review-evidence")
def uuba_admin_granted_documents(request:_GrantRequest):
    actor=_grant_admin(request)
    with _grant_engine().begin() as con:
        _grant_schema(con)
        rows=con.execute(_GrantSQL("""SELECT g.case_id,g.document_id,g.expires_at,
              d.original_name_enc,d.content_type,d.created_at
              FROM uuba_review_document_grants g
              JOIN documents d ON d.id=g.document_id AND d.user_id=g.user_id AND d.case_id=g.case_id
              JOIN cases c ON c.id=g.case_id AND c.user_id=g.user_id
              WHERE g.expires_at>NOW()
              ORDER BY g.granted_at DESC LIMIT 200""")).fetchall()
        _grant_log(con,"list_authorised",0,0,actor_type="admin",actor_tag=actor)
    return {"items":[{"case_id":int(r.case_id),"document_id":int(r.document_id),
      "name":dec(r.original_name_enc) or "Document","type":r.content_type,
      "size":None,"uploaded_at":str(r.created_at),"expires_at":r.expires_at.isoformat()} for r in rows]}

@app.get("/api/admin/review-evidence/{document_id}/download")
def uuba_admin_granted_download(document_id:int,request:_GrantRequest):
    actor=_grant_admin(request)
    with _grant_engine().begin() as con:
        _grant_schema(con)
        row=con.execute(_GrantSQL("""SELECT d.id,d.user_id,d.case_id,d.stored_key,
             d.original_name_enc,d.content_type
             FROM uuba_review_document_grants g
             JOIN documents d ON d.id=g.document_id AND d.user_id=g.user_id AND d.case_id=g.case_id
             JOIN cases c ON c.id=d.case_id AND c.user_id=d.user_id
             WHERE d.id=:id AND g.expires_at>NOW()"""),{"id":document_id}).first()
        if row is not None:
            _grant_log(con,"download_attempt",row.user_id,row.case_id,document_id,actor_type="admin",actor_tag=actor)
        else:
            _grant_log(con,"download_denied",0,0,document_id,actor_type="admin",actor_tag=actor)
    if row is None:
        raise _GrantError(404,"No active customer permission for this document")
    try:
        raw=fernet.decrypt(read_blob(row.stored_key))
    except _GrantError:
        raise
    except Exception:
        raise _GrantError(410,"Document is no longer available")
    with _grant_engine().begin() as con:
        _grant_log(con,"download_success",row.user_id,row.case_id,document_id,actor_type="admin",actor_tag=actor)
    name=(dec(row.original_name_enc) or "document").replace("\r","").replace("\n","")[:180]
    filename="attachment; filename=\"evidence\"; filename*=UTF-8''"+_GrantQuote(name,safe="")
    return _GrantStream(_GrantIO.BytesIO(raw),media_type="application/octet-stream",
      headers={"Content-Disposition":filename,"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})

# Safe, non-customer synthetic consent and SQL compatibility test on startup.
# All synthetic grants are rolled back; no customer files or real accounts touched.
@app.on_event("startup")
def _uuba_review_evidence_integrity_test():
    import logging as _GrantLog
    logger=_GrantLog.getLogger("uvicorn.error")
    try:
        with _grant_engine().begin() as con:
            _grant_schema(con)
            # Parse the exact production query columns and joins without
            # returning names, personal data or evidence.
            con.execute(_GrantSQL("""EXPLAIN SELECT g.case_id,g.document_id,g.expires_at,
                  d.original_name_enc,d.content_type,d.created_at
                  FROM uuba_review_document_grants g
                  JOIN documents d ON d.id=g.document_id AND d.user_id=g.user_id AND d.case_id=g.case_id
                  JOIN cases c ON c.id=g.case_id AND c.user_id=g.user_id
                  WHERE g.expires_at>NOW()
                  ORDER BY g.granted_at DESC LIMIT 200""")).fetchall()
            con.execute(_GrantSQL("""EXPLAIN SELECT d.id,d.user_id,d.case_id,d.stored_key,
                  d.original_name_enc,d.content_type
                  FROM uuba_review_document_grants g
                  JOIN documents d ON d.id=g.document_id AND d.user_id=g.user_id AND d.case_id=g.case_id
                  JOIN cases c ON c.id=d.case_id AND c.user_id=d.user_id
                  WHERE d.id=-1 AND g.expires_at>NOW()""")).fetchall()
            savepoint=con.begin_nested()
            try:
                con.execute(_GrantSQL("""INSERT INTO uuba_review_document_grants
                      (user_id,case_id,document_id,expires_at)
                      VALUES(-90000017,-90000017,-90000017,NOW()+INTERVAL '1 day')"""))
                allowed=con.execute(_GrantSQL("""SELECT COUNT(*) FROM uuba_review_document_grants
                      WHERE user_id=-90000017 AND case_id=-90000017
                      AND document_id=-90000017 AND expires_at>NOW()""")).scalar()
                if allowed!=1: raise AssertionError("Grant validation failed")
                con.execute(_GrantSQL("""DELETE FROM uuba_review_document_grants
                      WHERE user_id=-90000017 AND case_id=-90000017 AND document_id=-90000017"""))
                denied=con.execute(_GrantSQL("""SELECT COUNT(*) FROM uuba_review_document_grants
                      WHERE user_id=-90000017 AND case_id=-90000017
                      AND document_id=-90000017 AND expires_at>NOW()""")).scalar()
                if denied!=0: raise AssertionError("Grant revocation failed")
            finally:
                savepoint.rollback()
        with _grant_engine().begin() as _schema_con:
            _columns=_schema_con.execute(_GrantSQL("""SELECT table_name,column_name FROM information_schema.columns
                 WHERE table_schema='public' AND table_name IN ('users','cases','documents')
                 ORDER BY table_name,ordinal_position""")).fetchall()
        _names={}
        for _record in _columns: _names.setdefault(_record.table_name,[]).append(_record.column_name)
        logger.info("Uuba non-sensitive auth/document schema columns: %s",_names)
        logger.info("Uuba customer-authorised evidence DB query, grant and revocation self-test PASSED")
    except Exception as exc:
        logger.error("Uuba customer-authorised evidence self-test FAILED: %s",type(exc).__name__)
'''
# Non-sensitive structural check of original document data model.
# Exposes only column names and handler field names to private build logs;
# never customer data or stored files.
_app_tree=ast.parse(app)
for _node in ast.walk(_app_tree):
    if isinstance(_node,(ast.FunctionDef,ast.AsyncFunctionDef)) and _node.name in ("upload_document","download_document"):
        _cols=sorted({n.value for n in ast.walk(_node) if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value in ("stored_key","storage_key","storage_path","path","size","size_bytes","content_type","original_name_enc")})
        print("Evidence handler structure:",_node.name,_cols)
for _m in __import__("re").finditer(r"CREATE TABLE IF NOT EXISTS documents.{0,1500}",app,__import__("re").I|__import__("re").S):
    print("Evidence table schema fragment:",_m.group(0)[:1300].replace(chr(10)," "))
combined=app+chr(10)+backend
ast.parse(combined)
appfile.write_text(combined,encoding="utf-8")

customer=r'''<!doctype html><html lang="en-GB"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Review Evidence Permission | Uúba</title>
<style>
body{font:16px/1.5 system-ui,sans-serif;color:#17384a;background:#f6fafb;margin:0}
main{max-width:720px;margin:35px auto;padding:24px;background:white;border:1px solid #d9e5e9;border-radius:18px}
a{color:#007b83}h1{font-size:27px}.hint{color:#496473}
label{display:block;padding:12px;border-bottom:1px solid #e3ebef}button{background:#087e82;color:white;border:0;border-radius:9px;padding:13px 19px;font-size:16px;font-weight:700;cursor:pointer;margin:12px 10px 8px 0}
button:disabled{opacity:.5}.secondary{background:#dae9e9;color:#16424c}#status{font-weight:650;min-height:28px}
</style></head><body><main>
<p><a id="back" href="/cases">← Back to My Cases</a></p>
<h1>Control who can view your evidence</h1>
<p><strong>Your documents are stored securely and encrypted.</strong> By default, only you, as the signed-in case holder, can access and download the files on your account. Uúba staff do not automatically have access just because you upload a document.</p><p>If you ask Uúba to review your case, we may need to examine relevant evidence. We will access only the individual documents you expressly choose to share for that review. Permission lasts for up to <strong>30 days</strong> and you can withdraw it at any time. Authorised reviewer access is logged. Granting permission does not mean Uúba has accepted your case for review.</p>
<p class="hint">Only share relevant evidence if you have requested a Personal Case Review. Do not share unnecessary third-party personal information.</p>
<div id="documents" aria-label="Choose files to share">Loading your documents…</div>
<button id="grant" type="button">Save selected permissions</button>
<button id="revoke" type="button" class="secondary">Revoke all access</button>
<div id="status" role="status" aria-live="polite"></div>
<p class="hint">Authorised access is recorded in an audit log. Other Uúba users cannot use this permission to download your files.</p>
</main><script>
(async function(){
const id=new URLSearchParams(location.search).get('case_id');
const status=document.getElementById('status'),list=document.getElementById('documents');
document.getElementById('back').href='/journey?case_id='+encodeURIComponent(id||'');
if(!id||!/^[0-9]+$/.test(id)){status.textContent='Open a case first.';list.textContent='';return;}
let csrf='';
async function request(url,options){const r=await fetch(url,{credentials:'same-origin',...options});const v=await r.json().catch(()=>({}));if(!r.ok)throw Error(v.detail||'Request failed');return v}
try{
const me=await request('/api/me');csrf=me.csrf;
const data=await request('/api/cases/'+id+'/review-evidence');list.replaceChildren();
if(!data.documents.length){list.textContent='No documents on this case yet.';}
const selected=new Set(data.shared.map(x=>x.id));
for(const d of data.documents){const label=document.createElement('label'),check=document.createElement('input');check.type='checkbox';check.value=String(d.id);check.checked=selected.has(d.id);label.appendChild(check);label.appendChild(document.createTextNode(' '+String(d.name)+' ('+String(d.type||'file')+')'));list.appendChild(label)}
status.textContent=selected.size?selected.size+' document(s) currently shared.':'No documents currently shared.';
}catch(e){status.textContent=e.message}
async function submit(revoke){const buttons=[document.getElementById('grant'),document.getElementById('revoke')];buttons.forEach(x=>x.disabled=true);status.textContent='Saving permissions…';try{const ids=revoke?[]:Array.from(list.querySelectorAll('input:checked')).map(x=>Number(x.value));const result=await request('/api/cases/'+id+'/review-evidence',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify({document_ids:ids})});if(revoke)list.querySelectorAll('input').forEach(x=>x.checked=false);status.textContent=result.shared_count?result.shared_count+' document(s) shared for 30 days. You can revoke access here at any time.':'All review-document access revoked.'}catch(e){status.textContent='Permission update failed: '+e.message}finally{buttons.forEach(x=>x.disabled=false)}}
document.getElementById('grant').onclick=()=>submit(false);
document.getElementById('revoke').onclick=()=>submit(true);
})();
</script></body></html>'''
(root/"share-evidence.html").write_text(customer,encoding="utf-8")

admin=r'''<!doctype html><html lang="en-GB"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Authorised Case Evidence | Uúba Admin</title>
<style>body{font:16px/1.5 system-ui,sans-serif;margin:0;background:#f5fafb;color:#15384b}
main{max-width:890px;margin:30px auto;padding:26px;border-radius:18px;background:white;border:1px solid #dbe6e8}
input{font:inherit;padding:10px;width:min(100%,520px)}button{font:inherit;background:#007e84;color:#fff;border:0;border-radius:9px;padding:10px 15px;margin:8px;cursor:pointer}
section{padding:15px 0;border-bottom:1px solid #e2e9ed}small{color:#506878}#notice{min-height:32px}</style></head>
<body><main><p><a href="/admin">← Admin</a></p>
<h1>Customer-authorised evidence</h1>
<p>Only documents the customer has explicitly selected for case review appear here. Permission expires after 30 days or sooner if revoked. All download attempts are recorded.</p>
<label>Admin token (not saved permanently) <input id="token" type="password" autocomplete="off" placeholder="Enter your Admin access token"></label>
<button type="button" id="load">Show authorised evidence</button><button type="button" id="forget">Clear token</button>
<div id="notice" role="status" aria-live="polite"></div><div id="files"></div>
</main><script>
(function(){let token='';const input=document.getElementById('token'),files=document.getElementById('files'),notice=document.getElementById('notice');input.value=token;
async function call(url){const res=await fetch(url,{headers:{Authorization:'Bearer '+token},credentials:'omit',cache:'no-store'});if(!res.ok){const obj=await res.json().catch(()=>({}));throw Error(obj.detail||'Access was not authorised')}return res}
document.getElementById('forget').onclick=()=>{token='';input.value='';files.replaceChildren();notice.textContent='Access token cleared from this tab.'};
document.getElementById('load').onclick=async()=>{token=input.value.trim();files.replaceChildren();if(!token){notice.textContent='Enter your existing Uúba Admin token.';return;}notice.textContent='Checking authorised documents…';try{const r=await call('/api/admin/review-evidence');const j=await r.json();notice.textContent=j.items.length+' customer-authorised document(s).';for(const d of j.items){const section=document.createElement('section'),heading=document.createElement('strong'),meta=document.createElement('small'),button=document.createElement('button');heading.textContent='Case '+d.case_id+' — '+d.name;meta.textContent=' '+String(d.type||'File')+' | Permission expires '+d.expires_at;button.type='button';button.textContent='Download authorised document';button.onclick=async()=>{button.disabled=true;notice.textContent='Checking permission and retrieving document…';try{const result=await call('/api/admin/review-evidence/'+d.document_id+'/download');const blob=await result.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=d.name||'evidence';a.click();setTimeout(()=>URL.revokeObjectURL(url),1500);notice.textContent='Document download authorised and recorded.'}catch(e){notice.textContent=e.message}finally{button.disabled=false}};section.append(heading,document.createElement('br'),meta,document.createElement('br'),button);files.appendChild(section)}}catch(e){notice.textContent=e.message}}
})();
</script></body></html>'''
(root/"admin-evidence.html").write_text(admin,encoding="utf-8")

journey=root/"resolution-journey.html"
page=journey.read_text(encoding="utf-8")
# Instead of changing the stage renderer, expose a case-specific control
# in the always-present workspace, visible to signed-in case owners only.
anchor='<div id="stage-content"></div>'
assert page.count(anchor)==1,"Unexpected journey layout; refusing injection"
page=page.replace(anchor,anchor+'<p><a id="review-evidence-link" href="/cases" style="color:#087e82;font-weight:750">Manage permission for Uúba to review selected uploaded documents</a></p>',1)
old_draw="by('stage-content').innerHTML=stageHTML();"
assert page.count(old_draw)==1,"Unexpected journey script"
page=page.replace(old_draw,old_draw+"by('review-evidence-link').href='/share-evidence?case_id='+current;",1)
journey.write_text(page,encoding="utf-8")

# Add a distinct discoverable admin shortcut without exposing customer data.
hub=root/"admin-hub.html"
h=hub.read_text(encoding="utf-8")
assert "</main>" in h,"Admin hub main element not found"
h=h.replace("</main>",'<section style="margin:24px auto;max-width:850px;padding:18px;background:#eef8f9;border-radius:14px"><h2>Authorised document review</h2><p>Review only documents explicitly shared by customers for casework.</p><a href="/admin-evidence">Open permission-controlled evidence</a></section></main>',1)
hub.write_text(h,encoding="utf-8")
# Keep the link discoverable from both the existing login administration and
# caseworker views, without opening document access without a valid token.
for admin_name in ("admin.html","caseworker-admin.html"):
    admin_file=root/admin_name
    source=admin_file.read_text(encoding="utf-8")
    if "href=\"/admin-evidence\"" not in source:
        assert "</body>" in source,admin_name+" has no body tag"
        source=source.replace("</body>",'<p style="text-align:center;padding:14px"><a href="/admin-evidence">View customer-authorised evidence</a></p></body>',1)
        admin_file.write_text(source,encoding="utf-8")

# Make the privacy explanation visible near the upload interface as well.
start_page=root/"start-case.html"
start=start_page.read_text(encoding="utf-8")
privacy_note='<p class="tiny muted" id="uuba-upload-privacy-note" style="margin-top:10px"><strong>Your evidence is stored securely and encrypted.</strong> Documents are private to the signed-in case holder. Uúba reviewers can only access selected files if you explicitly authorise a case review; that permission can be withdrawn. <a href="/cases">Manage your cases</a> to choose what to share.</p>'
upload_anchor='id="doc-list"></ul>'
assert start.count(upload_anchor)==1,"Expected evidence list not found"
start=start.replace(upload_anchor,upload_anchor+privacy_note,1)
start_page.write_text(start,encoding="utf-8")
assert 'uuba-upload-privacy-note' in start_page.read_text(encoding="utf-8")

print("Uuba opt-in case evidence access installed: encrypted documents, 30-day permission, admin access audit")
