# Uúba — Operational security, privacy and incident response (draft for owner approval)
28 December 2026. This is an operating procedure; it does **not** certify legal compliance or completion of independent security testing.

## Responsibilities and access
Owner must designate: service owner, data-protection lead, technical incident responder, and customer-contact lead, with secure out-of-band contacts. Record role assignments privately, not in repository. Administrator access must use named staff accounts, MFA, unique role privileges and revocable access; do not share production bearer tokens. Access to customer documents requires case-specific authorised purpose, explicit file selection, expiry and audit logs.

## Daily / weekly checks
Daily during beta: inspect Render deployment state, HTTP error rates, backup age, document-storage threshold, AI error rates and subscription webhook failures. Never put customer case text or secret values in application logs. Weekly: review authorised document access logs, staff changes, expired grants, dependency vulnerabilities and reported AI errors. Assign a named reviewer and record the result.

## Incidents
1. Record discovery time, system affected, reporter, severity, actions and evidence in a restricted incident register; do not upload personal case data into public issues.
2. Contain: limit feature access, rotate affected credentials if needed, stop compromised services, preserve evidence, and avoid destroying audit logs.
3. Investigate type/volume of data exposed, unauthorised access paths, relevant processors, containment and recovery options.
4. For personal data breaches, determine promptly whether ICO notification is required; where reportable, notify without undue delay and where feasible within 72 hours of awareness. Notify affected people without undue delay if likely high risk; document assessment for *every* breach, including non-reportable ones. See ICO current guidance.
5. Restore only from a verified clean backup; compare record counts, permission grants, encrypted evidence decryption, and integrity before returning to service. Monitor for recurrence.
6. Provide an honest customer update through the approved support channel. Do not promise restoration deadlines without evidence.
7. Perform post-incident review and track remediation.

## Backup restoration exercise — not yet executed
Set up independent backups of the PostgreSQL database and encryption key, with strict separation and protected access. Include all application tables, encrypted evidence blobs, metadata, access grants and audit records. Create an isolated temporary restore environment with no public access. Restore from an actual backup and check: login records, case count, evidence blob count, sampled encrypted fixture decryptability, permission revocation records, and key availability. Delete temporary copies securely after signoff. Confirm retention and budget. **Do not perform a live destructive restore on production.**

## Support operations
Provide a monitored support address/form, incident reporting path and ticket reference; verify receipt, acknowledgement, accessibility, and escalation. Agents should see minimum necessary personal data. Do not ask users to send passwords or secret API keys. Develop a retention and deletion schedule aligned with lawful purposes, legal holds and customer rights; exercise deletion and access requests.

## AI safeguards and professional referrals
Label AI outputs as unverified assistance, distinguish allegations from facts, never invent legal deadlines or citations, encourage verification through primary regulator/government sources and warn on urgent time limits. Never send uploaded evidence to an AI provider silently. Refer high-value, regulated, urgent or technical matters to appropriately qualified, independent professionals with consent. Check legal adviser regulatory status, insurance, conflicts, responsibilities, fees and referral arrangements; never suggest that Uúba itself provides regulated legal services if it does not.

## Launch decision
The owner signs off the test matrix, DPIA screening, security remediation, backup restore, paid billing, adviser network and incident contacts. Without signed evidence, restrict to a controlled test or limited private beta.
