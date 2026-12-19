# LocalFrom promotion checkout

Django Standard Web Checkout. All prices are server-owned INR/paise amounts.
Plans: shop 299, product 99, home banner 499, product banner 399, offer 79,
combo 499 rupees, each 30 days. Combo requires exactly 3 owned active products
and one owned active offer. Banner plans require an owned ad application.

## Setup and test

Install requirements.txt, configure matching RAZORPAY_KEY_ID and
RAZORPAY_KEY_SECRET in the ignored .env (production /etc/localfrom/localfrom.env),
apply reviewed migrations jobs 0090_promotion_payments and 0091_shop_membership, then 0092_ad_checkout_plan, restart the application.
Open /payments/ while signed in as a shop owner. Select targets and pay using
Razorpay test credentials. My payments shows the captured request awaiting review.
At /super-admin/payments/ a LocalFrom super admin can approve, reject, reconcile
or request refund for rejected payments. Approval starts a 30-day window.
Test orders are labelled TEST and never rank public content or publish banners.
A banner needs a final creative uploaded through Ad applications before approval.
No new live charges are enabled without a webhook secret.

## Required Razorpay dashboard step

Create an HTTPS webhook for https://www.localfrom.com/api/razorpay/webhook/.
Select payment.captured, order.paid, refund.processed. Generate a separate random
webhook signing secret; enter the SAME value in RAZORPAY_WEBHOOK_SECRET on the
server and Razorpay dashboard, not in Git or chat. Configure Test and Live modes
separately. Localhost cannot receive Razorpay webhooks directly; use dashboard
Test webhook via an authorised HTTPS tunnel or test after staging deployment.
The signature is verified using the Razorpay SDK over the original request body.
Events are deduplicated and captures are row-locked. Invalid/unknown order races
return a retryable status; reconciliations recover missed callbacks.

## Operations

Only captured amounts matching the stored order are accepted. Signature callbacks
alone do not activate promotions. Admin review is audited. Repeated approvals do
not extend dates. Expiration is query-enforced; no cron is needed for boosts.
City ordering remains the outer priority. Paid listings rotate in a stable hourly order within each city; home product picks also shuffle. Public boosts are labelled Sponsored.
Normal offer validity and owner/product active settings continue to apply.
Rejecting requires a reason; owner sees refund pending. Request full refund once.
If the provider request times out, DO NOT repeatedly issue refunds: reconcile or
inspect the Razorpay dashboard. Only a full refund confirmation marks refunded;
partial refunds retain the current state. Refunded banners are removed.
Financial references survive account deletion, without the deleted user link.
Review data retention/privacy terms before taking live payments.

Previous test payments from before migration were not stored locally. They remain
visible in Razorpay; do not charge again to recreate history. New payments persist.
Switching API key mode does not let the new mode reconcile old-mode transactions;
use the matching dashboard mode for historical transactions.

## Release

Back up database and environment; install razorpay==2.0.2; apply only reviewed
migrations 0090, 0091 and 0092; collectstatic; check --deploy; restart; configure webhook; perform
one end-to-end test including admin review, duplicate event, and refund. Rotate
keys exposed in chat. Credentials never enter templates, logs or committed files.
Production deployment has not been performed by this implementation task.

## Shop membership (new registrations only)

User accounts remain free. New shops require INR 349 for 3 calendar months,
including the existing 20 product slots and normal offer posting at no extra fee.
Capture automatically activates membership (no promotion review needed). January
31 renews to April 30. Early renewals stack after current expiry; expired plans
restart on capture. Expired/unpaid new shops, products, offers and banners are
hidden from public browsing and detail URLs; owner management/data remain intact.
Test memberships are simulated in history but never publish real public content.

Migration 0091 FIRST adds membership_required=False for all existing shops, THEN
changes its default to True for future registrations. Existing shops are exempt
indefinitely per owner instruction, remain visible, and cannot be charged membership
by checkout. Do not bulk-set this field True for existing shops. Refund confirmation
removes that payment entitlement. Promotions remain separate 30-day purchases.
Old orders retain their original stored price; price updates affect new orders only.
SHOP_MEMBERSHIP_ENFORCED defaults True in production; baseline regression tests
explicitly disable it and membership tests enable it. Apply migrations before
restarting the web workers to avoid partially upgraded membership queries.

## Owner actions and banner checkout

Manage shop now presents prominent Share shop & QR and Promotion plans actions.
The old WhatsApp Promote your shop action and long marketing disclaimer are removed.
Post an Ad offers Home banner INR 499 / Products banner INR 399, each 30 days.
Saving the application redirects to owned, preselected banner checkout. New paid
applications have payment_required=True (migration 0092; old applications remain
False). Admin saves the finished design, then approves the captured payment in
Payments & promotions. Legacy ad approval/republish cannot bypass this flow.
Unpaid applications can resume checkout from My applications.
