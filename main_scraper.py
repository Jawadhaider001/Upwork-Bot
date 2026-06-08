import cloudscraper
from seleniumbase import Driver
import json, os, time, requests, re, sys, logging
from datetime import datetime
from db_manager import DatabaseManager # Manager import kiya

# 1. LOGGING CONFIGURATION
logger = logging.getLogger("UpworkScraper")
logger.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s [%(levelname)s]: %(message)s', datefmt='%H:%M:%S')

sh = logging.StreamHandler(); sh.setFormatter(formatter); logger.addHandler(sh)
fh = logging.FileHandler('scraper_history.log', mode='a', encoding='utf-8')
fh.setFormatter(formatter); logger.addHandler(fh)
# 
# 2. CONFIGURATION
DB = DatabaseManager() # DB initialized once
DISCORD_WEBHOOKS = {
    "Python": "YOUR_DISCORD_WEBHOOK_URL_FOR_PYTHON",
    "Data Science": "YOUR_DISCORD_WEBHOOK_URL_FOR_DATA_SCIENCE",
    "Web Development": "YOUR_DISCORD_WEBHOOK_URL_FOR_WEB_DEVELOPMENT" 
}
MAX_DEEP_SCAN_PAGES = 30


def clean_text(text):
    if not text: return "N/A"
    return re.sub(r'[\x00-\x1f\x7f-\x9f]', '', text).strip()

def animated_timer(seconds):
    chars = ["|", "/", "-", "\\"]
    for i in range(seconds, 0, -1):
        char = chars[i % len(chars)]
        sys.stdout.write(f"\r[*] Next cycle in {i} seconds {char}   ")
        sys.stdout.flush()
        time.sleep(1)
    sys.stdout.write("\r[*] Restarting scan cycle...            \n")

def refresh_session_data():
    logger.warning("Session Refreshing! Launching browser...")
    driver = Driver(uc=True, headless=True, log_cdp=True) 
    try:
        driver.uc_open_with_reconnect("https://www.upwork.com", 6)
        time.sleep(30) 
        cookies = "; ".join([f"{c['name']}={c['value']}" for c in driver.get_cookies()])
        auth_token = None
        logs = driver.get_log('performance')
        for entry in logs:
            try:
                log_data = json.loads(entry['message'])['message']
                if 'params' in log_data and 'request' in log_data['params']:
                    headers = log_data['params']['request']['headers']
                    token = headers.get('authorization') or headers.get('Authorization')
                    if token and "Bearer" in token:
                        auth_token = token
                        break
            except: continue
        if auth_token:
            session_data = {"token": auth_token, "cookies": cookies}
            with open("session_data.json", "w") as f:
                json.dump(session_data, f)
            logger.info("Session Refreshed successfully.")
            return session_data
    except Exception as e:
        logger.error(f"Refresh Error: {e}")
    finally:
        driver.quit()
    return None

def fetch_page(scraper, session, category, offset):
    headers = {
        "authorization": session['token'],
        "cookie": session['cookies'],
        "content-type": "application/json"
    }
    payload = {
        #  add your GraphQL query with variables
        "variables": {
            "requestVariables": {
                "userQuery": category, "sort": "recency", 
                "paging": {"offset": offset, "count": 10}
            }
        }
    }
    try:
        resp = scraper.post("https://www.upwork.com/", headers=headers, json=payload, timeout=20)
        if resp.status_code == 200:
            return resp.json().get('data', {}).get('search', {}).get('universalSearchNuxt', {}).get('visitorJobSearchV1', {}).get('results', [])
        elif resp.status_code in [401, 403]: return "REFRESH"
    except Exception as e: logger.error(f"Fetch Error: {e}"); return []
    return []

def send_discord_alert(webhook, title, budget, desc, link, cat):
    payload = {
        "embeds": [{
            "title": f"New Job: {title}",
            "url": link,
            "color": 3066993,
            "fields": [
                {"name": "Budget", "value": budget, "inline": True},
                {"name": "Category", "value": cat, "inline": True},
                {"name": "Description", "value": desc[:500] + "..."}
            ]
        }]
    }
    try: requests.post(webhook, json=payload)
    except Exception as e: logger.error(f"Webhook Error: {e}")

def run_scraper_cycle():
    if not os.path.exists("session_data.json"):
        session = refresh_session_data()
    else:
        with open("session_data.json", "r") as f: session = json.load(f)

    if not session: return
    scraper = cloudscraper.create_scraper(browser='chrome')
    
    for category, webhook_url in DISCORD_WEBHOOKS.items():
        logger.info(f"Scanning: {category}")
        current_page = 0
        while current_page < MAX_DEEP_SCAN_PAGES:
            results = fetch_page(scraper, session, category, current_page * 10)
            
            if results == "REFRESH":
                if os.path.exists("session_data.json"): os.remove("session_data.json")
                return

            if not results: break

            new_jobs_count = 0
            for job in results:
                jid = job['id']
                
                # Naya DB Manager logic use ho raha hai
                if DB.is_job_new(jid):
                    title = clean_text(job['title'])
                    desc = clean_text(job.get('description', ''))
                    jt = job.get('jobTile', {}).get('job', {})
                    budget = "N/A"
                    if jt.get('fixedPriceAmount'): budget = f"Fixed: ${jt['fixedPriceAmount']['amount']}"
                    elif jt.get('hourlyBudgetMin'): budget = f"Hourly: ${jt['hourlyBudgetMin']}-${jt['hourlyBudgetMax']}"
                    
                    link = f"https://www.upwork.com/jobs/{jt.get('ciphertext')}"
                    date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                    # Data save karna
                    DB.save_job((jid, title, budget, category, desc, link, date_str))
                    send_discord_alert(webhook_url, title, budget, desc, link, category)
                    new_jobs_count += 1

            logger.info(f"Page {current_page+1}: Found {new_jobs_count} new jobs.")
            if new_jobs_count == 0: current_page += 1
            else: break

            

if __name__ == "__main__":
    logger.info("--- Upwork Jobs Scraper Started ---")
    while True:
        try:
            run_scraper_cycle()
            animated_timer(420) 
        except KeyboardInterrupt: break
        except Exception as e:
            logger.error(f"Loop Error: {e}")
            time.sleep(30)