#!/usr/bin/env bash
# Run on the server with a reviewed, pinned commit argument.
set -e
cd /srv/localfrom/app
target=${1:?Pass the pinned deployment commit}
if [ -n "$(git status --porcelain)" ]; then
  echo "STOP: Uncommitted changes found."
  exit 1
fi
git cat-file -e "$target^{commit}"
test -s /etc/localfrom/razorpay-test.env
previous=$(git rev-parse HEAD)
systemctl start localfrom-backup.service
test "$(systemctl show localfrom-backup.service -p Result --value)" = success
test "$(systemctl show localfrom-backup.service -p ExecMainStatus --value)" = 0
echo "BACKUP SUCCESSFUL"
env_backup=$(mktemp /etc/localfrom/localfrom.env.before-razorpay.XXXXXX)
cp -p /etc/localfrom/localfrom.env "$env_backup"
chmod 600 "$env_backup"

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
    echo "UPDATE FAILED: restoring previous code and environment. Additive database migrations are retained."
    cp -p "$env_backup" /etc/localfrom/localfrom.env
    if git checkout --detach "$previous"; then
      run_manage collectstatic --noinput || echo "Static recovery needs inspection."
    fi
    systemctl restart localfrom || echo "Service recovery needs inspection."
  fi
  exit "$result"
}
trap recover EXIT
/srv/localfrom/venv/bin/python -m pip install 'razorpay==2.0.2'
systemctl stop localfrom
git checkout --detach "$target"
/srv/localfrom/venv/bin/python - <<'PY'
from dotenv import dotenv_values,set_key
staged=dotenv_values('/etc/localfrom/razorpay-test.env')
required=('RAZORPAY_KEY_ID','RAZORPAY_KEY_SECRET','RAZORPAY_WEBHOOK_SECRET')
if not all(staged.get(k) for k in required) or not staged['RAZORPAY_KEY_ID'].startswith('rzp_test_'):
    raise SystemExit('STOP: Missing or non-test Razorpay credentials.')
for key in required:
    set_key('/etc/localfrom/localfrom.env',key,staged[key])
set_key('/etc/localfrom/localfrom.env','SHOP_MEMBERSHIP_ENFORCED','true')
print('Test payment configuration installed; secrets hidden.')
PY
run_manage check --deploy --fail-level ERROR
run_manage shell -c "from django.db import connection; from django.db.migrations.executor import MigrationExecutor; e=MigrationExecutor(connection); pending={(m.app_label,m.name) for m,b in e.migration_plan(e.loader.graph.leaf_nodes())}; print('Pending migrations:',pending); allowed={('jobs','0090_promotion_payments'),('jobs','0091_shop_membership'),('jobs','0092_ad_checkout_plan')}; assert pending <= allowed, 'STOP: Additional migrations need review.'"
run_manage migrate jobs 0092_ad_checkout_plan --noinput
run_manage migrate --check
run_manage collectstatic --noinput
run_manage check
run_manage shell -c "from jobs.models import CompanyProfile; print('Existing shops with free access:',CompanyProfile.objects.filter(membership_required=False).count())"
systemctl restart localfrom
for domain in localfrom.com www.localfrom.com; do
  curl --fail --silent --show-error --location \
    --retry 10 --retry-all-errors --retry-delay 2 \
    --connect-timeout 5 --max-time 20 --output /dev/null \
    --write-out "$domain HTTP: %{http_code}\n" "https://$domain/"
done
systemctl is-active --quiet localfrom
webhook_status=$(curl --silent --show-error --connect-timeout 5 --max-time 20 \
  --output /dev/null --write-out '%{http_code}' https://www.localfrom.com/api/razorpay/webhook/)
test "$webhook_status" = 405
echo "Webhook route reachable (GET 405 expected; Razorpay sends signed POST)."
trap - EXIT
echo "LOCALFROM TEST PAYMENT UPDATE COMPLETE"
