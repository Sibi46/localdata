"""Stage server-only TEST credentials interactively; never print secret values."""
import getpass
import os
from pathlib import Path
import re
import requests
from dotenv import set_key


def main():
    if os.geteuid() != 0:
        raise SystemExit('Run as root on the LocalFrom server.')
    key=input('Razorpay TEST Key ID: ').strip()
    secret=getpass.getpass('Razorpay TEST Key Secret (hidden): ').strip()
    webhook=getpass.getpass('Webhook Secret - same as Razorpay dashboard (hidden): ').strip()
    if not re.fullmatch(r'rzp_test_[A-Za-z0-9]+',key) or not secret or not webhook:
        raise SystemExit('STOP: Enter a test key and both secrets. Nothing changed.')
    try:
        response=requests.get('https://api.razorpay.com/v1/orders',params={'count':1},
                              auth=(key,secret),timeout=15,allow_redirects=False)
        accepted=response.status_code==200
        response.close()
    except requests.RequestException:
        raise SystemExit('Unable to check Razorpay. Nothing changed.') from None
    if not accepted:
        raise SystemExit('Razorpay rejected these test keys. Nothing changed.')
    os.umask(0o077)
    path=Path('/etc/localfrom/razorpay-test.env')
    path.touch(mode=0o600,exist_ok=True)
    os.chmod(path,0o600)
    for name,value in {'RAZORPAY_KEY_ID':key,'RAZORPAY_KEY_SECRET':secret,
                       'RAZORPAY_WEBHOOK_SECRET':webhook}.items():
        set_key(str(path),name,value)
    os.chmod(path,0o600)
    print('TEST KEYS VERIFIED AND SAVED. No order or payment created.')


if __name__=='__main__':
    main()
