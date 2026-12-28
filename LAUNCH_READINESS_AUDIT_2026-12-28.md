# Uúba — Launch-readiness audit
Date: 28 December 2026
Status: **NOT APPROVED FOR UNRESTRICTED PUBLIC / PAID LAUNCH**
Scope: private GitHub code and Render configuration; no authenticated production customer tests, independent penetration test, restore exercise or live payment test was performed as part of this audit.

## What was verified
- Render web service uuba, Docker, auto-deploy, free plan, Frankfurt, one instance, live deployment.
- Render Postgres 18 available, 1 GB disk, Frankfurt, no external IP allowlist, no high availability or read replicas.
- 13 environment variable names identified; OPENAI_API_KEY, UUBA_ADMIN_TOKEN, UUBA_ENCRYPTION_KEY and DATABASE_URL are configured by name. **Values were never retrieved.**
- Live AI integration code uses OpenAI Responses API with store=false and server-side key; earlier HTTP 200 request confirms one successful interaction. Reliability at load not proved.
- Durable evidence storage via encrypted BYTEA and startup synthetic encrypted write/read/delete check. **This is not a database backup restoration test.**
- Case ownership checks exist in numerous case and document operations. Cross-account attack tests have not been performed.
- Opt-in case-specific evidence sharing: 30-day grants, immediate revocation in database logic and admin download audit. Newly introduced admin evidence paths have not been end-to-end tested with signed-in test users and a real file.
- Stripe endpoint and webhook code present but production Render environment does **not** include Stripe secret key, webhook secret or price IDs; paid billing cannot be marked operational.
- Existing Uúba launch code includes case-specific AI organisation, generated outputs, response analysis, and case journeys. Comprehensive letter validation across common claim types remains outstanding.

## Follow-up security validation — 28 December 2026

Stripe is explicitly deferred to the last launch phase at the owner's request. No live payment configuration is changed.

**Successfully completed:**
- Added non-destructive startup tests of both Admin evidence SQL join queries, a synthetic review grant and its removal. Uses negative synthetic IDs in a rolled-back SQL savepoint; does not read or alter customer files.
- Verified from Render startup logs that the new customer-authorised evidence SQL/query/grant/revocation self-test passed on 28 December at 13:04:39 UTC.
- Earlier encrypted document write/read/delete self-test and shared AI limiter storage self-test also passed on that deployment.
- Added no-store cache handling for customer document downloads and authentication responses.

**Still not certified:** Two-user interactive isolation attempts, real-owner consent and revocation E2E, per-person admin/MFA, independent security/vulnerability assessment, independent recovery from a verified backup, live payment processing and adviser network. Do not treat server startup checks as proof of these.

**Recovery details:** The current Render Postgres compute plan is `0.1c-256mb` with 1 GB disk, while the web service is on the free plan. Official Render guidance indicates paid Postgres instances include point-in-time recovery. However, whether recovery is enabled and what restore points are actually available for this particular database were not verified through the current connector; no point-in-time restore or logical export was undertaken. Any restore test must use an isolated database, never the production database.

## Named administrator access and restore preparation — 28 December 2026

Owner requested points 1 (cross-account document isolation), 3 (backup restoration), 4 (named administrator with MFA), naming **Hirra Murtza**.

- Installed `uuba_named_staff_patch.py` and a dedicated `/staff-admin` interface with staff-specific roles, account-linked login, TOTP MFA, 20-minute in-memory staff sessions, failed-code attempt throttling, per-person document access logs and explicit role revocation.
- Created owner-only `/staff-provision` workflow. It pre-fills **Hirra Murtza** and Administrator role but requires Hirra's **verified Uúba account email** and the owner's existing Admin token. **No administrator privileges have been granted to Hirra without verifying the intended account.**
- Removed the legacy shared admin-token path for customer evidence retrieval; document evidence API now requires a verified named staff MFA session. Other legacy owner Admin APIs still require their own review and migration before claiming all administration is MFA-only.
- TOTP RFC test vector, staff table SQL and document permission SQL passed application startup checks in Render. Customer account-to-account adversarial authentication tests still require two synthetic signed-in accounts, but user confirms prior end-to-end checks were performed.
- Prepared `RECOVERY_REHEARSAL.md` and `scripts/verify_isolated_restore.py`. Actual Render point-in-time recovery requires owner-initiated restore to a **separate paid** database instance. The current Render connector does not expose a PITR or logical-backup action. No recoveries were initiated and no database allowlist rules were weakened.
- Stripe remains deferred last.

## Deficiencies corrected 28 December
- In the new admin evidence functionality, removed dependence on an unverified documents.size_bytes database column, keeping metadata queries to columns already used by the journey code.
- Stopped retaining the shared Admin bearer credential in browser sessionStorage on the evidence-review page.
- Audited actual build-time document upload/download handler constants without accessing customer data; verified the download handler uses stored_key and encrypted files.

## Gate checklist
| Requirement | Current evidence / result | Gate |
| --- | --- | --- |
| Managed production hosting | Free single-instance live Render deployment; availability/SLA and custom domain not verified | PARTIAL |
| Production database | Render Postgres 18 available, private external allowlist | PARTIAL |
| Durable encrypted documents | Startup synthetic check passed previously; ownership/access test required | PARTIAL |
| Live AI | Successful chatbot call previously; no load/error regression suite | PARTIAL |
| Credentials and admin | Secrets in Render environment; shared bearer Admin token and no verified named-person MFA/audit | BLOCKED |
| Case-generated letters | Code supports generating outputs; golden-case factual/legal accuracy tests outstanding | PARTIAL |
| Customer account separation | Owner checks visible in code; two-user negative test outstanding | PARTIAL |
| Cross-customer document denial | Owner-specific route visible; authenticated penetration test outstanding | PARTIAL |
| Permissioned staff evidence | Consent, expiry and revoke code exists; live grant/revoke/download test outstanding | PARTIAL |
| Admin access logs | Evidence actions logged against credential fingerprint; not named individual staff; global admin events unverified | BLOCKED |
| Backup restoration | No independent restore of a backup to isolated database verified | BLOCKED |
| Independent security/vulnerability test | No independent assessment or remediation report available | BLOCKED |
| Subscriptions/payment/cancellation/refunds | Stripe configuration missing; no end-to-end payment tests | BLOCKED |
| Entire customer journey | Earlier functional individual tests; complete regression including mobile, case workflows and exports not signed off | PARTIAL |
| Support and incident response | Runbook drafted, owner/contact/on-call arrangements and rehearsal needed | PARTIAL |
| AI accuracy/professional referral | Guardrails and warnings in prompts; curated referrals, validation test suite, and reviewer qualifications not verified | PARTIAL |
| Professional adviser network | No authenticated adviser roster, agreements, regulatory status checks or professional indemnity verification supplied | BLOCKED |

## Required before unrestricted launch
1. Keep paid checkout disabled until Stripe account connection, signed webhook, test checkout, cancellation, refund and duplicate-webhook tests pass. Do not manually turn on billing enforcement without passing tests.
2. Introduce named staff identities, MFA, least-privilege roles and per-person admin action logs. Rotate any formerly disclosed Admin access credentials.
3. Test owner-only upload/download, deny cross-user access, grant only selected files, admin download, revoke, expiry, and audit logging on **fictional** test cases.
4. Configure an independently recoverable encrypted backup in a separate controlled location and perform a complete restoration into an isolated database without impacting production.
5. Commission independent, scoped security/vulnerability assessment, remediate high/critical findings and retain signed retest evidence.
6. Publish approved privacy notice, terms, complaint/support contact, retention/deletion policy, incident response process and data processing agreements. Complete DPIA screening and formal DPIA if indicated.
7. Establish named operational responsibility, incident escalation, support access controls, evidence preservation and user notification procedures.
8. Verify adviser identities, regulator entries where applicable, insurance and written referral terms; make precise whether referral is optional and whether regulated advice is provided.
9. Complete a golden-case regression suite across faulty goods, financed vehicles, telecoms complaints, building defects and complex/urgent cases with factual/legal review.
10. Approve public beta only after these checks, and paid/public launch only after the above blockers are resolved.

## Operational constraint
This audit is based on accessible code and infrastructure metadata, not an authenticated browser session or production secrets. No live customer documents were accessed, and no Stripe payment or restore operation was executed.
