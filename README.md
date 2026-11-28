# 김해교회 일정표

교회/강연회 일정을 동기화하고, 방송실 담당자를 일정 제목에 표시하는 웹 앱입니다.

## 로컬 실행

```bash
py -3 serve.py
```

브라우저에서 `http://127.0.0.1:8765/code_artifact.html` 을 엽니다. Windows는 `start.bat` 도 사용할 수 있습니다.

## Render 배포

1. 이 저장소를 GitHub에 연결합니다.
2. [Render](https://render.com) 에서 **New → Blueprint** 또는 **Web Service** 로 저장소를 가져옵니다.
3. `render.yaml` 설정이 있으면 그대로 사용합니다.
   - Build: `pip install -r requirements.txt`
   - Start: `python serve.py`
   - 디스크를 `/opt/render/project/src/data` 에 마운트하면 공용 저장소(`store.json`)가 유지됩니다.

## 주요 API

- `GET/POST /api/store` — 직접 등록 일정·방송담당자 공용 저장
- `GET /api/schedules?url=...` — 김해교회 일정 프록시
- `GET /api/seminar-detail?id=...` — 강연회 강사/제목
- `GET /api/seminar-places?year=...` — 강연회 장소/강사 목록
