#!/usr/bin/env python3
"""Read-only verification of a Render PostgreSQL point-in-time recovery.
Run only after Render creates a distinct recovery instance; never in production.
Never prints rows, documents, customer names, secrets or database URLs.
"""
import os, sys, json
from urllib.parse import urlsplit
from sqlalchemy import create_engine, text

def require(name):
    val=os.getenv(name,"").strip()
    if not val:
        raise RuntimeError(name+" not set")
    return val.replace("postgres://","postgresql://",1) if val.startswith("postgres://") else val

source=require("PRODUCTION_DATABASE_URL")
recovered=require("RESTORED_DATABASE_URL")
a,b=urlsplit(source),urlsplit(recovered)
if not a.hostname or not b.hostname or (a.hostname,a.port,a.path)==(b.hostname,b.port,b.path):
    raise SystemExit("REFUSED: recovery and production connections are not distinct")
tables=("users","cases","documents","uuba_evidence_blobs","uuba_review_document_grants","uuba_review_document_audit","uuba_named_staff","uuba_named_staff_audit")
def summary(uri):
    engine=create_engine(uri,pool_pre_ping=True,connect_args={"connect_timeout":8})
    try:
        with engine.connect() as con:
            transaction=con.begin()
            try:
                con.execute(text("SET TRANSACTION READ ONLY"))
                available={r[0] for r in con.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema='public'"))}
                expected={"users","cases","documents","uuba_evidence_blobs"}
                if not expected.issubset(available):
                    raise RuntimeError("Required Uuba tables are absent in tested database")
                results={}
                for tab in tables:
                    if tab in available:
                        results[tab]=int(con.execute(text('SELECT count(*) FROM "'+tab+'"')).scalar())
                    else: results[tab]=None
                rows=con.execute(text("""SELECT count(*) FROM uuba_evidence_blobs
                  WHERE octet_length(encrypted_blob)>0""")).scalar()
                if rows!=results["uuba_evidence_blobs"]:
                    raise RuntimeError("Restored encrypted evidence includes empty blobs")
                return results
            finally: transaction.rollback()
    finally: engine.dispose()
source_counts=summary(source)
restored_counts=summary(recovered)
mismatch={k:{"source":source_counts[k],"restored":restored_counts[k]}
          for k in tables if source_counts[k]!=restored_counts[k]}
print(json.dumps({"recovery_is_separate":True,"required_tables_found":True,
  "source_counts":source_counts,"restored_counts":restored_counts,
  "count_differences":mismatch,
  "warning":"Count differences may reflect writes after the selected recovery time. Reconcile before sign-off." if mismatch else None,
  "result":"COUNTS_MATCH" if not mismatch else "REVIEW_DIFFERENCES"},indent=2))
# This validation is not an end-to-end backup restore unless a separate
# recovery instance has actually been restored by Render first.
