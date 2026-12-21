#!/usr/bin/env bash
# Code/static-only update: preserve the production environment and require no pending migrations.
set -e
cd /srv/localfrom/app
target=${1:?Pass the pinned deployment commit}
if [ -n "$(git status --porcelain)" ]; then
  echo "STOP: Uncommitted changes found."
  exit 1
fi
git cat-file -e "$target^{commit}"
previous=$(git rev-parse HEAD)
systemctl start localfrom-backup.service
test "$(systemctl show localfrom-backup.service -p Result --value)" = success
test "$(systemctl show localfrom-backup.service -p ExecMainStatus --value)" = 0
echo "BACKUP SUCCESSFUL"

run_manage() {
  /srv/localfrom/venv/bin/python - "$@" <<'PY'
import os, subprocess, sys
from dotenv import dotenv_values
environment=os.environ.copy()
environment.update({k:v for k,v in dotenv_values('/etc/localfrom/localfrom.env').items() if v is not None})
environment['PYTHONDONTWRITEBYTECODE']='1'
environment['DJANGO_SETTINGS_MODULE']='jobportal.settings'
subprocess.run(['/srv/localfrom/venv/bin/python','manage.py',*sys.argv[1:]],
    cwd='/srv/localfrom/app',env=environment,user='localfrom',group='www-data',
    extra_groups=[],umask=0o027,check=True)
PY
}

recover() {
  result=$?
  trap - EXIT
  if [ "$result" -ne 0 ]; then
    echo "UPDATE FAILED: restoring previous code. Production environment was not modified."
    if git checkout --detach "$previous"; then
      run_manage collectstatic --noinput || echo "Static recovery needs inspection."
    fi
    systemctl restart localfrom || echo "Service recovery needs inspection."
  fi
  exit "$result"
}
trap recover EXIT
systemctl stop localfrom
git checkout --detach "$target"
run_manage check --deploy --fail-level ERROR
run_manage migrate --check
run_manage collectstatic --noinput
run_manage check
systemctl restart localfrom
for domain in localfrom.com www.localfrom.com; do
  curl --fail --silent --show-error --location \
    --retry 10 --retry-all-errors --retry-delay 2 \
    --connect-timeout 5 --max-time 20 --output /dev/null \
    --write-out "$domain HTTP: %{http_code}\n" "https://$domain/"
done
systemctl is-active --quiet localfrom
trap - EXIT
echo "LOCALFROM UPDATE COMPLETE - production payment configuration preserved"
