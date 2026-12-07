# 이화픽 (EwhaPick)

2026 오픈소스SW플랫폼 팀 프로젝트 · 팀 246

이화여대 주변 가게의 **마감 할인·이화인 할인 상품**을 학생이 미리 예약하고 매장에서 픽업하는 웹 서비스예요.
사장님은 남는 상품을 등록하고, 들어온 예약의 픽업을 처리하고, 받은 리뷰에 답글을 달 수 있어요.

## 목차
1. [테스트 계정](#테스트-계정)
2. [주요 기능](#주요-기능)
3. [시연 순서](#시연-순서)
4. [화면과 주소](#화면과-주소)
5. [기술 스택](#기술-스택)
6. [실행 방법](#실행-방법)
7. [설정 파일](#설정-파일)
8. [DB 구조](#db-구조)
9. [폴더 구조](#폴더-구조)
10. [라이선스](#라이선스)

## 테스트 계정

| 구분 | 아이디 | 비밀번호 | 이름 |
|---|---|---|---|
| 학생 | `ewha` | `abc123` | 김이화 |
| 사장님 | `cafe_ewha` | `abc123` | 카페 이화 |

- 학생으로 로그인하면 **상품 목록**, 사장님으로 로그인하면 **예약 관리** 화면으로 이동해요.
- 사장님 메뉴에도 **상품 목록**과 **리뷰 목록**이 있어서, 교수님 필수 시연(사장님이 상품 등록 → 학생이 리뷰 → 사장님이 리뷰 확인)을 그대로 할 수 있어요.
- 다른 계정으로 보려면 메뉴의 **로그아웃**을 누른 뒤 다시 로그인하면 돼요.

## 주요 기능

### 공통
- **회원가입**: 학생 / 사장님 중 선택해서 가입해요.
  - 아이디는 영문·숫자·밑줄 4~20자이고, **중복 확인**을 할 수 있어요.
  - 비밀번호는 영문과 숫자를 섞어 8자 이상이어야 해요.
  - 학생은 이화 메일(`@ewha.ac.kr`), 사장님은 가게 이름·전화번호·주소를 입력해요.
- **로그인·로그아웃**: "로그인 상태 유지"를 체크하면 7일 동안 로그인이 유지돼요.
- **아이디·비밀번호 찾기**
  - 가입한 이메일로 아이디를 찾아요. 아이디는 일부를 `*`로 가려서 보여 줘요.
  - 비밀번호는 이메일로 받은 인증번호(5분 안, 5회까지)로 확인한 뒤 새로 정해요.
- **반응형 화면**: 휴대폰부터 PC까지 화면 폭에 맞춰 보여요.

### 학생
- **상품 목록**
  - 할인 유형(마감 할인 / 이화인 할인)과 카테고리(베이커리·도시락·카페·분식)로 걸러 볼 수 있어요.
  - 한 페이지에 4개씩 보여요.
  - 위치 사용을 허용하면 가게까지의 거리가 표시돼요. 카카오 키가 필요해요.
- **상품 상세**
  - 가격, 할인율, 픽업 시간, 남은 수량, 가게 정보를 보여 줘요.
  - **좋아요**를 누를 수 있어요.
  - 수량을 골라 **예약**해요.
- **예약 완료**: 예약 번호, 4자리 **픽업 코드**, 결제 금액, 픽업 장소와 시간을 보여 줘요.
- **리뷰**
  - 리뷰 목록은 카테고리 필터와 최신순·별점 높은순·별점 낮은순 정렬을 지원해요.
  - 리뷰 상세에서 사장님 답글도 함께 볼 수 있어요.
  - 리뷰를 쓸 때는 별점 1~5점과 사진 1장(JPG·PNG)을 올려요.
- **마이페이지**: 예약 내역과 픽업 코드, 좋아요한 상품, 내가 쓴 리뷰를 보여 줘요.

### 사장님
- **상품 등록**
  - 사진은 1~5장(JPG·PNG·GIF·WEBP)까지 올릴 수 있어요.
  - 상품 이름, 할인 유형, 카테고리, 가격·할인율, 픽업 시간, 수량, 상태, 설명을 입력해요.
  - 같은 이름의 상품은 다시 등록할 수 없어요.
- **예약 관리**
  - 전체 / 픽업 대기 / 픽업 완료 / 취소로 걸러 볼 수 있어요.
  - 학생이 보여 주는 픽업 코드를 확인한 뒤 **픽업 완료** 처리해요.
- **받은 리뷰**: 평점 요약을 보고, 리뷰마다 **답글**을 달 수 있어요.
- **마이페이지**: 가게 정보, 판매·예약·리뷰 현황, 오늘 픽업 예정, 등록한 상품을 보여 줘요.

### 데이터를 안전하게 지키는 처리
- **재고 동시 예약 방지**
  - 여러 학생이 같은 상품을 동시에 예약해도 재고가 음수가 되지 않아요.
  - Firebase ETag 조건부 쓰기를 사용했어요.
  - 재고가 0이 되면 상품이 자동으로 **판매완료**로 바뀌어요.
- **같은 픽업 코드로 두 번 완료되지 않게 막기**: 픽업 완료도 조건부 쓰기로 처리해요.
- **비밀번호 저장**: 비밀번호는 SHA-256 해시로만 저장해요.
- **위조 요청 방지**: 모든 POST 요청에 CSRF 토큰을 확인해요.
- **페이지 권한**: 상품·리뷰 목록과 상세는 누구나 볼 수 있고, 예약·리뷰 작성·학생 마이페이지는 학생만, 상품 등록·예약 관리·받은 리뷰는 사장님만 들어갈 수 있어요.

## 시연 순서

### 필수 시나리오
1. **사장님 A**: 회원가입(사장님) → 로그인 → 상품 목록 → **상품 등록** → 로그아웃
2. **학생 B**: 로그인 → A가 등록한 **상품 상세** → **리뷰 작성** → 로그아웃
3. **사장님 A**: 로그인 → **리뷰 목록** → B가 쓴 **리뷰 상세**

단계마다 Firebase 콘솔에서 `user` → `item` → `review` 노드가 생기는 것을 확인해요.

### 이화픽 특화 기능
1. 학생 B: 상품 상세에서 **좋아요** → 수량을 골라 **예약** → 예약 완료 화면에서 **픽업 코드** 확인 (`reservation` 생성, `item` 재고 감소)
2. 사장님 A: **예약 관리**에서 픽업 코드를 확인하고 **픽업 완료** (`reservation` 상태가 `completed`로 변경)
3. 사장님 A: **받은 리뷰**에서 답글 작성 → 학생 B가 **리뷰 상세**에서 답글 확인 (`review`에 `reply` 추가)

## 화면과 주소

| 화면 | 주소 | 파일 | 접근 |
|---|---|---|---|
| 로그인 | `/login` | `pages/common/login/` | 누구나 |
| 회원가입 | `/signup` | `pages/common/signup/` | 누구나 |
| 아이디·비밀번호 찾기 | `/find` | `pages/common/find/` | 누구나 |
| 상품 목록 | `/products` | `pages/student/product_list/` | 누구나 |
| 상품 상세 | `/products/<상품 이름>` | `pages/student/product_detail/` | 누구나 (예약은 학생, 좋아요는 로그인 회원) |
| 예약 완료 | `/reserve/done/<예약 ID>` | `pages/student/reserve_done/` | 학생(본인 예약) |
| 리뷰 목록 | `/reviews` | `pages/student/review_list/` | 누구나 |
| 리뷰 상세 | `/reviews/<리뷰 ID>` | `pages/student/review_detail/` | 누구나 |
| 리뷰 작성 | `/reviews/write` | `pages/student/review_write/` | 학생 |
| 학생 마이페이지 | `/mypage` | `pages/student/mypage/` | 학생 |
| 상품 등록 | `/owner/products/new` | `pages/owner/product_register/` | 사장님 |
| 예약 관리 | `/owner/reservations` | `pages/owner/reservations/` | 사장님 |
| 받은 리뷰 | `/owner/reviews` | `pages/owner/reviews/` | 사장님 |
| 사장님 마이페이지 | `/owner/mypage` | `pages/owner/mypage/` | 사장님 |

`/`로 들어오면 사장님은 예약 관리, 그 외(학생·로그인 전)는 상품 목록으로 가요.

<details>
<summary>화면 없이 요청만 받는 주소</summary>

| 주소 | 방식 | 하는 일 |
|---|---|---|
| `/login_confirm` | POST | 로그인 확인 |
| `/logout` | POST | 로그아웃 |
| `/signup_post` | POST | 회원가입 저장 |
| `/check-id` | GET | 아이디 중복 확인 (JSON) |
| `/find/id` | POST | 아이디 찾기 |
| `/find/password/code` | POST | 비밀번호 재설정 인증번호 메일 발송 |
| `/find/password` | POST | 새 비밀번호 저장 |
| `/item_like/<상품 이름>` | GET·POST | 좋아요 조회·변경 (JSON) |
| `/reserve/<상품 이름>` | POST | 예약하고 재고 줄이기 |
| `/owner/reservations/pickup` | POST | 픽업 코드 확인·픽업 완료 처리 |
| `/owner/reviews/<리뷰 ID>/reply` | POST | 리뷰 답글 저장 |

</details>

## 기술 스택

| 구분 | 사용 기술 |
|---|---|
| Frontend | HTML, CSS, JavaScript, Jinja2 템플릿, Pretendard 폰트 |
| Backend | Python, Flask 3.1 |
| Database | Firebase Realtime Database (Pyrebase4 4.9.0) |
| 외부 API | 카카오 로컬 API(주소 → 좌표, 선택), Gmail SMTP(인증번호 메일, 선택) |

## 실행 방법

Python 3.10 이상이 필요해요. 실행 전에 `authentication/` 폴더에 Firebase 설정 파일 두 개를 넣어 주세요. ([설정 파일](#설정-파일) 참고)

```bash
git clone https://github.com/chanmi1125/2026_osp_project_246.git
cd 2026_osp_project_246

python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

python app.py
```

브라우저에서 http://127.0.0.1:5000 에 접속해요.

> **macOS에서 5000번 포트가 이미 사용 중이라고 나올 때**
> AirPlay 수신 모드가 5000번 포트를 쓰고 있어서 그래요. 아래처럼 다른 포트로 실행하고 http://127.0.0.1:5001 에 접속하면 돼요.
> ```bash
> flask --app app run --port 5001
> ```

## 설정 파일

**`authentication/` 폴더와 `.env`는 비밀 키가 들어 있어서 깃에 올리지 않아요.** `.gitignore`에 이미 들어 있으니, 팀원에게 따로 받아서 넣어 주세요.

| 파일 | 필수 | 용도 |
|---|---|---|
| `authentication/firebase_auth.json` | ✅ | Firebase 웹 앱 설정 (`apiKey`, `databaseURL` 등) |
| `authentication/serviceAccountKey.json` | ✅ | Firebase 서비스 계정 키. 없으면 DB 읽기·쓰기가 거부돼요. |
| `authentication/flask_secret_key.txt` | 자동 생성 | 로그인 세션용 키. 처음 실행할 때 자동으로 만들어져요. |
| `authentication/mail_auth.json` | 선택 | 비밀번호 찾기 인증번호 메일 발송용 Gmail 계정 |
| `.env` | 선택 | 카카오 REST API 키 (가게까지 거리 표시) |

### 키 파일 넣기 (압축 파일로 받은 경우)
필수 키 파일 두 개는 `ewhapick_firebase_keys.zip`으로 따로 전달해요. 압축 비밀번호는 **`0000`**이에요.

1. 위 [실행 방법](#실행-방법)대로 저장소를 내려받아요.
2. 받은 `ewhapick_firebase_keys.zip`을 저장소 폴더(`2026_osp_project_246`) 안에 넣어요.
3. 저장소 폴더에서 압축을 `authentication/` 폴더에 풀어요. 비밀번호를 물어보면 `0000`을 입력해요.
   ```
   mkdir -p authentication
   unzip ewhapick_firebase_keys.zip -d authentication
   ```
   Windows는 압축 파일을 우클릭 → **압축 풀기**(비밀번호 `0000`)로 `authentication` 폴더에 풀면 돼요. (기본 압축 풀기에서 비밀번호 창이 안 뜨면 7-Zip이나 반디집을 써 주세요.)
4. `authentication/` 안에 `firebase_auth.json`, `serviceAccountKey.json` 두 파일이 있으면 끝이에요. 압축 파일은 지워도 돼요.
5. `python app.py`로 실행하고 [테스트 계정](#테스트-계정)으로 로그인해요.

### 카카오 API (선택)
상품 목록에 가게까지 거리를 띄울 때 씁니다. 없어도 나머지 기능은 돌아가요.
```
cp .env.example .env
```
`.env`에 키 입력:
```
KAKAO_REST_API_KEY=여기에_키
```

### 메일 설정 (선택)
비밀번호 찾기 인증번호 메일용입니다. `authentication/mail_auth.json`
```json
{
  "sender": "Gmail 주소",
  "app_password": "앱 비밀번호",
  "sender_name": "이화픽"
}
```

## DB 구조

Firebase Realtime Database의 최상위 노드는 다음과 같아요.

```
user/<아이디>            id, pw(SHA-256), nickname, user_type(student|owner), email,
                          phone(학생) / store_name, store_phone, store_address(사장님)
item/<상품 이름>          name, price, discount_type(closing|ewha), discount_rate,
                          category(bakery|lunchbox|cafe|snack), status(on_sale|reserved|sold_out),
                          quantity, pickup_start, pickup_end, address, email, description,
                          img_path[], seller_id
reservation/<예약 ID>     reservation_no, code(픽업 코드 4자리), buyer_id, seller_id,
                          product_name, quantity, unit_price, total_price,
                          status(waiting|completed), created_at, completed_at
review/<리뷰 ID>          writer, product_name, seller_id, title, body, rating(1~5),
                          img_path, created_at, reply
like/<아이디>/<상품 이름>  true
reset_code/<아이디>       비밀번호 재설정 인증번호 (5분 뒤 만료)
```

- 상품은 **상품 이름을 키**로 저장해서, 같은 이름은 다시 등록할 수 없어요.
- 예약과 리뷰는 Firebase가 만들어 주는 고유 ID(`push`)를 키로 써요.
- DB 함수는 모두 `database.py`의 `DBhandler` 클래스에 있어요.

## 폴더 구조

```
app.py                      # 페이지 주소(라우트)와 요청 처리
database.py                 # Firebase 연결과 DB 함수 (DBhandler)
requirements.txt            # 설치할 라이브러리
.env.example                # 카카오 키 예시 파일
authentication/             # Firebase·메일 키 (깃에 안 올림)
pages/
  core/                     # 모든 페이지 공통
    base.html               #   공통 뼈대
    header.html             #   이화픽 헤더
    drawer.html             #   메뉴 서랍
    menu_student.html       #   학생 메뉴
    menu_owner.html         #   사장님 메뉴
    common.css              #   색상 변수, 버튼, 카드 등 공통 스타일
    menu.js                 #   메뉴 열기·닫기
  common/                   # 로그인 전: login, signup, find
  student/                  # product_list, product_detail, reserve_done,
                            # review_list, review_detail, review_write, mypage
  owner/                    # product_register, reservations, reviews, mypage
  images/                   # 기본 상품 이미지
  uploads/                  # 사장님·학생이 올린 상품·리뷰 사진
```

- 페이지마다 폴더 하나에 `이름.html / 이름.css / 이름.js`가 같이 있어요.
- 각 페이지는 `{% extends "core/base.html" %}`로 공통 뼈대를 쓰고, `{% block content %}` 안만 채워요.
- css·js·이미지 경로는 `pages/` 기준으로 써요. 예: `{{ url_for('static', filename='student/product_list/product_list.css') }}`

## 라이선스

[MIT License](LICENSE)
