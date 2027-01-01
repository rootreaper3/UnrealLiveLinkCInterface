#!/usr/bin/env python3
"""Generate the self-hosted OSINT practice target (Acme Logistics).

Everything produced here is fictional. The script only uses the Python
standard library so it can run anywhere, including inside the slim build
container for the target-web image.

Usage:
    python3 generate.py [output_dir]      # default: ./site
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
import zlib
from datetime import date
from pathlib import Path

DOMAIN = "acmelogistics.lab"

# ---------------------------------------------------------------------------
# Flags. check_flag.py only ships hashes; SOLUTIONS.md has the walkthrough.
# ---------------------------------------------------------------------------
FLAGS = {
    "01-robots": "FLAG{robots_txt_is_a_treasure_map}",
    "02-staff-directory": "FLAG{humans_txt_leaks_the_org_chart}",
    "03-email-format": "FLAG{first_dot_last_at_acme}",
    "04-exif-gps": "FLAG{photo_metadata_pins_the_warehouse}",
    "05-subdomain-dev": "FLAG{dev_subdomain_exposes_api_docs}",
    "06-backup-config": "FLAG{bak_files_never_expire}",
    "07-paste-leak": "FLAG{credential_pastes_are_forever}",
    "08-intranet-js": "FLAG{comments_in_js_are_public}",
    "09-dns-txt": "FLAG{spf_records_reveal_vendors}",
    "10-press-release": "FLAG{press_releases_leak_timelines}",
}

EMPLOYEES = [
    # name, title, handle, city
    ("Dana Whitfield", "Chief Executive Officer", "dwhitfield", "Rotterdam"),
    ("Marcus Oyelaran", "VP of Operations", "m.oyelaran", "Rotterdam"),
    ("Priya Raghunathan", "Head of Engineering", "praghu", "Hamburg"),
    ("Tomasz Zielinski", "Senior DevOps Engineer", "tzielinski-ops", "Hamburg"),
    ("Elena Castellanos", "IT Support Lead", "elena.c", "Rotterdam"),
    ("Jonas Berg", "Fleet Manager", "jberg_fleet", "Gothenburg"),
    ("Aiko Tanaka", "Security Analyst", "aiko.sec", "Hamburg"),
    ("Samuel Adeyemi", "Finance Controller", "sadeyemi", "Rotterdam"),
]


def email_for(name: str) -> str:
    first, last = name.lower().split()
    return f"{first}.{last}@{DOMAIN}"


# ---------------------------------------------------------------------------
# Minimal PNG writer with an eXIf chunk (readable by exiftool / exifread)
# ---------------------------------------------------------------------------
def _chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def _rational(num: int, den: int = 1) -> bytes:
    return struct.pack("<II", num, den)


def _deg_to_dms(value: float) -> bytes:
    value = abs(value)
    d = int(value)
    m = int((value - d) * 60)
    s = round(((value - d) * 60 - m) * 60 * 10000)
    return _rational(d) + _rational(m) + _rational(s, 10000)


def build_exif(lat: float, lon: float, artist: str, make: str, model: str,
               datetime_str: str, comment: str) -> bytes:
    """Build a little-endian TIFF/EXIF blob with IFD0, ExifIFD and GPS IFD."""
    TYPE_ASCII, TYPE_SHORT, TYPE_LONG, TYPE_RATIONAL, TYPE_UNDEFINED = 2, 3, 4, 5, 7

    def encode_ifd(entries, offset_base, next_ifd=0):
        # entries: list of (tag, type, count, raw_bytes)
        n = len(entries)
        ifd_size = 2 + n * 12 + 4
        data_blob = b""
        out = struct.pack("<H", n)
        for tag, typ, count, raw in sorted(entries, key=lambda e: e[0]):
            if len(raw) <= 4:
                out += struct.pack("<HHI", tag, typ, count) + raw.ljust(4, b"\0")
            else:
                ptr = offset_base + ifd_size + len(data_blob)
                out += struct.pack("<HHII", tag, typ, count, ptr)
                data_blob += raw + (b"\0" if len(raw) % 2 else b"")
        out += struct.pack("<I", next_ifd)
        return out + data_blob

    def ascii(s: str) -> bytes:
        return s.encode("ascii") + b"\0"

    gps_entries = [
        (0x0000, 1, 4, bytes([2, 3, 0, 0])),  # GPSVersionID
        (0x0001, TYPE_ASCII, 2, ascii("N" if lat >= 0 else "S")),
        (0x0002, TYPE_RATIONAL, 3, _deg_to_dms(lat)),
        (0x0003, TYPE_ASCII, 2, ascii("E" if lon >= 0 else "W")),
        (0x0004, TYPE_RATIONAL, 3, _deg_to_dms(lon)),
    ]
    exif_entries = [
        (0x9003, TYPE_ASCII, len(datetime_str) + 1, ascii(datetime_str)),  # DateTimeOriginal
        (0x9286, TYPE_UNDEFINED, 8 + len(comment),
         b"ASCII\0\0\0" + comment.encode("ascii")),  # UserComment
    ]

    # Layout: header(8) | IFD0 | ExifIFD | GPSIFD
    ifd0_count = 5
    ifd0_size_fixed = 2 + ifd0_count * 12 + 4
    ifd0_data_padded = b"".join(
        s + (b"\0" if len(s) % 2 else b"") for s in (ascii(make), ascii(model), ascii(artist))
    )
    exif_ifd_offset = 8 + ifd0_size_fixed + len(ifd0_data_padded)
    exif_blob = encode_ifd(exif_entries, exif_ifd_offset)
    gps_ifd_offset = exif_ifd_offset + len(exif_blob)
    gps_blob = encode_ifd(gps_entries, gps_ifd_offset)

    ifd0_entries = [
        (0x010F, TYPE_ASCII, len(make) + 1, ascii(make)),
        (0x0110, TYPE_ASCII, len(model) + 1, ascii(model)),
        (0x013B, TYPE_ASCII, len(artist) + 1, ascii(artist)),
        (0x8769, TYPE_LONG, 1, struct.pack("<I", exif_ifd_offset)),
        (0x8825, TYPE_LONG, 1, struct.pack("<I", gps_ifd_offset)),
    ]
    ifd0_blob = encode_ifd(ifd0_entries, 8)
    assert len(ifd0_blob) == ifd0_size_fixed + len(ifd0_data_padded), "IFD0 layout mismatch"

    header = b"II*\0" + struct.pack("<I", 8)
    return header + ifd0_blob + exif_blob + gps_blob


def write_png(path: Path, width: int, height: int, rgb: tuple[int, int, int],
              exif: bytes | None = None, text: dict[str, str] | None = None) -> None:
    raw = b"".join(b"\0" + bytes(rgb) * width for _ in range(height))
    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    if exif:
        png += _chunk(b"eXIf", exif)
    for key, value in (text or {}).items():
        png += _chunk(b"tEXt", key.encode("latin-1") + b"\0" + value.encode("latin-1"))
    png += _chunk(b"IDAT", zlib.compress(raw, 9))
    png += _chunk(b"IEND", b"")
    path.write_bytes(png)


# ---------------------------------------------------------------------------
# HTML helpers
# ---------------------------------------------------------------------------
def page(title: str, body: str, host: str = f"www.{DOMAIN}") -> str:
    nav = " | ".join(
        f'<a href="/{p}">{p.strip("/").capitalize() or "Home"}</a>'
        for p in ("", "about.html", "team.html", "careers.html", "news.html", "contact.html")
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title} - Acme Logistics</title>
<meta name="generator" content="AcmeCMS 2.3.1">
<meta name="author" content="Acme Logistics Web Team">
<link rel="stylesheet" href="/static/style.css">
</head>
<body>
<header><h1>Acme Logistics</h1><nav>{nav}</nav></header>
<main>
{body}
</main>
<footer>
<p>&copy; 2024 Acme Logistics B.V. &middot; Havenstraat 42, 3011 Rotterdam &middot; KvK 68123456</p>
<p><a href="/privacy.html">Privacy</a> &middot; <a href="/.well-known/security.txt">Security</a> &middot; <a href="/sitemap.xml">Sitemap</a></p>
<!-- deployed from {host} via jenkins.{DOMAIN} build #418 -->
</footer>
</body>
</html>
"""


def w(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


# ---------------------------------------------------------------------------
# Site builders
# ---------------------------------------------------------------------------
def build_www(root: Path) -> None:
    w(root / "static/style.css",
      "body{font-family:sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#222}"
      "header{border-bottom:2px solid #0a4;margin-bottom:1rem}nav a{margin-right:.75rem}"
      "footer{margin-top:3rem;font-size:.85rem;color:#666}table{border-collapse:collapse}"
      "td,th{border:1px solid #ccc;padding:.3rem .6rem}")

    w(root / "index.html", page("Home", """
<h2>Moving freight across Northern Europe since 2009</h2>
<p>Acme Logistics operates 140 trucks and three bonded warehouses serving the
Rotterdam, Hamburg and Gothenburg corridors.</p>
<p><a href="/news.html">Latest news</a> &middot; <a href="/careers.html">We're hiring!</a></p>
<img src="/images/hq.png" alt="Acme HQ" width="320" height="200">
"""))

    w(root / "about.html", page("About", """
<h2>About us</h2>
<p>Founded in Rotterdam in 2009 by Dana Whitfield, Acme Logistics grew from a
single van to a regional 3PL provider. Our engineering office opened in Hamburg
in 2019 and our Nordic hub in Gothenburg in 2022.</p>
<h3>Warehouses</h3>
<ul>
<li>Rotterdam Maasvlakte (bonded) &ndash; <a href="/images/warehouse-rtm.png">photo</a></li>
<li>Hamburg Billbrook &ndash; <a href="/images/warehouse-ham.png">photo</a></li>
<li>Gothenburg Hisingen</li>
</ul>
"""))

    rows = "\n".join(
        f"<tr><td>{n}</td><td>{t}</td><td>{c}</td>"
        f'<td><a href="/team/{email_for(n).split("@")[0]}.html">profile</a></td></tr>'
        for n, t, _, c in EMPLOYEES
    )
    w(root / "team.html", page("Team", f"""
<h2>Leadership &amp; key staff</h2>
<table><tr><th>Name</th><th>Title</th><th>Office</th><th></th></tr>
{rows}
</table>
<p>Press enquiries: <a href="mailto:press@{DOMAIN}">press@{DOMAIN}</a></p>
"""))

    for name, title, handle, city in EMPLOYEES:
        slug = email_for(name).split("@")[0]
        extra = ""
        if handle == "tzielinski-ops":
            extra = (f"<p>Tomasz maintains our deployment pipeline and speaks at "
                     f"local DevOps meetups. Blog: https://blog.{DOMAIN}/~tomasz</p>")
        if handle == "dwhitfield":
            extra = f"<p>Direct line: +31 10 555 0142. <a href=\"mailto:{email_for(name)}\">Email</a></p>"
        w(root / f"team/{slug}.html", page(name, f"""
<h2>{name}</h2>
<p><strong>{title}</strong> &middot; {city} office</p>
<p>Social: @{handle}</p>
<img src="/images/staff/{slug}.png" alt="{name}" width="120" height="120">
{extra}
"""))

    w(root / "careers.html", page("Careers", f"""
<h2>Open positions</h2>
<h3>Senior Backend Engineer (Hamburg)</h3>
<p>You will work on our Django 4.2 / PostgreSQL 15 tracking platform deployed on
Kubernetes (EKS). Experience with Jenkins, Terraform and Grafana is a plus. Our
on-call rotation uses PagerDuty and we chat on Slack (acme-logistics.slack.com).</p>
<h3>Warehouse Associate (Rotterdam)</h3>
<p>Forklift certification required. Shifts coordinated via the WMS portal at
wms.{DOMAIN}.</p>
<p>Apply: <a href="mailto:jobs@{DOMAIN}">jobs@{DOMAIN}</a></p>
"""))

    w(root / "news.html", page("News", f"""
<h2>Press releases</h2>
<article>
<h3>2024-03-18 &ndash; Acme Logistics completes migration to new TMS</h3>
<p>Following a nine-month project led by Priya Raghunathan, all dispatch
operations now run on the in-house "Atlas" transport management system. The
legacy system (ServiceDesk Plus 9.4) will be decommissioned on 2024-06-30.</p>
<p class="meta">Reference: PR-2024-03 &middot; {FLAGS['10-press-release']}</p>
</article>
<article>
<h3>2023-11-02 &ndash; Gothenburg hub reaches 10,000 pallets</h3>
<p>Fleet Manager Jonas Berg credits the team for a record quarter.</p>
</article>
"""))

    w(root / "contact.html", page("Contact", f"""
<h2>Contact</h2>
<p>Acme Logistics B.V.<br>Havenstraat 42<br>3011 Rotterdam, Netherlands</p>
<p>General: info@{DOMAIN} &middot; Support: helpdesk@{DOMAIN}<br>
Phone: +31 10 555 0100</p>
<p>Staff: use the <a href="http://intranet.{DOMAIN}/">intranet</a>.</p>
"""))

    w(root / "privacy.html", page("Privacy", "<h2>Privacy policy</h2><p>We use Matomo analytics hosted at "
                                  f"analytics.{DOMAIN}. Data protection officer: "
                                  f"Samuel Adeyemi (dpo@{DOMAIN}).</p>"))

    w(root / "robots.txt", f"""User-agent: *
Disallow: /internal/
Disallow: /backup/
Disallow: /old-site/
Allow: /

Sitemap: http://www.{DOMAIN}/sitemap.xml
# {FLAGS['01-robots']}
""")

    urls = ["", "about.html", "team.html", "careers.html", "news.html", "contact.html",
            "privacy.html"] + [f"team/{email_for(n).split('@')[0]}.html" for n, *_ in EMPLOYEES]
    w(root / "sitemap.xml",
      '<?xml version="1.0" encoding="UTF-8"?>\n'
      '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
      + "".join(f"  <url><loc>http://www.{DOMAIN}/{u}</loc></url>\n" for u in urls)
      + "</urlset>\n")

    w(root / "humans.txt", f"""/* TEAM */
{chr(10).join(f"{t}: {n} ({email_for(n)})" for n, t, _, _ in EMPLOYEES)}

/* SITE */
Last update: 2024-04-02
Standards: HTML5, CSS3
Components: AcmeCMS 2.3.1, jQuery 3.6.0
Software: Jenkins, nginx 1.24
Internal staff directory: /internal/staff.csv
# {FLAGS['02-staff-directory']}
""")

    w(root / ".well-known/security.txt", f"""Contact: mailto:security@{DOMAIN}
Contact: mailto:aiko.tanaka@{DOMAIN}
Expires: 2025-12-31T23:59:00.000Z
Preferred-Languages: en, nl, de
Policy: http://www.{DOMAIN}/security-policy.html
""")

    staff_csv = "name,title,email,extension,office,manager\n" + "\n".join(
        f"{n},{t},{email_for(n)},{1000 + i * 7},{c},{EMPLOYEES[0][0] if i else ''}"
        for i, (n, t, _, c) in enumerate(EMPLOYEES)
    )
    w(root / "internal/staff.csv", staff_csv + f"\n# email format: first.last@{DOMAIN} -- {FLAGS['03-email-format']}\n")
    w(root / "internal/index.html", page("Internal", "<h2>Internal</h2><p>Nothing to see here.</p>"))

    w(root / "backup/config.php.bak", f"""<?php
// Legacy AcmeCMS configuration - DO NOT DEPLOY
$db_host = "db01.{DOMAIN}";
$db_name = "acmecms";
$db_user = "cms_rw";
$db_pass = "W1nter2019!";   // rotated? ask Elena
$smtp_relay = "mail.{DOMAIN}";
$debug_token = "{FLAGS['06-backup-config']}";
""")
    w(root / "backup/index.html", "<h1>403</h1>")

    w(root / "old-site/index.html", page("Old site", f"""
<h2>Acme Logistics (archived 2019)</h2>
<p>Our old homepage. Contact webmaster@{DOMAIN}. Hosted on
old.{DOMAIN}.</p>
"""))

    # Images with metadata
    img = root / "images"
    img.mkdir(parents=True, exist_ok=True)
    (img / "staff").mkdir(exist_ok=True)
    write_png(img / "hq.png", 32, 20, (10, 100, 60),
              exif=build_exif(51.9225, 4.47917, "Acme Logistics Web Team", "Canon",
                              "Canon EOS R6", "2024:02:11 10:32:07", "Head office, Rotterdam"),
              text={"Software": "AcmeCMS 2.3.1"})
    write_png(img / "warehouse-rtm.png", 32, 20, (90, 90, 110),
              exif=build_exif(51.9555, 4.0335, "Jonas Berg", "Apple", "iPhone 13",
                              "2023:09:14 14:05:51", FLAGS["04-exif-gps"]),
              text={"Comment": "Maasvlakte bonded warehouse, bay 7"})
    write_png(img / "warehouse-ham.png", 32, 20, (110, 90, 90),
              exif=build_exif(53.5285, 10.0937, "Tomasz Zielinski", "Google", "Pixel 7",
                              "2023:10:02 09:12:40", "Billbrook site"),
              text={"Comment": "Hamburg Billbrook"})
    for name, _, handle, _ in EMPLOYEES:
        slug = email_for(name).split("@")[0]
        write_png(img / "staff" / f"{slug}.png", 12, 12, (60, 60, 60),
                  text={"Author": name, "Description": f"Profile photo @{handle}"})


def build_dev(root: Path) -> None:
    w(root / "index.html", page("Dev", f"""
<h2>Atlas TMS &ndash; development instance</h2>
<p>Swagger UI: <a href="/api/docs">/api/docs</a> &middot; Health: <a href="/api/health">/api/health</a></p>
<p>Build: atlas-api 1.8.0-rc3 (git 7f3e2a1) &middot; Deployed by jenkins@ci.{DOMAIN}</p>
""", host=f"dev.{DOMAIN}"))
    w(root / "api/health", json.dumps({"status": "ok", "version": "1.8.0-rc3",
                                       "db": f"postgres://atlas@db01.{DOMAIN}:5432/atlas_dev",
                                       "env": "development"}, indent=2))
    w(root / "api/docs/index.html", f"""<!DOCTYPE html><html><head><title>Atlas API</title></head><body>
<h1>Atlas API v1</h1>
<pre>
GET  /api/v1/shipments            list shipments (auth: Bearer)
GET  /api/v1/shipments/{{id}}       shipment detail
POST /api/v1/drivers/login        driver app login
GET  /api/v1/admin/export         CSV export (admin role)
</pre>
<p>Staging credentials for QA: see Confluence page ATLAS-QA-ENV (owner: tzielinski-ops).</p>
<!-- {FLAGS['05-subdomain-dev']} -->
</body></html>""")


def build_intranet(root: Path) -> None:
    w(root / "index.html", f"""<!DOCTYPE html><html><head><title>Acme Intranet</title>
<script src="/static/app.js"></script></head><body>
<h1>Acme Logistics Intranet</h1>
<form method="post" action="/login"><input name="user" placeholder="AD username">
<input name="pass" type="password"><button>Sign in</button></form>
<p>Forgot your password? Call IT Support (ext. 1028, Elena Castellanos).</p>
</body></html>""")
    w(root / "static/app.js", f"""// Acme intranet front-end
// TODO(tzielinski): remove before go-live
// Default onboarding account: acme\\onboarding / Welcome2024!
// LDAP: ldap://dc01.{DOMAIN}:389  base=DC=acme,DC=local
// {FLAGS['08-intranet-js']}
document.addEventListener('DOMContentLoaded', function () {{
  console.log('intranet v0.9.2');
}});
""")


def build_paste(root: Path) -> None:
    pastes = {
        "a8f3kq": ("shopping list", "milk\neggs\nbread\n"),
        "zx91pl": ("acme-ad-dump", f"""# dumped from acme dc01 - lol weak passwords
dana.whitfield:Summer2023!
marcus.oyelaran:Acme2023
elena.castellanos:Welcome1!
svc_backup:B@ckup2019
# {FLAGS['07-paste-leak']}
"""),
        "m2v8tt": ("nginx snippet", "server {\n  listen 80;\n}\n"),
    }
    links = "".join(f'<li><a href="/p/{k}.txt">{k}</a> &ndash; {t}</li>' for k, (t, _) in pastes.items())
    w(root / "index.html", f"""<!DOCTYPE html><html><head><title>pastelab</title></head><body>
<h1>pastelab &ndash; recent public pastes</h1>
<ul>{links}</ul>
<form><input name="q" placeholder="search pastes"></form>
</body></html>""")
    for key, (_, body) in pastes.items():
        w(root / "p" / f"{key}.txt", body)


def build_dns(root: Path) -> None:
    web_ip = "172.28.0.10"
    paste_ip = "172.28.0.11"
    zone = f"""$ORIGIN {DOMAIN}.
$TTL 300
@       IN SOA  ns1.{DOMAIN}. hostmaster.{DOMAIN}. (2024040201 3600 600 86400 300)
@       IN NS   ns1.{DOMAIN}.
ns1     IN A    172.28.0.53
@       IN A    {web_ip}
@       IN MX   10 mail.{DOMAIN}.
@       IN TXT  "v=spf1 include:_spf.google.com include:mailgun.org ip4:{web_ip} -all"
@       IN TXT  "google-site-verification=acme-lab-9f8e7d6c"
@       IN TXT  "{FLAGS['09-dns-txt']}"
_dmarc  IN TXT  "v=DMARC1; p=none; rua=mailto:dmarc@{DOMAIN}"
www     IN A    {web_ip}
dev     IN A    {web_ip}
staging IN A    {web_ip}
intranet IN A   {web_ip}
old     IN A    {web_ip}
mail    IN A    {web_ip}
vpn     IN A    {web_ip}
git     IN A    {web_ip}
jenkins IN A    {web_ip}
ci      IN CNAME jenkins.{DOMAIN}.
wms     IN A    {web_ip}
analytics IN A  {web_ip}
blog    IN A    {web_ip}
db01    IN A    172.28.0.20
dc01    IN A    172.28.0.21
"""
    w(root / f"db.{DOMAIN}", zone)
    w(root / "db.pastelab.lab", f"""$ORIGIN pastelab.lab.
$TTL 300
@       IN SOA  ns1.{DOMAIN}. hostmaster.{DOMAIN}. (2024040201 3600 600 86400 300)
@       IN NS   ns1.{DOMAIN}.
@       IN A    {paste_ip}
www     IN A    {paste_ip}
""")
    # "transfer { to * }" deliberately allows zone transfers (challenge 05).
    w(root / "Corefile", f"""{DOMAIN}:53 {{
    file /zones/db.{DOMAIN}
    transfer {{
        to *
    }}
    log
}}
pastelab.lab:53 {{
    file /zones/db.pastelab.lab
    log
}}
.:53 {{
    forward . 1.1.1.1 8.8.8.8
    cache 60
    log
}}
""")


def write_flag_hashes(path: Path) -> None:
    hashes = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in FLAGS.items()}
    w(path, json.dumps(hashes, indent=2, sort_keys=True) + "\n")


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "site")
    out.mkdir(parents=True, exist_ok=True)
    build_www(out / "www")
    build_dev(out / "dev")
    build_intranet(out / "intranet")
    build_paste(out / "paste")
    build_dns(Path(__file__).parent / "dns")
    write_flag_hashes(Path(__file__).parent.parent / "challenges" / "flags.sha256.json")
    print(f"[+] generated target content in {out} ({date.today()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
