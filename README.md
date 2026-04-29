# Play Console Analytics

Monthly report generator for Google Play Console CSV exports.

## Setup

```bash
pip install -r requirements.txt
python app.py
```

Then open: http://localhost:5000

## How to use

1. Export your CSV from Google Play Console (subscriptions or gross revenue)
2. Drop the CSV into the upload zone — the app auto-detects the file type
3. Confirm the mode (Subscriptions / Revenue) and select a country column if needed
4. Click **Generate Monthly Report**
5. View the breakdown and export to CSV

## Supported CSV formats

### Subscriptions CSV
Expected columns:
- `Date`
- `Total subscriptions`
- `New subscriptions`
- `Cancelled subscriptions`

### Revenue CSV (Gross revenue by Country/Region)
Expected columns:
- `Date`
- Country columns like `United States` with values like `USD 21.04`

## Notes
- Date formats like `1 Jan 2025`, `01/01/2025`, `2025-01-01` are all handled
- Revenue values like `USD 21.04` are parsed automatically
- Uploaded files are stored in the `uploads/` folder
