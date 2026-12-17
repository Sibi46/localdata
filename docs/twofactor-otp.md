# 2Factor SMS OTP activation

The default `sms` transport uses the provider custom OTP/template endpoint,
server-side only. The application generates a fresh random six-digit OTP and
retains the existing expiry, attempt limits, hashed proofs and one-time use.
No live SMS is sent by automated tests.

Configure `/etc/localfrom/localfrom.env` on the server, never in Git:

```dotenv
TWO_FACTOR_API_MODE=sms
TWO_FACTOR_API_KEY=REPLACE_WITH_YOUR_PRIVATE_KEY
TWO_FACTOR_OTP_TEMPLATE=OTP1
DJANGO_PUBLIC_DEMO_SIGNUP=false
DJANGO_DEMO_SIGNUP_OTP=false
DJANGO_DEMO_PASSWORD_RESET_OTP=false
```

Use an approved template and an active provider account with SMS credit.
Rotate any key shared in chat before activation. Do not paste the new key into
chat, command-line arguments or source files. Use a server editor for the env file.
Restart localfrom after deployment/configuration. Request one OTP through the
registration screen, check delivery, verify, then finish registration. Also test
password recovery with a normal existing account. Never share the received OTP.
Existing account passwords and shop records are unchanged; existing unverified
phone numbers are not automatically marked verified by this switch.

The legacy provider endpoint contains the key, recipient and OTP in its URL:
never enable HTTP wire/request URL logging or capture full outbound URLs in APM.
Provider exceptions and response bodies are not logged or returned to clients.
The `json` mode retains the earlier header/body transport for accounts using it.

References: https://2factor.in/API/DOCS/SMS_OTP.html
