# Referral prototype (Django + DRF)

A small prototype of cross-organisation referral tracking, built to get a feel for Django and Django REST Framework. A county case manager sends a referral to a provider; only those two organisations can see it; its status moves through a fixed set of steps, and every step is written to an append-only timeline.

## What's in it

| Piece | Where | What it shows |
|---|---|---|
| `Organization`, `Membership` | `referrals/models.py` | Multi-tenant access: users belong to orgs, and all access flows from membership |
| `Referral` + `ReferralQuerySet.visible_to(user)` | `referrals/models.py` | One visibility rule. The sender always sees it; the receiver sees it once it's sent; nobody else does |
| `ReferralEvent` | `referrals/models.py` | Append-only timeline that doubles as the audit trail (`save()` refuses updates, `delete()` refuses) |
| `change_status()` | `referrals/services.py` | `transaction.atomic()` + `select_for_update()`, a transition table saying which side may make each move, and the event written in the same transaction |
| `ReferralViewSet` | `referrals/views.py` | `get_queryset()` starts from `visible_to`, so hidden referrals are 404s. No update or delete; status only changes via `POST /transition/` |
| Admin | `referrals/admin.py` | Status and events are read-only in the admin too |
| Three tests | `referrals/tests/test_referrals.py` | Visibility, checked-and-logged transitions, and the row lock under concurrency |

Status flow:

```
draft → sent → opened → accepted → scheduled → closed
                      ↘ declined
withdrawn: by the sender, from draft, sent, opened or accepted
```

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python manage.py migrate
python manage.py seed_demo        # users casey (county), pat (provider), otto (other provider)
python manage.py runserver
```

Then, for example:

```bash
curl -u casey:demo-pass-123 -X POST localhost:8000/api/referrals/1/transition/ -d status=sent
curl -u pat:demo-pass-123   -X POST localhost:8000/api/referrals/1/transition/ -d status=opened
curl -u pat:demo-pass-123   -X POST localhost:8000/api/referrals/1/transition/ -d status=accepted
curl -u casey:demo-pass-123 localhost:8000/api/referrals/1/events/
curl -u otto:demo-pass-123  localhost:8000/api/referrals/1/          # 404
```

The browsable API is at <http://localhost:8000/api/>.

## Tests

```bash
pytest                                   # SQLite: 2 pass, the lock test is skipped

docker compose up -d                     # or any local Postgres
POSTGRES_DB=referrals POSTGRES_USER=referrals POSTGRES_PASSWORD=referrals pytest -v   # all 3
```

The lock test holds the referral's row lock, starts a second thread that tries to decline, checks the thread is blocked, accepts, then checks the decline was refused. Remove `select_for_update()` from `change_status()` and it fails: the second request reads the stale `opened` status and overwrites the accept. CI runs all three against Postgres 16.

## What I'd add next

- Log reads as well as writes: a "viewed" event when someone opens a referral with health information
- Notifications from `transaction.on_commit()` into a Celery task with retries, saying only "you have a new referral" and a link
- Attachments in S3 with KMS, short-lived presigned URLs and no health information in object keys
- Provider listings (service, waiver, counties, openings, `updated_at`) and search
- Roles inside an org (for example, only intake staff can accept), and factory_boy fixtures as the model grows
