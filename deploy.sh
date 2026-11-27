#!/usr/bin/env bash
# Deploy this working tree to the TEST Home Assistant (a HAOS VM on Proxmox) and restart HA Core
# there. Used by Claude via the Bash tool (Git Bash).
#
# The test HA has no SSH add-on: files go in through `qm guest exec` on the Proxmox node, which
# runs as root on the HAOS host, where /config is /mnt/data/supervisor/homeassistant.
#
# The target comes from .env (gitignored; see .env.example). The script refuses to run unless
# .env also names the production HA, and refuses when the test target matches it. Production
# installs are the owner's call; deploy.ps1 is the manual tool for that.
#
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
SRC="$REPO/custom_components/homeassistant_grenton"
if [ $# -ge 1 ]; then
  REV=$(git -C "$REPO" rev-parse --short "$1^{commit}")
  TMP=$(mktemp -d)
  trap 'rm -rf "$TMP"' EXIT
  git -C "$REPO" archive "$REV" custom_components/homeassistant_grenton | tar -x -C "$TMP"
  SRC="$TMP/custom_components/homeassistant_grenton"
  echo "==> Revision $REV"
fi
# shellcheck disable=SC1091
[ -f "$REPO/.env" ] || { echo "ERROR: no .env (copy .env.example and fill it in)" >&2; exit 1; }
set -a; . "$REPO/.env"; set +a
for v in HA_DEV_PVE HA_DEV_SSH_KEY HA_DEV_VMID HA_DEV_URL HA_PROD_HOST HA_PROD_VMID; do
  [ -n "${!v:-}" ] || { echo "ERROR: $v missing in .env" >&2; exit 1; }
done
if [ "$HA_DEV_VMID" = "$HA_PROD_VMID" ] || [[ "$HA_DEV_URL" == *"$HA_PROD_HOST"* ]]; then
  echo "ERROR: the test target in .env is the production HA; refusing" >&2; exit 1
fi
PVE="$HA_DEV_PVE"
KEY="${HA_DEV_SSH_KEY/#\~/$HOME}"
VMID="$HA_DEV_VMID"
DST="/mnt/data/supervisor/homeassistant/custom_components/grenton"
SSH="ssh -i $KEY -o StrictHostKeyChecking=no $PVE"

# guest exec prints JSON; fail if the command inside the VM failed
guest() {
  $SSH "qm guest exec $VMID $* " | python -c "import sys,json; o=json.load(sys.stdin); print(o.get('out-data','').strip()); sys.stderr.write(o.get('err-data','')); sys.exit(o.get('exitcode',1))"
}

echo "==> Copying $SRC to test HA VM $VMID:$DST"
tar -czf - --exclude=__pycache__ --exclude='*.pyc' -C "$SRC" . | base64 -w0 | \
  $SSH "qm guest exec $VMID --pass-stdin 1 -- sh -c 'base64 -d > /tmp/grenton.tgz'" > /dev/null
guest -- sh -c "'rm -rf $DST && mkdir -p $DST && tar -xzf /tmp/grenton.tgz -C $DST && rm /tmp/grenton.tgz && ls $DST | wc -l'"

echo "==> Restarting Home Assistant Core on the test HA"
guest -- ha core restart > /dev/null

echo "==> Waiting for the test HA to answer"
for i in $(seq 1 60); do
  code=$(curl -s -o /dev/null -w "%{http_code}" "${HA_DEV_URL%/}/manifest.json" || true)
  [ "$code" = "200" ] && { echo "==> Done. the test HA is up."; exit 0; }
  sleep 5
done
echo "ERROR: the test HA did not come back within 5 minutes" >&2
exit 1
