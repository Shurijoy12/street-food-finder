import math
import os
from flask import Flask, request, jsonify, abort, render_template
from flask_cors import CORS
from dotenv import load_dotenv
from db import db_cursor

load_dotenv()
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this")
CORS(app, resources={r"/*": {"origins": "*"}})

# ---------- Helpers ----------
def to_float(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default

def to_int(v, default=None):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default

def ok(data=None, **extra):
    payload = {"success": True, "data": data}
    payload.update(extra)
    return jsonify(payload)

def err(message, code=400):
    resp = jsonify({"success": False, "error": message})
    resp.status_code = code
    return resp

def parse_tags(tags):
    # Accept list ["vegan","halal"] or comma string "vegan,halal"
    if tags is None:
        return None
    if isinstance(tags, list):
        return ",".join(tags)
    return ",".join([t.strip() for t in str(tags).split(",") if t.strip()])

# ---------- Vendors ----------

@app.route('/')
def home():
    return render_template('landing.html')

@app.route('/preview')
def preview():
    return render_template('preview.html')

@app.get("/vendors")
def list_vendors():
    """
    Query params:
      q: search (name or food_type)
      dietary: comma list e.g. vegan,halal
      is_truck: 0/1
      lat, lng, radius_km: for 'near me' search (Haversine)
      page, page_size
    """
    q = request.args.get("q")
    dietary = request.args.get("dietary")
    is_truck = request.args.get("is_truck")
    lat = to_float(request.args.get("lat"))
    lng = to_float(request.args.get("lng"))
    radius_km = to_float(request.args.get("radius_km"))
    page = max(to_int(request.args.get("page"), 1), 1)
    page_size = min(max(to_int(request.args.get("page_size"), 50), 1), 200)
    offset = (page - 1) * page_size

    where = []
    params = []

    if q:
        where.append("(name LIKE %s OR food_type LIKE %s)")
        like = f"%{q}%"
        params.extend([like, like])

    if dietary:
        # MySQL SET can be matched with FIND_IN_SET for CSV input
        tags = [t.strip() for t in dietary.split(",") if t.strip()]
        for t in tags:
            where.append(f"FIND_IN_SET(%s, dietary_tags) > 0")
            params.append(t)

    if is_truck in ("0", "1"):
        where.append("is_truck = %s")
        params.append(int(is_truck))

    # Base select with avg rating
    base = """
        SELECT v.id, v.name, v.food_type, v.dietary_tags, v.latitude, v.longitude, v.is_truck,
               COALESCE(AVG(r.rating), 0) AS avg_rating,
               COUNT(r.id) AS ratings_count
        FROM vendors v
        LEFT JOIN ratings r ON r.vendor_id = v.id
    """

    group = " GROUP BY v.id"
    having = ""
    order = " ORDER BY avg_rating DESC, v.id DESC"
    limit = " LIMIT %s OFFSET %s"

    # Near me: filter by radius using Haversine (in SQL)
    if lat is not None and lng is not None and radius_km is not None:
        distance_expr = """
            (6371 * ACOS(
                COS(RADIANS(%s)) * COS(RADIANS(v.latitude)) *
                COS(RADIANS(v.longitude) - RADIANS(%s)) +
                SIN(RADIANS(%s)) * SIN(RADIANS(v.latitude))
            ))
        """
        select = f"SELECT *, {distance_expr} AS distance_km FROM ( " + base
        end = group
        if where:
            select += " WHERE " + " AND ".join(where)
        select += end + " ) as t"
        having = " HAVING distance_km <= %s"
        order = " ORDER BY distance_km ASC"
        sql = select + having + order + limit

        full_params = [lat, lng, lat] + params + [radius_km, page_size, offset]
        with db_cursor() as cur:
            cur.execute(sql, full_params)
            rows = cur.fetchall()

        # count total (approximate by ignoring pagination)
        count_sql = "SELECT COUNT(*) AS total FROM vendors v"
        if where:
            count_sql += " WHERE " + " AND ".join(where)
        with db_cursor() as cur:
            cur.execute(count_sql, params)
            total = cur.fetchone()["total"]
        return ok(rows, page=page, page_size=page_size, total=total)

    # Not a near-me query
    sql = base
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += group + order + limit

    with db_cursor() as cur:
        cur.execute(sql, params + [page_size, offset])
        rows = cur.fetchall()

    with db_cursor() as cur:
        cur.execute("SELECT COUNT(*) AS total FROM vendors v" + (" WHERE " + " AND ".join(where) if where else ""), params)
        total = cur.fetchone()["total"]

    return ok(rows, page=page, page_size=page_size, total=total)

@app.get("/vendor/<int:vendor_id>")
def get_vendor(vendor_id):
    with db_cursor() as cur:
        cur.execute("""
            SELECT v.*, COALESCE(AVG(r.rating),0) AS avg_rating, COUNT(r.id) AS ratings_count
            FROM vendors v
            LEFT JOIN ratings r ON r.vendor_id = v.id
            WHERE v.id = %s
            GROUP BY v.id
        """, (vendor_id,))
        row = cur.fetchone()
        if not row:
            return err("Vendor not found", 404)
    return ok(row)

@app.post("/vendors")
def create_vendor():
    data = request.get_json(force=True)
    name = data.get("name")
    food_type = data.get("food_type", "")
    dietary_tags = parse_tags(data.get("dietary_tags"))
    lat = to_float(data.get("latitude"))
    lng = to_float(data.get("longitude"))
    is_truck = 1 if data.get("is_truck") else 0

    if not name or lat is None or lng is None:
        return err("name, latitude, longitude are required", 400)

    with db_cursor() as cur:
        cur.execute("""
            INSERT INTO vendors (name, food_type, dietary_tags, latitude, longitude, is_truck)
            VALUES (%s,%s,%s,%s,%s,%s)
        """, (name, food_type, dietary_tags, lat, lng, is_truck))
        cur.execute("SELECT LAST_INSERT_ID() AS id")
        vid = cur.fetchone()["id"]

    return ok({"id": vid}, created=True)

@app.patch("/vendor/<int:vendor_id>")
def update_vendor(vendor_id):
    data = request.get_json(force=True)
    fields = []
    params = []

    for key, col in {
        "name": "name",
        "food_type": "food_type",
        "dietary_tags": "dietary_tags",
        "latitude": "latitude",
        "longitude": "longitude",
        "is_truck": "is_truck",
    }.items():
        if key in data:
            value = data[key]
            if key == "dietary_tags":
                value = parse_tags(value)
            if key in ("latitude", "longitude"):
                value = to_float(value)
            if key == "is_truck":
                value = 1 if value else 0
            fields.append(f"{col}=%s")
            params.append(value)

    if not fields:
        return err("No fields to update", 400)

    params.append(vendor_id)
    with db_cursor() as cur:
        cur.execute(f"UPDATE vendors SET {', '.join(fields)} WHERE id=%s", tuple(params))
        if cur.rowcount == 0:
            return err("Vendor not found", 404)

    return ok({"id": vendor_id, "updated": True})

@app.delete("/vendor/<int:vendor_id>")
def delete_vendor(vendor_id):
    with db_cursor() as cur:
        cur.execute("DELETE FROM vendors WHERE id=%s", (vendor_id,))
        if cur.rowcount == 0:
            return err("Vendor not found", 404)
    return ok({"id": vendor_id, "deleted": True})

# ---------- Ratings ----------
@app.post("/ratings")
def create_rating():
    data = request.get_json(force=True)
    vendor_id = to_int(data.get("vendor_id"))
    rating = to_int(data.get("rating"))
    comment = data.get("comment", "")

    if not vendor_id or rating is None or not (1 <= rating <= 5):
        return err("vendor_id and rating (1..5) are required", 400)

    with db_cursor() as cur:
        cur.execute("SELECT id FROM vendors WHERE id=%s", (vendor_id,))
        if not cur.fetchone():
            return err("Vendor not found", 404)

        cur.execute(
            "INSERT INTO ratings (vendor_id, rating, comment) VALUES (%s,%s,%s)",
            (vendor_id, rating, comment),
        )
        cur.execute("SELECT LAST_INSERT_ID() AS id")
        rid = cur.fetchone()["id"]

    return ok({"id": rid}, created=True)

@app.get("/ratings")
def list_ratings():
    vendor_id = to_int(request.args.get("vendor_id"))
    if not vendor_id:
        return err("vendor_id is required", 400)

    with db_cursor() as cur:
        cur.execute("SELECT * FROM ratings WHERE vendor_id=%s ORDER BY id DESC", (vendor_id,))
        rows = cur.fetchall()
    return ok(rows)

# ---------- Trucks (real-time-ish) ----------
@app.get("/trucks")
def list_trucks():
    """
    Returns trucks with their latest known location.
    Optional near-me: lat, lng, radius_km
    """
    lat = to_float(request.args.get("lat"))
    lng = to_float(request.args.get("lng"))
    radius_km = to_float(request.args.get("radius_km"))

    # Latest location per truck via subquery
    base = """
        SELECT v.id as vendor_id, v.name, v.food_type, v.dietary_tags, v.is_truck,
               tl.latitude, tl.longitude, tl.updated_at
        FROM vendors v
        JOIN (
            SELECT t1.*
            FROM truck_locations t1
            JOIN (
                SELECT vendor_id, MAX(updated_at) AS max_ts
                FROM truck_locations
                GROUP BY vendor_id
            ) t2
            ON t1.vendor_id = t2.vendor_id AND t1.updated_at = t2.max_ts
        ) tl ON tl.vendor_id = v.id
        WHERE v.is_truck = 1
    """

    params = []
    if lat is not None and lng is not None and radius_km is not None:
        base = f"""
            SELECT *, (6371 * ACOS(
                COS(RADIANS(%s)) * COS(RADIANS(latitude)) *
                COS(RADIANS(longitude) - RADIANS(%s)) +
                SIN(RADIANS(%s)) * SIN(RADIANS(latitude))
            )) AS distance_km
            FROM ({base}) x
            HAVING distance_km <= %s
            ORDER BY distance_km ASC
        """
        params = [lat, lng, lat, radius_km]
    else:
        base += " ORDER BY tl.updated_at DESC"

    with db_cursor() as cur:
        cur.execute(base, params)
        rows = cur.fetchall()
    return ok(rows)

@app.post("/trucks/update")
def update_truck_location():
    """
    Body: { vendor_id: int, latitude: float, longitude: float }
    This simply appends a new location row; latest one is returned by /trucks.
    """
    data = request.get_json(force=True)
    vendor_id = to_int(data.get("vendor_id"))
    lat = to_float(data.get("latitude"))
    lng = to_float(data.get("longitude"))

    if not vendor_id or lat is None or lng is None:
        return err("vendor_id, latitude, longitude are required", 400)

    with db_cursor() as cur:
        # validate vendor is a truck
        cur.execute("SELECT is_truck FROM vendors WHERE id=%s", (vendor_id,))
        v = cur.fetchone()
        if not v:
            return err("Vendor not found", 404)
        if not v["is_truck"]:
            return err("Vendor is not marked as a truck", 400)

        cur.execute(
            "INSERT INTO truck_locations (vendor_id, latitude, longitude) VALUES (%s,%s,%s)",
            (vendor_id, lat, lng),
        )
        cur.execute("SELECT LAST_INSERT_ID() AS id")
        tid = cur.fetchone()["id"]

    return ok({"id": tid, "vendor_id": vendor_id, "latitude": lat, "longitude": lng}, created=True)

# ---------- Health ----------
@app.get("/health")
def health():
    try:
        with db_cursor() as cur:
            cur.execute("SELECT 1 AS ok")
            cur.fetchone()
        return ok({"status": "ok"})
    except Exception as e:
        return err(f"db error: {e}", 500)

# ---------- Run ----------
if __name__ == "__main__":
    app.run(debug=True, port=3000)
