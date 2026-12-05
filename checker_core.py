import json
import re
from datetime import datetime
from urllib.parse import parse_qs, urljoin, urlparse
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0 (Linux; Android 10)"})


def extract_session(value):
    if not value:
        return None
    try:
        q = parse_qs(urlparse(value).query)
        for k, v in q.items():
            if k.lower() == "sessionid" and v:
                return v[0]
    except Exception:
        pass
    try:
        m = re.search(r"sessionId=([a-zA-Z0-9]+)", value, re.IGNORECASE)
        return m.group(1) if m else None
    except Exception:
        return None


def fetch_session_advanced():
    probes = [
        "http://connectivitycheck.gstatic.com/generate_204",
        "http://captive.apple.com/hotspot-detect.html",
    ]
    for url in probes:
        try:
            r = session.get(url, timeout=5, allow_redirects=True, verify=False)
        except Exception:
            continue

        p = urlparse(r.url)
        if "gstatic.com" in p.netloc or "apple.com" in p.netloc:
            continue

        portal_base = f"{p.scheme}://{p.netloc}"
        cands = [r.url, r.text]
        cands.extend(h.headers.get("Location", "") for h in r.history)
        cands.extend(h.url for h in r.history)

        for c in cands:
            sid = extract_session(c)
            if sid:
                return portal_base, sid

        if "wifidogAuth" in portal_base:
            macc_url = f"https://{p.netloc}/download/static/maccauth/src/index.html"
            try:
                r_macc = session.get(macc_url, timeout=5, allow_redirects=True, verify=False)
                sid = extract_session(r_macc.url) or extract_session(r_macc.text)
                if sid:
                    return macc_url, sid
            except Exception:
                pass

        try:
            m = re.search(r"(?:self|window)\.location\.href\s*=\s*['\"]([^'\"]+)['\"]", r.text)
            if m:
                nxt = urljoin(r.url, m.group(1))
                r2 = session.get(nxt, timeout=5, allow_redirects=True, verify=False)
                sid = extract_session(r2.url) or extract_session(r2.text)
                if sid:
                    return portal_base, sid
        except Exception:
            pass

    return None, None


def format_date(value):
    if value in (None, "", "unknown"):
        return "မရရှိပါ"
    try:
        if str(value).isdigit():
            ts = int(value)
            if ts > 9999999999:
                ts /= 1000
            return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
        return str(value)
    except Exception:
        return str(value)


def pick(data, keys):
    if not isinstance(data, dict):
        return None
    for key in keys:
        value = data.get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def check_voucher_code(portal_base, session_id, code):
    host = urlparse(portal_base).netloc
    url = f"https://{host}/api/auth/voucher/?lang=en_US"
    headers = {
        "Content-Type": "application/json",
        "Origin": f"https://{host}",
    }
    payload = {
        "accessCode": code,
        "sessionId": session_id,
        "apiVersion": 1,
        "authCode": "ABCD",
    }

    try:
        response = session.post(url, json=payload, headers=headers, timeout=10, verify=False)
        response.raise_for_status()
        raw = response.text
        low = raw.lower()

        if not (
            '"success":true' in low
            or '"authresult":"1"' in low
            or "logonurl" in low
        ):
            if "request limited" in low or "too many" in low or "blocked" in low:
                return ("RATE_LIMIT", code, "ခဏစောင့်ပြီး နောက်မှ ပြန်စစ်ပါ။")
            if "sta" in low:
                return ("LIMITED", code, "LIMITED")
            return ("INVALID", code, "INVALID")

        try:
            body = json.loads(raw)
        except ValueError:
            body = {}

        result = body.get("result", {})
        if not isinstance(result, dict):
            result = {}

        balance_result = {}
        try:
            balance_url = f"https://{host}/api/auth/balance/getBalance/{session_id}"
            balance_response = session.get(balance_url, headers=headers, timeout=10, verify=False)
            if balance_response.ok:
                balance_body = balance_response.json()
                candidate = balance_body.get("result", {})
                if isinstance(candidate, dict):
                    balance_result = candidate
        except (requests.RequestException, ValueError, TypeError):
            pass

        merged = {
            **result,
            **{k: v for k, v in balance_result.items() if v not in (None, "", [], {})},
        }

        plan = pick(merged, ["profileName", "planName", "packageName", "profile"]) or "မရရှိပါ"
        duration = pick(result, ["totalMinutes", "durationMinutes", "planMinutes", "minutes", "validityMinutes"])
        duration_text = "မရရှိပါ" if duration is None else f"{duration} မိနစ်"

        balance = pick(merged, [
            "remainingMinutes", "remainMinutes", "balanceMinutes",
            "leftMinutes", "remainingTime", "remainTime",
            "balance", "remain",
        ])
        if balance is None:
            balance_text = "မရရှိပါ"
        elif isinstance(balance, (int, float)):
            balance_text = f"{balance} မိနစ်"
        else:
            balance_text = str(balance)

        expiry = pick(merged, ["expireTime", "expiredTime", "endTime", "expiresAt", "expiryTime", "validUntil"])
        expiry_text = format_date(expiry)

        return (
            "VALID",
            code,
            f"CODE       : {code}\n"
            f"PLAN       : {plan}\n"
            f"DURATION   : {duration_text}\n"
            f"BALANCE    : {balance_text}\n"
            f"EXPIRES AT : {expiry_text}\n"
            f"CHECKED AT : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        )

    except requests.RequestException as exc:
        return ("ERROR", code, f"ERROR: {str(exc)[:100]}")


def check_codes_batch(raw_input):
    portal_url, session_id = fetch_session_advanced()
    if not portal_url or not session_id:
        return ["[-] Wi-Fi Portal သို့မဟုတ် Session မတွေ့ပါ။"]

    codes = [item for item in re.split(r"[,\s]+", (raw_input or "").strip()) if item]
    if not codes:
        return ["[!] Voucher Code တစ်ခုခု ထည့်ပါ။"]

    lines = [f"[+] Portal: {portal_url[:60]}"]
    for idx, code in enumerate(codes, 1):
        status, c, detail = check_voucher_code(portal_base=portal_url, session_id=session_id, code=code) if False else check_voucher_code(portal_url, session_id, code)
        if status == "VALID":
            lines.append(f"[{idx}/{len(codes)}] ✓ VALID VOUCHER\n{detail}\n" + "-" * 32)
        elif status == "LIMITED":
            lines.append(f"[{idx}/{len(codes)}] LIMITED: {c}")
        elif status == "RATE_LIMIT":
            lines.append(f"[{idx}/{len(codes)}] RATE LIMIT ({c}): {detail}")
        elif status == "ERROR":
            lines.append(f"[{idx}/{len(codes)}] {detail}")
        else:
            lines.append(f"[{idx}/{len(codes)}] INVALID: {c}")

    return lines
