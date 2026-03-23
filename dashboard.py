"""Flask dashboard for monitoring the job pipeline."""

import threading
import logging
from pathlib import Path

from flask import Flask, Response, redirect, url_for, render_template_string

from tracker.db import get_all_jobs, get_stats, export_csv

app = Flask(__name__)
logging.basicConfig(
    filename='pipeline.log',
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
)
logger = logging.getLogger(__name__)

TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="60">
<title>Job Pipeline Dashboard</title>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
         background: #f5f5f5; color: #333; padding: 2rem; }
  h1 { margin-bottom: 1.5rem; font-size: 1.6rem; }
  .stats-bar { display: flex; gap: 1rem; margin-bottom: 1.5rem; flex-wrap: wrap; }
  .stat-card { background: #fff; border-radius: 8px; padding: 1rem 1.5rem;
               box-shadow: 0 1px 3px rgba(0,0,0,0.1); min-width: 120px; text-align: center; }
  .stat-card .label { font-size: 0.8rem; text-transform: uppercase; color: #888; }
  .stat-card .value { font-size: 1.8rem; font-weight: 700; margin-top: 0.25rem; }
  .actions { margin-bottom: 1.5rem; display: flex; gap: 0.75rem; }
  .btn { padding: 0.6rem 1.2rem; border: none; border-radius: 6px; cursor: pointer;
         font-size: 0.9rem; font-weight: 600; color: #fff; text-decoration: none; }
  .btn-run { background: #2563eb; }
  .btn-run:hover { background: #1d4ed8; }
  .btn-csv { background: #059669; }
  .btn-csv:hover { background: #047857; }
  table { width: 100%; border-collapse: collapse; background: #fff;
          border-radius: 8px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
  th { background: #f9fafb; text-align: left; padding: 0.75rem 1rem;
       font-size: 0.8rem; text-transform: uppercase; color: #6b7280; border-bottom: 2px solid #e5e7eb; }
  td { padding: 0.75rem 1rem; border-bottom: 1px solid #f3f4f6; font-size: 0.9rem; }
  tr:hover { background: #f9fafb; }
  .badge { padding: 0.2rem 0.6rem; border-radius: 12px; font-size: 0.75rem;
           font-weight: 600; text-transform: uppercase; }
  .badge-seen { background: #e5e7eb; color: #6b7280; }
  .badge-tailored { background: #dbeafe; color: #2563eb; }
  .badge-notified { background: #d1fae5; color: #059669; }
  .badge-failed { background: #fee2e2; color: #dc2626; }
  a { color: #2563eb; text-decoration: none; }
  a:hover { text-decoration: underline; }
  .empty { text-align: center; padding: 3rem; color: #9ca3af; }
  .outreach-cell { font-size: 0.8rem; max-width: 200px; }
  .outreach-cell .contact { font-weight: 600; margin-bottom: 0.25rem; }
  .outreach-cell .dm-preview { color: #6b7280; font-style: italic; margin-bottom: 0.25rem; }
  .btn-copy { padding: 0.2rem 0.5rem; border: 1px solid #d1d5db; border-radius: 4px;
              cursor: pointer; font-size: 0.7rem; background: #f9fafb; margin-right: 0.25rem; }
  .btn-copy:hover { background: #e5e7eb; }
</style>
</head>
<body>
<h1>Job Pipeline Dashboard</h1>

<div class="stats-bar">
  <div class="stat-card"><div class="label">Total</div><div class="value">{{ stats.get('total', 0) }}</div></div>
  <div class="stat-card"><div class="label">Seen</div><div class="value">{{ stats.get('seen', 0) }}</div></div>
  <div class="stat-card"><div class="label">Tailored</div><div class="value">{{ stats.get('tailored', 0) }}</div></div>
  <div class="stat-card"><div class="label">Notified</div><div class="value">{{ stats.get('notified', 0) }}</div></div>
  <div class="stat-card"><div class="label">Failed</div><div class="value">{{ stats.get('failed', 0) }}</div></div>
</div>

<div class="actions">
  <form action="/run" method="post" style="display:inline;">
    <button type="submit" class="btn btn-run">Run Pipeline Now</button>
  </form>
  <a href="/export" class="btn btn-csv">Export CSV</a>
</div>

<table>
<thead>
<tr>
  <th>Title</th><th>Company</th><th>Location</th><th>Source</th><th>Apply Type</th>
  <th>Status</th><th>Outreach</th><th>Notified At</th><th>Resume</th><th>Cover Letter</th>
</tr>
</thead>
<tbody>
{% if jobs %}
  {% for job in jobs %}
  <tr>
    <td><a href="{{ job.url }}" target="_blank">{{ job.title }}</a></td>
    <td>{{ job.company }}</td>
    <td>{{ job.location }}</td>
    <td>{{ job.source or 'linkedin' }}</td>
    <td>{{ job.apply_type }}</td>
    <td><span class="badge badge-{{ job.status }}">{{ job.status }}</span></td>
    <td class="outreach-cell">
      {% if job.contact_name %}
        <div class="contact">
          {% if job.contact_linkedin %}<a href="{{ job.contact_linkedin }}" target="_blank">{{ job.contact_name }}</a>{% else %}{{ job.contact_name }}{% endif %}
        </div>
        {% if job.linkedin_dm %}
          <div class="dm-preview">{{ job.linkedin_dm[:60] }}{% if job.linkedin_dm|length > 60 %}…{% endif %}</div>
          <button class="btn-copy" onclick="navigator.clipboard.writeText({{ job.linkedin_dm|tojson }})">Copy DM</button>
        {% endif %}
        {% if job.email_subject and job.email_body %}
          <button class="btn-copy" onclick="navigator.clipboard.writeText('Subject: ' + {{ job.email_subject|tojson }} + '\n\n' + {{ job.email_body|tojson }})">Copy Email</button>
        {% endif %}
      {% else %}—{% endif %}
    </td>
    <td>{{ job.notified_at or '—' }}</td>
    <td>{% if job.resume_pdf_path %}<a href="file://{{ job.resume_pdf_path }}">PDF</a>{% else %}—{% endif %}</td>
    <td>{% if job.cover_letter_pdf_path %}<a href="file://{{ job.cover_letter_pdf_path }}">PDF</a>{% else %}—{% endif %}</td>
  </tr>
  {% endfor %}
{% else %}
  <tr><td colspan="10" class="empty">No jobs yet. Run the pipeline to get started.</td></tr>
{% endif %}
</tbody>
</table>
</body>
</html>
"""


@app.route('/')
def index():
    stats = get_stats()
    stats['total'] = sum(stats.values())
    jobs = get_all_jobs(limit=200)
    return render_template_string(TEMPLATE, stats=stats, jobs=jobs)


@app.route('/run', methods=['POST'])
def run():
    from scheduler import run_pipeline
    thread = threading.Thread(target=run_pipeline, daemon=True)
    thread.start()
    logger.info('Pipeline triggered manually from dashboard')
    return redirect(url_for('index'))


@app.route('/export')
def export():
    export_path = Path(__file__).parent / 'jobs_export.csv'
    export_csv(str(export_path))
    csv_content = export_path.read_text()
    return Response(
        csv_content,
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=jobs_export.csv'},
    )


if __name__ == '__main__':
    print('Dashboard running at http://localhost:5000')
    app.run(host='0.0.0.0', port=5000, debug=True)
