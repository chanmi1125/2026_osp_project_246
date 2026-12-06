import pyrebase
import json
import hmac
import re
from urllib.parse import quote
from pathlib import Path


class DBhandler:
    def __init__(self):
        config_path = Path(__file__).resolve().parent / 'authentication' / 'firebase_auth.json'
        with config_path.open(encoding='utf-8') as f:
            config = json.load(f)
        key_path = config_path.with_name("serviceAccountKey.json")
        if key_path.is_file():
            config.setdefault("serviceAccount", str(key_path))
        self.firebase = pyrebase.initialize_app(config)

    @property
    def db(self):
        return self.firebase.database()

    def get_items(self):
        return self.db.child("item").get().val() or {}

    def get_item(self, name):
        return self.db.child("item").child(name).get().val()

    def insert_review(self, review_info):
        return self.db.child("review").push(review_info)["name"]

    def get_reviews(self):
        return self.db.child("review").get().val() or {}

    def get_review_by_id(self, review_id):
        return self.db.child("review").child(review_id).get().val()

    def set_review_reply(self, review_id, reply):
        if not self.valid_key(review_id):
            raise ValueError("잘못된 리뷰 경로입니다.")
        self.db.child("review").child(review_id).update({"reply": reply})

    def insert_reservation(self, reservation_info):
        return self.db.child("reservation").push(reservation_info)["name"]

    def get_reservation(self, reservation_id):
        return self.db.child("reservation").child(reservation_id).get().val()

    def get_owner_reservations(self, seller_id):
        rows = self.db.child("reservation").get().val() or {}
        if not isinstance(rows, dict):
            return {}
        return {
            key: row for key, row in sorted(rows.items(), reverse=True)
            if isinstance(row, dict) and row.get("seller_id") == seller_id
        }

    def complete_owner_pickup(self, reservation_id, seller_id, code):
        database = self.db
        url = f"{database.database_url.rstrip('/')}/reservation/{quote(reservation_id, safe='')}.json"
        headers = database.build_headers()

        for _ in range(3):
            current = database.requests.get(
                url, headers={**headers, "X-Firebase-ETag": "true"}, timeout=8,
            )
            current.raise_for_status()
            reservation = current.json()
            if (
                not isinstance(reservation, dict)
                or reservation.get("seller_id") != seller_id
                or reservation.get("code") != code
            ):
                return "missing"
            if reservation.get("status") == "completed":
                return "completed"
            if reservation.get("status") != "waiting":
                return "closed"
            etag = current.headers.get("ETag")
            if not etag:
                raise ValueError("Firebase reservation response did not include an ETag")

            response = database.requests.put(
                url,
                headers={**headers, "if-match": etag},
                json={**reservation, "status": "completed", "completed_at": {".sv": "timestamp"}},
                timeout=8,
            )
            if response.status_code != 412:
                response.raise_for_status()
                return "completed"

        return "conflict"

    @staticmethod
    def _etag_conflict(result):
        return isinstance(result, dict) and set(result) == {"ETag", "value"}

    def insert_item(self, name, item_info):
        if not self.valid_key(name):
            raise ValueError("잘못된 상품 이름입니다.")
        snap = self.db.child("item").child(name).get_etag()
        if snap["value"] is not None:
            return False
        result = self.db.child("item").child(name).conditional_set(item_info, snap["ETag"])
        return not self._etag_conflict(result)

    def take_item_stock(self, name, qty):
        for _ in range(5):
            snap = self.db.child("item").child(name).get_etag()
            item = snap["value"]
            if not isinstance(item, dict):
                return None, "존재하지 않는 상품이에요."
            before = dict(item)
            stock = int(item.get("quantity", 0) or 0)
            if item.get("status") != "on_sale" or stock <= 0:
                return None, "지금은 예약할 수 없는 상품이에요."
            if not 1 <= qty <= stock:
                return None, f"수량은 1개부터 {stock}개까지 예약할 수 있어요."
            item["quantity"] = stock - qty
            if item["quantity"] <= 0:
                item["status"] = "sold_out"
            result = self.db.child("item").child(name).conditional_set(item, snap["ETag"])
            if not self._etag_conflict(result):
                return before, None
        return None, "예약이 몰리고 있어요. 잠시 후 다시 시도해 주세요."

    def return_item_stock(self, name, qty):
        for _ in range(5):
            snap = self.db.child("item").child(name).get_etag()
            item = snap["value"]
            if not isinstance(item, dict):
                return
            item["quantity"] = int(item.get("quantity", 0) or 0) + qty
            if item.get("status") == "sold_out" and item["quantity"] > 0:
                item["status"] = "on_sale"
            result = self.db.child("item").child(name).conditional_set(item, snap["ETag"])
            if not self._etag_conflict(result):
                return

    def get_items_by_seller(self, seller_id):
        return [(name, info) for name, info in self.get_items().items()
                if isinstance(info, dict) and info.get("seller_id") == seller_id]

    def get_reservations_by_user(self, field, user_id):
        rows = self.db.child("reservation").get().val() or {}
        found = [(key, info) for key, info in rows.items()
                 if isinstance(info, dict) and info.get(field) == user_id]
        found.sort(key=lambda row: str(row[1].get("created_at", "")), reverse=True)
        return found

    def get_reviews_by_writer(self, writer):
        found = [(key, info) for key, info in self.get_reviews().items()
                 if isinstance(info, dict) and info.get("writer") == writer]
        found.sort(key=lambda row: str(row[1].get("created_at", "")), reverse=True)
        return found

    def get_liked_items(self, user_id):
        if not self.valid_key(user_id):
            return []
        likes = self.db.child("like").child(user_id).get().val() or {}
        return [name for name, liked in likes.items() if liked is True]

    def get_user(self, user_id):
        return self.db.child("user").child(user_id).get().val()

    def user_duplicate_check(self, user_id):
        return self.db.child("user").child(user_id).get().val() is None

    def insert_user(self, data, pw_hash):
        user_id = data["user_id"]
        if not self.user_duplicate_check(user_id):
            return False

        user_info = {
            "id": user_id,
            "pw": pw_hash,
            "nickname": data["nickname"],
            "user_type": data["user_type"],
        }
        if data["user_type"] == "student":
            user_info["email"] = data["email_id"] + "@ewha.ac.kr"
            user_info["phone"] = data.get("phone", "")
        else:
            user_info["email"] = data["email"]
            user_info["store_name"] = data["store_name"]
            user_info["store_phone"] = data["store_phone"]
            user_info["store_address"] = data["store_address"]

        self.db.child("user").child(user_id).set(user_info)
        return True

    def find_user_ids_by_email(self, email):
        users = self.db.child("user").get().val() or {}
        email = email.strip().lower()
        return [
            user_id for user_id, info in users.items()
            if isinstance(info, dict) and str(info.get("email", "")).lower() == email
        ]

    def save_reset_code(self, user_id, info):
        self.db.child("reset_code").child(user_id).set(info)

    def get_reset_code(self, user_id):
        return self.db.child("reset_code").child(user_id).get().val()

    def update_reset_code(self, user_id, info):
        self.db.child("reset_code").child(user_id).update(info)

    def delete_reset_code(self, user_id):
        self.db.child("reset_code").child(user_id).remove()

    def update_password(self, user_id, pw_hash):
        self.db.child("user").child(user_id).update({"pw": pw_hash})

    def authenticate_user(self, user_id, pw_hash):
        if (not isinstance(user_id, str) or not user_id
                or any(char in user_id for char in '.#$[]/')
                or any(ord(char) < 32 or ord(char) == 127 for char in user_id)
                or len(user_id.encode('utf-8')) > 768):
            return None
        if not isinstance(pw_hash, str) or not re.fullmatch(r'[0-9a-f]{64}', pw_hash):
            return None

        user = self.db.child('user').child(user_id).get().val()
        if not isinstance(user, dict):
            return None
        stored_hash = user.get('pw')
        if not isinstance(stored_hash, str) or not re.fullmatch(r'[0-9a-f]{64}', stored_hash):
            return None
        if not hmac.compare_digest(stored_hash, pw_hash):
            return None
        if user.get('user_type') not in ('student', 'owner'):
            return None
        return {'id': user_id, 'user_type': user['user_type']}

    @staticmethod
    def valid_key(key):
        return (
            isinstance(key, str)
            and bool(key)
            and not any(c in key for c in ".#$[]/")
            and not any(ord(c) < 32 or ord(c) == 127 for c in key)
            and len(key.encode("utf-8")) <= 768
        )

    def get_heart(self, user_id, name):
        if not self.valid_key(user_id) or not self.valid_key(name):
            raise ValueError("잘못된 좋아요 경로입니다.")
        return self.db.child("like").child(user_id).child(name).get().val() is True

    def set_heart(self, user_id, name, liked):
        if not self.valid_key(user_id) or not self.valid_key(name):
            raise ValueError("잘못된 좋아요 경로입니다.")
        self.db.child("like").child(user_id).child(name).set(bool(liked))
        return bool(liked)