# Uúba isolated PostgreSQL recovery procedure

**Status:** Instructions prepared, actual restore has not been executed.

1. In the existing [Render database dashboard](https://dashboard.render.com/d/dpg-dbce6lg473hc73fvonkg-a), open **Recovery**. Confirm a point-in-time recovery point is available. Your production database is on paid PostgreSQL compute; retention depends on workspace plan.
2. Create a **new, separately named recovery database** from a recent restorable point. This may incur additional Render charges. Never use a destructive restore on the production database. Do not change Uúba's production `DATABASE_URL`.
3. Keep the restored instance private. Arrange access to both production and restored databases from a controlled temporary environment within the same private network; do not open the database IP allowlist globally.
4. Set `PRODUCTION_DATABASE_URL` and `RESTORED_DATABASE_URL` in that environment **without printing secrets**.
5. Install `sqlalchemy` and `psycopg2-binary`, and run `python scripts/verify_isolated_restore.py`. This uses read-only SQL and compares user/case/document and audit table counts, and checks nonempty encrypted evidence blobs.
6. Reconcile count changes caused by writes after the selected recovery time. Verify a previously created **synthetic** test document can be downloaded/decrypted by an authorised test account in the restored application. Confirm account and document ownership controls using synthetic principals. Do not inspect private customer evidence as part of the test.
7. Record the recovery point, elapsed duration, source and recovery instance IDs, count reconciliation, synthetic authentication checks and independent reviewer sign-off. Delete the temporary restored instance after verifying no further need; keep a secured recovery record.

**Do not mark backup restoration completed without evidence of a distinct recovered instance and successful verification.** Render's recovery creates a new database instance and is not supported as a destructive in-place operation through our current integration. No customer data should be uploaded to GitHub or ChatGPT.
