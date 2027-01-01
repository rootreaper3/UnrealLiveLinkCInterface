# Solutions (spoilers)

All commands run inside the workstation (`make shell`).

| # | Flag | Where |
|---|------|-------|
| 01 | `FLAG{robots_txt_is_a_treasure_map}` | `curl http://www.acmelogistics.lab/robots.txt` – last comment line. Also notes `/internal/`, `/backup/`, `/old-site/`. |
| 02 | `FLAG{humans_txt_leaks_the_org_chart}` | `curl http://www.acmelogistics.lab/humans.txt` – lists every employee with email and points to `/internal/staff.csv`. |
| 03 | `FLAG{first_dot_last_at_acme}` | `curl http://www.acmelogistics.lab/internal/staff.csv` – format is `first.last@acmelogistics.lab`. Enumerate with `wget -r -np -q http://www.acmelogistics.lab/ && grep -rhoE '[a-z.]+@acmelogistics\.lab' www.acmelogistics.lab \| sort -u` (16 addresses incl. role accounts). |
| 04 | `FLAG{photo_metadata_pins_the_warehouse}` | `curl -sO http://www.acmelogistics.lab/images/warehouse-rtm.png && exiftool -n warehouse-rtm.png`. Artist = Jonas Berg, iPhone 13, GPS 51.9555 N 4.0335 E → Maasvlakte, Rotterdam. Flag is in `UserComment`. `hq.png` and `warehouse-ham.png` also carry coordinates (Rotterdam centre / Hamburg Billbrook). |
| 05 | `FLAG{dev_subdomain_exposes_api_docs}` | `dig -t AXFR acmelogistics.lab @172.28.0.53` – the lab zone deliberately allows transfers (CoreDNS `transfer` plugin). Otherwise `dnsrecon -d acmelogistics.lab -n 172.28.0.53 -t brt -D <wordlist>` finds `dev`, `staging`, `intranet`, `old`, `jenkins`, `git`, `vpn`, `wms`, `db01`, `dc01`… Then `curl http://dev.acmelogistics.lab/api/docs/` – flag in an HTML comment. `/api/health` leaks the dev DB DSN. |
| 06 | `FLAG{bak_files_never_expire}` | `curl http://www.acmelogistics.lab/backup/config.php.bak` – DB creds, `db01`, `mail` hostnames, `$debug_token` is the flag. Finding the filename: common backup names (`config.php.bak`) in a disallowed directory. |
| 07 | `FLAG{credential_pastes_are_forever}` | `curl http://pastelab.lab/` → `/p/zx91pl.txt` (“acme-ad-dump”). Affected: dana.whitfield, marcus.oyelaran, elena.castellanos, plus service account `svc_backup`. |
| 08 | `FLAG{comments_in_js_are_public}` | `curl http://intranet.acmelogistics.lab/static/app.js` – default onboarding credentials and LDAP server in comments. |
| 09 | `FLAG{spf_records_reveal_vendors}` | `dig acmelogistics.lab TXT` – SPF includes Google Workspace and Mailgun; a Google site-verification token; DMARC at `_dmarc` is `p=none`. |
| 10 | `FLAG{press_releases_leak_timelines}` | `curl http://www.acmelogistics.lab/news.html` – PR-2024-03; legacy ServiceDesk Plus 9.4 decommissioned 2024-06-30; project lead Priya Raghunathan. |

## Model answer – key intelligence

**People** (8 named staff, `team.html`, `humans.txt`, `staff.csv`):
Dana Whitfield (CEO, @dwhitfield, +31 10 555 0142), Marcus Oyelaran (VP Ops),
Priya Raghunathan (Head of Eng, Hamburg), Tomasz Zielinski (DevOps,
@tzielinski-ops, owns pipeline + Confluence QA creds page), Elena Castellanos
(IT Support, ext. 1028 – password-reset social-engineering risk), Jonas Berg
(Fleet, Gothenburg), Aiko Tanaka (Security, security.txt contact), Samuel
Adeyemi (Finance, DPO). Role accounts: info, helpdesk, press, jobs, security,
dpo, webmaster, dmarc, hostmaster.

**Infrastructure** (`172.28.0.10` hosts www/dev/staging/intranet/old;
`db01` 172.28.0.20; `dc01` 172.28.0.21; ns1 172.28.0.53; also mail, vpn, git,
jenkins/ci, wms, analytics, blog in DNS). `pastelab.lab` 172.28.0.11.

**Tech stack**: AcmeCMS 2.3.1 (meta generator / X-Powered-By), nginx 1.24,
jQuery 3.6.0, Django 4.2, PostgreSQL 15, Kubernetes/EKS, Jenkins, Terraform,
Grafana, PagerDuty, Slack (`acme-logistics.slack.com`), Matomo, Google
Workspace, Mailgun, ServiceDesk Plus 9.4 (until 2024-06-30), Atlas TMS
1.8.0-rc3, Active Directory (`acme.local`).

**Exposed secrets**: CMS DB password (config.php.bak), onboarding AD account
(app.js), dev DB DSN (`/api/health`), credential paste for 3 staff + 1 service
account.

**Top recommendations**: remove `/backup` and `/internal`; strip comments from
production JS; restrict `dev`/`staging`/`intranet` to VPN; disable zone
transfers; force password resets for pasted accounts; set DMARC to
`quarantine`/`reject`; strip EXIF on upload; reduce staff detail on public
site.
