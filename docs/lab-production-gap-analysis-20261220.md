# SuperTicket: release gap analysis (2026-12-20)

**Decision: HOLD. No production change.** Scope: candidate `a8e0a537b39d0b699c75e40ebc1db6e917d3907e`, not the lab harness or PR merge ref.

| Gate | Observed evidence | Required completion |
|---|---|---|
| Source identity | PR #24 remains `a93e272f70afeb9d3802abc80e2ae37f44011407`. Candidate is exactly one commit ahead, zero behind, changing only runtime-container-ci.yml and release verification documentation. Prior PR review does not approve the candidate. | Bind all evidence and independent review to the exact candidate and published image digests. |
| Build input | The older CI used the temporary PR merge ref for its images. The cloud lab could not resolve registry hosts. GitHub run 50672898920 obtained the pinned Linux amd64 base anonymously. | Registry path demonstrated. Keep base pin; lock and verify transitive Python dependencies per target or explicitly document why an immutable image pair, not a later rebuild, is used as the release unit. |
| Build and local recovery | GitHub run 50673041713 built both images from the candidate, archived and reloaded both, and checked IDs, revision and platform. This was one ephemeral runner, not independent retention. | Keep exact immutable registry digests and a private record linking them to candidate, builder run and attempt, before recovery. Do not present a rebuild as the tested image pair. |
| Retention/read-back | GitHub's artifact endpoint returned **0** for run 50673041713; the lab intentionally did not upload. | Dedicated private custody. Check package visibility and repository access; do not inherit access from the public repository. Verify retrieval by digest in a separate job or guest using read-only authority. Stop if anonymous reads succeed or either digest differs. |
| Runtime identity and data | In disposable tests: 2 tenants, 3 identities, 5 restored tickets. A Keycloak snapshot taken while running led to stale cluster state; cold capture removed that symptom in the tested case. Integrated API/panel and OpenBao behavior worked before the full server restart was tested. | Recover PostgreSQL and identity state using validated backup procedures. Prove the complete chain after a real guest reboot (boot ID changes): browser login, tenant separation, fail-closed authorization, OpenBao seal/unseal behavior. Require measured readiness and times, not sleep-based success. |
| Release & recovery | App images were reloaded in the build runner; no full-machine rehearsal of the pair, no independently verified rollback of that pair, no approval for that release. | Perform private rollback from retained images and a compatible data snapshot. Record readiness time, recovery time and authorization results. Obtain independent review and exact owner approval before any production promotion. |

## Order of operations

1. Resolve private retention and establish the candidate-to-digest record.
2. Restore the same two digests on an isolated target; exercise cold boot, browser, seal/recovery and rollback with synthetic data only.
3. Review the full evidence and decide on promotion separately.

No production credentials, customer data, changes to access policy, uploads or deployment are authorized by this document.
