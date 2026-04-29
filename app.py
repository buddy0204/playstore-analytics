from flask import Flask, request, jsonify, render_template, send_file
import pandas as pd
import os
import io
from datetime import datetime

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024

ALLOWED_EXTENSIONS = {'csv'}


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def clean_numeric(series):
    """Strip commas and convert to numeric. Handles '2,297' style values from Play Console."""
    return pd.to_numeric(
        series.astype(str).str.replace(",", "", regex=False).str.strip(),
        errors="coerce"
    ).fillna(0)


def process_subscriptions(file_path):
    df = pd.read_csv(file_path)
    df["Date"] = pd.to_datetime(df["Date"], format="mixed", dayfirst=True)
    df = df.sort_values("Date")
    df["Month"] = df["Date"].dt.to_period("M")

    for col in ["Total subscriptions", "New subscriptions", "Cancelled subscriptions"]:
        if col in df.columns:
            df[col] = clean_numeric(df[col])

    monthly_summary = (
        df.groupby("Month")
        .agg(
            Last_Date_of_Month=("Date", "max"),
            Total_Subscriptions_End_of_Month=("Total subscriptions", "last"),
            New_Subscriptions=("New subscriptions", "sum"),
            Cancelled_Subscriptions=("Cancelled subscriptions", "sum"),
        )
        .reset_index()
    )
    monthly_summary["Month"] = monthly_summary["Month"].dt.strftime("%b %Y")
    monthly_summary["Last_Date_of_Month"] = monthly_summary["Last_Date_of_Month"].dt.strftime("%d %b %Y")
    monthly_summary = monthly_summary.rename(columns={
        "Total_Subscriptions_End_of_Month": "Total Subscriptions",
        "New_Subscriptions": "New Subscriptions",
        "Cancelled_Subscriptions": "Cancelled Subscriptions",
        "Last_Date_of_Month": "Last Date"
    })
    for col in ["Total Subscriptions", "New Subscriptions", "Cancelled Subscriptions"]:
        monthly_summary[col] = monthly_summary[col].astype(int)
    return monthly_summary


def process_revenue(file_path, revenue_column="All countries / regions"):
    df = pd.read_csv(file_path)
    df["Date"] = pd.to_datetime(df["Date"], format="mixed", dayfirst=True)

    df["Revenue"] = (
        df[revenue_column]
        .astype(str)
        .str.replace(r'[A-Z]{3}\s*', '', regex=True)
        .str.replace(",", "", regex=False)
        .str.strip()
        .replace("", "0")
        .astype(float)
    )

    monthly_summary = (
        df.groupby(df["Date"].dt.to_period("M"))["Revenue"]
        .sum()
        .reset_index()
    )
    monthly_summary["Month"] = monthly_summary["Date"].dt.strftime("%b %Y")
    monthly_summary = monthly_summary[["Month", "Revenue"]]
    monthly_summary["Revenue"] = monthly_summary["Revenue"].round(2)
    return monthly_summary


def detect_file_type(file_path):
    try:
        df = pd.read_csv(file_path, nrows=2)
        cols_lower = [c.lower().strip() for c in df.columns]
        if "new subscriptions" in cols_lower or "total subscriptions" in cols_lower:
            return "subscriptions"
        revenue_hints = [
            "united states", "all countries / regions", "all countries/regions",
            "india", "united kingdom", "germany", "france", "brazil", "japan"
        ]
        if any(h in cols_lower for h in revenue_hints):
            return "revenue"
        non_date_cols = [c for c in df.columns if "date" not in c.lower() and "unnamed" not in c.lower()]
        if non_date_cols:
            sample = df[non_date_cols[0]].astype(str).iloc[0]
            if "USD" in sample or "usd" in sample:
                return "revenue"
        return "unknown"
    except Exception:
        return "unknown"


def get_revenue_columns(file_path):
    try:
        df = pd.read_csv(file_path, nrows=1)
        skip_patterns = ["date", "unnamed:"]
        return [c for c in df.columns if not any(c.lower().startswith(p) for p in skip_patterns)]
    except Exception:
        return []


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/detect', methods=['POST'])
def detect():
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    f = request.files['file']
    if not f.filename or not allowed_file(f.filename):
        return jsonify({'error': 'Invalid file type. Only CSV files are accepted.'}), 400
    save_path = os.path.join(app.config['UPLOAD_FOLDER'], f.filename)
    f.save(save_path)
    file_type = detect_file_type(save_path)
    extra = {}
    if file_type == "revenue":
        extra["columns"] = get_revenue_columns(save_path)
    return jsonify({'file_type': file_type, 'filename': f.filename, **extra})


@app.route('/process', methods=['POST'])
def process():
    data = request.json
    filename = data.get('filename')
    mode = data.get('mode')
    rev_col = data.get('revenue_column') or 'All countries / regions'

    if not filename:
        return jsonify({'error': 'No filename provided'}), 400
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if not os.path.exists(file_path):
        return jsonify({'error': 'File not found on server. Please re-upload.'}), 400

    try:
        if mode == 'subscriptions':
            result = process_subscriptions(file_path)
        elif mode == 'revenue':
            result = process_revenue(file_path, rev_col)
        else:
            return jsonify({'error': 'Invalid mode'}), 400

        records = result.to_dict(orient='records')
        columns = list(result.columns)

        summary = {}
        if mode == 'subscriptions':
            summary = {
                'total_new': int(result['New Subscriptions'].sum()),
                'total_cancelled': int(result['Cancelled Subscriptions'].sum()),
                'latest_total': int(result['Total Subscriptions'].iloc[-1]) if len(result) else 0,
                'months': len(result)
            }
        elif mode == 'revenue':
            summary = {
                'total_revenue': round(float(result['Revenue'].sum()), 2),
                'avg_monthly': round(float(result['Revenue'].mean()), 2),
                'best_month': result.loc[result['Revenue'].idxmax(), 'Month'] if len(result) else '-',
                'months': len(result)
            }

        return jsonify({'columns': columns, 'data': records, 'summary': summary})

    except KeyError as e:
        return jsonify({'error': f'Missing expected column: {e}. Please check your CSV format.'}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/export', methods=['POST'])
def export():
    data = request.json
    filename = data.get('filename')
    mode = data.get('mode')
    rev_col = data.get('revenue_column') or 'All countries / regions'

    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    try:
        if mode == 'subscriptions':
            result = process_subscriptions(file_path)
        else:
            result = process_revenue(file_path, rev_col)

        buf = io.StringIO()
        result.to_csv(buf, index=False)
        buf.seek(0)
        return send_file(
            io.BytesIO(buf.getvalue().encode()),
            mimetype='text/csv',
            as_attachment=True,
            download_name=f'{mode}_monthly_{datetime.now().strftime("%Y%m%d")}.csv'
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    os.makedirs('uploads', exist_ok=True)
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
