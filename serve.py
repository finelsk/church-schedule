# 교회 일정 페이지 서버
# - KSM/김해교회 일정 API 프록시
# - 일정·방송담당자 공용 저장(data/store.json)
# 사용: py -3 serve.py  →  http://127.0.0.1:8765/code_artifact.html

import json
import os
import re
import threading
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

ROOT = os.path.dirname(os.path.abspath(__file__))
HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", "8765"))
DATA_DIR = os.path.join(ROOT, "data")
STORE_PATH = os.path.join(DATA_DIR, "store.json")
STORE_LOCK = threading.Lock()

SCHEDULE_PREFIX = "https://ghc.jbch.org/newsnotice/church_sche/listSchedule.php"
PROCESS_URL = "https://ghc.jbch.org/newsnotice/church_sche/process.php"
SEMINAR_LIST_URL = "https://ghc.jbch.org/newsnotice/church_sche_seminar/seminar.php?flag=1&chId=42"


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def default_store():
    return {
        "schedules": [],
        "settings": {"staffList": []},
        "remoteMeta": {},
        "updatedAt": None,
    }


def read_store():
    with STORE_LOCK:
        if not os.path.exists(STORE_PATH):
            return default_store()
        try:
            with open(STORE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return default_store()
        if not isinstance(data, dict):
            return default_store()
        data.setdefault("schedules", [])
        data.setdefault("settings", {"staffList": []})
        data.setdefault("remoteMeta", {})
        if not isinstance(data["schedules"], list):
            data["schedules"] = []
        if not isinstance(data["settings"], dict):
            data["settings"] = {"staffList": []}
        if not isinstance(data["remoteMeta"], dict):
            data["remoteMeta"] = {}
        data["settings"].setdefault("staffList", [])
        return data


def write_store(data):
    os.makedirs(DATA_DIR, exist_ok=True)
    payload = {
        "schedules": data.get("schedules", []),
        "settings": data.get("settings", {"staffList": []}),
        "remoteMeta": data.get("remoteMeta", {}),
        "updatedAt": utc_now(),
    }
    tmp_path = STORE_PATH + ".tmp"
    with STORE_LOCK:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, STORE_PATH)
    return payload


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def _write_bytes(self, code, content_type, data):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _write_json(self, code, obj):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._write_bytes(code, "application/json; charset=utf-8", raw)

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _fetch(self, url, data=None):
        headers = {"User-Agent": "Mozilla/5.0", "Accept": "*/*"}
        if data is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
        with urlopen(req, timeout=20) as res:
            return res.read()

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == "/api/store":
            self._write_json(200, read_store())
            return

        if parsed.path == "/api/schedules":
            target = parse_qs(parsed.query).get("url", [""])[0]
            if not target.startswith(SCHEDULE_PREFIX):
                self.send_error(400, "허용되지 않은 일정 주소입니다.")
                return
            try:
                data = self._fetch(target)
            except URLError as exc:
                self.send_error(502, f"일정 서버 연결 실패: {exc.reason}")
                return
            self._write_bytes(200, "application/json; charset=utf-8", data)
            return

        if parsed.path == "/api/seminar-detail":
            sche_id = parse_qs(parsed.query).get("id", [""])[0]
            if not sche_id.isdigit():
                self.send_error(400, "잘못된 일정 ID입니다.")
                return
            try:
                raw = self._fetch(PROCESS_URL, f"mode=loadSche_seminar&id={sche_id}".encode("utf-8")).decode(
                    "utf-8", errors="replace"
                )
            except (URLError, HTTPError) as exc:
                self.send_error(502, f"상세 조회 실패: {getattr(exc, 'reason', exc)}")
                return
            self._write_json(200, parse_seminar_detail(raw))
            return

        if parsed.path == "/api/seminar-places":
            year = parse_qs(parsed.query).get("year", [""])[0]
            if not year.isdigit():
                self.send_error(400, "잘못된 연도입니다.")
                return
            try:
                raw = self._fetch(f"{SEMINAR_LIST_URL}&selYear={year}").decode("utf-8", errors="replace")
            except (URLError, HTTPError) as exc:
                self.send_error(502, f"세미나 목록 조회 실패: {getattr(exc, 'reason', exc)}")
                return
            self._write_json(200, parse_seminar_places(raw))
            return

        return super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/store":
            self.send_error(404, "Not Found")
            return
        try:
            body = self._read_json_body()
        except json.JSONDecodeError:
            self.send_error(400, "JSON 형식이 올바르지 않습니다.")
            return

        current = read_store()
        if "schedules" in body and isinstance(body["schedules"], list):
            current["schedules"] = body["schedules"]
        if "settings" in body and isinstance(body["settings"], dict):
            current["settings"] = body["settings"]
            current["settings"].setdefault("staffList", [])
            if not isinstance(current["settings"].get("staffList"), list):
                current["settings"]["staffList"] = []
        if "remoteMeta" in body and isinstance(body["remoteMeta"], dict):
            merged = dict(current.get("remoteMeta") or {})
            for key, value in body["remoteMeta"].items():
                if not key or not isinstance(value, dict):
                    continue
                prev = merged.get(key) or {}
                merged[key] = {
                    "speaker": value.get("speaker") or prev.get("speaker") or "",
                    "location": value.get("location") or prev.get("location") or "",
                    "baseTitle": value.get("baseTitle") or prev.get("baseTitle") or "",
                    "manager": value.get("manager") or prev.get("manager") or "",
                    "phone": value.get("phone") or prev.get("phone") or "",
                    "memo": value.get("memo") or prev.get("memo") or "",
                }
            current["remoteMeta"] = merged
        saved = write_store(current)
        self._write_json(200, {"ok": True, "store": saved})

    def do_PUT(self):
        self.do_POST()


def parse_seminar_detail(raw):
    title_m = re.search(r"modal-title\s+text-white[^>]*>\s*([^<]+?)\s*<", raw)
    speaker_m = re.search(r"강사</span><div class='sv-val'>([^<]*)", raw)
    return {
        "ok": "@@ok@@" in raw,
        "title": (title_m.group(1).strip() if title_m else ""),
        "speaker": (speaker_m.group(1).strip() if speaker_m else ""),
    }


def parse_seminar_places(raw):
    places = {}
    for m in re.finditer(r"sche_(\d+)\b([\s\S]*?)(?=sche_\d+\b|$)", raw):
        sche_id, body = m.group(1), m.group(2)
        house = re.search(r"icon_house_alt[^>]*>\s*</i>\s*([^<]+)", body)
        group = re.search(r"icon_group[^>]*>\s*</i>\s*([^<]+)", body)
        if not house:
            continue
        places[sche_id] = {
            "place": house.group(1).strip(),
            "speaker": group.group(1).strip() if group else "",
        }
    return places


if __name__ == "__main__":
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(STORE_PATH):
        write_store(default_store())
    os.chdir(ROOT)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"교회 일정 페이지: http://127.0.0.1:{PORT}/code_artifact.html")
    print(f"같은 Wi-Fi의 다른 PC/휴대폰: http://<이 PC IP>:{PORT}/code_artifact.html")
    print(f"공용 저장 파일: {STORE_PATH}")
    server.serve_forever()
