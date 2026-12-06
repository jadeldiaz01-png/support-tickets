# Support Tickets: private pilot release procedure

**Decision: HOLD.** This branch combines previously tested staging components and
separately developed database hardening. It does not authorize a deployment,
copy staging credentials, or promote any service. Test this exact commit as
an integration, not as a collection of successful checks for older revisions.

## Scope and invariants

- Initial pilot: allowlisted supervisors over Tailscale, starting with a
  synthetic organization. No anonymous/public access. No Cloudflare, PayPal,
  public listener, or restart of the shared VPS.
- Panel read-only by design. Reject missing identity, failed OPA evaluation,
  non-supervisors, and cross-tenant requests; no silent demo fallback.
- Use a separately provisioned pilot OIDC issuer/client, PostgreSQL databases
  and roles, private CA or renewable trusted TLS, and independent OpenBao
  policy/keys and volumes. No staging trust roots, passwords, or test users.
- Keep API, PostgreSQL, OPA, OpenBao, Keycloak admin and metrics private. Use
  distinct systemd/Compose names, paths, ports and volumes. Fail if any match
  existing deployments or if dependencies are unhealthy.
- Existing files under `ops/private-staging/` are **staging-only**. Do not
  reuse their effective settings or loosen the guards in the SQL scripts.

## Evidence required before GO

| Gate | Evidence required from the release candidate |
|---|---|
| Identity | Browser login/logout over private TLS; separate supervisor organizations see only their own records; ordinary agent and anonymous requests are denied. Check access token issuer/audience and deny on OPA failure. |
| Schema | Rehearse 0005–0006 on a sanitized representative copy; record legacy FK checks and migration duration. Verify effective runtime grants, FORCE RLS and append-only protections. Treat outstanding polymorphic references and audit anchoring as limitations, not covered by green CI. |
| Cold start | Fresh boot on a matched Ubuntu/Docker test host; require API/panel closed until the secret store and dependencies are ready. After authorized unseal, recheck both tenant datasets and authorization. Record starting/ending boot IDs, versions, timings and redacted outcomes. |
| Recovery | Restore PostgreSQL app and identity backups and an OpenBao Raft snapshot on an isolated target, then repeat OIDC, counts and isolation checks. Store encrypted copies separately, with tested key custody and expiry. A persistent volume alone does not count as a backup. |
| Operations | Assign an operator, agreed recovery targets, and redacted alerts for application readiness, certificate expiry, backup age, OPA/IdP failure and sealed OpenBao. Verify alert delivery before accepting traffic. |
| Supply chain | Verify exact-head CI, component/manifest digests and deployment provenance. Retain rollback image by digest. Acquire independent human approval of the same commit and explicit owner approval for the pilot target. |

## Pilot and rollback

1. Keep the previous release and its runtime settings intact. Record release SHA,
   immutable image digest, database schema version and a verified backup before
   activation. Do not run migrations until the restore rehearsal has passed.
2. Run a private canary with identities authorized for this stage. No customer
   records during synthetic acceptance. Validate an expected deny as well as a
   successful request.
3. Halt on any wrong-tenant response, authentication bypass, unexpected public
   bind, secret exposure, failed restore, or unverified migration. Remove only
   pilot ingress; roll back the pilot application to its exact previous image
   and verify it, or leave the new pilot off if it is a first install.
4. Do not automatically downgrade database migrations. Confirm schema
   compatibility or restore into a separate database, validate, then switch
   with independent approval. Escalate rather than risking loss of writes.
5. Review collected evidence before adding any production users. Passing a
   private pilot does not authorize wider exposure.

References: [Keycloak production guide](https://www.keycloak.org/server/configuration-production),
[OpenBao Raft snapshots](https://openbao.org/docs/commands/operator/raft/),
[GitHub artifact attestations](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations).
