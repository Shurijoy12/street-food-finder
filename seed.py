from db import db_cursor

vendors = [
    {"name": "Tasty Tacos", "food_type": "Mexican", "dietary_tags": ["halal"], "latitude": 40.7138, "longitude": -74.0030, "is_truck": 1},
    {"name": "Vegan Delights", "food_type": "Vegan", "dietary_tags": ["vegan","gluten-free"], "latitude": 40.7112, "longitude": -74.0100, "is_truck": 0},
    {"name": "Curry Corner", "food_type": "Indian", "dietary_tags": ["halal","gluten-free"], "latitude": 40.7155, "longitude": -74.0052, "is_truck": 1},
]

ratings = [
    {"vendor_id": 1, "rating": 5, "comment": "Legendary tacos!"},
    {"vendor_id": 1, "rating": 4, "comment": "Great sauces."},
    {"vendor_id": 2, "rating": 5, "comment": "Amazing vegan bowls."},
    {"vendor_id": 3, "rating": 3, "comment": "Good but a bit spicy."},
]

def run():
    with db_cursor() as cur:
        for v in vendors:
            cur.execute("""
                INSERT INTO vendors (name, food_type, dietary_tags, latitude, longitude, is_truck)
                VALUES (%s,%s,%s,%s,%s,%s)
            """, (
                v["name"],
                v["food_type"],
                ",".join(v["dietary_tags"]) if v["dietary_tags"] else None,
                v["latitude"], v["longitude"], v["is_truck"]
            ))

        for r in ratings:
            cur.execute("""
                INSERT INTO ratings (vendor_id, rating, comment)
                VALUES (%s, %s, %s)
            """, (r["vendor_id"], r["rating"], r["comment"]))

    print("Seed data inserted.")

if __name__ == "__main__":
    run()
