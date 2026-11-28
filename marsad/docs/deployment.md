# Deploying Marsad (optional)

> **Deployment is optional.** Nothing in this guide changes how the project runs on your own
> machine.
> - `start.sh` and `stop.sh` keep working exactly as before, as do the local compose files and
>   your local database volumes.
> - Production uses its **own** compose project (`mrsad-prod`), files, volumes and ports, so it
>   never touches the development containers.

This guide is written for someone deploying for the first time. It puts the whole platform (both
UIs, both APIs, both databases) on **one AWS EC2 virtual machine** with Docker Compose, behind
**Caddy**, which gets free HTTPS certificates automatically.

![Deployment](design/09-deployment.svg)

**What is in the repo:**

| File | What it does |
|---|---|
| `marsad/infra/docker-compose.prod.yml` | the seven production containers |
| `marsad/infra/docker/<service>/Dockerfile` | one image per service: `mrsad-api`, `mrsad-web`, `sis-api`, `sis-web` |
| `marsad/infra/Caddyfile` | routes the two hostnames to the right containers |
| `marsad/infra/.env.production.example` | every production setting, with placeholders |
| `marsad/infra/make-env.sh` | writes `.env.production` with fresh random secrets |
| `marsad/infra/aws/bootstrap-ec2.sh` | installs Docker and adds swap on a new Ubuntu server |
| `marsad/infra/aws/deploy.sh` | builds or pulls the images and starts everything |
| `.github/workflows/ci.yml` | lint, tests and image builds on every push and pull request |
| `.github/workflows/deploy.yml` | a manual "Deploy to AWS" button |

**Honest limits of this setup:**
- **One machine.** If it stops, everything stops. There are no automatic backups unless you
  add them (§10).
- **One CPU-only API process.** It comfortably handles one camera at a time. A 16-face frame
  takes about a second.
- **The Free Tier is temporary.** On new accounts it ends after 6 months or when the credits
  run out, whichever comes first.

---

## 1. Docker in five minutes

- **Image:** a packaged application, with its code, libraries and settings. It is built from a
  `Dockerfile`.
- **Container:** a running copy of an image.
- **Volume:** a named storage area that survives restarts and rebuilds. The databases and
  evidence clips live in volumes.
- **Compose:** one YAML file describing several containers that work together.
  `docker compose up -d` starts them all in the background.
- **Project name (`-p`):** compose groups containers, networks and volumes by project. Every
  production command here uses `-p mrsad-prod`, which is what keeps it apart from your
  development databases (projects `mrsad` and `mock-sis`).

The production stack:

| Container | Image | Job |
|---|---|---|
| `proxy` | `caddy:2.10-alpine` | the only container reachable from outside, on ports 80 and 443; HTTPS |
| `mrsad-web` | built from `mrsad-web/Dockerfile` | the Marsad UI, served by nginx |
| `mrsad-api` | built from `mrsad-api/Dockerfile` | FastAPI and the models; reached as `/api` and `/ws` |
| `mrsad-db` | `pgvector/pgvector:pg17` | Marsad's database |
| `sis-web` | built from `sis-web/Dockerfile` | the mock SIS console |
| `sis-api` | built from `sis-api/Dockerfile` | the mock SIS API; reached as `/sis-api` on the SIS hostname |
| `sis-db` | `postgres:17` | the SIS database |

**Migrations** run automatically when the API containers start (`RUN_MIGRATIONS=1`).

**Model weights** (VGGFace2 and YOLO11n) are downloaded while the `mrsad-api` image is built,
and each is checked against its SHA-256. They are never in git.

## 2. Try production on your own computer first

This runs the real production images locally, on port **8088**, with no HTTPS and no AWS. Your
development setup is not touched. Run every command from the **repo root** in Git Bash.

```bash
bash marsad/infra/make-env.sh --local          # writes marsad/infra/.env.production (git-ignored)
P="docker compose -p mrsad-prod -f marsad/infra/docker-compose.prod.yml --env-file marsad/infra/.env.production"
$P build                                       # first build: 15-40 minutes, mostly downloading torch
$P up -d
$P ps                                          # wait until every service says "healthy"
```

Then do the one-time setup:

```bash
$P exec sis-api npx prisma db seed             # demo university; note the university id it prints
$P exec mrsad-api python -m app.cli create-platform-admin --email admin@example.org   # asks for a password
grep SEED_PASSWORD marsad/infra/.env.production   # the password of every demo SIS account
```

**Open the two sites:**
- **Marsad:** <http://mrsad.localhost:8088>. Sign in as the Platform Admin, onboard the
  university with the id the seed printed and the timezone `Asia/Beirut`, then sign in as
  `director@demo-university.example`.
- **SIS console:** <http://sis.localhost:8088>.

Chrome treats `*.localhost` as a secure address, so the camera works here without HTTPS.

**Stop it:**

```bash
$P down          # stops and removes the containers; the data volumes stay
$P down -v       # ALSO deletes the production test data (only the mrsad-prod volumes)
```

`down -v` with `-p mrsad-prod` deletes only volumes whose names start with `mrsad-prod_`. Your
development volumes (`mrsad_mrsad-db-data`, `mock-sis_sis-db-data`) belong to other projects
and are never touched.

## 3. AWS account, Free Tier and a billing alarm

1. **Create an account** at <https://aws.amazon.com/free/>. It needs a card, even if you only
   use free credits.
2. **What new accounts get** (created on or after 15 July 2025):
   - **credits:** $100 at sign-up, and up to $100 more for trying services;
   - **duration:** a free plan that lasts **6 months** or until the credits are used up;
   - **instances:** the eligible EC2 types include `t3.micro`, `t3.small`, `t4g.micro`,
     `t4g.small`, `c7i-flex.large` and `m7i-flex.large`.

   Accounts created earlier follow the old 12-month Free Tier (`t2.micro`/`t3.micro` only).
   Check your own account's page, because the list changes.
3. **Before anything else, set a budget alarm:**
   1. Open **Billing and Cost Management → Budgets → Create budget**.
   2. Choose **Use a template → Zero spend budget**.
   3. Enter your email and create it.

   You get an email as soon as anything costs money. Budget data refreshes a few times a day,
   so alerts are not instant.
4. **Turn on MFA** for the root user (**Security credentials → Assign MFA**).

**Which machine to choose.** The Marsad API with its models needs about 1.1–1.5 GB of memory,
plus about 1 GB for everything else.

| Instance | Memory | Verdict |
|---|---|---|
| `t3.micro` / `t4g.micro` | 1 GB | **too small**; `t4g` is also ARM, and the images are built for x86 |
| `t3.small` | 2 GB | works only with swap (the bootstrap adds 4 GB); slow |
| **`c7i-flex.large`** | 4 GB | **recommended** |
| `m7i-flex.large` | 8 GB | comfortable; uses credits faster |

**Disk:** use a **30 GB gp3** root volume. The images take about 4 GB: `mrsad-api` is 2.85 GB,
`sis-api` about 1 GB, and each web image about 80 MB. Building them on the server needs several
GB more while it runs.

**What still costs money:**
- a public IPv4 address is billed by the hour;
- a stopped instance still pays for its disk.

Both come out of the credits, but they keep counting while the account exists (§11).

Sources: [AWS Free Tier](https://aws.amazon.com/free/),
[EC2 Free Tier usage](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html),
[the July 2025 Free Tier update](https://aws.amazon.com/about-aws/whats-new/2025/07/aws-free-tier-credits-month-free-plan/),
[budget templates](https://docs.aws.amazon.com/cost-management/latest/userguide/budget-templates.html).

## 4. IAM user, region, key pair and firewall

1. **Stop using the root user** for daily work:
   1. Go to **IAM → Users → Create user**.
   2. Give it console access and attach `AdministratorAccess`. For a student project that is
      fine; tighten it later.
   3. Sign in as that user from now on.
2. **Region.** Pick one close to your users and keep using it, because everything you create
   lives in that region. For Lebanon, `eu-central-1` (Frankfurt) or `eu-south-1` (Milan) are
   close. Not every region offers every instance type.
3. **Key pair.** This is your SSH login.
   1. Go to **EC2 → Key pairs → Create key pair**.
   2. Choose type **ED25519** and format **.pem**.
   3. The `.pem` file downloads once. Keep it **outside the repo** (for example `~/.ssh/`) and
      never commit it.
4. **Security group.** This is the firewall. Create one called `mrsad-web` with three inbound
   rules:

   | Type | Port | Source | Why |
   |---|---|---|---|
   | SSH | 22 | **My IP** | only you can log in |
   | HTTP | 80 | Anywhere | the certificate check and the redirect to HTTPS |
   | HTTPS | 443 | Anywhere | the sites |

   Never open 5432, 4000 or 8000. The databases and APIs are reachable only inside Docker.

## 5. Launch the server, connect, install Docker

1. **EC2 → Launch instance.** Use these settings:
   - **name:** `mrsad`;
   - **image:** **Ubuntu Server 24.04 LTS (x86_64)**;
   - **type:** `c7i-flex.large`, or another from the table in §3;
   - **key pair and security group:** the ones from §4;
   - **storage:** 30 GB gp3.

   Launch it.
2. **Connect** from your computer:
   ```bash
   chmod 600 ~/.ssh/mrsad.pem
   ssh -i ~/.ssh/mrsad.pem ubuntu@<the instance's public IPv4>
   ```
3. **Get the code onto the server:**
   ```bash
   git clone https://github.com/<you>/<repo>.git ~/senior_project
   ```
   If the repo is private, use a fine-grained GitHub token with read-only access as the
   password, or add a read-only **deploy key**.
4. **Install Docker and add swap** (4 GB by default):
   ```bash
   cd ~/senior_project
   sudo bash marsad/infra/aws/bootstrap-ec2.sh
   exit     # log out and back in, so you can run docker without sudo
   ```

## 6. The databases (PostgreSQL + pgvector)

- **Where they run.** Both databases run as containers on the same server, with their data in
  the volumes `mrsad-prod_mrsad-db-data` and `mrsad-prod_sis-db-data`.
- **pgvector is built in.** The Marsad database image is `pgvector/pgvector:pg17`, and the first
  migration runs `CREATE EXTENSION vector`. There is nothing to install.
- **Why not Amazon RDS?** It would add a second paid resource and network setup. RDS
  PostgreSQL does support pgvector, so moving later only means changing `DATABASE_URL`.
- **Backup** (run on the server; keep copies off the machine):
  ```bash
  P="docker compose -p mrsad-prod -f marsad/infra/docker-compose.prod.yml --env-file marsad/infra/.env.production"
  $P exec -T mrsad-db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > mrsad-$(date +%F).dump
  $P exec -T sis-db   sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > sis-$(date +%F).dump
  ```
- **Restore** with `pg_restore -c -d …` inside the same container.

## 7. Settings, secrets and model weights

1. **Pick two hostnames.** The easiest free option is <https://www.duckdns.org>:
   1. Sign in, then create two names, for example `myproject-mrsad` and `myproject-sis`.
   2. Set both to the server's public IP.

   That gives you `myproject-mrsad.duckdns.org` and `myproject-sis.duckdns.org`.
2. **Write the settings file on the server:**
   ```bash
   cd ~/senior_project
   bash marsad/infra/make-env.sh myproject-mrsad.duckdns.org myproject-sis.duckdns.org
   ```
   This writes `marsad/infra/.env.production`, readable only by you. It contains new random
   database passwords, the shared `SERVICE_KEY`, `ADMIN_JWT_SECRET`, a fresh RS256 key pair for
   the SIS and a `SEED_PASSWORD`. It prints no secret.
   - **Never commit this file.** It is git-ignored.
   - **It must not be shared** with the development `.env` files.
3. **Optional: email and WhatsApp.** Fill in the `SMTP_*` and `TWILIO_*` lines in the same file.
   Without them the platform still works: every email or WhatsApp attempt is recorded as
   *failed* with the reason, and nothing is ever reported as sent.
4. **Model weights.** There is nothing to copy. The `mrsad-api` image downloads the VGGFace2 and
   YOLO11n weights during its build and checks their SHA-256. Do **not** copy `.pth` or `.pt`
   files into the repo.

## 8. Deploy, HTTPS and the first sign-in

```bash
cd ~/senior_project
bash marsad/infra/aws/deploy.sh      # builds the images on the server, then starts everything
```

- **The first build takes a while.** It downloads torch, and building on a small instance can
  take 30–60 minutes. With CI/CD (§9) the images are built on GitHub instead.
- **Static IP (optional).** The public IP changes if you stop and start the instance. To keep
  it fixed, go to **EC2 → Elastic IPs → Allocate → Associate** with the instance, then update
  DuckDNS. While it is attached to a running instance it is billed like any public IPv4.
- **HTTPS is automatic.** Once DNS points at the server and ports 80 and 443 are open, Caddy
  requests Let's Encrypt certificates for both hostnames on first start. Check with
  `docker compose -p mrsad-prod … logs proxy`.

**First sign-in.** Same commands as in §2:

```bash
P="docker compose -p mrsad-prod -f marsad/infra/docker-compose.prod.yml --env-file marsad/infra/.env.production"
$P exec sis-api npx prisma db seed
$P exec mrsad-api python -m app.cli create-platform-admin --email you@example.org
```

Then:
1. Open `https://myproject-mrsad.duckdns.org` and sign in as the Platform Admin.
2. Onboard the university (the id the seed printed, timezone `Asia/Beirut`).
3. Sign in as `director@demo-university.example` with the `SEED_PASSWORD` from
   `.env.production`.

**Real data.** The seed creates demo people only. Before you enroll real students' faces you
need their consent. Biometric data is personal data.

## 9. CI/CD with GitHub Actions

**CI** (`.github/workflows/ci.yml`) runs on every push and pull request. Each part runs only
when its files changed:
- backend ruff, mypy, structure, `alembic check` and pytest (with a pgvector service);
- frontend lint, tests and build, for both UIs;
- the SIS API tests;
- builds of all four Docker images;
- `docker compose config` on the production file;
- a secret scan and dependency audits;
- `actionlint`.

It needs no secrets.

**Deploy** (`.github/workflows/deploy.yml`) runs only when you press **Actions → Deploy to AWS
→ Run workflow**.
1. It builds the four images on GitHub.
2. It pushes them to GitHub's container registry (GHCR), tagged with the commit.
3. It connects to the server over SSH and runs `deploy.sh`, which now **pulls** instead of
   building.

If the settings below are missing, the job prints a notice and **skips**. It never fails half
way. Set them under **Settings → Secrets and variables → Actions**:

| Kind | Name | Value |
|---|---|---|
| Secret | `EC2_HOST` | the server's public IP or hostname |
| Secret | `EC2_USER` | `ubuntu` |
| Secret | `EC2_SSH_KEY` | the full contents of your `.pem` key |
| Variable | `MRSAD_PUBLIC_URL` | `https://myproject-mrsad.duckdns.org` |
| Variable | `SIS_PUBLIC_URL` | `https://myproject-sis.duckdns.org` |

The server must already have the repo at `~/senior_project` and its `.env.production` (§5,
§7). The workflow uses the `production` environment, so you can require a manual approval
there (**Settings → Environments**).

## 10. Day-to-day: logs, restarts, updates, problems

```bash
cd ~/senior_project
P="docker compose -p mrsad-prod -f marsad/infra/docker-compose.prod.yml --env-file marsad/infra/.env.production"
$P ps                        # status and health of every container
$P logs -f mrsad-api         # follow one service's log (Ctrl+C to stop)
$P restart mrsad-api         # restart one service
git pull && bash marsad/infra/aws/deploy.sh    # update by hand (or press Deploy in GitHub)
docker system df             # disk use; `docker image prune` removes old images
free -h                      # memory and swap
```

| Problem | Likely cause and fix |
|---|---|
| The site doesn't load at all | DNS isn't pointing at the current IP (check DuckDNS), or ports 80/443 aren't open in the security group |
| Browser warns about the certificate | Caddy couldn't get one yet: read `$P logs proxy`. Let's Encrypt needs port 80 reachable and DNS correct, and it rate-limits repeated failures, so fix the cause and wait |
| `mrsad-api` stays "starting" for minutes | normal on first start: the models load (up to about 3 minutes). If it restarts in a loop, read its log; usually memory, so add swap or use a larger instance |
| The camera doesn't start | the page must be HTTPS (or `*.localhost`), and the browser must be allowed to use the camera |
| Sign-in says the university isn't onboarded | sign in as the Platform Admin and onboard it (§8) |
| `deploy.sh` says `.env.production` is missing | run `make-env.sh` on the server (§7) |
| Out of disk | `docker image prune -a` (removes unused images); grow the EBS volume if needed |

## 11. Stopping and deleting everything

**Pause** (keeps the data; the disk is still billed):
- **EC2 → Instances → Stop**. Starting it again gives a new public IP unless you use an Elastic
  IP. Update DuckDNS if the IP changes.

**Delete everything** (when the project is over):
1. **Back up** anything you want to keep (§6).
2. **EC2 → Instances → Terminate.** The root volume is deleted with it by default; check
   **Volumes** for leftovers.
3. **EC2 → Elastic IPs → Release** any address you allocated. An unattached one is still
   billed.
4. **EC2 → Snapshots / AMIs:** delete any you made.
5. **Optional:** delete the GHCR packages on GitHub, and the DuckDNS names.
6. **Check Billing → Bills** a day later: it should be $0.

Your local development setup is unaffected by all of this.
