import requests
import json
import base64
from datetime import datetime, timedelta, timezone

LOGIN_URL = base64.b64decode("aHR0cHM6Ly9pb2NyYW1zYXBpLmtyaXRpbGFicy5jb20vdXNlci9sb2dpbg==").decode()
DATA_URL = base64.b64decode("aHR0cHM6Ly92dHNhcGkua3JpdGlsYWJzLmNvbS9yZXBvcnQvcm12dHMvdHJhbnNhY3Rpb24vbGlzdA==").decode()
ORIGIN_URL = base64.b64decode("aHR0cHM6Ly92dHMua3JpdGlsYWJzLmNvbQ==").decode()

EMAIL = "dilipsinghrathore1967@gmail.com"
PASSWORD = "nKmliKRqr4"
JSON_FILE = "vehicle_data.json"

# असली Chrome ब्राउज़र के पूरे हेडर्स (ताकि 406 एरर न आए)
HEADERS = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "en-IN,en-GB;q=0.9,en-US;q=0.8,en;q=0.7,hi;q=0.6",
    "content-type": "application/json",
    "origin": ORIGIN_URL,
    "priority": "u=1, i",
    "referer": ORIGIN_URL + "/",
    "sec-ch-ua": '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-site",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
}

def extract_token(obj):
    if isinstance(obj, str) and obj.startswith("eyJ"):
        return obj
    if isinstance(obj, dict):
        for v in obj.values():
            res = extract_token(v)
            if res:
                return res
    if isinstance(obj, list):
        for item in obj:
            res = extract_token(item)
            if res:
                return res
    return None

def find_records(obj):
    if isinstance(obj, list) and len(obj) > 0 and isinstance(obj[0], dict):
        if any(k in obj[0] for k in ["vehicleNumber", "coordinates", "latitude", "lat", "imeiNo"]):
            return obj
    if isinstance(obj, dict):
        for v in obj.values():
            res = find_records(v)
            if res:
                return res
    return []

def run_api_sync():
    session = requests.Session()
    print("1. Logging in to:", LOGIN_URL)
    login_payload = {
        "username": EMAIL,
        "password": PASSWORD,
        "loginFrom": "VTSDMS"
    }
    resp = session.post(LOGIN_URL, headers=HEADERS, data=json.dumps(login_payload), timeout=30)
    print("Login status:", resp.status_code)
    if resp.status_code != 200:
        print("Server reply:", resp.text[:300])
    resp.raise_for_status()
    token = extract_token(resp.json())

    if not token:
        raise Exception("Token not found: " + str(resp.text)[:300])

    print("2. Token received! Fetching from:", DATA_URL)
    ist = timezone(timedelta(hours=5, minutes=30))
    now_ist = datetime.now(ist)
    from_ms = int((now_ist - timedelta(hours=24)).timestamp() * 1000)

    data_headers = HEADERS.copy()
    data_headers["authorization"] = f"Bearer {token}"

    data_payload = {
        "fromDate": from_ms,
        "toDate": None,
        "vehicleNumber": None,
        "groundSpeed": None,
        "frameStatus": "",
        "packetTypes": None,
        "imeiNo": None,
        "packetStatus": None,
        "timeZone": "Asia/Calcutta",
        "timeZoneOffset": "+05:30",
        "pageSize": 500,
        "pageNumber": 1
    }

    data_resp = session.post(DATA_URL, headers=data_headers, data=json.dumps(data_payload), timeout=30)
    print("Data status:", data_resp.status_code)
    data_resp.raise_for_status()
    records = find_records(data_resp.json())

    print(f"3. Fetched {len(records)} raw records.")
    vehicles_data = {}

    for rec in records:
        veh_no = rec.get("vehicleNumber") or rec.get("vehicleNo") or "UNKNOWN"
        coords = str(rec.get("coordinates") or "")
        
        lat, lng = None, None
        if "," in coords:
            parts = coords.split(",")
            try:
                lat, lng = float(parts[0].strip()), float(parts[1].strip())
            except ValueError:
                pass
        elif rec.get("latitude") and rec.get("longitude"):
            lat, lng = float(rec["latitude"]), float(rec["longitude"])

        if lat is None or lng is None:
            continue

        raw_time = rec.get("gpsTime") or rec.get("createdOn") or ""
        if isinstance(raw_time, (int, float)) and raw_time > 1000000000000:
            dt = datetime.fromtimestamp(raw_time / 1000, tz=ist)
            gps_time = dt.strftime("%d-%m-%Y | %H:%M")
        else:
            gps_time = str(raw_time)

        packet = str(rec.get("packetType") or rec.get("frameStatus") or "Normal")

        if veh_no not in vehicles_data:
            vehicles_data[veh_no] = []

        if not any(p['time'] == gps_time and abs(p['lat'] - lat) < 0.00001 for p in vehicles_data[veh_no]):
            vehicles_data[veh_no].append({
                "lat": lat,
                "lng": lng,
                "time": gps_time,
                "packet": packet
            })

    for veh in vehicles_data:
        vehicles_data[veh].sort(key=lambda x: x['time'], reverse=True)

    if vehicles_data:
        with open(JSON_FILE, "w", encoding="utf-8") as f:
            json.dump(vehicles_data, f, indent=4, ensure_ascii=False)
        print("SUCCESS! Saved vehicles:", {k: len(v) for k, v in vehicles_data.items()})
    else:
        print("Raw sample:", str(data_resp.json())[:400])
        raise Exception("No valid coordinates parsed.")

if __name__ == "__main__":
    run_api_sync()
