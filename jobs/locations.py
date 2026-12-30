"""Pincode locality lookup shared by onboarding, shops, and area labels."""
import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from urllib.request import urlopen
from django.core.cache import cache
from .models import PinCode

logger=logging.getLogger(__name__)
FRESH_TTL=7*86400
LAST_KNOWN_TTL=90*86400


def remember(pin,data):
    cache.set('local-from-pincode:'+pin,data,FRESH_TTL)
    cache.set('local-from-pincode:last-known:'+pin,data,LAST_KNOWN_TTL)
    return data


class PincodeLookupUnavailable(Exception):
    """The postal service could not confirm whether a pincode exists."""


@lru_cache(maxsize=1)
def pilot_pincodes():
    return json.loads((Path(__file__).parent/'data'/'pilot-pincodes.json').read_text(encoding='utf-8'))


def lookup_pincode(pin,remote=True):
    if not re.fullmatch(r'[1-9][0-9]{5}',pin or ''):return None
    key='local-from-pincode:'+pin
    cached=cache.get(key)
    if cached:return cached
    local=PinCode.objects.select_related('district__state').filter(code=pin).first()
    if local:
        area=local.area_name or local.district.name
        data={'success':True,'area':area,'city':area,'district':local.district.name,'state':local.district.state.name}
        return remember(pin,data)
    pilot=pilot_pincodes().get(pin)
    if pilot:
        data={'success':True,**pilot}
        return remember(pin,data)
    last_known=cache.get('local-from-pincode:last-known:'+pin)
    if not remote:return last_known
    # One bounded retry for transient failures; never treat an outage as an
    # invalid pincode or invent a locality. Each attempt has a 3s socket timeout.
    failure=None
    for attempt in range(2):
        try:
            with urlopen(f'https://api.postalpincode.in/pincode/{pin}',timeout=3) as response:
                payload=json.loads(response.read())
            if not isinstance(payload,list) or not payload or not isinstance(payload[0],dict):
                raise PincodeLookupUnavailable()
            status=payload[0].get('Status')
            if status not in ('Success','Error'):raise PincodeLookupUnavailable()
            if status=='Error':return None
            offices=payload[0].get('PostOffice')
            if not isinstance(offices,list) or not offices or not all(isinstance(item,dict) for item in offices):
                raise PincodeLookupUnavailable()
            office=next((item for item in offices if item.get('BranchType')=='Head Post Office'),None) or next((item for item in offices if item.get('BranchType')=='Sub Post Office'),offices[0])
            area=office.get('Name','')
            if not isinstance(area,str) or not area.strip():raise PincodeLookupUnavailable()
            data={'success':True,'area':area,'city':area,'district':office.get('District',''),'state':office.get('State','')}
            return remember(pin,data)
        except (PincodeLookupUnavailable,OSError,ValueError,KeyError,TypeError,IndexError) as error:
            failure=error
            if last_known:return last_known
    # No exception messages, request data, phone numbers or provider URLs.
    logger.warning('Postal lookup unavailable after retry; category=%s provider_status=%s',
                   type(failure).__name__,getattr(failure,'code','unavailable'))
    raise PincodeLookupUnavailable() from failure
