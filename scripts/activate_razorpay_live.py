"""Interactive live activation. No keys in source, argv, output or Git."""
import getpass
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import requests
from dotenv import dotenv_values, set_key


def restart():
    subprocess.run(['systemctl','restart','localfrom'],check=True)
    subprocess.run(['systemctl','is-active','--quiet','localfrom'],check=True)


def main():
    if os.geteuid()!=0:
        raise SystemExit('Run as root on the LocalFrom server.')
    path=Path('/etc/localfrom/localfrom.env')
    current=dotenv_values(path)
    key=input('NEW Razorpay LIVE Key ID: ').strip()
    secret=getpass.getpass('Matching LIVE Key Secret (hidden): ').strip()
    hook=getpass.getpass('LIVE webhook secret from dashboard (hidden): ').strip()
    if not re.fullmatch(r'rzp_live_[A-Za-z0-9]+',key) or not secret or not hook:
        raise SystemExit('STOP: Live key and both secrets required. Configuration unchanged.')
    if str(current.get('RAZORPAY_KEY_ID','')).startswith('rzp_test_') and hook==current.get('RAZORPAY_WEBHOOK_SECRET'):
        raise SystemExit('STOP: Use a separate Live webhook secret. Configuration unchanged.')
    try:
        response=requests.get('https://api.razorpay.com/v1/orders',params={'count':1},
            auth=(key,secret),timeout=15,allow_redirects=False)
        code=response.status_code
        response.close()
    except requests.RequestException:
        raise SystemExit('Cannot verify Razorpay. Configuration unchanged.') from None
    if code!=200:
        raise SystemExit(f'Razorpay rejected access (HTTP {code}). Check matching Live keys and server IP allowlist. Configuration unchanged.')
    # Verify deployed integration exists before altering credentials or restarting.
    if not Path('/srv/localfrom/app/jobs/payment_webhooks.py').is_file():
        raise SystemExit('STOP: Deploy the payment integration first.')
    os.umask(0o077)
    fd,backup=tempfile.mkstemp(prefix='localfrom.env.before-live.',dir='/etc/localfrom')
    os.close(fd)
    shutil.copy2(path,backup)
    os.chmod(backup,0o600)
    try:
        for name,value in {'RAZORPAY_KEY_ID':key,'RAZORPAY_KEY_SECRET':secret,
                           'RAZORPAY_WEBHOOK_SECRET':hook}.items():
            set_key(str(path),name,value)
        restart()
        healthy=False
        for _ in range(10):
            try:
                with requests.get('https://www.localfrom.com/',timeout=10) as response:
                    healthy=response.status_code==200
            except requests.RequestException:
                pass
            if healthy:
                break
            time.sleep(2)
        if not healthy:
            raise RuntimeError('Site health check failed.')
    except Exception:
        shutil.copy2(backup,path)
        try:
            restart()
        except Exception:
            print('Service recovery needs inspection.')
        raise SystemExit('Live activation failed; previous environment restored. No payment created.') from None
    # The old test-deploy helper must fail closed instead of reverting Live mode.
    staged=Path('/etc/localfrom/razorpay-test.env')
    if staged.exists():
        try:
            staged.rename('/etc/localfrom/razorpay-test.env.disabled-after-live')
        except OSError:
            print('Do not run the old test deployment script; its staged test credentials remain.')
    print('RAZORPAY LIVE CONFIGURATION ACTIVE')
    print('Live key authentication and website HTTP 200 verified. No order or payment created.')
    print('Next: one controlled real payment, then verify Live webhook delivery and refund.')


if __name__=='__main__':
    main()
