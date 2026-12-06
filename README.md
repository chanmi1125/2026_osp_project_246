# 2026_osp_project_246

2026 오픈소스SW플랫폼 팀 프로젝트 (팀 246)

## 실행 방법
```
python3 -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
브라우저에서 http://127.0.0.1:5000 접속

### Firebase 연결
- `authentication/firebase_auth.json`(웹 앱 설정)과 `authentication/serviceAccountKey.json`(서비스 계정 키)이 있어야 DB를 읽고 쓸 수 있어요. 깃에는 안 올라가니 팀원한테 따로 받아서 넣어 주세요.
- 이 파일들은 절대 깃에 올리면 안 돼요. (`.gitignore`에 `authentication/`이 들어 있어요)

### 가게 거리 표시 (선택)
- `.env.example`을 복사해 `.env`를 만들고 `KAKAO_REST_API_KEY`에 카카오 REST API 키를 넣으면 상품 목록에 가게까지의 거리가 표시돼요. 없어도 다른 기능은 정상 동작해요.

### 비밀번호 찾기 메일 설정
- 비밀번호 찾기 인증번호는 Gmail로 보내요. `authentication/mail_auth.json` 파일이 있어야 메일이 나가요. (없어도 다른 기능은 정상 동작)
- 이 파일도 깃에 안 올라가니 팀원한테 따로 받아서 넣어 주세요.
```json
{
  "sender": "보내는 Gmail 주소",
  "app_password": "Gmail 앱 비밀번호 16자리",
  "sender_name": "이화픽"
}
```

## 폴더 구조
```
app.py                      # 페이지 주소(라우트)
database.py                 # Firebase 연결 (DBhandler)
authentication/             # Firebase 키 (깃에 안 올림)
pages/
  core/                     # 공통 (담당: 박찬미)
    base.html               # 모든 페이지 공통 뼈대
    header.html             # 이화픽 헤더
    menu_student.html       # 학생 메뉴
    menu_owner.html         # 사장님 메뉴
    common.css              # 색상 변수, 버튼, 카드 등 공통 스타일
    menu.js                 # 메뉴 열기/닫기
  images/                   # 상품·가게 이미지
  common/                   # 로그인 전: login, signup
  student/                  # product_list, product_detail, reserve_done, review_list, review_detail, review_write, mypage
  owner/                    # product_register, reservations, reviews, mypage
```
- 페이지마다 폴더 하나에 `이름.html / 이름.css / 이름.js`가 같이 있어요.
- 각 페이지는 `{% extends "core/base.html" %}` 후 `{% block content %}` 안만 채우면 돼요.
- css·js·이미지 경로는 `{{ url_for('static', filename='student/product_list/product_list.css') }}`처럼 `pages/` 기준으로 써요.

## 라이선스
[MIT License](LICENSE)
