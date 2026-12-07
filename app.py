import hashlib
import hmac
import json
import os
import re
import secrets
import requests
import smtplib
import time
from datetime import datetime, timedelta

from oauth2client.client import Error as CredentialError
from requests import RequestException

from flask import Flask, render_template, redirect, url_for, request, flash, jsonify, session, abort

from database import DBhandler
from werkzeug.exceptions import HTTPException
from email.message import EmailMessage
from pathlib import Path
from uuid import uuid4
from functools import lru_cache
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().with_name(".env"))

def load_secret_key():
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = Path(__file__).resolve().parent / "authentication" / "flask_secret_key.txt"
    try:
        key = path.read_text(encoding="utf-8").strip()
    except OSError:
        key = ""
    if not key:
        key = secrets.token_hex(32)
        try:
            path.write_text(key, encoding="utf-8")
        except OSError:
            pass
    return key


app = Flask(__name__, template_folder="pages", static_folder="pages", static_url_path="/pages")
app.config.update(
    SECRET_KEY=load_secret_key(),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
)

DB = DBhandler()


def csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(32)
    return session["_csrf_token"]


def valid_csrf_token():
    saved = session.get("_csrf_token")
    submitted = request.form.get("_csrf_token", "")
    return isinstance(saved, str) and hmac.compare_digest(
        saved.encode("utf-8"), submitted.encode("utf-8")
    )


def home_endpoint():
    if session.get("id") and session.get("user_type") == "owner":
        return "owner_reservations"
    return "product_list"


def login_redirect(role=None):
    if not session.get("id"):
        flash("로그인 후 이용할 수 있어요.", "error")
        return redirect(url_for("login"))
    if role and session.get("user_type") != role:
        flash("학생 회원만 이용할 수 있어요." if role == "student" else "사장님 회원만 이용할 수 있어요.", "error")
        return redirect(url_for(home_endpoint()))
    return None


@app.context_processor
def auth_context():
    auth_role = session.get("user_type") if session.get("id") else None
    return {"auth_role": auth_role, "csrf_token": csrf_token}


@app.after_request
def prevent_auth_page_cache(response):
    if session.get("id") or request.endpoint in {"login", "login_confirm", "logout"}:
        response.headers["Cache-Control"] = "no-store"
    return response


PASSWORD_RULE = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).{8,}$")
USER_ID_RULE = re.compile(r"^[A-Za-z0-9_]{4,20}$")
EMAIL_RULE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@app.route("/")
def index():
    return redirect(url_for(home_endpoint()))


@app.route("/login")
def login():
    if session.get("id"):
        return redirect(url_for(home_endpoint()))
    return render_template("common/login/login.html")


@app.route("/login_confirm", methods=["POST"])
def login_confirm():
    if not valid_csrf_token():
        flash("로그인 화면이 만료됐습니다. 다시 시도해 주세요.", "error")
        return redirect(url_for("login"))

    if session.get("id"):
        return redirect(url_for(home_endpoint()))

    user_id = request.form.get("user_id", "").strip()
    password = request.form.get("password", "")
    if not user_id or not password:
        flash("아이디와 비밀번호를 모두 입력해 주세요.", "error")
        return redirect(url_for("login"))

    pw_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
    try:
        user = DB.authenticate_user(user_id, pw_hash)
    except Exception as error:
        app.logger.error("Firebase 로그인 조회 실패 (%s)", type(error).__name__)
        flash("서버에 연결할 수 없습니다. 잠시 후 다시 로그인해 주세요.", "error")
        return redirect(url_for("login"))

    if user is None:
        flash("아이디 또는 비밀번호가 올바르지 않습니다.", "error")
        return redirect(url_for("login"))

    session.clear()
    session["id"] = user["id"]
    session["user_type"] = user["user_type"]
    session.permanent = request.form.get("remember") == "on"
    return redirect(url_for(home_endpoint()))


@app.route("/logout", methods=["POST"])
def logout():
    if not valid_csrf_token():
        return "잘못된 로그아웃 요청입니다. 페이지를 새로고침해 주세요.", 400
    session.clear()
    return redirect(url_for("index"))


@app.route("/signup")
def signup():
    return render_template("common/signup/signup.html")


def signup_error(data):
    user_type = data.get("user_type")
    if user_type not in ("student", "owner"):
        return "회원 유형을 선택해 주세요."
    required = ["user_id", "password", "nickname"]
    required += ["email_id"] if user_type == "student" else ["email", "store_name", "store_phone", "store_address"]
    if any(not data.get(field, "").strip() for field in required):
        return "필수 항목을 모두 입력해 주세요."
    if not USER_ID_RULE.match(data["user_id"]):
        return "아이디는 영문, 숫자, _ 로 4~20자 입력해 주세요."
    if not PASSWORD_RULE.match(data["password"]):
        return "비밀번호는 영문, 숫자 포함 8자 이상이어야 해요."
    if data["password"] != data.get("password_confirm", ""):
        return "비밀번호가 서로 달라요."
    if user_type == "student" and "@" in data["email_id"]:
        return "이메일은 @ 앞부분만 입력해 주세요."
    if user_type == "owner" and not EMAIL_RULE.match(data["email"]):
        return "올바른 이메일을 입력해 주세요."
    if data.get("agree") != "on":
        return "이용약관에 동의해 주세요."
    return None


@app.route("/signup_post", methods=["POST"])
def signup_post():
    if not valid_csrf_token():
        flash("회원가입 화면이 만료됐습니다. 다시 시도해 주세요.")
        return redirect(url_for("signup"))
    data = {key: value.strip() if key not in ("password", "password_confirm") else value
            for key, value in request.form.items()}
    error = signup_error(data)
    if error:
        flash(error)
        return redirect(url_for("signup"))
    pw_hash = hashlib.sha256(data["password"].encode("utf-8")).hexdigest()
    if DB.insert_user(data, pw_hash):
        return redirect(url_for("login"))
    flash("이미 있는 아이디예요")
    return redirect(url_for("signup"))


@app.route("/check-id")
def check_id():
    user_id = request.args.get("user_id", "").strip()
    if not USER_ID_RULE.match(user_id):
        return jsonify(available=False)
    return jsonify(available=DB.user_duplicate_check(user_id))


def mask_id(user_id):
    shown = 3 if len(user_id) > 4 else 2
    return user_id[:shown] + "*" * (len(user_id) - shown)


RESET_CODE_TTL = 5 * 60
RESET_CODE_RESEND = 60
RESET_CODE_MAX_TRIES = 5
MAIL_CONFIG = Path(__file__).resolve().parent / "authentication" / "mail_auth.json"


def send_mail(to, subject, body):
    with MAIL_CONFIG.open(encoding="utf-8") as f:
        config = json.load(f)
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"{config.get('sender_name', '이화픽')} <{config['sender']}>"
    message["To"] = to
    message.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10) as smtp:
        smtp.login(config["sender"], config["app_password"].replace(" ", ""))
        smtp.send_message(message)


def hash_code(code, salt):
    return hashlib.sha256((salt + code).encode("utf-8")).hexdigest()


def matching_user(user_id, email):
    if not DB.valid_key(user_id):
        return None
    user = DB.get_user(user_id)
    if isinstance(user, dict) and str(user.get("email", "")).lower() == email.lower():
        return user
    return None


def render_find(tab="id", status=200, **context):
    context.setdefault("form", {})
    return render_template("common/find/find.html", tab=tab, **context), status


@app.route("/find")
def find_account():
    tab = "pw" if request.args.get("tab") == "pw" else "id"
    return render_find(tab)


@app.route("/find/id", methods=["POST"])
def find_id():
    form = {"email": request.form.get("email", "").strip()}
    if not valid_csrf_token():
        return render_find("id", 400, form=form, error="화면이 만료됐습니다. 다시 시도해 주세요.")
    if not form["email"]:
        return render_find("id", form=form, error="이메일을 입력해 주세요.")
    try:
        user_ids = DB.find_user_ids_by_email(form["email"])
    except Exception as error:
        app.logger.error("Firebase 아이디 찾기 실패 (%s)", type(error).__name__)
        return render_find("id", 503, form=form, error="서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.")
    if not user_ids:
        return render_find("id", form=form, error="이 이메일로 가입된 아이디가 없어요.")
    return render_find("id", found_ids=[mask_id(user_id) for user_id in user_ids])


@app.route("/find/password/code", methods=["POST"])
def send_reset_code():
    user_id = request.form.get("user_id", "").strip()
    email = request.form.get("email", "").strip()
    if not valid_csrf_token():
        return jsonify(error="화면이 만료됐습니다. 새로고침해 주세요."), 400
    if not (user_id and email):
        return jsonify(error="아이디와 이메일을 입력해 주세요."), 400
    try:
        user = matching_user(user_id, email)
        if user is None:
            return jsonify(error="아이디 또는 이메일이 맞지 않아요."), 400

        saved = DB.get_reset_code(user_id)
        now = time.time()
        if isinstance(saved, dict) and now - saved.get("sent_at", 0) < RESET_CODE_RESEND:
            wait = int(RESET_CODE_RESEND - (now - saved.get("sent_at", 0))) + 1
            return jsonify(error=f"{wait}초 뒤에 다시 요청해 주세요."), 429

        code = f"{secrets.randbelow(1000000):06d}"
        salt = secrets.token_hex(8)
        DB.save_reset_code(user_id, {
            "code_hash": hash_code(code, salt),
            "salt": salt,
            "sent_at": now,
            "expires_at": now + RESET_CODE_TTL,
            "tries": 0,
        })
    except Exception as error:
        app.logger.error("Firebase 인증번호 저장 실패 (%s)", type(error).__name__)
        return jsonify(error="서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요."), 503

    try:
        send_mail(
            user["email"],
            "[이화픽] 비밀번호 찾기 인증번호",
            f"안녕하세요, 이화픽입니다.\n\n"
            f"비밀번호 찾기 인증번호는 [{code}] 입니다.\n"
            f"{RESET_CODE_TTL // 60}분 안에 입력해 주세요.\n\n"
            f"본인이 요청하지 않았다면 이 메일은 무시해 주세요.",
        )
    except Exception as error:
        app.logger.error("인증 메일 발송 실패 (%s)", type(error).__name__)
        DB.delete_reset_code(user_id)
        return jsonify(error="메일을 보내지 못했어요. 잠시 후 다시 시도해 주세요."), 503

    return jsonify(message=f"인증번호를 보냈어요. {RESET_CODE_TTL // 60}분 안에 입력해 주세요.")


def check_reset_code(user_id, code):
    saved = DB.get_reset_code(user_id)
    if not isinstance(saved, dict) or time.time() > saved.get("expires_at", 0):
        return "인증번호를 먼저 받아 주세요. (유효 시간이 지났다면 다시 받아 주세요)"
    if not re.fullmatch(r"\d{6}", code):
        return "인증번호 6자리를 입력해 주세요."
    if not hmac.compare_digest(saved.get("code_hash", ""), hash_code(code, saved.get("salt", ""))):
        tries = saved.get("tries", 0) + 1
        if tries >= RESET_CODE_MAX_TRIES:
            DB.delete_reset_code(user_id)
            return "인증번호를 여러 번 틀렸어요. 인증번호를 다시 받아 주세요."
        DB.update_reset_code(user_id, {"tries": tries})
        return f"인증번호가 맞지 않아요. ({tries}/{RESET_CODE_MAX_TRIES})"
    return None


@app.route("/find/password", methods=["POST"])
def reset_password():
    form = {
        "user_id": request.form.get("user_id", "").strip(),
        "email": request.form.get("email", "").strip(),
    }
    password = request.form.get("password", "")
    if not valid_csrf_token():
        return render_find("pw", 400, form=form, error="화면이 만료됐습니다. 다시 시도해 주세요.")
    if not (form["user_id"] and form["email"] and password):
        return render_find("pw", form=form, error="모든 칸을 입력해 주세요.")
    if not PASSWORD_RULE.match(password):
        return render_find("pw", form=form, error="비밀번호는 영문, 숫자 포함 8자 이상이어야 해요.")
    if password != request.form.get("password_confirm", ""):
        return render_find("pw", form=form, error="새 비밀번호가 서로 달라요.")
    try:
        if matching_user(form["user_id"], form["email"]) is None:
            return render_find("pw", form=form, error="아이디 또는 이메일이 맞지 않아요.")
        code_error = check_reset_code(form["user_id"], request.form.get("code", "").strip())
        if code_error:
            return render_find("pw", form=form, error=code_error)
        pw_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
        DB.update_password(form["user_id"], pw_hash)
        DB.delete_reset_code(form["user_id"])
    except Exception as error:
        app.logger.error("Firebase 비밀번호 변경 실패 (%s)", type(error).__name__)
        return render_find("pw", 503, form=form, error="서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.")
    return render_find("pw", reset_done=True)


ITEMS_PER_PAGE = 4


@lru_cache(maxsize=256)
def geocode_store_address(address, api_key):
    response = requests.get(
        "https://dapi.kakao.com/v2/local/search/address.json",
        params={"query": address},
        headers={"Authorization": f"KakaoAK {api_key}"},
        timeout=2,
    )
    response.raise_for_status()

    matches = response.json()["documents"]
    if matches:
        return float(matches[0]["y"]), float(matches[0]["x"])
    return None


@app.route("/products")
def product_list():
    discount = request.args.get("discount", "all")
    category = request.args.get("category", "all")
    page = request.args.get("page", 1, type=int)

    items = [
        (name, info) for name, info in DB.get_items().items()
        if (discount == "all" or info.get("discount_type") == discount)
        and (category == "all" or info.get("category") == category)
    ]

    total_pages = max(1, (len(items) + ITEMS_PER_PAGE - 1) // ITEMS_PER_PAGE)
    page = max(1, min(page, total_pages))
    start = (page - 1) * ITEMS_PER_PAGE
    page_items = items[start:start + ITEMS_PER_PAGE]

    stores = {}
    api_key = os.environ.get("KAKAO_REST_API_KEY")
    products = []

    for name, info in page_items:
        seller_id = info.get("seller_id", "")
        if seller_id not in stores:
            seller = (DB.get_user(seller_id) or {}) if seller_id else {}
            address = (seller.get("store_address") or "").strip()
            coordinates = None

            if address and api_key:
                try:
                    coordinates = geocode_store_address(address, api_key)
                except (requests.RequestException, KeyError, ValueError, TypeError):
                    app.logger.warning("가게 주소를 좌표로 변환하지 못했습니다.")

            stores[seller_id] = (seller.get("store_name") or seller_id, coordinates)

        store_name, coordinates = stores[seller_id]
        price = info.get("price", 0)
        rate = info.get("discount_rate", 0)
        products.append({
            "name": name,
            "image": (info.get("img_path") or [None])[0],
            "discount_type": info.get("discount_type"),
            "category": info.get("category"),
            "discount_rate": rate,
            "price": price * (100 - rate) // 100,
            "store_name": store_name,
            "coordinates": coordinates,
        })

    return render_template("student/product_list/product_list.html",
                           products=products, page=page, total_pages=total_pages,
                           discount=discount, category=category)


@app.route("/products/<name>")
def product_detail(name):
    product = None
    item_name = name
    info = DB.get_item(item_name)

    if info is not None:
        seller_id = info.get("seller_id", "")
        seller = (DB.get_user(seller_id) or {}) if seller_id else {}
        original_price = info.get("price", 0)
        discount_rate = info.get("discount_rate", 0)

        product = {
            **info,
            "id": item_name,
            "name": item_name,
            "image": (info.get("img_path") or [None])[0],
            "discount_type": info.get("discount_type", ""),
            "discount_rate": discount_rate,
            "original_price": original_price,
            "price": original_price * (100 - discount_rate) // 100,
            "store_name": seller.get("store_name") or seller_id,
            "address": info.get("address", ""),
            "seller_id": seller_id,
            "email": info.get("email", ""),
            "quantity": info.get("quantity", 0),
            "description": info.get("description", ""),
            "status": {
                "on_sale": "판매중",
                "reserved": "예약중",
                "sold_out": "판매완료",
            }.get(info.get("status"), info.get("status", "")),
            "pickup_time": f"{info.get('pickup_start', '')}–{info.get('pickup_end', '')}",
        }
        product["rating"], product["review_count"] = review_rating(item_name)

    return render_template("student/product_detail/product_detail.html", product=product)


def review_rating(item_name):
    try:
        reviews = DB.get_reviews().values()
    except Exception:
        app.logger.exception("Firebase review lookup failed")
        return 0, 0
    ratings = []
    for info in reviews:
        if not isinstance(info, dict):
            continue
        if (info.get("product_name") or info.get("product")) != item_name:
            continue
        try:
            rating = int(info.get("rating", 0))
        except (ValueError, TypeError):
            continue
        if 1 <= rating <= 5:
            ratings.append(rating)
    if not ratings:
        return 0, 0
    return round(sum(ratings) / len(ratings), 1), len(ratings)


@app.route("/item_like/<name>", methods=["GET", "POST"])
def item_like(name):
    user_id = session.get("id")
    if user_id is None:
        return jsonify({"error": "로그인이 필요합니다."}), 401
    if not DB.valid_key(name):
        return jsonify({"error": "잘못된 상품 이름입니다."}), 400

    try:
        if DB.get_item(name) is None:
            return jsonify({"error": "존재하지 않는 상품입니다."}), 404

        if request.method == "GET":
            return jsonify({"liked": DB.get_heart(user_id, name)})

        saved_token = session.get("_csrf_token")
        submitted_token = request.headers.get("X-CSRF-Token", "")
        if not isinstance(saved_token, str) or not hmac.compare_digest(
            saved_token.encode("utf-8"), submitted_token.encode("utf-8")
        ):
            return jsonify({"error": "잘못된 요청입니다."}), 403

        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("liked"), bool):
            return jsonify({"error": "잘못된 요청입니다."}), 400

        saved = DB.set_heart(user_id, name, data["liked"])
        return jsonify({"liked": saved})

    except Exception as error:
        app.logger.error("좋아요 처리 실패 (%s)", type(error).__name__)
        return jsonify({"error": "좋아요 처리에 실패했습니다."}), 500


DISCOUNT_LABELS = {"closing": "마감 할인", "ewha": "이화인 할인"}


@app.route("/reserve/<name>", methods=["POST"])
def reserve(name):
    if not DB.valid_key(name):
        abort(404)
    if not session.get("id"):
        flash("로그인 후 예약할 수 있어요.", "error")
        return redirect(url_for("login"))
    if session.get("user_type") != "student":
        flash("학생 회원만 예약할 수 있어요.", "error")
        return redirect(url_for("product_detail", name=name))
    if not valid_csrf_token():
        flash("상품 화면이 만료됐습니다. 다시 시도해 주세요.", "error")
        return redirect(url_for("product_detail", name=name))

    if DB.get_item(name) is None:
        abort(404)

    qty = request.form.get("qty", 0, type=int)
    info, error = DB.take_item_stock(name, qty)
    if error:
        flash(error, "error")
        return redirect(url_for("product_detail", name=name))

    seller_id = info.get("seller_id", "")
    seller = (DB.get_user(seller_id) or {}) if seller_id else {}
    rate = int(info.get("discount_rate", 0) or 0)
    unit_price = int(info.get("price", 0) or 0) * (100 - rate) // 100
    now = datetime.now()

    reservation = {
        "reservation_no": f"EP-{now:%m%d}-{secrets.randbelow(10000):04d}",
        "code": f"{secrets.randbelow(10000):04d}",
        "buyer_id": session["id"],
        "seller_id": seller_id,
        "product_name": name,
        "image": (info.get("img_path") or [""])[0],
        "quantity": qty,
        "unit_price": unit_price,
        "total_price": unit_price * qty,
        "discount": f"{DISCOUNT_LABELS.get(info.get('discount_type'), '할인')} {rate}%",
        "pickup_start": info.get("pickup_start", ""),
        "pickup_end": info.get("pickup_end", ""),
        "store_name": seller.get("store_name") or seller_id,
        "address": info.get("address") or seller.get("store_address", ""),
        "status": "waiting",
        "created_at": now.isoformat(timespec="seconds"),
    }
    try:
        reservation_id = DB.insert_reservation(reservation)
    except Exception:
        app.logger.exception("Firebase reservation save failed")
        DB.return_item_stock(name, qty)
        flash("예약을 저장하지 못했어요. 잠시 후 다시 시도해 주세요.", "error")
        return redirect(url_for("product_detail", name=name))
    return redirect(url_for("reserve_done", reservation_id=reservation_id))


@app.route("/reserve/done/<reservation_id>")
def reserve_done(reservation_id):
    if not DB.valid_key(reservation_id):
        abort(404)
    reservation = DB.get_reservation(reservation_id)
    if not isinstance(reservation, dict) or reservation.get("buyer_id") != session.get("id"):
        abort(404)
    return render_template("student/reserve_done/reserve_done.html", r=reservation)


REVIEW_PHOTO_EXTS = {".jpg", ".jpeg", ".png"}
REVIEW_CATEGORIES = {
    "all": "전체", "bakery": "베이커리", "lunchbox": "도시락",
    "cafe": "카페", "snack": "분식",
}
REVIEW_SORTS = {"recent": "최신순", "high": "별점 높은순", "low": "별점 낮은순"}
REVIEWS_PER_PAGE = 4


@app.route("/reviews")
def review_list():
    page = request.args.get("page", 1, type=int)
    category = request.args.get("category", "all")
    sort = request.args.get("sort", "recent")
    if category not in REVIEW_CATEGORIES:
        category = "all"
    if sort not in REVIEW_SORTS:
        sort = "recent"
    try:
        stored_reviews = DB.get_reviews()
        items = DB.get_items()
        reviews = []
        for key, info in stored_reviews.items():
            if not isinstance(info, dict):
                continue
            review = review_view(key, info)
            item = items.get(review["product"])
            item = item if isinstance(item, dict) else {}
            item_category = item.get("category")
            if not isinstance(item_category, str) or item_category not in REVIEW_CATEGORIES or item_category == "all":
                item_category = None
            if category != "all" and item_category != category:
                continue
            created_at = info.get("created_at")
            created_at = created_at if isinstance(created_at, str) else ""
            seller_id = item.get("seller_id")
            seller_id = seller_id if isinstance(seller_id, str) and DB.valid_key(seller_id) else None
            review.update({
                "category": item_category,
                "category_label": REVIEW_CATEGORIES.get(item_category, "분류 정보 없음"),
                "seller_id": seller_id,
                "writer": info.get("writer") or "작성자 정보 없음",
                "created_at": created_at,
                "date": created_at[:10].replace("-", ".") if created_at else "",
            })
            if not review["image_url"]:
                review["image_url"] = review_view(key, {"img_path": item.get("img_path")})["image_url"]
            reviews.append(review)

        reviews.sort(key=lambda review: (review["created_at"], review["id"]), reverse=True)
        if sort in {"high", "low"}:
            reviews.sort(key=lambda review: (
                review["rating"] is None,
                (-review["rating"] if sort == "high" else review["rating"]) if review["rating"] is not None else 0,
            ))
        total_pages = max(1, (len(reviews) + REVIEWS_PER_PAGE - 1) // REVIEWS_PER_PAGE)
        page = max(1, min(page, total_pages))
        start = (page - 1) * REVIEWS_PER_PAGE
        page_reviews = reviews[start:start + REVIEWS_PER_PAGE]
        sellers = {}
        for review in page_reviews:
            seller_id = review["seller_id"]
            if seller_id and seller_id not in sellers:
                seller = DB.get_user(seller_id)
                sellers[seller_id] = seller.get("store_name") if isinstance(seller, dict) else None
            review["store"] = sellers.get(seller_id) or "가게 정보 없음"
    except Exception:
        app.logger.exception("Firebase review list lookup failed")
        abort(503, description="리뷰를 불러올 수 없습니다. 잠시 후 다시 시도해 주세요.")
    return render_template(
        "student/review_list/review_list.html",
        reviews=page_reviews, page=page, total_pages=total_pages,
        total_reviews=len(reviews), category=category, sort=sort,
        categories=REVIEW_CATEGORIES, sorts=REVIEW_SORTS,
    )


def review_view(review_id, info):
    photo = info.get("img_path") or info.get("photo") or info.get("image")
    if isinstance(photo, list):
        photo = next((path for path in photo if isinstance(path, str) and path), None)
    image_url = None
    if isinstance(photo, str) and photo.strip():
        photo = photo.strip().replace("\\", "/")
        if photo.startswith(("https://", "http://")):
            image_url = photo
        else:
            photo = photo.lstrip("/")
            if photo.startswith("pages/"):
                photo = photo[len("pages/"):]
            if not photo.startswith(("uploads/", "images/")) and "/" not in photo:
                photo = "images/" + photo
            image_url = url_for("static", filename=photo)
    try:
        rating = int(info.get("rating", 0))
    except (ValueError, TypeError, OverflowError):
        rating = 0
    return {
        "id": review_id,
        "title": info.get("title") or "제목 없는 리뷰",
        "product": info.get("product_name") or info.get("product") or "상품 정보 없음",
        "body": info.get("body") or info.get("content") or info.get("text") or "",
        "rating": rating if 1 <= rating <= 5 else None,
        "image_url": image_url,
    }


@app.route("/reviews/<review_id>")
@app.route("/view_review_detail/<review_id>", endpoint="view_review_detail")
def review_detail(review_id):
    if not DB.valid_key(review_id):
        abort(404)

    try:
        info = DB.get_review_by_id(review_id)
    except Exception:
        app.logger.exception("Firebase review detail lookup failed")
        abort(503, description="리뷰를 불러올 수 없습니다. 잠시 후 다시 시도해 주세요.")

    if not isinstance(info, dict) or not info:
        return render_template("student/review_detail/review_detail.html", review=None), 404

    review = review_view(review_id, info)

    writer = info.get("writer")
    reply = info.get("reply")
    created_at = info.get("created_at")
    created_at = created_at if isinstance(created_at, str) else ""

    raw_photos = info.get("img_path") or info.get("photo") or info.get("image") or []
    raw_photos = raw_photos if isinstance(raw_photos, list) else [raw_photos]
    photos = [
        review_view(review_id, {"img_path": photo})["image_url"]
        for photo in raw_photos
    ]

    review.update({
        "writer": writer if isinstance(writer, str) and writer.strip() else "작성자 정보 없음",
        "created_at": created_at,
        "date": created_at[:10].replace("-", "."),
        "photos": [photo for photo in photos if photo],
        "reply": reply.strip() if isinstance(reply, str) else "",
        "store_name": "가게 정보 없음",
        "product_exists": False,
        "product_image": None,
        "address": "",
    })

    product_name = info.get("product_name") or info.get("product")
    if DB.valid_key(product_name):
        try:
            product = DB.get_item(product_name)
        except Exception:
            app.logger.exception("Firebase review product lookup failed")
            product = None

        if isinstance(product, dict) and product:
            review["product"] = product_name
            review["product_exists"] = True
            review["address"] = product.get("address", "")

            image = product.get("img_path")
            if isinstance(image, list):
                image = next(
                    (path for path in image if isinstance(path, str) and path.strip()),
                    None,
                )
            if isinstance(image, str) and image.strip():
                review["product_image"] = review_view(
                    review_id, {"img_path": image}
                )["image_url"]

            seller_id = product.get("seller_id")
            if DB.valid_key(seller_id):
                try:
                    seller = DB.get_user(seller_id)
                except Exception:
                    app.logger.exception("Firebase review seller lookup failed")
                    seller = None

                if isinstance(seller, dict) and seller.get("store_name"):
                    review["store_name"] = seller["store_name"]

    return render_template("student/review_detail/review_detail.html", review=review)


@app.route("/reviews/write", methods=["GET", "POST"])
def review_write():
    denied = login_redirect("student")
    if denied:
        return denied
    if request.method == "GET":
        name = request.args.get("name", "").strip()
        locked = bool(name) and DB.get_item(name) is not None
        return render_template("student/review_write/review_write.html",
                               name=name, product_locked=locked)

    if not valid_csrf_token():
        flash("리뷰 작성 화면이 만료됐습니다. 다시 시도해 주세요.", "error")
        return redirect(url_for("review_write", name=request.form.get("product_name", "")))

    data = request.form
    writer = session["id"]
    product_name = data.get("product_name", "").strip()
    title = data.get("title", "").strip()
    body = data.get("body", "").strip()
    rating = data.get("rating", "0")
    photo = request.files.get("photo")
    ext = Path(photo.filename).suffix.lower() if photo and photo.filename else ""

    error = None
    if not (writer and product_name and title and body):
        error = "필수 항목을 모두 입력해 주세요."
    elif rating not in {"1", "2", "3", "4", "5"}:
        error = "평점을 선택해 주세요."
    elif ext not in REVIEW_PHOTO_EXTS:
        error = "리뷰 사진(JPG, PNG)을 올려 주세요."
    elif DB.get_item(product_name) is None:
        error = "등록된 상품 이름이 아니에요. 상품 상세에서 리뷰 쓰기를 눌러 주세요."
    if error:
        flash(error, "error")
        return redirect(url_for("review_write", name=product_name))

    upload_dir = Path(app.static_folder) / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid4().hex}{ext}"
    photo.save(upload_dir / filename)

    DB.insert_review({
        "writer": writer,
        "product_name": product_name,
        "seller_id": (DB.get_item(product_name) or {}).get("seller_id", ""),
        "title": title,
        "body": body,
        "rating": int(rating),
        "img_path": f"uploads/{filename}",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    })
    return redirect(url_for("review_list"))


STATUS_LABELS = {"on_sale": "판매중", "reserved": "예약중", "sold_out": "판매완료"}
RESERVATION_LABELS = {"waiting": "픽업 대기", "completed": "픽업 완료", "cancelled": "취소"}


def short_date(value):
    return f"{value[5:7]}/{value[8:10]}" if isinstance(value, str) and len(value) >= 10 else ""


def first_image(img_path):
    if isinstance(img_path, list):
        return next((p for p in img_path if isinstance(p, str) and p), None)
    return img_path if isinstance(img_path, str) and img_path else None


@app.route("/mypage")
def student_mypage():
    denied = login_redirect("student")
    if denied:
        return denied
    user_id = session["id"]
    try:
        user = DB.get_user(user_id) or {}
        rows = DB.get_reservations_by_user("buyer_id", user_id)
        my_reviews = DB.get_reviews_by_writer(user_id)
        liked_names = DB.get_liked_items(user_id)
        items = DB.get_items()
    except Exception:
        app.logger.exception("Firebase student mypage lookup failed")
        abort(503, description="마이페이지를 불러올 수 없습니다. 잠시 후 다시 시도해 주세요.")

    reviewed = {info.get("product_name") or info.get("product") for _, info in my_reviews}
    reservations = []
    for key, info in rows:
        status = info.get("status", "waiting")
        product_name = info.get("product_name", "")
        reservations.append({
            "id": key,
            "product_name": product_name,
            "product_exists": product_name in items,
            "image": info.get("image"),
            "store_name": info.get("store_name", ""),
            "quantity": info.get("quantity", 1),
            "total_price": info.get("total_price", 0),
            "code": info.get("code", ""),
            "status": status,
            "status_label": RESERVATION_LABELS.get(status, status),
            "pickup": f"{info.get('pickup_start', '')}–{info.get('pickup_end', '')}",
            "date": short_date(info.get("created_at")),
            "can_review": status == "completed" and product_name in items
                          and product_name not in reviewed,
        })
    upcoming = next((r for r in reservations if r["status"] == "waiting"), None)

    reviews = []
    for key, info in my_reviews:
        view = review_view(key, info)
        view["date"] = short_date(info.get("created_at"))
        reviews.append(view)

    liked = []
    for name in liked_names:
        info = items.get(name)
        if not isinstance(info, dict):
            continue
        rate = info.get("discount_rate", 0)
        liked.append({
            "name": name,
            "image": first_image(info.get("img_path")),
            "price": info.get("price", 0) * (100 - rate) // 100,
            "discount_rate": rate,
            "status_label": STATUS_LABELS.get(info.get("status"), ""),
        })

    return render_template("student/mypage/mypage.html", user=user, upcoming=upcoming,
                           reservations=reservations, reviews=reviews, liked=liked)


PRODUCT_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
PRODUCT_CATEGORIES = {"bakery", "lunchbox", "cafe", "snack"}


def valid_time(value):
    try:
        return datetime.strptime(value, "%H:%M").strftime("%H:%M") == value
    except (TypeError, ValueError):
        return False


def validate_product_form(data, images):
    name = data.get("name", "").strip()
    if not name or len(name) > 30:
        return None, "상품 이름을 30자 이내로 입력해 주세요."
    if not DB.valid_key(name):
        return None, "상품 이름에는 . # $ [ ] / 를 쓸 수 없어요."
    try:
        price = int(data.get("price", "").replace(",", ""))
        rate = int(data.get("discount_rate", ""))
        quantity = int(data.get("quantity", ""))
    except ValueError:
        return None, "정가, 할인율, 수량은 숫자로 입력해 주세요."
    if not 1 <= price <= 10_000_000:
        return None, "정가를 확인해 주세요."
    if not 1 <= rate <= 99:
        return None, "할인율은 1~99% 사이로 입력해 주세요."
    if not 1 <= quantity <= 999:
        return None, "판매 수량은 1~999개로 입력해 주세요."
    discount_type = data.get("discount_type")
    category = data.get("category")
    status = data.get("status", "on_sale")
    if discount_type not in DISCOUNT_LABELS or category not in PRODUCT_CATEGORIES \
            or status not in STATUS_LABELS:
        return None, "할인 종류, 카테고리, 판매 상태를 다시 선택해 주세요."
    start, end = data.get("pickup_start", ""), data.get("pickup_end", "")
    if not (valid_time(start) and valid_time(end)) or start >= end:
        return None, "픽업 종료 시간이 시작 시간보다 늦어야 해요."
    email = data.get("email", "").strip()
    address = data.get("address", "").strip()
    if "@" not in email or len(email) > 100:
        return None, "올바른 이메일을 입력해 주세요."
    if not address or len(address) > 100:
        return None, "픽업 주소를 입력해 주세요."
    description = data.get("description", "").strip()
    if len(description) > 200:
        return None, "상품 설명은 200자 이내로 입력해 주세요."
    if not 1 <= len(images) <= 5:
        return None, "상품 사진을 1~5장 올려 주세요."
    if any(Path(image.filename).suffix.lower() not in PRODUCT_IMAGE_EXTS for image in images):
        return None, "상품 사진은 JPG, PNG, GIF, WEBP 파일만 올릴 수 있어요."
    return {
        "name": name, "price": price, "discount_type": discount_type, "discount_rate": rate,
        "category": category, "status": status, "quantity": quantity,
        "pickup_start": start, "pickup_end": end, "email": email, "address": address,
        "description": description,
    }, None


@app.route("/owner/products/new", methods=["GET", "POST"])
def product_register():
    denied = login_redirect("owner")
    if denied:
        return denied
    seller_id = session["id"]
    try:
        seller = DB.get_user(seller_id) or {}
    except Exception:
        app.logger.exception("Firebase seller lookup failed")
        seller = {}

    def show_form(error=None, status=200):
        return render_template("owner/product_register/product_register.html", seller=seller,
                               error=error, restore=error is not None), status

    if request.method == "GET":
        return show_form()

    if not valid_csrf_token():
        return show_form("등록 화면이 만료됐습니다. 다시 시도해 주세요.", 400)
    images = [image for image in request.files.getlist("images") if image and image.filename]
    info, error = validate_product_form(request.form, images)
    if error:
        return show_form(error, 400)

    upload_dir = Path(app.static_folder) / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    saved = []
    for image in images:
        filename = f"{uuid4().hex}{Path(image.filename).suffix.lower()}"
        image.save(upload_dir / filename)
        saved.append(filename)

    name = info.pop("name")
    item_info = {
        **info,
        "seller_id": seller_id,
        "img_path": [f"uploads/{filename}" for filename in saved],
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    try:
        created = DB.insert_item(name, item_info)
    except Exception:
        app.logger.exception("Firebase product save failed")
        created = None
    if not created:
        for filename in saved:
            (upload_dir / filename).unlink(missing_ok=True)
        if created is None:
            return show_form("상품을 저장하지 못했어요. 잠시 후 다시 시도해 주세요.", 503)
        return show_form("이미 같은 이름의 상품이 있어요. 다른 이름으로 등록해 주세요.", 409)

    flash(f"'{name}' 상품을 등록했어요.", "success")
    return redirect(url_for("owner_mypage") + "#products")


@app.route("/owner/reservations")
def owner_reservations():
    if not session.get("id"):
        return redirect(url_for("login"))
    if session.get("user_type") != "owner":
        abort(403)

    try:
        rows = DB.get_owner_reservations(session["id"])
    except (RequestException, CredentialError, ValueError):
        app.logger.warning("Could not load owner reservations")
        return render_template(
            "owner/reservations/reservations.html", reservations=[],
            load_error="예약을 불러오지 못했습니다. 새로고침해 주세요.",
        ), 503

    reservations = [
        {
            "id": key,
            "number": row.get("reservation_no", key),
            "product": row.get("product_name", ""),
            "image": row.get("image"),
            "price": row.get("total_price", 0),
            "buyer": row.get("buyer_id", ""),
            "quantity": row.get("quantity", 1),
            "pickup_start": row.get("pickup_start", ""),
            "pickup_end": row.get("pickup_end", ""),
            "status": row["status"],
        }
        for key, row in rows.items()
        if row.get("status") in ("waiting", "completed", "cancelled")
    ]
    return render_template("owner/reservations/reservations.html", reservations=reservations)


@app.post("/owner/reservations/pickup")
def owner_pickup():
    seller_id = session.get("id")
    if not seller_id:
        return jsonify(message="다시 로그인해 주세요."), 401
    if session.get("user_type") != "owner":
        return jsonify(message="사장님 계정으로 이용해 주세요."), 403
    if not valid_csrf_token():
        return jsonify(message="화면을 새로고침한 뒤 다시 시도해 주세요."), 400

    code = request.form.get("code", "")
    if not re.fullmatch(r"[0-9]{4}", code):
        return jsonify(message="픽업 코드 숫자 4자리를 입력해 주세요."), 400
    action = request.form.get("action")
    reservation_id = request.form.get("reservation_id", "")
    if action not in ("verify", "complete") or (
        (reservation_id or action == "complete") and not DB.valid_key(reservation_id)
    ):
        return jsonify(message="예약을 다시 선택해 주세요."), 400

    try:
        if action == "complete":
            result = DB.complete_owner_pickup(reservation_id, seller_id, code)
            if result == "completed":
                return jsonify(id=reservation_id, status="completed", message="픽업이 완료되었습니다.")
            if result == "conflict":
                return jsonify(message="예약 정보가 변경되었습니다. 다시 확인해 주세요."), 409
            if result == "closed":
                return jsonify(message="픽업 대기 상태인 예약만 완료할 수 있습니다."), 409
        elif reservation_id:
            row = DB.get_reservation(reservation_id)
            if isinstance(row, dict) and row.get("seller_id") == seller_id and row.get("code") == code:
                if row.get("status") != "waiting":
                    return jsonify(message="픽업 대기 상태인 예약만 확인할 수 있습니다."), 409
                return jsonify(id=reservation_id)
        else:
            matches = [
                key for key, row in DB.get_owner_reservations(seller_id).items()
                if row.get("status") == "waiting" and row.get("code") == code
            ]
            if len(matches) == 1:
                return jsonify(id=matches[0])
            if matches:
                return jsonify(message="같은 코드의 예약이 여러 건입니다. 예약 번호를 대조한 뒤 해당 카드에서 코드를 확인해 주세요."), 409
    except (RequestException, CredentialError, ValueError):
        app.logger.warning("Could not process pickup request")
        return jsonify(message="예약 서버에 연결할 수 없습니다. 잠시 후 다시 확인해 주세요."), 503

    return jsonify(message="코드와 일치하는 픽업 대기 예약이 없습니다."), 404


@app.route("/owner/reviews")
def owner_reviews():
    if not session.get("id"):
        flash("로그인 후 이용할 수 있어요.", "error")
        return redirect(url_for("login"))
    if session.get("user_type") != "owner":
        abort(403)

    try:
        items = DB.get_items()
        stored_reviews = DB.get_reviews()
    except Exception:
        app.logger.exception("Firebase owner review lookup failed")
        abort(503, description="리뷰를 불러올 수 없습니다. 잠시 후 다시 시도해 주세요.")

    owner_id = session["id"]
    owned_products = {name for name, item in items.items()
                      if isinstance(item, dict) and item.get("seller_id") == owner_id}
    reviews = []
    for review_id, info in stored_reviews.items():
        if not isinstance(info, dict):
            continue
        product_name = info.get("product_name") or info.get("product")
        if not isinstance(product_name, str) or product_name not in owned_products:
            continue
        review = review_view(review_id, info)
        created_at = info.get("created_at")
        date_iso = created_at[:10] if isinstance(created_at, str) else ""
        review.update({
            "user": info.get("writer") or "알 수 없음",
            "date_iso": date_iso,
            "date": date_iso.replace("-", "."),
            "text": review["body"],
            "reply": info.get("reply") if isinstance(info.get("reply"), str) else "",
        })
        reviews.append(review)

    reviews.sort(key=lambda review: (review["date_iso"], review["id"]), reverse=True)
    ratings = [review["rating"] for review in reviews if review["rating"] is not None]
    distribution = {score: ratings.count(score) for score in range(1, 6)}
    return render_template(
        "owner/reviews/reviews.html", reviews=reviews,
        average_rating=sum(ratings) / len(ratings) if ratings else 0,
        distribution=distribution, rated_count=len(ratings),
        pending_count=sum(not review["reply"] for review in reviews),
    )


@app.route("/owner/reviews/<review_id>/reply", methods=["POST"])
def owner_review_reply(review_id):
    if not session.get("id"):
        return redirect(url_for("login"))
    if session.get("user_type") != "owner":
        abort(403)
    if not valid_csrf_token():
        abort(403)
    if not DB.valid_key(review_id):
        abort(404)

    reply = request.form.get("reply", "").strip()
    if not reply or len(reply) > 300:
        flash("답글은 1자 이상 300자 이하로 입력해 주세요.", "error")
        return redirect(url_for("owner_reviews"))

    try:
        review = DB.get_review_by_id(review_id)
        if not isinstance(review, dict):
            abort(404)
        product_name = review.get("product_name") or review.get("product")
        if not DB.valid_key(product_name):
            abort(404)
        product = DB.get_item(product_name)
        if not isinstance(product, dict) or product.get("seller_id") != session["id"]:
            abort(404)
        if review.get("reply"):
            flash("이미 답글이 등록된 리뷰입니다.", "error")
            return redirect(url_for("owner_reviews"))
        DB.set_review_reply(review_id, reply)
    except HTTPException:
        raise
    except Exception:
        app.logger.exception("Firebase review reply save failed")
        abort(503, description="답글을 저장할 수 없습니다. 잠시 후 다시 시도해 주세요.")
    flash("답글을 등록했습니다.", "success")
    return redirect(url_for("owner_reviews"))


@app.route("/owner/mypage")
def owner_mypage():
    denied = login_redirect("owner")
    if denied:
        return denied
    seller_id = session["id"]
    try:
        seller = DB.get_user(seller_id) or {}
        my_items = DB.get_items_by_seller(seller_id)
        rows = DB.get_reservations_by_user("seller_id", seller_id)
        all_reviews = DB.get_reviews()
    except Exception:
        app.logger.exception("Firebase owner mypage lookup failed")
        abort(503, description="마이페이지를 불러올 수 없습니다. 잠시 후 다시 시도해 주세요.")

    my_items.sort(key=lambda row: str(row[1].get("created_at", "")), reverse=True)
    products = [{
        "name": name,
        "image": first_image(info.get("img_path")),
        "discount": f"{DISCOUNT_LABELS.get(info.get('discount_type'), '할인')} {info.get('discount_rate', 0)}%",
        "quantity": info.get("quantity", 0),
        "status": info.get("status"),
        "status_label": STATUS_LABELS.get(info.get("status"), info.get("status", "")),
    } for name, info in my_items]
    names = {name for name, _ in my_items}

    waiting = [{
        "id": key,
        "product_name": info.get("product_name", ""),
        "image": info.get("image"),
        "buyer": info.get("buyer_id", ""),
        "quantity": info.get("quantity", 1),
        "pickup": f"{info.get('pickup_start', '')}–{info.get('pickup_end', '')}",
        "code": info.get("code", ""),
    } for key, info in rows if info.get("status") == "waiting"]

    review_count = sum(
        1 for info in all_reviews.values()
        if isinstance(info, dict) and (info.get("product_name") or info.get("product")) in names
    )
    return render_template(
        "owner/mypage/mypage.html", seller=seller, products=products, waiting=waiting,
        on_sale_count=sum(p["status"] == "on_sale" for p in products),
        review_count=review_count,
    )


if __name__ == "__main__":
    app.run(debug=True)