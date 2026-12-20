# SuperTicket: image recovery rehearsal

**State: HOLD. Laboratory procedure only. This is not a deployment or approval.**

## Candidate and scope

Build only `a8e0a537b39d0b699c75e40ebc1db6e917d3907e` from a clean checkout. This runbook's commit is not the build input. Use a disposable Linux amd64 guest, synthetic identities and records, isolated services, no production credentials or traffic. The existing runtime workflow tests health but does not retain the panel and API images. A passing job does not prove image recovery.

## Build, retain and restore

1. Confirm the checkout HEAD is exactly the candidate and the build context is clean. Check the base image pin in both Dockerfiles; do not substitute a different digest if the pinned image is unavailable.
2. Build the panel from `Dockerfile` and API from `Dockerfile.api` for `linux/amd64`. Tag both with the full commit SHA and set the OCI revision label to it. Record the two image IDs, platform, labels, build run and attempt. Use no build secrets.
3. Use `docker image save` to write one archive per image. Record SHA-256 and size for both archives. Do not archive build context, database, OpenBao data, runner state, credentials or application logs. Confirm approved storage, quota and retention before upload; if not verified, do not upload or claim recoverability. Avoid turning the public repository into a store for private evidence.
4. Retrieve both archives from retention into a different guest or clean image store. Verify the archive checksums against the original sealed record before using `docker image load`. Verify both loaded image IDs, revision labels and platform against the build record. Reject missing, swapped or changed files; don't rebuild to stand in for the original.
5. Restore the synthetic PostgreSQL data and start the pinned Keycloak, OPA and OpenBao dependencies. Run panel/API privately, reboot the entire guest (prove the boot ID changed), and use fresh browser sessions for the two test tenants. Require each tenant to see only its own tickets, anonymous and cross-tenant access to be denied, OpenBao seal to block access, and unseal to recover without exposing stale data. Verify rollback in isolation. Keep only sanitized outcomes and timestamps.
6. The exact candidate and recovered image pair need independent review and separate approval before any promotion. Stop on an identity, persistence, isolation or recovery failure.

Sources: [Docker save](https://docs.docker.com/reference/cli/docker/image/save/), [Docker load](https://docs.docker.com/reference/cli/docker/image/load/), [GitHub artifacts](https://docs.github.com/en/actions/tutorials/store-and-share-data).
