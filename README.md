# KDU 셔틀버스 좌석 예약 (소프트웨어개발 1차 · 2221027 박용우)

Flask + SQLite로 만든 경동대학교 셔틀버스 좌석 예약 웹앱입니다.

## 실행 방법

```bash
pip install flask
python app.py
```

브라우저에서 http://127.0.0.1:5000 으로 접속합니다. `database.db`는 처음 실행할 때 자동으로 만들어집니다.

## 구성

- `app.py` — 서버 (회원가입, 로그인, 좌석 예약)
- `templates/` — `index.html`, `login.html`, `register.html`
- `static/bg.jpg` — 배경 이미지
- `shuttle_plan_from_docs.pdf` — 셔틀 운행 계획 자료
