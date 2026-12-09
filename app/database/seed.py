"""Realistic synthetic data. Same seed + same end date = same data."""
import random
from bisect import bisect_left, bisect_right
from datetime import date, timedelta
from decimal import Decimal
from itertools import accumulate

from sqlalchemy import insert, text
from sqlalchemy.engine import Engine

from app.database.models import PAYMENT_METHODS, Customer, Order, OrderItem, Payment, Product

FIRST = ["Aarav", "Aditi", "Ananya", "Arjun", "Diya", "Isha", "Kabir", "Meera", "Neha", "Rohan",
         "Saanvi", "Vihaan", "Priya", "Rahul", "Sneha", "Liam", "Emma", "Noah", "Olivia", "Lucas"]
LAST = ["Sharma", "Patil", "Kulkarni", "Iyer", "Reddy", "Gupta", "Joshi", "Nair", "Mehta", "Das",
        "Smith", "Brown", "Wilson", "Taylor", "Miller"]
PLACES = [("Pune", "India"), ("Mumbai", "India"), ("Bengaluru", "India"), ("Delhi", "India"),
          ("Hyderabad", "India"), ("London", "United Kingdom"), ("New York", "United States"),
          ("Austin", "United States"), ("Singapore", "Singapore"), ("Dubai", "United Arab Emirates")]
PLACE_WEIGHTS = [20, 18, 15, 12, 10, 6, 7, 4, 4, 4]
CATALOG = {
    "Electronics": (["Headphones", "Speaker", "Webcam", "Monitor", "Keyboard", "Mouse"], 700, 15000),
    "Home": (["Lamp", "Cushion Set", "Kettle", "Mixer", "Wall Clock", "Bedsheet"], 300, 5000),
    "Fashion": (["T-Shirt", "Jeans", "Sneakers", "Backpack", "Watch", "Jacket"], 400, 6000),
    "Books": (["Novel", "SQL Handbook", "Python Guide", "Notebook", "Planner", "Atlas"], 150, 900),
    "Sports": (["Yoga Mat", "Dumbbells", "Cricket Bat", "Football", "Bottle", "Racket"], 250, 4000),
}


def generate(end: date, n_customers: int = 2000, n_orders: int = 12000, seed: int = 42) -> dict:
    rng = random.Random(seed)
    start = end - timedelta(days=3 * 365)
    span = (end - start).days

    products = []
    for category, (names, low, high) in CATALOG.items():
        for name in names:
            for variant in ("Classic", "Pro"):
                price = Decimal(rng.randrange(low, high))
                products.append({"product_id": len(products) + 1,
                                 "product_name": f"{name} {variant}",
                                 "category": category, "price": price})

    # The company already has some customers on day one; sign-ups then grow over time.
    existing = n_customers // 10
    signups = [start] * existing + sorted(
        start + timedelta(days=round(span * rng.random() ** 0.8))
        for _ in range(n_customers - existing))
    customers = []
    for i, signup in enumerate(signups, 1):
        first, last = rng.choice(FIRST), rng.choice(LAST)
        city, country = rng.choices(PLACES, weights=PLACE_WEIGHTS)[0]
        customers.append({"customer_id": i, "customer_name": f"{first} {last}",
                          "email": f"{first}.{last}.{i}@example.com".lower(),
                          "signup_date": signup, "city": city, "country": country})

    # Some customers buy more often than others.
    loyalty = list(accumulate(rng.lognormvariate(0, 0.8) for _ in customers))
    popularity = [rng.lognormvariate(0, 0.5) for _ in products]
    # Pick order dates first (business grows slowly), then a customer who had signed up by then.
    order_dates = sorted(start + timedelta(days=round(span * rng.random() ** 0.75))
                         for _ in range(n_orders))

    orders, items, payments = [], [], []
    for order_id, order_date in enumerate(order_dates, 1):
        eligible = bisect_right(signups, order_date)
        pick = bisect_left(loyalty, rng.random() * loyalty[eligible - 1], 0, eligible - 1)
        customer = customers[pick]
        age = (end - order_date).days

        total = Decimal(0)
        for product in rng.choices(products, weights=popularity, k=rng.choices([1, 2, 3, 4], [45, 30, 17, 8])[0]):
            quantity = rng.choices([1, 2, 3, 5], [70, 18, 9, 3])[0]
            items.append({"order_item_id": len(items) + 1, "order_id": order_id,
                          "product_id": product["product_id"], "quantity": quantity,
                          "unit_price": product["price"]})
            total += product["price"] * quantity

        if age <= 3:
            status = rng.choices(["pending", "shipped", "cancelled"], [60, 35, 5])[0]
        elif age <= 10:
            status = rng.choices(["shipped", "completed", "cancelled"], [30, 63, 7])[0]
        else:
            status = rng.choices(["completed", "cancelled"], [92, 8])[0]
        orders.append({"order_id": order_id, "customer_id": customer["customer_id"],
                       "order_date": order_date, "order_status": status, "total_amount": total})

        method = rng.choices(PAYMENT_METHODS, [40, 25, 18, 9, 8])[0]
        pay_date = min(end, order_date + timedelta(days=rng.choice([0, 0, 0, 1])))

        def add_payment(payment_status):
            payments.append({"payment_id": len(payments) + 1, "order_id": order_id,
                             "payment_date": pay_date, "payment_status": payment_status,
                             "payment_method": method, "amount": total})

        if status == "completed":
            if rng.random() < 0.05:
                add_payment("failed")  # failed first attempt, then success
            add_payment("partially_refunded" if rng.random() < 0.04 else "completed")
        elif status == "cancelled":
            add_payment(rng.choice(["failed", "refunded"]))
        else:
            add_payment(rng.choice(["pending", "completed"]))

    return {"customers": customers, "products": products, "orders": orders,
            "order_items": items, "payments": payments}


def load(engine: Engine, data: dict) -> None:
    """Parent tables first so foreign keys are always satisfied. Values are bound parameters."""
    with engine.begin() as conn:
        for model, key in [(Customer, "customers"), (Product, "products"), (Order, "orders"),
                           (OrderItem, "order_items"), (Payment, "payments")]:
            conn.execute(insert(model), data[key])
        conn.execute(text("ANALYZE"))
