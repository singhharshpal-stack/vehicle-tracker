import time
import json
import os
import re
import subprocess
from playwright.sync_api import sync_playwright

HOST = "vts." + "kritilabs.com"
LOGIN_URL = "https://" + HOST + "/"
DATA_URL = "https://" + HOST + "/rmvts/transaction"
EMAIL = "dilipsinghrathore1967@gmail.com"
PASSWORD = "nKmliKRqr4"
JSON_FILE = "vehicle_data.json"

def load_existing_data():
    if os.path.exists(JSON_FILE):
        try:
            with open(JSON_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def push_to_github():
    """नए डेटा को सीधे मोबाइल ऐप (GitHub Pages) पर लाइव भेजता है"""
    try:
        subprocess.run(["git", "add", JSON_FILE], check=True)
        subprocess.run(["git", "commit", "-m", "Live GPS update"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["git", "push", "origin", "main"], check=True)
        print("🚀 मोबाइल ऐप (GitHub) पर लाइव अपडेट भेज दिया गया!")
    except Exception as e:
        print("⚠️ GitHub अपलोड में देरी:", e)

def select_100_entries(page):
    try:
        select_box = page.locator("select").first
        if select_box.is_visible():
            select_box.select_option("100")
            page.wait_for_timeout(3000)
            print("-> 100 एंट्रीज़ लोड की गईं!")
    except Exception:
        pass

def parse_dom_data(page):
    raw_text = page.evaluate("() => document.body.innerText || document.body.textContent")
    vehicles_data = load_existing_data()
    
    veh_pattern = re.compile(r'\b[A-Z]{2}\d{2}[A-Z]{1,2}\d{4}\b')
    coord_pattern = re.compile(r'(\d{2}\.\d+)\s*,\s*(\d{2}\.\d+)')
    time_pattern = re.compile(r'\d{2}-\d{2}-\d{4}\s*\|\s*\d{2}:\d{2}')

    clean_text = re.sub(r'\s+', ' ', raw_text)
    matches = list(veh_pattern.finditer(clean_text))
    new_points_added = 0

    for i in range(len(matches)):
        veh_no = matches[i].group(0)
        start_idx = matches[i].start()
        end_idx = matches[i+1].start() if i + 1 < len(matches) else len(clean_text)
        chunk = clean_text[start_idx:end_idx]

        coord_match = coord_pattern.search(chunk)
        time_matches = time_pattern.findall(chunk)

        if coord_match:
            lat = float(coord_match.group(1))
            lng = float(coord_match.group(2))
            gps_time = time_matches[-1] if time_matches else "Unknown"
            
            packet = "Normal"
            if "Ignition Off" in chunk:
                packet = "Ignition Off"
            elif "Ignition On" in chunk:
                packet = "Ignition On"

            if veh_no not in vehicles_data:
                vehicles_data[veh_no] = []

            exists = any(p['time'] == gps_time and abs(p['lat'] - lat) < 0.00001 for p in vehicles_data[veh_no])
            if not exists:
                vehicles_data[veh_no].append({
                    "lat": lat,
                    "lng": lng,
                    "time": gps_time,
                    "packet": packet
                })
                new_points_added += 1

    for veh in vehicles_data:
        vehicles_data[veh].sort(key=lambda x: x['time'], reverse=True)
        vehicles_data[veh] = vehicles_data[veh][:1500]

    return vehicles_data, new_points_added

def run_auto_tracker():
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="chrome", headless=False)
        except Exception:
            browser = p.chromium.launch(headless=False)

        context = browser.new_context(viewport={"width": 1366, "height": 768})
        page = context.new_page()

        print("1. पोर्टल खोल रहे हैं...")
        page.goto(LOGIN_URL, wait_until="networkidle")
        page.wait_for_timeout(2000)

        print("2. ऑटो-लॉगिन कर रहे हैं...")
        page.locator('input[type="email"], input[placeholder*="Email"]').first.fill(EMAIL)
        page.locator('input[type="password"]').first.fill(PASSWORD)
        page.locator('button:has-text("Sign In")').click()
        page.wait_for_timeout(5000)

        print("3. ट्रांजैक्शन पेज पर जा रहे हैं...")
        page.goto(DATA_URL, wait_until="networkidle")
        page.wait_for_timeout(4000)
        select_100_entries(page)

        while True:
            try:
                if "Sign In" in page.evaluate("() => document.body.innerText"):
                    page.locator('input[type="email"], input[placeholder*="Email"]').first.fill(EMAIL)
                    page.locator('input[type="password"]').first.fill(PASSWORD)
                    page.locator('button:has-text("Sign In")').click()
                    page.wait_for_timeout(5000)
                    page.goto(DATA_URL, wait_until="networkidle")
                    page.wait_for_timeout(4000)
                    select_100_entries(page)

                page.wait_for_function("() => /\\d{2}\\.\\d+\\s*,\\s*\\d{2}\\.\\d+/.test(document.body.innerText)", timeout=15000)
                vehicles_data, added = parse_dom_data(page)

                if vehicles_data:
                    with open(JSON_FILE, "w", encoding="utf-8") as f:
                        json.dump(vehicles_data, f, indent=4, ensure_ascii=False)
                    
                    summary = {k: len(v) for k, v in vehicles_data.items()}
                    print(f"[{time.strftime('%H:%M:%S')}] ✅ डेटा अपडेट! नए: {added} | कुल: {summary}")
                    push_to_github()

            except Exception as e:
                print(f"[{time.strftime('%H:%M:%S')}] ⚠️ अगले साइकिल में फिर कोशिश होगी...")

            print("अगला अपडेट 2 मिनट बाद होगा...\n")
            time.sleep(120)
            page.goto(DATA_URL, wait_until="networkidle")
            page.wait_for_timeout(4000)
            select_100_entries(page)

if __name__ == "__main__":
    run_auto_tracker()