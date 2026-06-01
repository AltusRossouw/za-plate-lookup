import json
import os
import random
import re
import string
import requests
from flask import Flask, jsonify, render_template, request
from datetime import datetime, timedelta

app = Flask(__name__)

PAYCITY_BASE = "https://www.paycity.co.za"
import os

_creds_file = os.path.join(os.path.dirname(__file__), "creds.json")
if os.path.exists(_creds_file):
    with open(_creds_file) as f:
        CREDENTIALS = json.load(f)
else:
    CREDENTIALS = {
        "Username": os.environ.get("PAYCITY_USER", ""),
        "Password": os.environ.get("PAYCITY_PASS", ""),
        "RememberMe": False,
    }

session = requests.Session()
csrf_token = None
auth_expiry = None


def _rand_uuid():
    return "".join(random.choices(string.hexdigits.lower(), k=8)) + "-" + \
           "".join(random.choices(string.hexdigits.lower(), k=4)) + "-4" + \
           "".join(random.choices(string.hexdigits.lower(), k=3)) + "-" + \
           "".join(random.choices(string.hexdigits.lower(), k=4)) + "-" + \
           "".join(random.choices(string.hexdigits.lower(), k=12))


def _needs_auth():
    return auth_expiry is None or datetime.now() >= auth_expiry


def ensure_auth():
    global csrf_token, auth_expiry

    if csrf_token and not _needs_auth():
        return True

    landing = session.get(f"{PAYCITY_BASE}/Login", timeout=15)
    landing.raise_for_status()

    m = re.search(r'name="__RequestVerificationToken".*?value="([^"]+)"', landing.text)
    if not m:
        raise Exception("Could not extract CSRF token")
    csrf_token = m.group(1)

    auth_headers = {
        "Content-Type": "application/json;charset=UTF-8",
        "Accept": "application/json, text/plain, */*",
        "Referer": f"{PAYCITY_BASE}/Login",
        "Origin": PAYCITY_BASE,
        "RequestVerificationToken": csrf_token,
        "wl-pc": "AE7837ED-7DA2-488C-8B2F-502A3441AA80",
        "pcc-platform": "Site-Chrome-100",
        "pcc-log-trace": _rand_uuid(),
        "X-Requested-With": "XMLHttpRequest",
    }

    resp = session.post(
        f"{PAYCITY_BASE}/API/Account/Login",
        json=CREDENTIALS, headers=auth_headers, timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    if not data.get("Success"):
        raise Exception(f"Login failed: {data.get('Message', '?')}")
    auth_expiry = datetime.now() + timedelta(minutes=55)
    return True


def _api_headers():
    return {
        "Content-Type": "application/json",
        "Referer": f"{PAYCITY_BASE}/MyServices",
        "RequestVerificationToken": csrf_token,
    }


def _api_get(path):
    ensure_auth()
    resp = session.get(f"{PAYCITY_BASE}{path}", headers=_api_headers(), timeout=30)
    resp.raise_for_status()
    return resp.json()


def _api_post(path, body=None):
    ensure_auth()
    resp = session.post(f"{PAYCITY_BASE}{path}", json=body or {}, headers=_api_headers(), timeout=30)
    resp.raise_for_status()
    return resp.json()


# ── JIS vehicle lookups ──

def jis_lookup(plate):
    return _api_post(f"/API/UserVehicles/JISVehicleLookup?vehicleLicenseNumber={plate}")


def jis_batch_lookup(plates):
    return _api_post("/API/UserVehicles/MultiJISVehicleLookup", plates)


def jis_person_lookup(id_number):
    return _api_post(f"/API/UserVehicles/JISPersonLookup?identificationNumber={id_number}")


# ── formatting ──

def format_vehicle_data(raw):
    if not raw or not raw.get("Data"):
        return None
    data = raw["Data"]
    enatis = data.get("EnatisResults", {})
    x1001 = enatis.get("x1001Response") or {}
    owner = x1001.get("Owner", {})
    vehicle = x1001.get("VehicleDet") or {}
    per_det = owner.get("PerDet", {})
    per_id = per_det.get("PerId", {})
    post_addr = per_det.get("PostAddr", {})
    rel_det = owner.get("RelDet", {})

    return {
        "found": bool(x1001),
        "is_hot": bool(enatis.get("isHot", False)),
        "owner": {
            "surname": per_id.get("BusOrSurname", ""),
            "initials": per_id.get("Initials", ""),
            "full_name": f"{per_id.get('Initials', '')} {per_id.get('BusOrSurname', '')}".strip(),
            "id_number": per_id.get("IdDocN", ""),
            "id_type": (per_id.get("IdDocType") or {}).get("Desc", ""),
            "birth_date": per_det.get("BirthDate", ""),
            "age": per_det.get("Age", ""),
        },
        "address": {
            "line1": post_addr.get("Addr1", ""),
            "line2": post_addr.get("Addr2", ""),
            "line3": post_addr.get("Addr3", ""),
            "line4": post_addr.get("Addr4", ""),
            "postal_code": (post_addr.get("PostalCd") or {}).get("Code", ""),
            "postal_desc": (post_addr.get("PostalCd") or {}).get("Desc", ""),
        },
        "ownership": {
            "status": (rel_det.get("CurrStat") or {}).get("Desc", ""),
            "start_date": rel_det.get("RelStartD", ""),
            "nat_status": (rel_det.get("StatNat") or {}).get("Desc", ""),
        },
        "vehicle": {
            "plate": vehicle.get("LicN", ""),
            "registration": vehicle.get("MvRegN", ""),
            "make": (vehicle.get("Make") or {}).get("Desc", ""),
            "model": (vehicle.get("ModelName") or {}).get("Desc", ""),
            "color": (vehicle.get("MainColour") or {}).get("Desc", ""),
            "category": (vehicle.get("MvCat") or {}).get("Desc", ""),
            "body_type": (vehicle.get("MvDesc") or {}).get("Desc", ""),
            "fuel_type": (vehicle.get("FuelType") or {}).get("Desc", ""),
            "engine_capacity": vehicle.get("EngineDisp", ""),
            "engine_number": vehicle.get("EngineN", ""),
            "power_kw": vehicle.get("NetPower", ""),
            "tare": vehicle.get("Tare", ""),
            "gvm": vehicle.get("Gvm", ""),
            "vin": vehicle.get("VinOrChassis", ""),
            "usage": (vehicle.get("MvUsage") or {}).get("Desc", ""),
        },
        "license": {
            "expiry_date": vehicle.get("MvLicExpiryD", ""),
            "change_date": vehicle.get("MvLicChgD", ""),
            "reg_date": vehicle.get("MvRegtD", ""),
            "reg_authority": (vehicle.get("RegAuthOfLic") or {}).get("Desc", ""),
            "status": (vehicle.get("MvState") or {}).get("Desc", ""),
            "roadworthy": (vehicle.get("RwStat") or {}).get("Desc", ""),
            "roadworthy_test_date": vehicle.get("RwTstStatD", ""),
            "life_status": (vehicle.get("MvLifeStat") or {}).get("Desc", ""),
            "previous_plate": vehicle.get("PrevLicN", ""),
        },
    }


# ── routes ──

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/profile")
def api_profile():
    try:
        return jsonify(_api_get("/API/Account/CurrentUser"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/notifications")
def api_notifications():
    try:
        return jsonify(_api_get("/API/Notifications/GetHistory"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/lookup/<plate>")
def api_lookup(plate):
    try:
        raw = jis_lookup(plate.strip().upper())
        fmt = format_vehicle_data(raw)
        if fmt is None:
            return jsonify({"success": False, "error": "API returned no data"})
        return jsonify({"success": True, "data": fmt})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/batch", methods=["POST"])
def api_batch():
    body = request.get_json(silent=True) or {}
    plates = body.get("plates", [])
    if not plates:
        return jsonify({"success": False, "error": "No plates"}), 400
    try:
        raw = jis_batch_lookup(plates)
        results = []
        for item in raw.get("Data", []):
            fmt = format_vehicle_data({"Data": item.get("JISResponse", {})})
            if fmt:
                fmt["plate_queried"] = item.get("VehicleRegistrationNumber", "")
                fmt["is_invalid"] = item.get("IsInvalidVehicle", False)
                fmt["error_message"] = item.get("errorMessage", "")
            results.append(fmt)
        return jsonify({"success": True, "data": results})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/person/<id_number>")
def api_person(id_number):
    try:
        data = jis_person_lookup(id_number.strip())
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/regional-services")
def api_regional_services():
    try:
        return jsonify(_api_get("/API/Fines/FindRegionalServices"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/makes")
def api_makes():
    try:
        return jsonify(_api_get("/API/Lookups/GetMakes"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/models/<int:make_id>")
def api_models(make_id):
    try:
        return jsonify(_api_get(f"/API/Lookups/GetModels?makeID={make_id}"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/provinces")
def api_provinces():
    try:
        return jsonify(_api_get("/API/Lookups/GetProvinces"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/vehicle-types")
def api_vehicle_types():
    try:
        return jsonify(_api_get("/API/Lookups/GetVehicleTypes"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/local-authorities")
def api_local_authorities():
    try:
        return jsonify(_api_get("/API/Lookups/LocalAuthorities"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/subscription-packages")
def api_subscription_packages():
    try:
        return jsonify(_api_get("/API/Subscriptions/SubscriptionPackages"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/fine-regions")
def api_fine_regions():
    try:
        return jsonify(_api_get("/API/Lookups/MunicipalAccountProviders"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/fines/ids")
def api_fine_ids():
    try:
        return jsonify(_api_get("/API/Fines/ID"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/fines/check", methods=["POST"])
def api_fines_check():
    body = request.get_json(silent=True) or {}
    id_number = body.get("idNumber", "")
    services = body.get("services", [])
    if not id_number or not services:
        return jsonify({"success": False, "error": "idNumber and services required"}), 400
    results = {}
    for svc in services:
        try:
            data = _api_post("/API/Fines/UserCollection", {"IDNumber": id_number, "ServiceName": svc})
            infringements = (data.get("Data") or {}).get("Infringements") or []
            results[svc] = infringements
        except Exception as e:
            results[svc] = {"error": str(e)}
    return jsonify({"success": True, "data": results})


@app.route("/api/drivers-licence")
def api_drivers_licence():
    try:
        return jsonify(_api_get("/API/DriversLicence/GetCollection"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/payment-history")
def api_payment_history():
    try:
        return jsonify(_api_post("/API/Payments/UserHistory"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/user-vehicles")
def api_user_vehicles():
    try:
        return jsonify(_api_get("/API/UserVehicles/GetCollection"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    print("Authenticating with PayCity...")
    try:
        ensure_auth()
        print("Authentication successful!")
    except Exception as e:
        print(f"Warning: {e}")
    app.run(host="0.0.0.0", port=5050, debug=False)
