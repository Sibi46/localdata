# Admin audience reporting

/super-admin/analytics/ shows overall tracked browsers and current registered
non-admin accounts, plus registration and guest observations for Today/7/30 days.
Registered users links open /super-admin/users/ with activity/account-status filters.
Online means a visible-site heartbeat within 60 seconds, not guaranteed presence.
Account enabled/disabled is a separate login permission flag.

Visitors are distinct signed browser cookies, not exact people. Analytics only
includes recorded traffic since tracking began; bots identified by user agent,
admin activity, DNT/GPC and blocked JavaScript may not be included. Counts cannot
reconstruct historical untracked visitors.

Opened registration counts observed browser visits to /register/. No registration
recorded counts starts older than 30 minutes without a newly-created account
linked to that browser's visits. Browsers already linked to older member accounts
are excluded from this signup calculation. This is an observation, not proof of
abandonment or a definitive conversion rate. Account registrations use server-side
User.date_joined, independent of analytics events. Deleted accounts are not counted
as current registrations. Guest identities are never guessed from names or IPs.

Only LocalFrom super admins can access dashboard, live feed and registered-user
lists. Live names/phones link to the existing private user-detail page. Private
form values and message contents are not added to the analytics collector.
No database migration is required for this reporting change.
