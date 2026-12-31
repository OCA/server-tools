**Which links are affected**

The portal links to records that Odoo sends by email or that are copied with
*Share*: quotations, sales orders, invoices, purchase orders, projects, tasks,
helpdesk tickets and any other model using `portal.mixin`. The chatter links of
those pages are covered too.

Attachment downloads, surveys, calendar invitations, ratings and unsubscribe
links are not affected.

**How the lifetime counts**

It starts when the record is shared for the first time. Sending it again while
the link is still valid reuses the same link, with the same expiration date. Once
expired, the next time it is shared a new link with a full lifetime is created.

**What the recipient sees**

While the link is valid, the record opens as usual. Once expired, it redirects to
the login page. The recipient needs a new email, or a new link copied with
*Share*, to open the record without logging in. Users who already have access to
the record are not affected once they log in.

**See and change the expiration of a link**

1. Go to *Settings > Users & Companies > Access Tokens*. You need the *Access
   Tokens Manager* group, which administrators have by default.
2. Search by model name (for instance `sale.order`) and record ID. The record ID
   is the number shown in the address bar when the record is open.
3. Set the *Expiration Date*. Leave it empty for a link which never expires.

**Revoke a link now**

Open its token and press *Revoke*, or select several in the list and use
*Action > Revoke links*.

A page shared by link may show links to related documents: the page of a sales
order links to its invoices, creating a new token for them if needed. To cut the
access to an invoice, revoke the order too.

**History**

Tokens which stop working are kept with their state (*Expired* or *Revoked*),
when they stopped working and who revoked them. The token itself is not stored. They are
deleted after 90 days, or the number of days set in the system parameter
`portal_access_token_expiration.history_days` (0 keeps them forever).

**A different lifetime for a model**

In *Settings > Users & Companies > Access Token Lifetimes* add the model and its
days. It replaces the lifetime of every company for that model, and 0 means its
links never expire. It shortens the links already shared, but never extends
them.

**Invitations and password resets**

Installing the module invalidates previously sent invitations and reset links.
Odoo 15 stores them in `res.partner.signup_token`; the module clears that field
on installation and when revoking all links. New invitations last at most 6
days, or the shorter positive company lifetime. A company lifetime of zero still
gives invitations a 6-day expiration. Lowering the company lifetime also
shortens pending invitations, including those without an expiration date.
Password reset links keep the expiration supplied by Odoo.

Review portal links in *Settings > Users & Companies > Access Tokens*. Review
invitations and password resets in the adjacent *Invitations and Resets* menu.
That list shows the contact, type, expiration and validity without exposing the
secret token. Revoking a row invalidates that link immediately.

**Revoke all links now**

Run this in an Odoo shell. It cannot be undone.

    env["rotating.token"]._revoke_all_links()
    env.cr.commit()

**For developers**

Expiration is checked before every HTTP request, so it does not depend on the
scheduled action. That action runs every 5 minutes to remove expired tokens and
to start tracking new links.
