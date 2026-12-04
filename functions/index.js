const { onRequest } = require("firebase-functions/v2/https");
const { setGlobalOptions } = require("firebase-functions/v2");

setGlobalOptions({ region: "asia-northeast3", maxInstances: 10 });

const SCHEDULE_PREFIX = "https://ghc.jbch.org/newsnotice/church_sche/listSchedule.php";
const PROCESS_URL = "https://ghc.jbch.org/newsnotice/church_sche/process.php";
const SEMINAR_LIST_URL = "https://ghc.jbch.org/newsnotice/church_sche_seminar/seminar.php?flag=1&chId=42";

function sendJson(res, code, obj) {
  res.status(code).set("Cache-Control", "no-store").json(obj);
}

async function fetchText(url, init) {
  const response = await fetch(url, {
    ...init,
    headers: {
      "User-Agent": "Mozilla/5.0",
      Accept: "*/*",
      ...(init && init.headers),
    },
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.text();
}

function parseSeminarDetail(raw) {
  const titleM = String(raw).match(/modal-title\s+text-white[^>]*>\s*([^<]+?)\s*</);
  const speakerM = String(raw).match(/강사<\/span><div class='sv-val'>([^<]*)/);
  return {
    ok: String(raw).includes("@@ok@@"),
    title: titleM ? titleM[1].trim() : "",
    speaker: speakerM ? speakerM[1].trim() : "",
  };
}

function parseSeminarPlaces(raw) {
  const places = {};
  const text = String(raw);
  const re = /sche_(\d+)\b([\s\S]*?)(?=sche_\d+\b|$)/g;
  let match;
  while ((match = re.exec(text))) {
    const scheId = match[1];
    const body = match[2];
    const house = body.match(/icon_house_alt[^>]*>\s*<\/i>\s*([^<]+)/);
    if (!house) continue;
    const group = body.match(/icon_group[^>]*>\s*<\/i>\s*([^<]+)/);
    places[scheId] = {
      place: house[1].trim(),
      speaker: group ? group[1].trim() : "",
    };
  }
  return places;
}

exports.api = onRequest({ cors: true, invoker: "public" }, async (req, res) => {
  const path = String(req.path || "");
  try {
    if (req.method === "OPTIONS") {
      res.status(204).send("");
      return;
    }

    if (path.endsWith("/schedules") || path.includes("/api/schedules")) {
      const target = String(req.query.url || "");
      if (!target.startsWith(SCHEDULE_PREFIX)) {
        sendJson(res, 400, { error: "허용되지 않은 일정 주소입니다." });
        return;
      }
      const data = await fetchText(target);
      res.status(200).set({ "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" }).send(data);
      return;
    }

    if (path.endsWith("/seminar-detail") || path.includes("/api/seminar-detail")) {
      const scheId = String(req.query.id || "");
      if (!/^\d+$/.test(scheId)) {
        sendJson(res, 400, { error: "잘못된 일정 ID입니다." });
        return;
      }
      const raw = await fetchText(PROCESS_URL, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: `mode=loadSche_seminar&id=${scheId}`,
      });
      sendJson(res, 200, parseSeminarDetail(raw));
      return;
    }

    if (path.endsWith("/seminar-places") || path.includes("/api/seminar-places")) {
      const year = String(req.query.year || "");
      if (!/^\d+$/.test(year)) {
        sendJson(res, 400, { error: "잘못된 연도입니다." });
        return;
      }
      const raw = await fetchText(`${SEMINAR_LIST_URL}&selYear=${year}`);
      sendJson(res, 200, parseSeminarPlaces(raw));
      return;
    }

    sendJson(res, 404, { error: "Not Found" });
  } catch (err) {
    sendJson(res, 502, { error: String((err && err.message) || err) });
  }
});
