# Support dashboard: read-only staging acceptance

**Prepared only; no infrastructure change, credential connection or production authorization.** This is an acceptance tool, not a third competing Docker/systemd staging proposal. The two existing staging proposals are GitHub PRs #15 (Compose) and #16 (systemd). The existing CI uses test identities; it is not evidence that either proposal is running against a real IdP and OPA.

## Controlled inputs, supplied separately

- An operator who already has separately approved staging access selects **one** isolated stack. The listener is `127.0.0.1:18080` and the verifier runs in the same host network namespace. Do not use a public URL, production worker, shared production DB, proxy or GitHub-hosted runner loopback to reach this listener.
- Use a real staging OIDC IdP with HTTPS JWKS and mapped synthetic actors: one supervisor in tenant A, one supervisor in tenant B, and an ordinary support agent. Verify issuer, audience, HTTPS and configured signing algorithms. Provision separate staging-only PostgreSQL and OPA through the approved owner; no real client data. Pin the source SHA and deployed image digest, and load the expected reviewed OPA policy.
- Prepare an approved synthetic fixture in isolation before running this client. [Example](../../examples/support-dashboard-staging-fixture.json) has two tickets for A and three for B; status, priority and UTC day counts deliberately differ. The sample is not proof those records exist. Use exact synthetic dates and ensure no other data in that cohort. This tool never seeds, migrates or queries the database directly.
- Use short-lived bearer tokens already obtained through the authorized IdP. Put only the tokens (no `Bearer` prefix) into `tenant_a.jwt`, `tenant_b.jwt` and `support_agent.jwt` under an operator-owned directory outside Git. Directory permissions `0700` and file permissions `0600`. Do not paste or pass token values as command arguments. No credential provisioning, policy edits or IdP login are performed by this tool.

From the approved staging host/context and exact reviewed repo revision:

```sh
python3 scripts/support_dashboard_staging_readiness.py \
  --fixture examples/support-dashboard-staging-fixture.json \
  --token-dir /absolute/private/staging-oidc-tokens
```

## Five checks, exactly five GETs on success

| Check | Expected |
| --- | --- |
| Staging readiness contract | Database readiness response and `production_authorized: "false"` |
| No credentials | `401 BEARER_TOKEN_REQUIRED` |
| Ordinary support agent | `403 POLICY_DENY` |
| Tenant A supervisor | Expected A-only counts by status, priority and UTC date; no unexpected fields |
| Tenant B supervisor | Expected different B-only counts, with exactly the same schema and cache controls |

The client accepts only strict JSON, `Cache-Control: private, no-store` for successful summaries, and no additional fields that could carry personal data. It does not follow redirects or use proxies. Evidence is a small JSON record containing only fixed check names, not actual response bodies, identifiers, URLs, customer data or tokens. Failure output is also check-code only.

## Evidence that the client cannot infer

A client's `PASS` proves the observed endpoint behavior, not deployment provenance, JWKS key rotation, OPA outage behavior, PostgreSQL role safety, or production readiness. Keep approved, sanitized records alongside it:

1. Running SHA and image digest; verified effective `SUPPORT_ENV=staging`, `SUPPORT_AUTH_MODE=oidc`, `SUPPORT_POLICY_MODE=opa`, issuer/audience/JWKS identifiers or approved digests, and identity binding confirmation. Health alone is only a DB ping. The readiness body is also not proof of the running environment.
2. Staging DB identity and application role are independently verified; role is neither owner, superuser nor BYPASSRLS; dashboard tables retain ENABLE and FORCE RLS. Preserve synthetic-only fixture evidence with the observed test window. Expected totals must come from fixture planning, never copy them from responses.
3. Approved OPA revision and sanitized decision/trace evidence of both allows and the agent deny. Verify fail-closed behavior during a separately approved isolated outage and identity-key rotation. Do not create outages in a shared or production service.
4. Only after this evidence and approval, connect a version-matched frontend. A browser on another host cannot use the staging host's 127.0.0.1. Named test users, no production DNS, no live clients or tickets.
