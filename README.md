# ZA Plate & Fine Lookup

Web dashboard for South African vehicle registration lookups and traffic fine checks via the PayCity/eNaTIS JIS API bridge.

## Features

- **Plate Lookup** — full eNaTIS vehicle + owner details by license plate
- **Batch Lookup** — query multiple plates at once
- **Person Lookup** — look up person by SA ID number
- **Fine Check** — check traffic fines across all 13 regional municipalities by ID number (no CAPTCHA required)
- **Vehicle Catalog** — browse 399 SA vehicle makes and their models
- **Reference Data** — provinces, vehicle types, local authorities, regional fine services
- **Account** — PayCity profile, payment history, notifications

## Setup

```bash
pip install flask requests
```

Create `creds.json` in the project root:

```json
{"Username": "your@email.com", "Password": "your-password", "RememberMe": false}
```

## Run

```bash
python3 app.py
```

Open **http://127.0.0.1:5050**

## How it works

The app authenticates against PayCity's API and proxies requests through a Flask backend. Vehicle data comes from the eNaTIS (National Traffic Information System) via the JIS (Justice Information System) bridge. Fine data is queried from regional municipal databases.

## Endpoints

| Route | Description |
|---|---|
| `/api/lookup/<plate>` | Single plate lookup |
| `/api/batch` | Batch plate lookup (POST `{"plates":[...]}`) |
| `/api/person/<id>` | Person lookup by ID number |
| `/api/fines/check` | Fine check (POST `{"idNumber":"...","services":[...]}`) |
| `/api/makes` | Vehicle makes catalog |
| `/api/models/<id>` | Models for a make |
| `/api/provinces` | All provinces |
| `/api/vehicle-types` | Vehicle types |
| `/api/local-authorities` | Fine-issuing authorities |
| `/api/regional-services` | Regional fine services |
| `/api/profile` | Account profile |
| `/api/notifications` | Notification history |
| `/api/payment-history` | Payment history |
