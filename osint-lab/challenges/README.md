# OSINT Lab Challenges

Target organisation: **Acme Logistics B.V.** (fictional)
In scope: `*.acmelogistics.lab`, `*.pastelab.lab`, `172.28.0.0/24`. Nothing else.

Each challenge hides a flag of the form `FLAG{...}`. Submit with
`lab-flag FLAG{...}` inside the workstation (`lab-flag --progress` shows your
score). Walkthroughs are in [SOLUTIONS.md](SOLUTIONS.md) – no peeking until
you have tried.

Work like an analyst: keep notes in `/workspace`, record **where** each piece
of information came from, and build a picture of the organisation (people,
infrastructure, technology, locations, timelines) rather than just hunting
flags.

---

## Phase 1 – Passive web reconnaissance

### 01 · Treasure map
Webmasters tell crawlers what *not* to index. Find out what Acme does not want
you to see on `www.acmelogistics.lab`.
*Skills: robots.txt, sitemaps.*

### 02 · Who built this?
Developers sometimes credit themselves and their colleagues in a plain-text
file on the web root. Find the org chart it leaks.
*Skills: humans.txt, well-known files, security.txt.*

### 03 · Email format
Determine Acme's corporate email naming convention and prove it with the
internal staff list. How many addresses can you enumerate without sending a
single email?
*Skills: pattern inference, mirroring with `wget -r`, `grep -oE`.*

### 10 · Timelines
Press releases are a gift: project names, vendors, decommission dates. Find the
reference ID of the TMS migration announcement and the date the legacy
system goes away.
*Skills: reading for intelligence value, not just flags.*

## Phase 2 – Files and metadata

### 04 · Where was this taken?
Acme publishes photos of its warehouses. One of them carries GPS coordinates
and the name of the person who took it. Extract the coordinates, convert to
decimal degrees, and identify which city the photo was taken in.
*Skills: `exiftool`, `exifread`, EXIF GPS → decimal.*

## Phase 3 – Infrastructure

### 05 · Forgotten environments
Companies rarely only have `www`. Enumerate Acme's subdomains using the lab
DNS server (`172.28.0.53`), identify the non-production instance of the
"Atlas" application and read its API documentation.
*Skills: `dig`, `dnsrecon`, `subfinder`/`amass` brute force, zone transfer
attempts, name-based virtual hosts (`curl -H "Host: ..."`).*

### 09 · DNS tells
Mail-related DNS records reveal which third parties handle a company's
email. List Acme's email vendors from SPF, and note any verification tokens.
*Skills: `dig TXT`, SPF/DMARC parsing.*

## Phase 4 – Exposed data

### 06 · Backups never expire
A disallowed directory from challenge 01 contains a leftover configuration
file. What internal hostnames and secrets does it expose? (Do **not** try to
use the credentials – document them.)
*Skills: directory discovery, `.bak` extensions, reporting.*

### 08 · View source
The intranet login page ships a JavaScript file. Read it like an attacker
would.
*Skills: client-side source review.*

### 07 · Paste sites
A public paste site (`pastelab.lab`) hosts a dump that mentions Acme. Find it
and determine which employees are affected.
*Skills: breach-data triage, correlation with the staff list from 03.*

---

## Final report (no flag)

Write `/workspace/report.md` containing:

1. Executive summary (3–5 sentences)
2. People: name, role, email, handles, location, source URL
3. Infrastructure: every hostname/IP found, what it hosts, how you found it
4. Technology stack and third-party vendors
5. Exposed secrets / sensitive data (redact passwords, state where they are)
6. Recommendations ranked by risk

Compare with `SOLUTIONS.md` when done.

## Going further (needs internet + authorisation)

The workstation also ships `theHarvester`, `sherlock`, `maigret`, `holehe`,
`shodan`, `censys`, `waybackpy`, `recon-ng` and SpiderFoot (`make up-full`).
These query real services. Use them **only** against targets you own or are
explicitly authorised to assess, and be aware that some techniques (account
enumeration via `holehe`) can trigger notifications to the person being
researched.
