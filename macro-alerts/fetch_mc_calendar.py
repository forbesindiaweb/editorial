import os
import datetime
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

GAS_WEBHOOK_URL = os.environ["GAS_WEBHOOK_URL"]
GAS_SECRET = os.environ.get("GAS_SECRET", "MC_INDIA_ALERT_2026")

WIDGET_URL = (
    "https://www.moneycontrol.com/economic-widget"
    "?duration=T&startDate=&endDate=&impact=&country=India&deviceType=web&classic=true"
)


def fetch_widget_html() -> str:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
        )
        page = context.new_page()

        # First load the main calendar page so Akamai sets valid session cookies
        page.goto(
            "https://www.moneycontrol.com/economic-calendar",
            wait_until="domcontentloaded",
            timeout=60000,
        )
        page.wait_for_timeout(3000)

        # Fetch the widget endpoint using the authenticated browser session
        response = page.request.get(
            WIDGET_URL,
            headers={
                "Referer": "https://www.moneycontrol.com/economic-calendar",
                "X-Requested-With": "XMLHttpRequest",
            },
        )
        html = response.text() if response.status == 200 else ""
        browser.close()
        return html


def parse_events(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    events = []

    for tr in soup.find_all("tr"):
        if tr.find("th"):
            continue
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        clean_cells = [c for c in cells if c]
        if len(clean_cells) < 4:
            continue

        row_text = " ".join(clean_cells).lower()
        if any(skip in row_text for skip in ["no data", "no event", "no record"]):
            continue

        events.append(
            {
                "time": clean_cells[0],
                "event": clean_cells[1],
                "actual": clean_cells[-3],
                "forecast": clean_cells[-2],
                "previous": clean_cells[-1],
            }
        )
    return events


def main():
    html = fetch_widget_html()
    if not html:
        print("Failed to retrieve Moneycontrol widget HTML.")
        return

    events = parse_events(html)
    if not events:
        print("No Indian economic events scheduled for today.")
        return

    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    date_label = datetime.datetime.now(ist).strftime("%d %b %Y (%a)")

    rows_html = ""
    for ev in events:
        rows_html += f"""
        <tr>
          <td style="padding:8px 10px;border:1px solid #e0e0e0;white-space:nowrap;">{ev['time']}</td>
          <td style="padding:8px 10px;border:1px solid #e0e0e0;"><strong>{ev['event']}</strong></td>
          <td style="padding:8px 10px;border:1px solid #e0e0e0;text-align:center;">{ev['actual']}</td>
          <td style="padding:8px 10px;border:1px solid #e0e0e0;text-align:center;">{ev['forecast']}</td>
          <td style="padding:8px 10px;border:1px solid #e0e0e0;text-align:center;">{ev['previous']}</td>
        </tr>"""

    email_html = f"""
    <div style="font-family:Arial,sans-serif;color:#222;max-width:700px;">
      <h3 style="margin-bottom:4px;">India Economic Calendar</h3>
      <p style="margin-top:0;color:#666;font-size:13px;">{date_label} | Source: Moneycontrol</p>
      <table style="border-collapse:collapse;width:100%;font-size:13px;">
        <thead>
          <tr style="background:#f5f7fa;color:#333;">
            <th style="padding:8px 10px;border:1px solid #e0e0e0;text-align:left;">Time</th>
            <th style="padding:8px 10px;border:1px solid #e0e0e0;text-align:left;">Event</th>
            <th style="padding:8px 10px;border:1px solid #e0e0e0;text-align:center;">Actual</th>
            <th style="padding:8px 10px;border:1px solid #e0e0e0;text-align:center;">Forecast</th>
            <th style="padding:8px 10px;border:1px solid #e0e0e0;text-align:center;">Previous</th>
          </tr>
        </thead>
        <tbody>{rows_html}</tbody>
      </table>
      <p style="font-size:12px;color:#888;margin-top:12px;">
        <a href="https://www.moneycontrol.com/economic-calendar" style="color:#1a73e8;text-decoration:none;">View full calendar on Moneycontrol</a>
      </p>
    </div>"""

    res = requests.post(
        GAS_WEBHOOK_URL,
        json={
            "secret": GAS_SECRET,
            "subject": f"India Macro Events: {date_label} ({len(events)} scheduled)",
            "html": email_html,
        },
        timeout=30,
    )
    print("Apps Script response:", res.text)


if __name__ == "__main__":
    main()
