import sqlite3
import datetime
from typing import List, Dict, Any, Optional
from config import (
    DATABASE_PATH,
    TELEMETRY_INTERVAL_SECONDS,
    OFFLINE_TIMEOUT_SECONDS,
    DEFAULT_TEMP_THRESHOLD,
    DEFAULT_GAS_THRESHOLD,
    DEFAULT_SIM_ROOM_ID,
    DEFAULT_SIM_ROOM_NAME,
    DEFAULT_SIM_FLOOR,
    STATUS_NORMAL,
    STATUS_OFFLINE,
    STATUS_CRITICAL,
    STATUS_ACKNOWLEDGED,
    HAZARD_NONE,
    HAZARD_GAS,
    HAZARD_FIRE,
    HAZARD_COMBINED,
)


def get_db_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    target_path = db_path or DATABASE_PATH
    conn = sqlite3.connect(target_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Optional[str] = None) -> None:
    conn = get_db_connection(db_path)
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS rooms (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                floor TEXT NOT NULL,
                temp_threshold REAL NOT NULL DEFAULT 50.0,
                gas_threshold REAL NOT NULL DEFAULT 300.0,
                is_simulation INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS telemetry_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id TEXT NOT NULL,
                temperature REAL NOT NULL,
                gas_ppm REAL NOT NULL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (room_id) REFERENCES rooms(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS incident_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id TEXT NOT NULL,
                hazard_type TEXT NOT NULL,
                temperature REAL NOT NULL,
                gas_ppm REAL NOT NULL,
                status TEXT NOT NULL,
                acknowledged_by TEXT,
                acknowledged_at TIMESTAMP,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (room_id) REFERENCES rooms(id) ON DELETE CASCADE
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_telemetry_room_ts ON telemetry_history(room_id, timestamp DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_incident_room ON incident_logs(room_id, timestamp DESC)")

        # Ensure default simulation room exists
        cur = conn.execute("SELECT id FROM rooms WHERE id = ?", (DEFAULT_SIM_ROOM_ID,))
        if not cur.fetchone():
            conn.execute("""
                INSERT INTO rooms (id, name, floor, temp_threshold, gas_threshold, is_simulation)
                VALUES (?, ?, ?, ?, ?, 1)
            """, (DEFAULT_SIM_ROOM_ID, DEFAULT_SIM_ROOM_NAME, DEFAULT_SIM_FLOOR, DEFAULT_TEMP_THRESHOLD, DEFAULT_GAS_THRESHOLD))

            # Initial normal telemetry seed
            conn.execute("""
                INSERT INTO telemetry_history (room_id, temperature, gas_ppm)
                VALUES (?, 22.5, 45.0)
            """, (DEFAULT_SIM_ROOM_ID,))
    conn.close()


def add_room(
    room_id: str,
    name: str,
    floor: str,
    temp_threshold: float = DEFAULT_TEMP_THRESHOLD,
    gas_threshold: float = DEFAULT_GAS_THRESHOLD,
    is_simulation: bool = False,
    db_path: Optional[str] = None
) -> Dict[str, Any]:
    conn = get_db_connection(db_path)
    with conn:
        conn.execute("""
            INSERT INTO rooms (id, name, floor, temp_threshold, gas_threshold, is_simulation)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (room_id, name, floor, temp_threshold, gas_threshold, 1 if is_simulation else 0))
    conn.close()
    return {
        "id": room_id,
        "name": name,
        "floor": floor,
        "temp_threshold": temp_threshold,
        "gas_threshold": gas_threshold,
        "is_simulation": is_simulation
    }


def delete_room(room_id: str, db_path: Optional[str] = None) -> bool:
    conn = get_db_connection(db_path)
    with conn:
        cur = conn.execute("DELETE FROM rooms WHERE id = ?", (room_id,))
        deleted = cur.rowcount > 0
    conn.close()
    return deleted


def record_telemetry(
    room_id: str,
    temperature: float,
    gas_ppm: float,
    db_path: Optional[str] = None
) -> Dict[str, Any]:
    conn = get_db_connection(db_path)
    with conn:
        # Check room exists or auto-register if unknown sensor
        cur = conn.execute("SELECT id, name, floor, temp_threshold, gas_threshold FROM rooms WHERE id = ?", (room_id,))
        room = cur.fetchone()
        if not room:
            try:
                conn.execute("""
                    INSERT OR IGNORE INTO rooms (id, name, floor, temp_threshold, gas_threshold, is_simulation)
                    VALUES (?, ?, ?, ?, ?, 0)
                """, (room_id, f"Otaq — {room_id}", "Bilinməyən Mərtəbə", DEFAULT_TEMP_THRESHOLD, DEFAULT_GAS_THRESHOLD))
            except Exception:
                pass
            temp_threshold = DEFAULT_TEMP_THRESHOLD
            gas_threshold = DEFAULT_GAS_THRESHOLD
        else:
            temp_threshold = room["temp_threshold"]
            gas_threshold = room["gas_threshold"]

        # Insert telemetry
        conn.execute("""
            INSERT INTO telemetry_history (room_id, temperature, gas_ppm)
            VALUES (?, ?, ?)
        """, (room_id, temperature, gas_ppm))

        # Check for hazard condition
        is_gas = gas_ppm >= gas_threshold
        is_temp = temperature >= temp_threshold

        hazard_type = HAZARD_NONE
        if is_gas and is_temp:
            hazard_type = HAZARD_COMBINED
        elif is_gas:
            hazard_type = HAZARD_GAS
        elif is_temp:
            hazard_type = HAZARD_FIRE

        # If hazard exists, record active incident if not already logged as active
        if hazard_type != HAZARD_NONE:
            # Check latest active incident for room
            cur_inc = conn.execute("""
                SELECT id, status FROM incident_logs
                WHERE room_id = ?
                ORDER BY timestamp DESC LIMIT 1
            """, (room_id,))
            last_inc = cur_inc.fetchone()

            # If no incident or last one was resolved/closed, create new KRİTİK incident
            if not last_inc or last_inc["status"] not in (STATUS_CRITICAL, STATUS_ACKNOWLEDGED):
                conn.execute("""
                    INSERT INTO incident_logs (room_id, hazard_type, temperature, gas_ppm, status)
                    VALUES (?, ?, ?, ?, ?)
                """, (room_id, hazard_type, temperature, gas_ppm, STATUS_CRITICAL))
            elif last_inc["status"] == STATUS_ACKNOWLEDGED:
                # If acknowledged, update the current reading in incident log or leave acknowledged until cleared
                pass

    conn.close()
    return {
        "room_id": room_id,
        "temperature": temperature,
        "gas_ppm": gas_ppm,
        "hazard_type": hazard_type
    }


def acknowledge_alarm(room_id: str, user_name: str = "Növbətçi Menecer", db_path: Optional[str] = None) -> bool:
    conn = get_db_connection(db_path)
    now = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    with conn:
        # Acknowledge the most recent active KRİTİK incident
        cur = conn.execute("""
            UPDATE incident_logs
            SET status = ?, acknowledged_by = ?, acknowledged_at = ?
            WHERE room_id = ? AND status = ?
        """, (STATUS_ACKNOWLEDGED, user_name, now, room_id, STATUS_CRITICAL))
        updated = cur.rowcount > 0
    conn.close()
    return updated


def get_all_rooms_status(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_db_connection(db_path)
    cur = conn.execute("SELECT * FROM rooms ORDER BY id ASC")
    rooms = cur.fetchall()

    now = datetime.datetime.utcnow()
    result = []

    for r in rooms:
        room_id = r["id"]
        # Fetch latest telemetry
        cur_t = conn.execute("""
            SELECT temperature, gas_ppm, timestamp
            FROM telemetry_history
            WHERE room_id = ?
            ORDER BY id DESC LIMIT 1
        """, (room_id,))
        latest_t = cur_t.fetchone()

        # Fetch recent 10 telemetry points for sparkline/trend
        cur_hist = conn.execute("""
            SELECT temperature, gas_ppm, timestamp
            FROM telemetry_history
            WHERE room_id = ?
            ORDER BY id DESC LIMIT 10
        """, (room_id,))
        history = [
            {"temperature": h["temperature"], "gas_ppm": h["gas_ppm"], "timestamp": h["timestamp"]}
            for h in reversed(cur_hist.fetchall())
        ]

        # Fetch latest incident
        cur_inc = conn.execute("""
            SELECT id, hazard_type, status, acknowledged_by, acknowledged_at, timestamp
            FROM incident_logs
            WHERE room_id = ?
            ORDER BY id DESC LIMIT 1
        """, (room_id,))
        latest_inc = cur_inc.fetchone()

        if not latest_t:
            status = STATUS_OFFLINE
            hazard = HAZARD_NONE
            temp = None
            gas = None
            last_seen = None
            seconds_ago = None
        else:
            temp = latest_t["temperature"]
            gas = latest_t["gas_ppm"]
            last_seen_str = latest_t["timestamp"]
            # Calculate offline timeout
            try:
                # Handle SQLite timestamp parsing
                last_seen_dt = datetime.datetime.fromisoformat(last_seen_str.replace(" ", "T"))
                seconds_ago = (now - last_seen_dt).total_seconds()
            except Exception:
                seconds_ago = 0.0

            is_offline = seconds_ago > OFFLINE_TIMEOUT_SECONDS
            is_gas_crit = gas >= r["gas_threshold"]
            is_temp_crit = temp >= r["temp_threshold"]
            has_hazard = is_gas_crit or is_temp_crit

            if is_gas_crit and is_temp_crit:
                hazard = HAZARD_COMBINED
            elif is_gas_crit:
                hazard = HAZARD_GAS
            elif is_temp_crit:
                hazard = HAZARD_FIRE
            else:
                hazard = HAZARD_NONE

            if is_offline:
                status = STATUS_OFFLINE
            elif has_hazard:
                # Check if acknowledged
                if latest_inc and latest_inc["status"] == STATUS_ACKNOWLEDGED:
                    status = STATUS_ACKNOWLEDGED
                else:
                    status = STATUS_CRITICAL
            else:
                status = STATUS_NORMAL

        result.append({
            "id": r["id"],
            "name": r["name"],
            "floor": r["floor"],
            "temp_threshold": r["temp_threshold"],
            "gas_threshold": r["gas_threshold"],
            "is_simulation": bool(r["is_simulation"]),
            "temperature": temp,
            "gas_ppm": gas,
            "status": status,
            "hazard_type": hazard,
            "seconds_since_last_seen": round(seconds_ago, 1) if seconds_ago is not None else None,
            "telemetry_interval": TELEMETRY_INTERVAL_SECONDS,
            "history": history,
            "acknowledged_by": latest_inc["acknowledged_by"] if latest_inc and status == STATUS_ACKNOWLEDGED else None,
            "acknowledged_at": latest_inc["acknowledged_at"] if latest_inc and status == STATUS_ACKNOWLEDGED else None,
        })

    conn.close()
    return result


def get_incident_logs(limit: int = 50, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_db_connection(db_path)
    cur = conn.execute("""
        SELECT i.id, i.room_id, r.name as room_name, r.floor, i.hazard_type,
               i.temperature, i.gas_ppm, i.status, i.acknowledged_by,
               i.acknowledged_at, i.timestamp
        FROM incident_logs i
        LEFT JOIN rooms r ON i.room_id = r.id
        ORDER BY i.id DESC LIMIT ?
    """, (limit,))
    logs = [dict(row) for row in cur.fetchall()]
    conn.close()
    return logs
