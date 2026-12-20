# R2 custody and execution fallback — SuperTicket pilot

**Proposed, off by default; no credentials, uploads or production action.**

## Route by failure, not by a generic red CI status

| Condition | Compute | Storage |
|---|---|---|
| Standard hosted job in this public repository | GitHub runner | R2 may be a separately authorized private primary destination for pilot evidence. Do not fabricate a GitHub quota failure. |
| GitHub explicitly rejects artifact storage and the tested bytes still exist | Keep the current runner until read-back succeeds | R2 fallback only for an enrolled project and not where a native artifact ID is mandatory. |
| GitHub compute unavailable before a build | A separately authorized isolated executor may build the exact candidate; otherwise defer | R2 holds previously verified objects but cannot build a missing artifact. |
| Authentication, network timeout, unknown result, integrity error, or missing bytes | Stop or reconcile; do not silently retry a write | No automatic fallback or capacity release until state is known. |

## Producer and custody contract

- Start with the exact SuperTicket candidate `a8e0a537b39d0b699c75e40ebc1db6e917d3907e`. Do not attach credentials to the public build. Transfer only the panel and API archives from an isolated, approved staging job. No customer data, logs, backups or environment files.
- The funded limits are **not** verified by an advertised free tier. The account-wide authority must have fresh, complete usage and reserve the combined measured sizes and operations in one transaction under US$0 incremental spend. This pilot cannot use the existing 8 MiB fallback threshold or assume all repositories are enrolled.
- Set a dedicated private Standard bucket, no public endpoint or custom domain, and separate write and read identities. Bind to project, candidate, workflow, run, attempt, and intended object keys. Require a fixed expiry for credentials and a deliberate retention policy for the paired evidence.
- Save in the original job lifetime. Create content-addressed keys without replacing existing bytes. An ambiguous timeout calls for reconciliation using the origin, not another write. Never publish through an unreviewed default repository credential.
- From a separate job or guest, fetch both bytes with a read-only scope; verify SHA-256, sizes, image IDs and labels. Only then mark the pair retained. A single retained object is not a recoverable pair.
- Existing bridges remain off. Before onboarding another project: register exact source and destination, verify quota and object access boundaries, verify read-back and rollback, and record an independent review. This procedure does not approve a deployment.

References: [GitHub Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage), [R2 pricing](https://developers.cloudflare.com/r2/pricing/), [R2 credentials](https://developers.cloudflare.com/r2/api/s3/temporary-credentials/), [R2 conditional writes](https://developers.cloudflare.com/r2/api/s3/conditional-operations/).
