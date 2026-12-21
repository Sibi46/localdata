"""Admin audience totals. Browser IDs are observations, not unique people."""
from datetime import timedelta
from django.db.models import Exists, OuterRef, Subquery
from django.utils import timezone
from .models import AnalyticsEvent, AnalyticsVisit, AnalyticsVisitor, User


def members():
    return User.objects.filter(admin_role='',is_staff=False,is_superuser=False)


def member_activity(records):
    seen=AnalyticsVisit.objects.filter(user_id=OuterRef('pk')).order_by('-last_seen')
    online=seen.filter(ended_at__isnull=True,last_seen__gte=timezone.now()-timedelta(seconds=60))
    return records.annotate(last_site_seen=Subquery(seen.values('last_seen')[:1]),
        online_now=Exists(online))


def audience(start):
    now=timezone.now()
    registered=members()
    active_members=AnalyticsVisit.objects.filter(user_id__in=registered.filter(is_active=True),
        ended_at__isnull=True,last_seen__gte=now-timedelta(seconds=60)).values('user_id')
    browsers=AnalyticsVisitor.objects.filter(visits__last_seen__gte=start).distinct()
    known=AnalyticsVisit.objects.filter(visitor_id=OuterRef('pk'),user__isnull=False)
    starts=AnalyticsEvent.objects.filter(visit__visitor_id=OuterRef('pk'),
        event_type='pageview',path='/register/',created_at__gte=start).order_by('created_at')
    signup=browsers.annotate(signup_started=Subquery(starts.values('created_at')[:1])).filter(signup_started__isnull=False)
    linked=AnalyticsVisit.objects.filter(visitor_id=OuterRef('pk'),user_id__in=registered,
        user__date_joined__gte=OuterRef('signup_started'),user__date_joined__lte=now)
    previous_member=AnalyticsVisit.objects.filter(visitor_id=OuterRef('pk'),user_id__in=registered,
        user__date_joined__lt=OuterRef('signup_started'))
    signup=signup.annotate(new_account_seen=Exists(linked),already_registered=Exists(previous_member)).filter(already_registered=False)
    return {
        'all_visitors':AnalyticsVisitor.objects.count(),
        'all_registrations':registered.count(),
        'new_registrations':registered.filter(date_joined__gte=start).count(),
        'enabled_accounts':registered.filter(is_active=True).count(),
        'disabled_accounts':registered.filter(is_active=False).count(),
        'online_members':registered.filter(pk__in=active_members).count(),
        'guest_only_browsers':browsers.alias(known=Exists(known)).filter(known=False).count(),
        'signup_started':signup.count(),
        # A recent signup may still be in progress. Never call it a proven abandonment.
        'signup_without_account':signup.filter(new_account_seen=False,
            signup_started__lt=now-timedelta(minutes=30)).count(),
    }
