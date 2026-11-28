import crypto from "node:crypto";
import { getStore } from "@netlify/blobs";

const STATUS_NORMAL = "NORMAL";
const STATUS_OFFLINE = "OFFLINE";
const STATUS_CRITICAL = "KRİTİK";
const STATUS_ACKNOWLEDGED = "TƏSDİQLƏNİB";

const DEFAULT_TEMP_LIMIT = 45.0;
const DEFAULT_GAS_LIMIT = 300;
const DEFAULT_SMOKE_LIMIT = 300;
const OFFLINE_TIMEOUT_MS = Number(process.env.OFFLINE_TIMEOUT_SEC || 10) * 1000;
const SESSION_TTL_SEC = 12 * 60 * 60;
const COOKIE_NAME = "campsafe_session";

function formatAzTimestamp(ms = Date.now()) {
  const date = new Date(ms);
  const pad = (n) => String(n).padStart(2, "0");
  return (
    `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())} ` +
    `${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())}`
  );
}

function createInitialState() {
  const nowStr = formatAzTimestamp();
  return {
    nextRoomId: 4,
    nextLogId: 2,
    rooms: [
      {
        id: 1,
        device_id: "ESP-101",
        name: "Otaq 101",
        floor: "1-ci mərtəbə",
        temp: 0.0,
        gas: 0,
        smoke: 0,
        temp_limit: DEFAULT_TEMP_LIMIT,
        gas_limit: DEFAULT_GAS_LIMIT,
        smoke_limit: DEFAULT_SMOKE_LIMIT,
        status: STATUS_OFFLINE,
        acknowledged: 0,
        last_seen: 0,
        updated_at: nowStr,
      },
      {
        id: 2,
        device_id: "ESP-204",
        name: "Otaq 204",
        floor: "2-ci mərtəbə",
        temp: 0.0,
        gas: 0,
        smoke: 0,
        temp_limit: DEFAULT_TEMP_LIMIT,
        gas_limit: DEFAULT_GAS_LIMIT,
        smoke_limit: DEFAULT_SMOKE_LIMIT,
        status: STATUS_OFFLINE,
        acknowledged: 0,
        last_seen: 0,
        updated_at: nowStr,
      },
      {
        id: 3,
        device_id: "ESP-302",
        name: "Laboratoriya 302",
        floor: "3-cü mərtəbə",
        temp: 0.0,
        gas: 0,
        smoke: 0,
        temp_limit: DEFAULT_TEMP_LIMIT,
        gas_limit: DEFAULT_GAS_LIMIT,
        smoke_limit: DEFAULT_SMOKE_LIMIT,
        status: STATUS_OFFLINE,
        acknowledged: 0,
        last_seen: 0,
        updated_at: nowStr,
      },
    ],
    logs: [
      {
        id: 1,
        timestamp: nowStr,
        room_id: null,
        device_id: "SİSTEM",
        room_name: "Ümumi Sistem",
        floor: "-",
        event_type: "SİSTEM",
        temp: null,
        gas: null,
        smoke: null,
        message: "CampSafe bulud monitorinq xidməti işə salındı.",
      },
    ],
  };
}

function getFallbackMemoryStore() {
  if (!globalThis.__campsafeMemoryState) {
    globalThis.__campsafeMemoryState = createInitialState();
  }
  return globalThis.__campsafeMemoryState;
}

async function loadState() {
  try {
    const store = getStore("campsafe");
    const existing = await store.get("state", { type: "json" });
    if (existing && Array.isArray(existing.rooms) && Array.isArray(existing.logs)) {
      return { state: existing, useBlob: true };
    }
    const initial = createInitialState();
    await store.setJSON("state", initial);
    return { state: initial, useBlob: true };
  } catch {
    return { state: getFallbackMemoryStore(), useBlob: false };
  }
}

async function saveState(state, useBlob) {
  if (state.logs.length > 200) {
    state.logs = state.logs.slice(0, 200);
  }
  if (useBlob) {
    try {
      const store = getStore("campsafe");
      await store.setJSON("state", state);
      return;
    } catch {
      // Fallback to in-memory state if blob write fails
    }
  }
  globalThis.__campsafeMemoryState = state;
}

function addLog(state, entry) {
  state.logs.unshift({
    id: state.nextLogId++,
    timestamp: formatAzTimestamp(),
    room_id: entry.room_id ?? null,
    device_id: entry.device_id,
    room_name: entry.room_name,
    floor: entry.floor,
    event_type: entry.event_type,
    temp: entry.temp ?? null,
    gas: entry.gas ?? null,
    smoke: entry.smoke ?? null,
    message: entry.message,
  });
}

function applyOfflineTimeouts(state) {
  const nowMs = Date.now();
  const nowStr = formatAzTimestamp(nowMs);
  let changed = false;

  for (const room of state.rooms) {
    if (
      room.status !== STATUS_OFFLINE &&
      room.last_seen > 0 &&
      nowMs - room.last_seen > OFFLINE_TIMEOUT_MS
    ) {
      room.status = STATUS_OFFLINE;
      room.updated_at = nowStr;
      addLog(state, {
        room_id: room.id,
        device_id: room.device_id,
        room_name: room.name,
        floor: room.floor,
        event_type: STATUS_OFFLINE,
        temp: room.temp,
        gas: room.gas,
        smoke: room.smoke,
        message: `Sensor bağlantısı kəsildi (${Math.round(OFFLINE_TIMEOUT_MS / 1000)} san. məlumat yoxdur).`,
      });
      changed = true;
    }
  }
  return changed;
}

function getAuthConfig() {
  const username = process.env.ADMIN_USERNAME || "admin";
  const password = process.env.ADMIN_PASSWORD || "CampSafe2026!";
  const secret =
    process.env.SESSION_SECRET ||
    crypto.createHash("sha256").update(`${username}:${password}:campsafe-jwt`).digest("hex");
  return { username, password, secret };
}

function safeEqualString(a, b) {
  const hashA = crypto.createHash("sha256").update(String(a)).digest();
  const hashB = crypto.createHash("sha256").update(String(b)).digest();
  return crypto.timingSafeEqual(hashA, hashB);
}

function signSessionToken(username, secret) {
  const payload = {
    user: username,
    exp: Math.floor(Date.now() / 1000) + SESSION_TTL_SEC,
  };
  const payloadB64 = Buffer.from(JSON.stringify(payload), "utf8").toString("base64url");
  const sigB64 = crypto
    .createHmac("sha256", secret)
    .update(payloadB64)
    .digest("base64url");
  return `${payloadB64}.${sigB64}`;
}

function verifySessionToken(token, secret) {
  if (!token || typeof token !== "string" || !token.includes(".")) {
    return null;
  }
  const [payloadB64, sigB64] = token.split(".", 2);
  if (!payloadB64 || !sigB64) return null;

  const expectedSig = crypto
    .createHmac("sha256", secret)
    .update(payloadB64)
    .digest("base64url");

  if (!safeEqualString(sigB64, expectedSig)) {
    return null;
  }
  try {
    const parsed = JSON.parse(Buffer.from(payloadB64, "base64url").toString("utf8"));
    if (!parsed || typeof parsed.user !== "string" || typeof parsed.exp !== "number") {
      return null;
    }
    if (parsed.exp < Math.floor(Date.now() / 1000)) {
      return null;
    }
    return parsed.user;
  } catch {
    return null;
  }
}

function parseCookies(cookieHeader) {
  const result = {};
  if (!cookieHeader) return result;
  for (const part of cookieHeader.split(";")) {
    const idx = part.indexOf("=");
    if (idx === -1) continue;
    const key = part.slice(0, idx).trim();
    const val = part.slice(idx + 1).trim();
    if (key) result[key] = decodeURIComponent(val);
  }
  return result;
}

function getAuthenticatedUser(req) {
  const { secret } = getAuthConfig();
  const authHeader = req.headers.get("authorization") || "";
  if (authHeader.startsWith("Bearer ")) {
    const token = authHeader.slice(7).trim();
    const user = verifySessionToken(token, secret);
    if (user) return user;
  }
  const cookies = parseCookies(req.headers.get("cookie") || "");
  if (cookies[COOKIE_NAME]) {
    return verifySessionToken(cookies[COOKIE_NAME], secret);
  }
  return null;
}

function jsonResponse(status, payload, extraHeaders = {}) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      ...extraHeaders,
    },
  });
}

async function readJsonBody(req) {
  const text = await req.text();
  if (!text.trim()) return {};
  const parsed = JSON.parse(text);
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("JSON məlumatı obyekt formatında olmalıdır.");
  }
  return parsed;
}

function validateAndApplyTelemetry(state, data) {
  const deviceId = data.device_id;
  if (typeof deviceId !== "string" || !deviceId.trim()) {
    return { ok: false, message: "Etibarlı 'device_id' sahəsi tələb olunur." };
  }
  const cleanDeviceId = deviceId.trim();
  if (cleanDeviceId.length > 64) {
    return { ok: false, message: "'device_id' uzunluğu maksimum 64 simvol ola bilər." };
  }

  for (const key of ["temp", "gas", "smoke"]) {
    if (!(key in data) || typeof data[key] === "boolean") {
      return { ok: false, message: "'temp', 'gas' və 'smoke' sahələri rəqəm formatında olmalıdır." };
    }
  }

  const temp = Number(data.temp);
  const gasRaw = Number(data.gas);
  const smokeRaw = Number(data.smoke);
  if (!Number.isFinite(temp) || !Number.isFinite(gasRaw) || !Number.isFinite(smokeRaw)) {
    return { ok: false, message: "Sensor göstəriciləri sonlu ədədlər olmalıdır." };
  }
  if (temp < -50 || temp > 250) {
    return { ok: false, message: "Temperatur göstəricisi icazə verilən aralıqdan kənardır." };
  }

  const gas = Math.round(gasRaw);
  const smoke = Math.round(smokeRaw);
  if (gas < 0 || gas > 100000 || smoke < 0 || smoke > 100000) {
    return { ok: false, message: "Qaz və ya tüstü göstəricisi icazə verilən aralıqdan kənardır." };
  }

  const nowMs = Date.now();
  const nowStr = formatAzTimestamp(nowMs);
  let room = state.rooms.find((r) => r.device_id === cleanDeviceId);

  if (!room) {
    const roomName = String(data.room || data.room_name || "").trim() || `Cihaz ${cleanDeviceId}`;
    const floor = String(data.floor || "").trim() || "Təyin edilməyib";
    room = {
      id: state.nextRoomId++,
      device_id: cleanDeviceId,
      name: roomName,
      floor,
      temp: 0.0,
      gas: 0,
      smoke: 0,
      temp_limit: DEFAULT_TEMP_LIMIT,
      gas_limit: DEFAULT_GAS_LIMIT,
      smoke_limit: DEFAULT_SMOKE_LIMIT,
      status: STATUS_OFFLINE,
      acknowledged: 0,
      last_seen: 0,
      updated_at: nowStr,
    };
    state.rooms.push(room);
    addLog(state, {
      room_id: room.id,
      device_id: cleanDeviceId,
      room_name: roomName,
      floor,
      event_type: "YENİ CİHAZ",
      message: `Yeni sensor avtomatik qeydiyyata alındı: ${roomName} (${cleanDeviceId})`,
    });
  }

  const isCritical =
    temp >= Number(room.temp_limit) ||
    gas >= Number(room.gas_limit) ||
    smoke >= Number(room.smoke_limit);

  const prevStatus = room.status;
  let acknowledged = Number(room.acknowledged || 0);
  let newStatus = STATUS_NORMAL;

  if (isCritical) {
    newStatus = acknowledged ? STATUS_ACKNOWLEDGED : STATUS_CRITICAL;
  } else {
    newStatus = STATUS_NORMAL;
    acknowledged = 0;
  }

  room.temp = Math.round(temp * 100) / 100;
  room.gas = gas;
  room.smoke = smoke;
  room.status = newStatus;
  room.acknowledged = acknowledged;
  room.last_seen = nowMs;
  room.updated_at = nowStr;

  if (isCritical && prevStatus !== STATUS_CRITICAL && prevStatus !== STATUS_ACKNOWLEDGED) {
    const reasons = [];
    if (temp >= Number(room.temp_limit)) reasons.push(`Temperatur: ${temp.toFixed(1)} °C`);
    if (gas >= Number(room.gas_limit)) reasons.push(`Qaz: ${gas} PPM`);
    if (smoke >= Number(room.smoke_limit)) reasons.push(`Tüstü: ${smoke} PPM`);
    addLog(state, {
      room_id: room.id,
      device_id: room.device_id,
      room_name: room.name,
      floor: room.floor,
      event_type: STATUS_CRITICAL,
      temp: room.temp,
      gas: room.gas,
      smoke: room.smoke,
      message: `Kritik hədd aşımı! ${reasons.join(", ")}`,
    });
  } else if (!isCritical && (prevStatus === STATUS_CRITICAL || prevStatus === STATUS_ACKNOWLEDGED)) {
    addLog(state, {
      room_id: room.id,
      device_id: room.device_id,
      room_name: room.name,
      floor: room.floor,
      event_type: STATUS_NORMAL,
      temp: room.temp,
      gas: room.gas,
      smoke: room.smoke,
      message: "Göstəricilər normal səviyyəyə qayıtdı.",
    });
  }

  return { ok: true, message: `${room.name} (${cleanDeviceId}) yeniləndi.`, room };
}

function buildStatusSnapshot(state, authUser) {
  const rooms = state.rooms;
  const normalCount = rooms.filter((r) => r.status === STATUS_NORMAL).length;
  const criticalRooms = rooms.filter((r) => r.status === STATUS_CRITICAL);
  const ackRooms = rooms.filter((r) => r.status === STATUS_ACKNOWLEDGED);
  const offlineCount = rooms.filter((r) => r.status === STATUS_OFFLINE).length;

  let banner;
  if (criticalRooms.length > 0) {
    banner = {
      level: "critical",
      text: `DİQQƏT! KRİTİK HƏYƏCAN: ${criticalRooms.map((r) => r.name).join(", ")}`,
    };
  } else if (ackRooms.length > 0) {
    banner = {
      level: "ack",
      text: `HƏYƏCAN TƏSDİQLƏNDİ — Nəzarət davam edir (${ackRooms.map((r) => r.name).join(", ")})`,
    };
  } else if (rooms.length > 0 && offlineCount === rooms.length) {
    banner = {
      level: "offline",
      text: "Bütün sensorlar OFFLINE vəziyyətindədir — Məlumat gözlənilir",
    };
  } else {
    banner = {
      level: "normal",
      text: "SİSTEM NORMAL REJİMDƏDİR — Bütün aktiv otaqlar təhlükəsizdir",
    };
  }

  return {
    server_time: formatAzTimestamp(),
    authenticated: Boolean(authUser),
    admin_user: authUser || null,
    banner,
    summary: {
      total: rooms.length,
      normal: normalCount,
      critical: criticalRooms.length,
      acknowledged: ackRooms.length,
      offline: offlineCount,
    },
    rooms,
    logs: state.logs.slice(0, 50),
  };
}

export default async (req) => {
  const url = new URL(req.url);
  const path = url.pathname
    .replace(/^\/\.netlify\/functions\/api/, "")
    .replace(/^\/api/, "") || "/";

  const { state, useBlob } = await loadState();
  const offlineChanged = applyOfflineTimeouts(state);
  if (offlineChanged) {
    await saveState(state, useBlob);
  }

  const authUser = getAuthenticatedUser(req);

  if (req.method === "GET" && path === "/status") {
    return jsonResponse(200, buildStatusSnapshot(state, authUser));
  }

  if (req.method === "GET" && path === "/auth/me") {
    return jsonResponse(200, {
      authenticated: Boolean(authUser),
      admin_user: authUser || null,
    });
  }

  if (req.method === "POST" && path === "/auth/login") {
    let body;
    try {
      body = await readJsonBody(req);
    } catch {
      return jsonResponse(400, { ok: false, message: "Yanlış sorğu formatı göndərildi." });
    }

    const { username, password, secret } = getAuthConfig();
    const inputUser = String(body.username || "").trim();
    const inputPass = String(body.password || "");

    if (!safeEqualString(inputUser, username) || !safeEqualString(inputPass, password)) {
      return jsonResponse(401, {
        ok: false,
        message: "İstifadəçi adı və ya şifrə yanlışdır.",
      });
    }

    const token = signSessionToken(username, secret);
    const secureFlag = url.protocol === "https:" ? "; Secure" : "";
    const cookie =
      `${COOKIE_NAME}=${encodeURIComponent(token)}; Path=/; HttpOnly; SameSite=Lax; ` +
      `Max-Age=${SESSION_TTL_SEC}${secureFlag}`;

    return jsonResponse(
      200,
      { ok: true, user: username, message: "Admin girişi uğurla tamamlandı." },
      { "Set-Cookie": cookie }
    );
  }

  if (req.method === "POST" && path === "/auth/logout") {
    const secureFlag = url.protocol === "https:" ? "; Secure" : "";
    const cookie = `${COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0${secureFlag}`;
    return jsonResponse(
      200,
      { ok: true, message: "Hesabdan çıxış edildi." },
      { "Set-Cookie": cookie }
    );
  }

  if (req.method === "POST" && path === "/telemetry") {
    const expectedKey = process.env.TELEMETRY_API_KEY || "";
    let body;
    try {
      body = await readJsonBody(req);
    } catch {
      return jsonResponse(400, { ok: false, message: "Yanlış JSON formatı göndərildi." });
    }

    if (expectedKey) {
      const providedKey = req.headers.get("x-api-key") || body.api_key || "";
      if (!safeEqualString(providedKey, expectedKey)) {
        return jsonResponse(401, {
          ok: false,
          message: "Telemetriya API açarı etibarsızdır.",
        });
      }
    }

    const result = validateAndApplyTelemetry(state, body);
    if (!result.ok) {
      return jsonResponse(400, result);
    }
    await saveState(state, useBlob);
    return jsonResponse(200, result);
  }

  // Protected admin endpoints below
  if (!authUser) {
    return jsonResponse(401, {
      ok: false,
      message: "Bu əməliyyat üçün admin girişi tələb olunur.",
    });
  }

  if (req.method === "POST" && path === "/ack") {
    let body;
    try {
      body = await readJsonBody(req);
    } catch {
      return jsonResponse(400, { ok: false, message: "Yanlış sorğu formatı göndərildi." });
    }

    let roomId = null;
    if ("room_id" in body && body.room_id !== null && body.room_id !== undefined) {
      if (typeof body.room_id === "boolean") {
        return jsonResponse(400, { ok: false, message: "Yanlış otaq ID dəyəri." });
      }
      roomId = Number(body.room_id);
      if (!Number.isInteger(roomId)) {
        return jsonResponse(400, { ok: false, message: "Yanlış otaq ID dəyəri." });
      }
    }

    const nowStr = formatAzTimestamp();
    let count = 0;
    for (const room of state.rooms) {
      if (room.status === STATUS_CRITICAL && (roomId === null || room.id === roomId)) {
        room.status = STATUS_ACKNOWLEDGED;
        room.acknowledged = 1;
        room.updated_at = nowStr;
        addLog(state, {
          room_id: room.id,
          device_id: room.device_id,
          room_name: room.name,
          floor: room.floor,
          event_type: STATUS_ACKNOWLEDGED,
          temp: room.temp,
          gas: room.gas,
          smoke: room.smoke,
          message: `Həyəcan operator tərəfindən təsdiqləndi (Veb Panel · ${authUser}).`,
        });
        count += 1;
      }
    }

    if (count > 0) {
      await saveState(state, useBlob);
    }
    return jsonResponse(200, {
      ok: true,
      acknowledged_count: count,
      message:
        count > 0
          ? `${count} kritik həyəcan təsdiqləndi.`
          : "Təsdiqlənəcək aktiv kritik həyəcan tapılmadı.",
    });
  }

  if (req.method === "POST" && path === "/rooms") {
    let body;
    try {
      body = await readJsonBody(req);
    } catch {
      return jsonResponse(400, { ok: false, message: "Yanlış sorğu formatı göndərildi." });
    }

    const deviceId = String(body.device_id || "").trim();
    const name = String(body.name || "").trim();
    const floor = String(body.floor || "").trim();
    const tempLimit = Number(body.temp_limit ?? DEFAULT_TEMP_LIMIT);
    const gasLimit = Math.round(Number(body.gas_limit ?? DEFAULT_GAS_LIMIT));
    const smokeLimit = Math.round(Number(body.smoke_limit ?? DEFAULT_SMOKE_LIMIT));

    if (!deviceId || !name || !floor) {
      return jsonResponse(400, {
        ok: false,
        message: "Cihaz ID, Otaq Adı və Mərtəbə sahələri boş buraxıla bilməz.",
      });
    }
    if (
      !Number.isFinite(tempLimit) ||
      tempLimit <= 0 ||
      !Number.isFinite(gasLimit) ||
      gasLimit <= 0 ||
      !Number.isFinite(smokeLimit) ||
      smokeLimit <= 0
    ) {
      return jsonResponse(400, {
        ok: false,
        message: "Hədd dəyərləri sıfırdan böyük olmalıdır.",
      });
    }
    if (state.rooms.some((r) => r.device_id === deviceId)) {
      return jsonResponse(409, {
        ok: false,
        message: "Bu Cihaz ID artıq başqa otağa təyin edilib.",
      });
    }

    const room = {
      id: state.nextRoomId++,
      device_id: deviceId,
      name,
      floor,
      temp: 0.0,
      gas: 0,
      smoke: 0,
      temp_limit: tempLimit,
      gas_limit: gasLimit,
      smoke_limit: smokeLimit,
      status: STATUS_OFFLINE,
      acknowledged: 0,
      last_seen: 0,
      updated_at: formatAzTimestamp(),
    };
    state.rooms.push(room);
    addLog(state, {
      room_id: room.id,
      device_id: room.device_id,
      room_name: room.name,
      floor: room.floor,
      event_type: "SİSTEM",
      message: `Yeni otaq əlavə edildi (${authUser}).`,
    });
    await saveState(state, useBlob);
    return jsonResponse(201, { ok: true, room, message: "Otaq uğurla əlavə edildi." });
  }

  if (req.method === "PUT" && path === "/rooms") {
    let body;
    try {
      body = await readJsonBody(req);
    } catch {
      return jsonResponse(400, { ok: false, message: "Yanlış sorğu formatı göndərildi." });
    }

    const roomId = Number(body.id);
    const room = state.rooms.find((r) => r.id === roomId);
    if (!room) {
      return jsonResponse(404, { ok: false, message: "Otaq tapılmadı." });
    }

    const deviceId = String(body.device_id || "").trim();
    const name = String(body.name || "").trim();
    const floor = String(body.floor || "").trim();
    const tempLimit = Number(body.temp_limit ?? room.temp_limit);
    const gasLimit = Math.round(Number(body.gas_limit ?? room.gas_limit));
    const smokeLimit = Math.round(Number(body.smoke_limit ?? room.smoke_limit));

    if (!deviceId || !name || !floor) {
      return jsonResponse(400, {
        ok: false,
        message: "Cihaz ID, Otaq Adı və Mərtəbə sahələri boş buraxıla bilməz.",
      });
    }
    if (
      !Number.isFinite(tempLimit) ||
      tempLimit <= 0 ||
      !Number.isFinite(gasLimit) ||
      gasLimit <= 0 ||
      !Number.isFinite(smokeLimit) ||
      smokeLimit <= 0
    ) {
      return jsonResponse(400, {
        ok: false,
        message: "Hədd dəyərləri sıfırdan böyük olmalıdır.",
      });
    }
    if (state.rooms.some((r) => r.device_id === deviceId && r.id !== roomId)) {
      return jsonResponse(409, {
        ok: false,
        message: "Bu Cihaz ID artıq başqa otağa təyin edilib.",
      });
    }

    room.device_id = deviceId;
    room.name = name;
    room.floor = floor;
    room.temp_limit = tempLimit;
    room.gas_limit = gasLimit;
    room.smoke_limit = smokeLimit;
    room.updated_at = formatAzTimestamp();

    addLog(state, {
      room_id: room.id,
      device_id: room.device_id,
      room_name: room.name,
      floor: room.floor,
      event_type: "SİSTEM",
      message: `Otaq məlumatları yeniləndi (${authUser}).`,
    });
    await saveState(state, useBlob);
    return jsonResponse(200, { ok: true, room, message: "Otaq məlumatları yeniləndi." });
  }

  if (req.method === "DELETE" && path === "/rooms") {
    let body;
    try {
      body = await readJsonBody(req);
    } catch {
      return jsonResponse(400, { ok: false, message: "Yanlış sorğu formatı göndərildi." });
    }

    const roomId = Number(body.id);
    const idx = state.rooms.findIndex((r) => r.id === roomId);
    if (idx === -1) {
      return jsonResponse(404, { ok: false, message: "Otaq tapılmadı." });
    }

    const [removed] = state.rooms.splice(idx, 1);
    addLog(state, {
      device_id: removed.device_id,
      room_name: removed.name,
      floor: removed.floor,
      event_type: "SİSTEM",
      message: `Otaq sistemdən silindi (${authUser}).`,
    });
    await saveState(state, useBlob);
    return jsonResponse(200, { ok: true, message: "Otaq silindi." });
  }

  if (req.method === "POST" && path === "/simulate") {
    let body;
    try {
      body = await readJsonBody(req);
    } catch {
      return jsonResponse(400, { ok: false, message: "Yanlış sorğu formatı göndərildi." });
    }

    const mode = body.mode === "critical" ? "critical" : "normal";
    if (state.rooms.length === 0) {
      return jsonResponse(400, { ok: false, message: "Simulyasiya üçün otaq yoxdur." });
    }

    const targetIndex = Number.isInteger(body.room_id)
      ? state.rooms.findIndex((r) => r.id === body.room_id)
      : 0;
    const target = state.rooms[targetIndex >= 0 ? targetIndex : 0];

    for (const room of state.rooms) {
      const isTargetCritical = mode === "critical" && room.id === target.id;
      const payload = isTargetCritical
        ? {
            device_id: room.device_id,
            temp: 54.2,
            gas: 465,
            smoke: 430,
          }
        : {
            device_id: room.device_id,
            temp: Number((22.0 + Math.random() * 4.5).toFixed(1)),
            gas: Math.floor(60 + Math.random() * 75),
            smoke: Math.floor(40 + Math.random() * 60),
          };
      validateAndApplyTelemetry(state, payload);
    }

    await saveState(state, useBlob);
    return jsonResponse(200, {
      ok: true,
      message:
        mode === "critical"
          ? `${target.name} üçün sınaq kritik həyəcan göndərildi.`
          : "Bütün otaqlar üçün normal sınaq göstəriciləri göndərildi.",
    });
  }

  return jsonResponse(404, { ok: false, message: "Axtarılan ünvan tapılmadı." });
};
