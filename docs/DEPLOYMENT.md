# Unleak release rehearsal • Phase 9A

**No public deployment is authorized.** The release has two independent parts. The cheapest useful first release is the public site alone. It includes the landing page, preset demo and local Quickstart. It has no API dependency. The gateway image is for private, mock-only evaluation. Production console access, real accounts, email and external model forwarding remain disabled. Never publish the development Compose stack, Vite preview, or the regular console bundle.

## Capacity and budget

The local Docker Desktop rehearsal used one Linux CPU inference worker, 2 vCPU quota, 2 GiB memory limit, one native thread per library and PostgreSQL 16 in another container. Startup to listening took 30.6 s including container start and polling. Ten short serial authenticated mock requests took 1.22 s wall time and 1.16 gateway cgroup CPU-seconds (about 0.95 core on average during this sample). Gateway cgroup peak was 1,121 MiB including page cache, probes and the synthetic key helper. The public server passed at 128 MiB. Docker reported 1.64 GB for the API image and 245 MB for the site. The Horizon pair totals 303 MB decimal.

[Earlier load testing](PERFORMANCE.md) measured about 766 MiB peak **process RSS**, warm p95 of 171 ms in one bounded run, and intermittent rejections at 16 simultaneous requests. Different accounting and workloads explain why the cgroup peak must also inform sizing. These are local observations, not throughput or availability guarantees. Keep one worker, reserve CPU for startup and test representative lengths and mixed traffic on the target before raising concurrency.

Illustrative USD monthly budgets below use assumed unit prices, 730 hours and one replica. No vendor quotes, current plan availability or free allowances were checked offline. Reprice in the chosen region including taxes, storage IOPS, snapshots, logs, egress, IPv4 and support.

| Option | Example monthly arithmetic | Trade-off |
| --- | --- | --- |
| Static hosting only | $0 within an eligible free allowance, plus any domain or excess traffic | Serve just the public files. No database, gateway, persistent users or live inspection. |
| Free sleeping container or 512 MiB–1 GiB instance | $0 if eligible | Below the observed peak or subject to repeated cold starts. Unsuitable for an always-ready gateway. Check image and disk limits too. |
| Single VM with PostgreSQL | Assume $20 for 2 vCPU / 4 GiB plus $5 off-host backup = $25 | Low-cost private pilot. Reserve at least 20 GB SSD to start, monitor WAL and keep rollback space. Operator owns patching, database recovery and a single failure domain. |
| Managed container plus managed PostgreSQL | Assume $0.04/h for 2 vCPU / 2 GiB × 730 + $20 DB + $5 backups = $54.20 | Prefer this if database operations are a constraint. Check minimum RAM, sustained CPU, connection budgets, health grace and cold-start policy. Add a second replica only after measuring its cost and memory. |

A domain, email delivery and model usage are separate. No paid inference or transactional email is needed for the release as built.

## Reproduce without deploying

Use a clean Linux x86-64 build environment. Node 24, Python 3.12, uv, Docker and the two lockfiles are required. Prepare the reviewed spaCy wheel and pinned Horizon files in a trusted dependency job using the existing CI preparation step. Keep model distribution rights and vulnerability scanning as release gates. `backend/app/detection/onnx.py` pins the revision and both SHA-256 digests. The image build loads spaCy and runs the ONNX probe as a non-root user. Missing or modified files fail the build. Never fetch models on startup.

Normal clean builds need access to approved package mirrors or populated caches. CI checks the Python lock before the frozen image build. From the repository root, with artifacts prepared and the PostgreSQL image cached, run:

```sh
docker build -t unleak-api:local backend
docker build -t unleak-site:local frontend
python deploy/smoke.py unleak-api:local unleak-site:local
```

The smoke script requires Docker with Linux cgroup v2. It publishes no ports. It creates disposable network-disabled containers, applies migrations twice, checks refusal of unconfigured and unsafe starts, restores a synthetic dump to a second database, verifies readiness, host and unauthenticated rejection, and executes ten mock calls. It removes its containers. Do not use a live database or operational credentials.

Both release Dockerfiles now apply distribution security updates during the build (`apt-get upgrade`, `apk upgrade`), so a build needs package mirror access unless those layers are already cached. The earlier `--network none` rehearsal predates this change. Rebuild and rescan for each release so that newer fixes are included. Hosted CI and a clean hosted build remain unverified.

## Public site on Cloudflare Workers Static Assets

[wrangler.jsonc](../frontend/wrangler.jsonc) publishes `dist-site/` to the `unleak` Worker with no Worker script, bindings or secrets. The site build in [vite.config.ts](../frontend/vite.config.ts) writes one HTML file per public route, `_headers` with the same headers as `site.mjs` (keep both in step) and `.assetsignore` to leave `site.html` unpublished. Unknown paths return 404. Trailing-slash and `.html` forms of public routes redirect to the clean route.

| Build setting | Value |
|---|---|
| Git repository, production branch | `prernashhh/unleak`, `main` |
| Root directory | `frontend` |
| Build command | `npm run build:site` |
| Deploy command | `npx wrangler deploy` |
| Build variable | `NODE_VERSION` = `24` |

Do not add runtime variables, secrets or bindings, and leave script injection such as automatic Web Analytics off. HSTS is not set here.

## Serving and network boundaries

- Serve the non-root site container on its private port 8080 behind an HTTPS edge. Alternatively upload only `frontend/dist-site/` from `npm run build:site` to a static host. Rewrite exactly `/`, `/welcome`, `/demo` and `/quickstart` to `site.html`. Serve local JS, CSS, theme script and favicon with their correct MIME types. Return 404 for private paths and unknown assets. Apply the headers in `frontend/site.mjs` including `connect-src 'none'`. Use the system font fallback until reviewed self-hosted fonts are available.
- Use a domain you control for the site, e.g. `www.example.com`. Verify DNS ownership and intended A/AAAA or CNAME records before switching. Require a matching TLS certificate, automatic renewal, HTTP to HTTPS redirection and secure response headers. Add HSTS at the edge after proving renewal and HTTPS coverage. Keep the gateway on private DNS. Never expose PostgreSQL or direct application ports.
- [Compose template](../deploy/compose.yaml) has no host ports. Attach only the intended edge to the site network. Require an explicit private ingress plan for gateway port 8000. Replace `gateway.internal.example` with the exact approved Host, including any required port. Keep `localhost` for the internal probe. Reject spoofed hosts at ingress, never pass public traffic using the probe Host, and strip untrusted forwarding headers. Proxy trust and access logs are off in the API command.
- Enforce TLS to private clients and verified TLS to remote PostgreSQL. Mount the database CA read-only at the referenced path. Deny unnecessary outbound traffic. Set edge body limit at or below 256 KiB, bound request headers, rates and concurrency before the API, and disable payload, query, authorization and cookie logging. Configure separate stock static-site limits. Keep backup stores private and encrypted.
- Use [release.env.example](../deploy/release.env.example) separately from the developer environment. Pin image digests after verification. Inject a dedicated `SIEVE_DATABASE_URL` and stable, random `SIEVE_GATEWAY_KEY_PEPPER` of at least 32 characters from a secret manager. URL-encode credentials. No provider, Google or Resend secrets belong in this release. Restrict Docker administration because container environment values can be inspected. Never print resolved Compose configuration. Loss of the pepper invalidates existing gateway keys.

## Migration and rollback runbook

These commands describe a future approved maintenance window. Use an isolated release directory, an explicit project name, protected environment file and a dedicated target database. Never reuse root `.env`, development volumes or the smoke test database.

1. Record the prior image digests, release configuration, database identity, current Alembic revision and approved recovery objectives. Confirm the migration role and runtime role target the same database. Review migrations for locks and destructive operations. Stop new writes, drain existing requests and ensure no competing migrator exists.
2. Take a consistent encrypted backup and record its checksum and timestamp. With libpq service profiles and protected credentials, use `pg_dump --format=custom --file=release.dump --dbname=service=unleak_backup` on encrypted storage. Restore into an empty isolated database using `pg_restore --exit-on-error --single-transaction --no-owner --no-privileges --dbname=service=unleak_restore release.dump`. Verify revision, constraints, row counts and tenant relationships. Restore grants separately. Never print row contents. Test point-in-time recovery where supported.
3. Use the migration credential for one job. From a POSIX shell with `RELEASE_ENV` set to a protected absolute path, define the helper below. The wrapper requires production guards, runs Alembic upgrade head, and compares the live revision with the single packaged head. At this review the head is `c4a8f2e61b37`.

```sh
release_compose() {
  docker compose --project-name unleak-release --env-file "$RELEASE_ENV" -f deploy/compose.yaml "$@"
}
release_compose config --quiet
release_compose run --rm --no-deps gateway migrate
```

4. On success switch to a least-privilege runtime credential with schema access and revision read permission. Run `release_compose run --rm --no-deps gateway check`. Do not seed a default workspace automatically. Provision any evaluation workspace and key through a separate authorized operator procedure. Stop on drift or failure.
5. Start one private canary only after approval. Allow at least 120 seconds for model startup. `/health` is liveness, `/ready` indicates warmed detectors. The container probe additionally verifies database connectivity and Alembic head. Require all three, test bad hosts and invalid keys, and check synthetic block, redact and allow behavior, audit completion and workspace isolation before shifting traffic. Drain for 60 seconds on shutdown.
6. Roll back on failed probes, unexpected forwarding, audit failures, increased error rate or memory exhaustion. Stop writes and retain the failed database for diagnosis. Restore prior site and gateway digests with matching secrets. The API refuses a mismatched schema even when changes look additive. If necessary restore the pre-change snapshot into a **new** database, verify with the previous image, reconcile any post-backup writes and session or key revocations, and switch only after approval. Do not blindly downgrade or overwrite the original. Revision 0008 downgrade drops pending registrations and rate limits. Repeat isolation and health checks before reopening.

## Identity and release checklist

- [ ] Google and Resend remain off. Current OAuth accepts only the registered localhost callback and development cookie policy. A future console needs reviewed HTTPS origin and host allowlists, Secure cookies, CSRF, session expiry, production authorization tests and removal of local access paths. Register an exact HTTPS web-client callback such as `https://console.example.com/api/v1/auth/google/callback` only after backend support exists. Match scheme, host, path and trailing slash exactly. Check consent audience and approved users. Never substitute an external URL into the current localhost flow.
- [ ] For a future Resend launch, verify a controlled sending domain and the sender address in the provider account. Publish the account-specific DNS records, check SPF/DKIM and DMARC alignment, use a restricted sending key, disable tracking for verification links and verify delivery to an operator account. Recheck provider requirements and current quotas before activation. See [manual checks](CONSOLE_AUTH.md#phase-7c-operator-checklist).
- [ ] Require clean CI, current dependency and image scans, license review, signed immutable artifacts, secrets review and restore evidence. Review [remaining risks](SECURITY_AUDIT.md). Confirm production DNS, certificate, edge controls and provider permissions separately.
- [ ] Monitor readiness, CPU throttling, peak memory, OOM restarts, disk and WAL growth, database connections, p95 latency, 429/5xx rates and incomplete audits. Alert on any unavailable detector or incomplete reservation. Keep logs metadata-only. Set retention, backup cadence, spend alerts, incident owner and rollback contact before any exposure.
