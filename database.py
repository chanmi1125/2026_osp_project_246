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
    def insert_item(self, name, data, img_paths):
        item_info = {
            "seller_id": data["seller_id"],
            "price": int(data["price"].replace(",", "")),
            "address": data["address"],
            "status": data["status"],
            "email": data["email"],
            "img_path": img_paths,
            "discount_type": data["discount_type"],
            "category": data["category"],
            "discount_rate": int(data["discount_rate"]),
            "pickup_start": data["pickup_start"],
            "pickup_end": data["pickup_end"],
            "quantity": int(data["quantity"]),
            "description": data.get("description", "")
        }

        self.db.child("item").child(name).set(item_info)

        return True

    def get_items(self):
        """item 노드 전체 {상품이름: 상품정보}. 없으면 빈 딕셔너리"""
        return self.db.child("item").get().val() or {}

    def get_item(self, name):
        """상품 이름을 키로 조회. 없으면 None."""
        return self.db.child("item").child(name).get().val()

    def insert_review(self, review_info):
        """review 노드 아래에 push()로 저장하고 자동 생성된 키를 돌려줌"""
        return self.db.child("review").push(review_info)["name"]

    def get_reviews(self):
        """Return reviews keyed by their Firebase push IDs."""
        return self.db.child("review").get().val() or {}

    def get_review_by_id(self, review_id):
        """Read one review without changing the stored schema."""
        return self.db.child("review").child(review_id).get().val()

    def set_review_reply(self, review_id, reply):
        """Save the owner's reply without replacing the other review fields."""
        if not self.valid_key(review_id):
            raise ValueError("잘못된 리뷰 경로입니다.")
        self.db.child("review").child(review_id).update({"reply": reply})

    def insert_reservation(self, reservation_info):
        """reservation 노드 아래에 push()로 저장하고 자동 생성된 키를 돌려줌"""
        return self.db.child("reservation").push(reservation_info)["name"]

    def get_reservation(self, reservation_id):
        """예약 하나 조회. 없으면 None"""
        return self.db.child("reservation").child(reservation_id).get().val()

    def get_owner_reservations(self, seller_id):
        """서버에서 로그인한 사장님의 예약만 골라 반환한다."""
        rows = self.db.child("reservation").get().val() or {}
        if not isinstance(rows, dict):
            return {}
        return {
            key: row for key, row in sorted(rows.items(), reverse=True)
            if isinstance(row, dict) and row.get("seller_id") == seller_id
        }

    def complete_owner_pickup(self, reservation_id, seller_id, code):
        """예약을 읽은 시점의 ETag가 일치할 때만 완료 상태를 저장한다."""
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

    def update_item_stock(self, name, quantity):
        """남은 수량을 바꾸고, 0개가 되면 판매완료로 바꿈"""
        update = {"quantity": quantity}
        if quantity <= 0:
            update["status"] = "sold_out"
        self.db.child("item").child(name).update(update)

    # ETag 조건부 저장: 읽은 뒤 다른 요청이 먼저 바꿨으면 412 응답(dict: ETag, value)이 옴
    @staticmethod
    def _etag_conflict(result):
        return isinstance(result, dict) and set(result) == {"ETag", "value"}

    def create_item(self, name, item_info):
        """같은 이름의 상품이 없을 때만 저장. 저장하면 True, 이미 있으면 False"""
        if not self.valid_key(name):
            raise ValueError("잘못된 상품 이름입니다.")
        snap = self.db.child("item").child(name).get_etag()
        if snap["value"] is not None:
            return False
        result = self.db.child("item").child(name).conditional_set(item_info, snap["ETag"])
        return not self._etag_conflict(result)

    def take_item_stock(self, name, qty):
        """재고를 qty만큼 줄임. 동시에 예약해도 남은 수량보다 많이 빠지지 않음.
        성공하면 (줄이기 전 상품 정보, None), 실패하면 (None, 안내 문장)"""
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
        """예약 저장에 실패했을 때 줄였던 재고를 되돌림"""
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
        """이 사장님이 등록한 상품 [(상품이름, 정보)]"""
        return [(name, info) for name, info in self.get_items().items()
                if isinstance(info, dict) and info.get("seller_id") == seller_id]

    def get_reservations_by_user(self, field, user_id):
        """field가 user_id인 예약 [(예약키, 정보)] 최신순. field: buyer_id 또는 seller_id"""
        rows = self.db.child("reservation").get().val() or {}
        found = [(key, info) for key, info in rows.items()
                 if isinstance(info, dict) and info.get(field) == user_id]
        found.sort(key=lambda row: str(row[1].get("created_at", "")), reverse=True)
        return found

    def get_reviews_by_writer(self, writer):
        """이 학생이 쓴 리뷰 [(리뷰키, 정보)] 최신순"""
        found = [(key, info) for key, info in self.get_reviews().items()
                 if isinstance(info, dict) and info.get("writer") == writer]
        found.sort(key=lambda row: str(row[1].get("created_at", "")), reverse=True)
        return found

    def get_liked_items(self, user_id):
        """좋아요(true)를 누른 상품 이름 목록"""
        if not self.valid_key(user_id):
            return []
        likes = self.db.child("like").child(user_id).get().val() or {}
        return [name for name, liked in likes.items() if liked is True]

    def get_user(self, user_id):
        """user/아이디 정보. 없으면 None"""
        return self.db.child("user").child(user_id).get().val()

    def user_duplicate_check(self, user_id):
        """이미 있는 아이디면 False, 쓸 수 있으면 True"""
        return self.db.child("user").child(user_id).get().val() is None

    def insert_user(self, data, pw_hash):
        """user 노드 아래에 아이디를 키로 저장. 중복이면 False"""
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
        """이 이메일로 가입한 아이디 목록 (대소문자 구분 없음)"""
        users = self.db.child("user").get().val() or {}
        email = email.strip().lower()
        return [
            user_id for user_id, info in users.items()
            if isinstance(info, dict) and str(info.get("email", "")).lower() == email
        ]

    def save_reset_code(self, user_id, info):
        """비밀번호 찾기 인증번호 정보를 reset_code/아이디 에 저장"""
        self.db.child("reset_code").child(user_id).set(info)

    def get_reset_code(self, user_id):
        return self.db.child("reset_code").child(user_id).get().val()

    def update_reset_code(self, user_id, info):
        self.db.child("reset_code").child(user_id).update(info)

    def delete_reset_code(self, user_id):
        self.db.child("reset_code").child(user_id).remove()

    def update_password(self, user_id, pw_hash):
        """user/아이디의 비밀번호 해시만 바꿈"""
        self.db.child("user").child(user_id).update({"pw": pw_hash})

    def authenticate_user(self, user_id, pw_hash):
        """Firebase user/<아이디>의 기존 해시를 확인하고 최소 회원 정보만 반환."""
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
    
    # Firebase 경로 유효성 검사
    @staticmethod
    def valid_key(key):
        return (
            isinstance(key, str)
            and bool(key)
            and not any(c in key for c in ".#$[]/")
            and not any(ord(c) < 32 or ord(c) == 127 for c in key)
            and len(key.encode("utf-8")) <= 768
        )

    # 상품 좋아요 상태 조회 (누르지 않았으면 False)
    def get_heart(self, user_id, name):
        if not self.valid_key(user_id) or not self.valid_key(name):
            raise ValueError("잘못된 좋아요 경로입니다.")
        return self.db.child("like").child(user_id).child(name).get().val() is True

    # 상품 좋아요 상태 저장 (True: 좋아요, False: 취소)
    def set_heart(self, user_id, name, liked):
        if not self.valid_key(user_id) or not self.valid_key(name):
            raise ValueError("잘못된 좋아요 경로입니다.")
        self.db.child("like").child(user_id).child(name).set(bool(liked))
        return bool(liked)