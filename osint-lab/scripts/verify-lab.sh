#!/usr/bin/env bash
# Host-side smoke test: exercises the running targets through the workstation
# container so DNS + vhost routing are tested exactly as a student sees them.
set -euo pipefail
cd "$(dirname "$0")/.."

COMPOSE=${COMPOSE:-docker compose}
run() { $COMPOSE run --rm --no-deps -T workstation "$@"; }

pass=0; fail=0
expect() {
  local desc=$1 needle=$2; shift 2
  if out=$(run "$@" 2>/dev/null) && grep -q -- "$needle" <<<"$out"; then
    echo "  [ok]   $desc"; pass=$((pass+1))
  else
    echo "  [FAIL] $desc"; fail=$((fail+1))
  fi
}

echo "Verifying OSINT lab targets..."
expect "DNS A record for www"              "172.28.0.10"   dig +short www.acmelogistics.lab
expect "DNS zone transfer allowed"         "intranet"      dig +short -t AXFR acmelogistics.lab @172.28.0.53
expect "DNS TXT records"                   "v=spf1"        dig +short acmelogistics.lab TXT
expect "www robots.txt"                    "Disallow: /backup/" curl -fs http://www.acmelogistics.lab/robots.txt
expect "www humans.txt"                    "/internal/staff.csv" curl -fs http://www.acmelogistics.lab/humans.txt
expect "www staff.csv"                     "first.last@"   curl -fs http://www.acmelogistics.lab/internal/staff.csv
expect "www backup file"                   "debug_token"   curl -fs http://www.acmelogistics.lab/backup/config.php.bak
expect "www image has GPS EXIF"            "GPS Latitude"  sh -c 'curl -fs http://www.acmelogistics.lab/images/warehouse-rtm.png -o /tmp/w.png && exiftool /tmp/w.png'
expect "dev vhost api docs"                "Atlas API"     curl -fs http://dev.acmelogistics.lab/api/docs/
expect "dev vhost health json"             '"status": "ok"' curl -fs http://dev.acmelogistics.lab/api/health
expect "intranet js"                       "onboarding"    curl -fs http://intranet.acmelogistics.lab/static/app.js
expect "paste site dump"                   "acme"          curl -fs http://pastelab.lab/p/zx91pl.txt
expect "flag checker accepts a valid flag" "Correct"       sh -c 'HOME=/tmp python3 /challenges/check_flag.py --dry-run "$(curl -fs http://www.acmelogistics.lab/robots.txt | grep -o "FLAG{[^}]*}")"'

echo
echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
