# OSINT Lab

A self-contained, Docker-based environment for practising open-source
intelligence (OSINT) techniques against a **fictional** company, *Acme
Logistics B.V.*, that you host yourself. Nothing in the default exercises
touches the real internet, so you can learn the methodology – web
reconnaissance, DNS enumeration, metadata analysis, breach-data triage,
reporting – without ever researching a real person or organisation.

```
┌─────────────────────────── docker network 172.28.0.0/24 ───────────────────────────┐
│                                                                                    │
│  workstation (.100)        target-dns (.53)         target-web (.10)               │
│  theHarvester, amass,      CoreDNS, authoritative   nginx vhosts:                  │
│  subfinder, dnsrecon,  ──► for acmelogistics.lab ──► www / dev / staging /          │
│  sherlock, maigret,        and pastelab.lab         intranet / old                 │
│  holehe, exiftool,         (AXFR allowed!)                                         │
│  recon-ng, photon, …                                target-paste (.11)             │
│                                                     "pastelab" with a leaked dump  │
│  spiderfoot (.101) :5001   cyberchef :8000          [profile: full]                │
└────────────────────────────────────────────────────────────────────────────────────┘
```

## Quick start

```bash
cd osint-lab
make build        # builds target + workstation images (first run: several minutes)
make up           # starts DNS, web and paste targets
make verify       # smoke-tests DNS, vhosts, files and the flag checker
make shell        # drops you into the analyst workstation
```

Inside the workstation:

```bash
lab-help                         # tool cheat-sheet
lab-check                        # confirm the targets are reachable
cat /challenges/README.md        # the ten challenges
dig acmelogistics.lab ANY        # ... start hunting
lab-flag FLAG{...}               # submit a flag; lab-flag --progress for score
```

Optional extras:

```bash
make up-full      # also SpiderFoot (http://localhost:5001) and CyberChef (http://localhost:8000)
make up-airgap    # no container can reach the internet (classroom / strict mode)
make down         # stop everything;  make clean  also wipes volumes and progress
```

## What's inside

| Path | Purpose |
|------|---------|
| `docker-compose.yml` | Lab topology (static IPs, DNS, vhost aliases, profiles) |
| `docker-compose.airgap.yml` | Override that makes the lab network `internal` |
| `workstation/` | Analyst image: Debian + Python with the tools listed above, plus `lab-*` helpers |
| `target/generate.py` | Stdlib-only generator for the whole fictional target (HTML, DNS zone, EXIF'd images, flags) |
| `target/nginx.conf` | Name-based vhost routing for `www`, `dev`, `staging`, `intranet`, `old`, `pastelab.lab` |
| `target/dns/` | CoreDNS `Corefile` and zone files (generated, committed because compose mounts them) |
| `challenges/README.md` | Ten challenges in four phases + a final report exercise |
| `challenges/SOLUTIONS.md` | Walkthrough and model intelligence summary (spoilers) |
| `challenges/check_flag.py` | Flag checker; only SHA-256 hashes are mounted into the workstation |
| `scripts/verify-lab.sh` | Host-side end-to-end smoke test |
| `workspace/` | Persisted on the host; keep notes, downloads and `report.md` here |

## The target

The generated organisation has eight named employees with consistent email
addresses, handles and offices; a public site with `robots.txt`, `humans.txt`,
`security.txt`, a sitemap, press releases, careers pages that leak the tech
stack, and warehouse photos with GPS EXIF; a `dev`/`staging` Atlas API with
Swagger-style docs and a chatty health endpoint; an intranet login whose
JavaScript contains developer comments; a forgotten `/backup/config.php.bak`;
a DNS zone with SPF/DMARC/verification TXT records and permitted zone
transfers; and a "paste site" with a credential dump. All data – names,
passwords, phone numbers, coordinates of the *buildings*, company registration
number – is invented.

To change or extend the scenario edit `target/generate.py` and run
`make flags && make build`.

## Rules of engagement

* The lab scope is `*.acmelogistics.lab`, `*.pastelab.lab` and `172.28.0.0/24`.
* The workstation also ships internet-facing tools (`theHarvester`,
  `sherlock`, `maigret`, `holehe`, `shodan`, `censys`, SpiderFoot). Those
  query real third-party services. **Only use them against assets you own or
  have written authorisation to assess**, respect each service's terms, and
  remember that some techniques (e.g. account-existence checks) can notify
  the subject.
* Use `make up-airgap` if you want a hard guarantee that nothing leaves the
  lab network.
* API keys go in `.env` (see `.env.example`); it is git-ignored.

## Requirements

Docker Engine 24+ with the Compose plugin, ~2 GB disk for images, and
outbound internet during `make build` (packages, GitHub releases, SpiderFoot
source). The target generator itself needs only Python 3.9+ standard library.
