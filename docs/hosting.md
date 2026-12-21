# Deploying Blueprint

Blueprint runs in one of two modes.

- **Local** (the default): specifications are JSON files in a folder, there are no
  accounts, and the server binds to `127.0.0.1`. Nothing to deploy.
- **Hosted**: people sign in, belong to one or more organisations, and
  specifications live in Postgres with a version saved on every change. Setting
  `BLUEPRINT_DATABASE_URL` switches this mode on.

This guide sets up the hosted mode. The [Supabase](https://supabase.com) free plan
and a small container are enough to start.

## How the pieces fit

```text
                   HTTPS
  Browser  ───────────────────►  Blueprint container (Docker)
     │                           FastAPI API + the built editor and landing page
     │ sign-in (email link,          │                     ▲
     │ GitHub), token refresh        │ SQL over the        │ webhooks: subscription
     ▼                               │ pooler (port 6543)  │ started, changed, ended
  Supabase Auth                      ▼                     │
                                 Supabase Postgres       Stripe (optional)
```

- **One container** serves everything: the API under `/api`, the editor under
  `/app` and the landing page at `/`. There is no separate frontend to host.
- **Supabase Auth** signs people in and hands the browser an access token. The
  browser sends it with every API call, and the server checks it against the
  project's public keys before touching any data.
- **Supabase Postgres** holds organisations, members, invitations, workflows,
  their versions and the waitlist. Only the server connects to it; row level
  security blocks the public Supabase API.
- **Stripe** is optional. Without it there are no plans or limits.
- The container keeps nothing on disk in hosted mode, so it can be restarted,
  redeployed or scaled without losing data.

## 1. Create the Supabase project

1. Create a project. Pick the region closest to your users, for example
   Zurich (`eu-central-2`) for teams in Switzerland.
2. In **Project Settings → API**, copy the project URL and the publishable
   (anon) key.
3. In **Connect**, copy the **Transaction pooler** connection string (port 6543)
   and put the database password in it. On the free plan the direct
   connection host only answers over IPv6, which most hosts and containers do not
   have; the pooler works everywhere. Blueprint disables prepared statements,
   which the transaction pooler does not support.

## 2. Create the tables

Either run the migration with Blueprint:

```bash
BLUEPRINT_DATABASE_URL='postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres' \
  blueprint db migrate
```

or with the Supabase CLI, which reads the same file from `supabase/migrations`:

```bash
supabase link --project-ref <ref>
```

```bash
supabase db push
```

Every table has row level security switched on and no policies, so the public
Supabase API cannot read them with the publishable key. Only the Blueprint
server, which connects as the database owner, reads and writes them.

## 3. Set up sign-in

In **Authentication → URL Configuration**:

- Set **Site URL** to the address people open Blueprint at, for example
  `https://blueprint.example.com`.
- Add `https://blueprint.example.com/app/login/**` to **Redirect URLs**
  (and `http://localhost:8000/app/login/**` for testing).

Email sign-in links work out of the box. The free plan's built-in mailer sends
only a few emails an hour; add your own SMTP server under
**Authentication → Emails** before inviting a whole team.

To offer **Continue with GitHub**, create a GitHub OAuth app whose callback URL is
`https://<ref>.supabase.co/auth/v1/callback`, then paste its client ID and secret
under **Authentication → Sign In / Providers → GitHub**.

## 4. Run the server

Blueprint ships as one Docker image (the `Dockerfile` at the root builds the
editor, then the Python server). Any host that runs a Dockerfile works: Render,
Fly.io, Railway, Google Cloud Run, or your own VM. Pick a region close to your
Supabase project, for example Frankfurt or Zurich, because every API call talks
to the database.

1. Point the host at this repository (or build and push the image yourself):

   ```bash
   docker build -t blueprint .
   ```

2. Set these environment variables, as secrets where the host offers them:

   ```bash
   BLUEPRINT_DATABASE_URL='postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres'
   BLUEPRINT_SUPABASE_URL=https://<ref>.supabase.co
   BLUEPRINT_SUPABASE_PUBLISHABLE_KEY=<publishable key>
   BLUEPRINT_PUBLIC_URL=https://blueprint.example.com
   ```

   New projects sign tokens with asymmetric keys, which Blueprint checks against
   the project's public key set. Projects that still use the legacy shared JWT
   secret also need `BLUEPRINT_SUPABASE_JWT_SECRET`. To offer the assistant, add
   the `BLUEPRINT_LLM_*` settings from `.env.example`.

3. Expose port **8000** over HTTPS and use `/api/health` as the health check.
   The image already listens on all interfaces as an unprivileged user.

4. Point your domain at the host and make sure `BLUEPRINT_PUBLIC_URL` and the
   Supabase **Site URL** both use it.

To try the hosted mode on your machine first:

```bash
docker run --env-file .env -p 8000:8000 blueprint
```

## 5. Take payments (optional)

Without Stripe settings a hosted server has no plans and no limits, which suits a
company running Blueprint for itself. To sell it, connect Stripe:

1. In the Stripe dashboard, create a product **Blueprint Team** with a recurring
   monthly price per unit, for example CHF 29. Copy the price ID (`price_...`).
2. Under **Developers → Webhooks**, add an endpoint
   `https://blueprint.example.com/api/billing/webhook` that listens for
   `checkout.session.completed`, `customer.subscription.created`,
   `customer.subscription.updated` and `customer.subscription.deleted`. Copy its
   signing secret (`whsec_...`).
3. Under **Settings → Billing → Customer portal**, allow customers to update
   payment methods, see invoices and cancel.
4. Set the three settings and restart:

```bash
BLUEPRINT_STRIPE_SECRET_KEY=sk_live_...
BLUEPRINT_STRIPE_WEBHOOK_SECRET=whsec_...
BLUEPRINT_STRIPE_PRICE_TEAM=price_...
```

With billing on, organisations start on the free plan (3 workflows, one person,
no assistant). An owner or admin clicks **Upgrade to Team** on the Team page,
pays on Stripe Checkout and comes back on the Team plan. Each member is a seat:
the subscription quantity follows the member count, with prorated charges.
A failed payment keeps the plan while Stripe retries (`past_due`); once the
subscription is unpaid or cancelled the organisation returns to the free plan.
Nothing is deleted: existing workflows and members stay and can still be edited,
but new workflows beyond three, invitations and the assistant need the Team plan.

Organisations on an enterprise contract are set by hand and webhooks never change
them:

```sql
update organizations set plan = 'enterprise' where id = '<organisation id>';
```

To try it without real payments, use test-mode keys and forward events with the
Stripe CLI:

```bash
stripe listen --forward-to localhost:8000/api/billing/webhook
```

## 6. Check that it works

1. Open `https://blueprint.example.com/api/config`. It should say
   `"mode": "hosted"` (and `"billing": true` once Stripe is set).
2. Open `/app/`, sign in with an email link, and save a workflow. It appears in
   the Supabase table editor under `specs`.
3. Create a team on the Team page and invite a second address; open the link in
   a private window and sign in as that person.
4. With Stripe in test mode, upgrade with the card `4242 4242 4242 4242`. The
   Team page should switch to the Team plan within a few seconds.

## How accounts work

- Signing in for the first time creates a personal workspace.
- **Create a team** on the Team page to share workflows. Owners and admins invite
  people by email; each invitation is a one-time link that only works for the
  address it was sent to.
- Every request names its organisation in the `X-Blueprint-Org` header. The
  server checks membership on every call, so a link to another team's workflow
  returns 404.

## Free plan limits to know about

- Free projects **pause after a week without activity**. Restore them from the
  dashboard. Local mode is unaffected, which is why it stays the default.
- The database holds 500 MB. A specification is a few kilobytes and every save
  keeps a version, so this lasts a long time for small teams.
