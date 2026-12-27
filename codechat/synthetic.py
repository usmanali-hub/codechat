"""A labelled synthetic codebase for evaluation.

Eight small shop modules (auth, billing, cache, email, inventory,
reports, scheduler, search) written as source strings, plus questions
whose gold answer is a known file + symbol. Vocabulary deliberately
overlaps across modules (tokens, users, orders, email) so first-match
grep has to fail sometimes and ranking has to earn its keep. This is a
wiring test with exact gold labels, not a sample of real-world code:
the README says so next to the numbers.
"""

from __future__ import annotations

from dataclasses import dataclass

AUTH = '''\
"""Authentication: passwords, session tokens, account lockout."""
import hashlib
import secrets
import time

MAX_FAILED_LOGINS = 5
SESSION_TTL_SECONDS = 3600


def hash_password(password, salt):
    """Hash a user password with a per-user salt for storage."""
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 120000)
    return digest.hex()


def verify_password(password, salt, expected_hash):
    """Check a login password against the stored password hash."""
    return secrets.compare_digest(hash_password(password, salt), expected_hash)


def issue_session_token(user_id):
    """Create a signed session token that expires after one hour."""
    token = secrets.token_urlsafe(32)
    return {"user_id": user_id, "token": token,
            "expires_at": time.time() + SESSION_TTL_SECONDS}


def expire_password_reset_tokens(store, now):
    """Delete password reset tokens whose expiry time has passed."""
    expired = [t for t, exp in store.items() if exp < now]
    for token in expired:
        del store[token]
    return len(expired)


def lock_account_after_failed_logins(user, failed_count):
    """Lock a user account once failed login attempts hit the limit."""
    if failed_count >= MAX_FAILED_LOGINS:
        user["locked"] = True
        user["locked_at"] = time.time()
    return user["locked"]


class SessionStore:
    """In-memory store of active login sessions keyed by token."""

    def __init__(self):
        self.sessions = {}

    def create_session(self, user_id):
        """Start a new login session and return its session token."""
        session = issue_session_token(user_id)
        self.sessions[session["token"]] = session
        return session["token"]

    def revoke_session(self, token):
        """Revoke one session token so the user is logged out."""
        return self.sessions.pop(token, None) is not None
'''

BILLING = '''\
"""Billing: invoices, discounts, card charges, refunds."""
import time

TAX_RATE = 0.08


def calculate_invoice_total(line_items, tax_rate=TAX_RATE):
    """Sum invoice line items and add sales tax to get the total."""
    subtotal = sum(item["price"] * item["quantity"] for item in line_items)
    return round(subtotal * (1 + tax_rate), 2)


def apply_discount_code(total, code, discount_table):
    """Apply a percentage discount code to an invoice total."""
    percent = discount_table.get(code, 0)
    return round(total * (1 - percent / 100), 2)


def charge_credit_card(card_token, amount_cents, currency="usd"):
    """Charge a customer's credit card through the payment gateway."""
    if amount_cents <= 0:
        raise ValueError("charge amount must be positive")
    return {"charge_id": "ch_" + card_token[-6:], "amount": amount_cents,
            "currency": currency, "status": "succeeded"}


def refund_payment(charge_id, amount_cents, reason):
    """Refund part or all of a previous card charge to the customer."""
    return {"refund_id": "re_" + charge_id[-6:], "amount": amount_cents,
            "reason": reason, "refunded_at": time.time()}


class Invoice:
    """A customer invoice with line items and a payment status."""

    def __init__(self, customer_id):
        self.customer_id = customer_id
        self.line_items = []
        self.paid = False

    def add_line_item(self, description, price, quantity=1):
        """Append one priced line item to this invoice."""
        self.line_items.append(
            {"description": description, "price": price, "quantity": quantity})

    def total_due(self):
        """Return the amount still due on this invoice including tax."""
        if self.paid:
            return 0.0
        return calculate_invoice_total(self.line_items)
'''

CACHE = '''\
"""Caching: LRU cache, expiry eviction, cache keys."""
import time
from collections import OrderedDict

DEFAULT_TTL_SECONDS = 300


class LRUCache:
    """Least-recently-used cache with a fixed maximum size."""

    def __init__(self, capacity=128):
        self.capacity = capacity
        self.entries = OrderedDict()

    def get(self, key):
        """Return a cached value and mark the key as recently used."""
        if key not in self.entries:
            return None
        self.entries.move_to_end(key)
        return self.entries[key][0]

    def put(self, key, value, ttl=DEFAULT_TTL_SECONDS):
        """Store a value, evicting the least recently used entry if full."""
        self.entries[key] = (value, time.time() + ttl)
        self.entries.move_to_end(key)
        while len(self.entries) > self.capacity:
            self.entries.popitem(last=False)


def evict_expired_entries(cache, now):
    """Remove cache entries whose time-to-live has expired."""
    expired = [k for k, (_, exp) in cache.entries.items() if exp < now]
    for key in expired:
        del cache.entries[key]
    return len(expired)


def cache_key_for_product(product_id, locale):
    """Build the cache key for a product page in one locale."""
    return f"product:{product_id}:{locale}"


def warm_product_cache(cache, products):
    """Preload popular product pages into the cache at startup."""
    for product in products:
        cache.put(cache_key_for_product(product["id"], "en"), product)
    return len(products)
'''

EMAILER = '''\
"""Email: welcome mail, receipts, reset mail, bounce handling."""

FROM_ADDRESS = "shop@example.com"


def send_welcome_email(user, mailer):
    """Send the welcome email to a newly registered user."""
    subject = "Welcome to the shop"
    body = f"Hi {user['name']}, thanks for creating an account."
    return mailer.send(FROM_ADDRESS, user["email"], subject, body)


def render_receipt_template(order):
    """Render the plain-text receipt email body for one order."""
    lines = [f"Receipt for order {order['id']}"]
    for item in order["items"]:
        lines.append(f"{item['name']}: {item['price']}")
    lines.append(f"Total: {order['total']}")
    return "\\n".join(lines)


def queue_password_reset_email(user, reset_token, queue):
    """Queue a password reset email containing the reset link token."""
    message = {"to": user["email"], "subject": "Reset your password",
               "body": f"Use this token to reset: {reset_token}"}
    queue.append(message)
    return len(queue)


def handle_bounced_message(event, user_store):
    """Mark a user email address as undeliverable after a bounce."""
    user = user_store.get(event["email"])
    if user is not None:
        user["email_bounced"] = True
    return user is not None


def unsubscribe_user_from_newsletter(user):
    """Remove a user from the marketing newsletter mailing list."""
    user["newsletter"] = False
    return user["email"]
'''

INVENTORY = '''\
"""Inventory: stock reservation, warehouse quantities, alerts."""

LOW_STOCK_THRESHOLD = 5


def reserve_stock(product_id, quantity, stock):
    """Reserve stock for an order so it cannot be sold twice."""
    if stock.get(product_id, 0) < quantity:
        return False
    stock[product_id] -= quantity
    return True


def release_reservation(product_id, quantity, stock):
    """Return reserved stock to the shelf when an order is cancelled."""
    stock[product_id] = stock.get(product_id, 0) + quantity
    return stock[product_id]


def low_stock_alerts(stock, threshold=LOW_STOCK_THRESHOLD):
    """List products whose warehouse stock fell below the threshold."""
    return [pid for pid, qty in stock.items() if qty < threshold]


def adjust_warehouse_quantity(product_id, delta, stock, reason):
    """Adjust a warehouse quantity after a stock count or damage report."""
    stock[product_id] = max(0, stock.get(product_id, 0) + delta)
    return {"product_id": product_id, "quantity": stock[product_id],
            "reason": reason}
'''

REPORTS = '''\
"""Reports: revenue summaries, CSV export, best sellers."""
import csv
import io


def monthly_revenue_report(orders, month):
    """Total revenue and order count for one calendar month."""
    selected = [o for o in orders if o["month"] == month]
    return {"month": month, "orders": len(selected),
            "revenue": sum(o["total"] for o in selected)}


def export_orders_to_csv(orders):
    """Export orders as CSV text with one row per order."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["order_id", "customer", "total"])
    for order in orders:
        writer.writerow([order["id"], order["customer"], order["total"]])
    return buffer.getvalue()


def top_selling_products(orders, limit=10):
    """Rank products by units sold across all orders, best first."""
    sold = {}
    for order in orders:
        for item in order["items"]:
            sold[item["name"]] = sold.get(item["name"], 0) + item["quantity"]
    ranked = sorted(sold.items(), key=lambda pair: -pair[1])
    return ranked[:limit]


def refund_rate_by_month(orders, refunds):
    """Share of each month's orders that were later refunded."""
    rates = {}
    for order in orders:
        month = order["month"]
        total, refunded = rates.get(month, (0, 0))
        rates[month] = (total + 1, refunded + (order["id"] in refunds))
    return {m: r / t for m, (t, r) in rates.items()}
'''

SCHEDULER = '''\
"""Scheduler: nightly backups, job retries, digest timing."""

MAX_JOB_RETRIES = 3


def schedule_nightly_backup(hour, registry):
    """Register the nightly database backup job at the given hour."""
    registry.append({"job": "backup", "hour": hour, "daily": True})
    return registry[-1]


def retry_failed_jobs(jobs, runner):
    """Retry failed background jobs up to the maximum retry count."""
    retried = 0
    for job in jobs:
        while job["status"] == "failed" and job["attempts"] < MAX_JOB_RETRIES:
            job["attempts"] += 1
            job["status"] = runner(job)
            retried += 1
    return retried


def cron_expression_for_weekly_digest(weekday, hour):
    """Build the cron expression for the weekly email digest schedule."""
    return f"0 {hour} * * {weekday}"


def cancel_scheduled_job(job_id, registry):
    """Remove one scheduled job from the registry by its job id."""
    before = len(registry)
    registry[:] = [j for j in registry if j.get("id") != job_id]
    return len(registry) < before
'''

SEARCH = '''\
"""Search: product indexing, keyword search, spelling suggestions."""


def index_product_document(index, product):
    """Add one product document to the search index by its keywords."""
    for word in product["name"].lower().split():
        index.setdefault(word, []).append(product["id"])
    return len(index)


def search_products_by_keyword(index, keyword):
    """Return product ids whose indexed keywords match the search term."""
    return list(index.get(keyword.lower(), []))


def suggest_spelling_correction(keyword, vocabulary):
    """Suggest the closest vocabulary word for a misspelled keyword."""
    candidates = [w for w in vocabulary if w[0] == keyword[0]]
    if not candidates:
        return None
    return min(candidates, key=lambda w: abs(len(w) - len(keyword)))


def rank_results_by_popularity(product_ids, sales):
    """Order search results by how many units each product has sold."""
    return sorted(product_ids, key=lambda pid: -sales.get(pid, 0))
'''

FIXTURE_SOURCES: dict[str, str] = {
    "shop/auth.py": AUTH,
    "shop/billing.py": BILLING,
    "shop/cache.py": CACHE,
    "shop/emailer.py": EMAILER,
    "shop/inventory.py": INVENTORY,
    "shop/reports.py": REPORTS,
    "shop/scheduler.py": SCHEDULER,
    "shop/search.py": SEARCH,
}


@dataclass(frozen=True)
class LabelledQuestion:
    question: str
    path: str
    symbol: str


QUESTIONS: list[LabelledQuestion] = [
    LabelledQuestion("How is a user password hashed for storage?",
                     "shop/auth.py", "hash_password"),
    LabelledQuestion("Where is a login password checked against the stored hash?",
                     "shop/auth.py", "verify_password"),
    LabelledQuestion("How is a session token issued and when does it expire?",
                     "shop/auth.py", "issue_session_token"),
    LabelledQuestion("What deletes password reset tokens after their expiry?",
                     "shop/auth.py", "expire_password_reset_tokens"),
    LabelledQuestion("When does an account get locked after failed logins?",
                     "shop/auth.py", "lock_account_after_failed_logins"),
    LabelledQuestion("How is a new login session created in the session store?",
                     "shop/auth.py", "SessionStore.create_session"),
    LabelledQuestion("How do we revoke a session token to log a user out?",
                     "shop/auth.py", "SessionStore.revoke_session"),
    LabelledQuestion("How is the invoice total calculated with sales tax?",
                     "shop/billing.py", "calculate_invoice_total"),
    LabelledQuestion("Where is a percentage discount code applied to a total?",
                     "shop/billing.py", "apply_discount_code"),
    LabelledQuestion("How is a customer credit card charged?",
                     "shop/billing.py", "charge_credit_card"),
    LabelledQuestion("How do we refund a previous card charge?",
                     "shop/billing.py", "refund_payment"),
    LabelledQuestion("How is a priced line item added to an invoice?",
                     "shop/billing.py", "Invoice.add_line_item"),
    LabelledQuestion("What returns the amount still due on an invoice?",
                     "shop/billing.py", "Invoice.total_due"),
    LabelledQuestion("How does the LRU cache mark a key as recently used on get?",
                     "shop/cache.py", "LRUCache.get"),
    LabelledQuestion("What evicts the least recently used entry when the cache is full?",
                     "shop/cache.py", "LRUCache.put"),
    LabelledQuestion("How are expired cache entries removed after their time to live?",
                     "shop/cache.py", "evict_expired_entries"),
    LabelledQuestion("How is the cache key built for a product page locale?",
                     "shop/cache.py", "cache_key_for_product"),
    LabelledQuestion("What preloads popular product pages into the cache at startup?",
                     "shop/cache.py", "warm_product_cache"),
    LabelledQuestion("Where is the welcome email sent to a new user?",
                     "shop/emailer.py", "send_welcome_email"),
    LabelledQuestion("How is the receipt email body rendered for an order?",
                     "shop/emailer.py", "render_receipt_template"),
    LabelledQuestion("How is a password reset email queued with its token?",
                     "shop/emailer.py", "queue_password_reset_email"),
    LabelledQuestion("What marks an email address undeliverable after a bounce?",
                     "shop/emailer.py", "handle_bounced_message"),
    LabelledQuestion("How is a user removed from the newsletter mailing list?",
                     "shop/emailer.py", "unsubscribe_user_from_newsletter"),
    LabelledQuestion("How is stock reserved for an order so it is not sold twice?",
                     "shop/inventory.py", "reserve_stock"),
    LabelledQuestion("What returns reserved stock when an order is cancelled?",
                     "shop/inventory.py", "release_reservation"),
    LabelledQuestion("Which products trigger a low stock alert below the threshold?",
                     "shop/inventory.py", "low_stock_alerts"),
    LabelledQuestion("How is a warehouse quantity adjusted after a stock count?",
                     "shop/inventory.py", "adjust_warehouse_quantity"),
    LabelledQuestion("How is monthly revenue reported for one calendar month?",
                     "shop/reports.py", "monthly_revenue_report"),
    LabelledQuestion("Where are orders exported as CSV rows?",
                     "shop/reports.py", "export_orders_to_csv"),
    LabelledQuestion("How are top selling products ranked by units sold?",
                     "shop/reports.py", "top_selling_products"),
    LabelledQuestion("What computes the refund rate for each month?",
                     "shop/reports.py", "refund_rate_by_month"),
    LabelledQuestion("How is the nightly database backup job scheduled?",
                     "shop/scheduler.py", "schedule_nightly_backup"),
    LabelledQuestion("How are failed background jobs retried?",
                     "shop/scheduler.py", "retry_failed_jobs"),
    LabelledQuestion("What builds the cron expression for the weekly digest?",
                     "shop/scheduler.py", "cron_expression_for_weekly_digest"),
    LabelledQuestion("How is a product document added to the search index?",
                     "shop/search.py", "index_product_document"),
    LabelledQuestion("How are products searched by keyword?",
                     "shop/search.py", "search_products_by_keyword"),
    LabelledQuestion("What suggests a spelling correction for a misspelled keyword?",
                     "shop/search.py", "suggest_spelling_correction"),
    LabelledQuestion("How are search results ranked by product popularity?",
                     "shop/search.py", "rank_results_by_popularity"),
]

# Paraphrase questions: same gold symbols, deliberately little shared
# vocabulary. Lexical retrieval is expected to miss some of these; they
# are in the set so the headline number is not a vocabulary-matching
# tautology.
QUESTIONS += [
    LabelledQuestion(
        "Where do we stop someone signing in after too many wrong passwords?",
        "shop/auth.py", "lock_account_after_failed_logins"),
    LabelledQuestion("How do we give money back to a buyer?",
                     "shop/billing.py", "refund_payment"),
    LabelledQuestion(
        "What keeps the store from overselling items it does not have?",
        "shop/inventory.py", "reserve_stock"),
    LabelledQuestion(
        "Where is a shopper kicked out by invalidating their login?",
        "shop/auth.py", "SessionStore.revoke_session"),
    LabelledQuestion("How do we know which goods are nearly out of stock?",
                     "shop/inventory.py", "low_stock_alerts"),
    LabelledQuestion(
        "What sends a greeting message to someone who just signed up?",
        "shop/emailer.py", "send_welcome_email"),
]

UNANSWERABLE: list[str] = [
    "How are database migrations rolled back?",
    "Where is the Kubernetes deployment configured?",
    "How does the image resizing pipeline crop thumbnails?",
    "What encrypts files uploaded to object storage?",
    "How are websocket connections authenticated?",
    "Where are GraphQL subscription resolvers defined?",
]
