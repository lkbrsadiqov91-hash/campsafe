"""CampSafe sistemi üçün SQLite verilənlər bazası idarəetmə modulu."""

from datetime import datetime
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from src.config import (
    DB_FILE,
    DEFAULT_GAS_LIMIT,
    DEFAULT_SMOKE_LIMIT,
    DEFAULT_TEMP_LIMIT,
    OFFLINE_TIMEOUT_SEC,
    STATUS_ACKNOWLEDGED,
    STATUS_CRITICAL,
    STATUS_NORMAL,
    STATUS_OFFLINE,
)

DEFAULT_SAMPLE_ROOMS = [
    ("ESP-101", "Otaq 101", "1-ci mərtəbə"),
    ("ESP-204", "Otaq 204", "2-ci mərtəbə"),
    ("ESP-302", "Laboratoriya 302", "3-cü mərtəbə"),
]


class DatabaseManager:
    """Otaqlar və hadisə jurnalları üçün thread-safe SQLite meneceri."""

    def __init__(self, db_path: str = DB_FILE) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        self._seed_default_rooms()

    def _init_schema(self) -> None:
        """Verilənlər bazası cədvəllərini yaradır."""
        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS rooms (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    floor TEXT NOT NULL,
                    temp REAL NOT NULL DEFAULT 0.0,
                    gas INTEGER NOT NULL DEFAULT 0,
                    smoke INTEGER NOT NULL DEFAULT 0,
                    temp_limit REAL NOT NULL DEFAULT 45.0,
                    gas_limit INTEGER NOT NULL DEFAULT 300,
                    smoke_limit INTEGER NOT NULL DEFAULT 300,
                    status TEXT NOT NULL DEFAULT 'OFFLINE',
                    acknowledged INTEGER NOT NULL DEFAULT 0,
                    last_seen REAL NOT NULL DEFAULT 0.0,
                    updated_at TEXT NOT NULL DEFAULT ''
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS incident_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    room_id INTEGER,
                    device_id TEXT NOT NULL,
                    room_name TEXT NOT NULL,
                    floor TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    temp REAL,
                    gas INTEGER,
                    smoke INTEGER,
                    message TEXT NOT NULL
                )
                """
            )
            self._conn.commit()

    def _seed_default_rooms(self) -> None:
        """Otaqlar cədvəli boş olduqda nümunə otaqları əlavə edir."""
        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM rooms")
            count = cursor.fetchone()[0]
            if count == 0:
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                for device_id, name, floor in DEFAULT_SAMPLE_ROOMS:
                    cursor.execute(
                        """
                        INSERT INTO rooms (
                            device_id, name, floor, temp, gas, smoke,
                            temp_limit, gas_limit, smoke_limit,
                            status, acknowledged, last_seen, updated_at
                        )
                        VALUES (?, ?, ?, 0.0, 0, 0, ?, ?, ?, ?, 0, 0.0, ?)
                        """,
                        (
                            device_id,
                            name,
                            floor,
                            DEFAULT_TEMP_LIMIT,
                            DEFAULT_GAS_LIMIT,
                            DEFAULT_SMOKE_LIMIT,
                            STATUS_OFFLINE,
                            now_str,
                        ),
                    )
                self._conn.commit()

    def close(self) -> None:
        """Verilənlər bazası bağlantısını təhlükəsiz bağlayır."""
        with self._lock:
            self._conn.close()

    @staticmethod
    def _row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
        if row is None:
            return None
        return dict(row)

    def create_room(
        self,
        device_id: str,
        name: str,
        floor: str,
        temp_limit: float = DEFAULT_TEMP_LIMIT,
        gas_limit: int = DEFAULT_GAS_LIMIT,
        smoke_limit: int = DEFAULT_SMOKE_LIMIT,
    ) -> Dict[str, Any]:
        """Yeni otaq qeydi yaradır."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute(
                """
                INSERT INTO rooms (
                    device_id, name, floor, temp, gas, smoke,
                    temp_limit, gas_limit, smoke_limit,
                    status, acknowledged, last_seen, updated_at
                )
                VALUES (?, ?, ?, 0.0, 0, 0, ?, ?, ?, ?, 0, 0.0, ?)
                """,
                (
                    device_id.strip(),
                    name.strip(),
                    floor.strip(),
                    float(temp_limit),
                    int(gas_limit),
                    int(smoke_limit),
                    STATUS_OFFLINE,
                    now_str,
                ),
            )
            room_id = cursor.lastrowid
            self._conn.commit()
            cursor.execute("SELECT * FROM rooms WHERE id = ?", (room_id,))
            return dict(cursor.fetchone())

    def get_all_rooms(self) -> List[Dict[str, Any]]:
        """Bütün otaqları siyahı şəklində qaytarır."""
        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute("SELECT * FROM rooms ORDER BY id ASC")
            return [dict(row) for row in cursor.fetchall()]

    def get_room_by_id(self, room_id: int) -> Optional[Dict[str, Any]]:
        """ID-yə görə otağı qaytarır."""
        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute("SELECT * FROM rooms WHERE id = ?", (room_id,))
            return self._row_to_dict(cursor.fetchone())

    def get_room_by_device_id(self, device_id: str) -> Optional[Dict[str, Any]]:
        """Cihaz ID-sinə görə otağı qaytarır."""
        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute("SELECT * FROM rooms WHERE device_id = ?", (device_id,))
            return self._row_to_dict(cursor.fetchone())

    def get_or_register_room_by_device(
        self,
        device_id: str,
        default_name: Optional[str] = None,
        default_floor: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], bool]:
        """Cihaz ID-sinə görə otağı tapır və ya mövcud deyilsə avtomatik qeydiyyata alır."""
        clean_device_id = device_id.strip()
        room_name = (default_name or "").strip() or f"Cihaz {clean_device_id}"
        room_floor = (default_floor or "").strip() or "Təyin edilməyib"
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute(
                "SELECT * FROM rooms WHERE device_id = ?",
                (clean_device_id,),
            )
            existing = cursor.fetchone()
            if existing is not None:
                return dict(existing), False

            cursor.execute(
                """
                INSERT INTO rooms (
                    device_id, name, floor, temp, gas, smoke,
                    temp_limit, gas_limit, smoke_limit,
                    status, acknowledged, last_seen, updated_at
                )
                VALUES (?, ?, ?, 0.0, 0, 0, ?, ?, ?, ?, 0, 0.0, ?)
                """,
                (
                    clean_device_id,
                    room_name,
                    room_floor,
                    DEFAULT_TEMP_LIMIT,
                    DEFAULT_GAS_LIMIT,
                    DEFAULT_SMOKE_LIMIT,
                    STATUS_OFFLINE,
                    now_str,
                ),
            )
            room_id = cursor.lastrowid
            cursor.execute(
                """
                INSERT INTO incident_logs (
                    timestamp, room_id, device_id, room_name, floor,
                    event_type, temp, gas, smoke, message
                )
                VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?)
                """,
                (
                    now_str,
                    room_id,
                    clean_device_id,
                    room_name,
                    room_floor,
                    "YENİ CİHAZ",
                    f"Yeni Wi-Fi sensoru avtomatik qeydiyyata alındı: {room_name} ({clean_device_id})",
                ),
            )
            self._conn.commit()
            cursor.execute("SELECT * FROM rooms WHERE id = ?", (room_id,))
            return dict(cursor.fetchone()), True

    def update_room(
        self,
        room_id: int,
        device_id: str,
        name: str,
        floor: str,
        temp_limit: float,
        gas_limit: int,
        smoke_limit: int,
    ) -> Optional[Dict[str, Any]]:
        """Mövcud otağın məlumatlarını və hədd dəyərlərini yeniləyir."""
        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute(
                """
                UPDATE rooms
                SET device_id = ?, name = ?, floor = ?,
                    temp_limit = ?, gas_limit = ?, smoke_limit = ?
                WHERE id = ?
                """,
                (
                    device_id.strip(),
                    name.strip(),
                    floor.strip(),
                    float(temp_limit),
                    int(gas_limit),
                    int(smoke_limit),
                    room_id,
                ),
            )
            if cursor.rowcount == 0:
                return None
            self._conn.commit()
            cursor.execute("SELECT * FROM rooms WHERE id = ?", (room_id,))
            return self._row_to_dict(cursor.fetchone())

    def delete_room(self, room_id: int) -> bool:
        """Otağı verilənlər bazasından silir."""
        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute("DELETE FROM rooms WHERE id = ?", (room_id,))
            deleted = cursor.rowcount > 0
            self._conn.commit()
            return deleted

    def update_telemetry(
        self,
        device_id: str,
        temp: float,
        gas: int,
        smoke: int,
        room_name: Optional[str] = None,
        floor: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], bool]:
        """Sensor göstəricilərini yeniləyir, statusu hesablayır və hadisələri qeyd edir."""
        now_epoch = time.time()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        room, is_new = self.get_or_register_room_by_device(
            device_id=device_id,
            default_name=room_name,
            default_floor=floor,
        )

        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute("SELECT * FROM rooms WHERE id = ?", (room["id"],))
            current = dict(cursor.fetchone())

            is_critical = (
                temp >= float(current["temp_limit"])
                or gas >= int(current["gas_limit"])
                or smoke >= int(current["smoke_limit"])
            )

            prev_status = current["status"]
            acknowledged = int(current["acknowledged"])

            if is_critical:
                new_status = STATUS_ACKNOWLEDGED if acknowledged else STATUS_CRITICAL
            else:
                new_status = STATUS_NORMAL
                acknowledged = 0

            cursor.execute(
                """
                UPDATE rooms
                SET temp = ?, gas = ?, smoke = ?, status = ?,
                    acknowledged = ?, last_seen = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    round(float(temp), 2),
                    int(gas),
                    int(smoke),
                    new_status,
                    acknowledged,
                    now_epoch,
                    now_str,
                    current["id"],
                ),
            )

            if is_critical and prev_status not in (STATUS_CRITICAL, STATUS_ACKNOWLEDGED):
                reasons = []
                if temp >= float(current["temp_limit"]):
                    reasons.append(f"Temperatur: {temp:.1f} °C")
                if gas >= int(current["gas_limit"]):
                    reasons.append(f"Qaz: {gas} PPM")
                if smoke >= int(current["smoke_limit"]):
                    reasons.append(f"Tüstü: {smoke} PPM")
                reason_text = ", ".join(reasons)
                cursor.execute(
                    """
                    INSERT INTO incident_logs (
                        timestamp, room_id, device_id, room_name, floor,
                        event_type, temp, gas, smoke, message
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        now_str,
                        current["id"],
                        current["device_id"],
                        current["name"],
                        current["floor"],
                        STATUS_CRITICAL,
                        round(float(temp), 2),
                        int(gas),
                        int(smoke),
                        f"Kritik hədd aşımı! {reason_text}",
                    ),
                )
            elif not is_critical and prev_status in (STATUS_CRITICAL, STATUS_ACKNOWLEDGED):
                cursor.execute(
                    """
                    INSERT INTO incident_logs (
                        timestamp, room_id, device_id, room_name, floor,
                        event_type, temp, gas, smoke, message
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        now_str,
                        current["id"],
                        current["device_id"],
                        current["name"],
                        current["floor"],
                        STATUS_NORMAL,
                        round(float(temp), 2),
                        int(gas),
                        int(smoke),
                        "Göstəricilər normal səviyyəyə qayıtdı.",
                    ),
                )

            self._conn.commit()
            cursor.execute("SELECT * FROM rooms WHERE id = ?", (current["id"],))
            return dict(cursor.fetchone()), is_new

    def mark_offline_rooms(self, timeout_sec: int = OFFLINE_TIMEOUT_SEC) -> List[Dict[str, Any]]:
        """Vaxt aşımına uğramış otaqları OFFLINE statusuna keçirir."""
        now_epoch = time.time()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        changed_rooms: List[Dict[str, Any]] = []

        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute(
                """
                SELECT * FROM rooms
                WHERE status != ? AND last_seen > 0 AND (? - last_seen) > ?
                """,
                (STATUS_OFFLINE, now_epoch, timeout_sec),
            )
            stale_rows = [dict(row) for row in cursor.fetchall()]

            for room in stale_rows:
                cursor.execute(
                    "UPDATE rooms SET status = ?, updated_at = ? WHERE id = ?",
                    (STATUS_OFFLINE, now_str, room["id"]),
                )
                cursor.execute(
                    """
                    INSERT INTO incident_logs (
                        timestamp, room_id, device_id, room_name, floor,
                        event_type, temp, gas, smoke, message
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        now_str,
                        room["id"],
                        room["device_id"],
                        room["name"],
                        room["floor"],
                        STATUS_OFFLINE,
                        room["temp"],
                        room["gas"],
                        room["smoke"],
                        f"Sensor bağlantısı kəsildi ({timeout_sec} san. məlumat yoxdur).",
                    ),
                )
                room["status"] = STATUS_OFFLINE
                changed_rooms.append(room)

            if stale_rows:
                self._conn.commit()

        return changed_rooms

    def acknowledge_room(
        self, room_id: Optional[int] = None, source: str = "Masaüstü Panel"
    ) -> int:
        """Kritik vəziyyətdəki otaqları real göstəriciləri dəyişmədən TƏSDİQLƏNİB kimi işarələyir."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            cursor = self._conn.cursor()
            if room_id is not None:
                cursor.execute(
                    "SELECT * FROM rooms WHERE id = ? AND status = ?",
                    (room_id, STATUS_CRITICAL),
                )
            else:
                cursor.execute(
                    "SELECT * FROM rooms WHERE status = ?",
                    (STATUS_CRITICAL,),
                )

            targets = [dict(row) for row in cursor.fetchall()]
            for room in targets:
                cursor.execute(
                    """
                    UPDATE rooms
                    SET status = ?, acknowledged = 1, updated_at = ?
                    WHERE id = ?
                    """,
                    (STATUS_ACKNOWLEDGED, now_str, room["id"]),
                )
                cursor.execute(
                    """
                    INSERT INTO incident_logs (
                        timestamp, room_id, device_id, room_name, floor,
                        event_type, temp, gas, smoke, message
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        now_str,
                        room["id"],
                        room["device_id"],
                        room["name"],
                        room["floor"],
                        STATUS_ACKNOWLEDGED,
                        room["temp"],
                        room["gas"],
                        room["smoke"],
                        f"Həyəcan operator tərəfindən təsdiqləndi ({source}).",
                    ),
                )

            if targets:
                self._conn.commit()
            return len(targets)

    def add_incident_log(
        self,
        device_id: str,
        room_name: str,
        floor: str,
        event_type: str,
        message: str,
        room_id: Optional[int] = None,
        temp: Optional[float] = None,
        gas: Optional[int] = None,
        smoke: Optional[int] = None,
    ) -> None:
        """Hadisə jurnalına yeni sətir əlavə edir."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute(
                """
                INSERT INTO incident_logs (
                    timestamp, room_id, device_id, room_name, floor,
                    event_type, temp, gas, smoke, message
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now_str,
                    room_id,
                    device_id,
                    room_name,
                    floor,
                    event_type,
                    temp,
                    gas,
                    smoke,
                    message,
                ),
            )
            self._conn.commit()

    def get_incident_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Ən son hadisə jurnallarını qaytarır."""
        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute(
                "SELECT * FROM incident_logs ORDER BY id DESC LIMIT ?",
                (int(limit),),
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_all_incident_logs(self) -> List[Dict[str, Any]]:
        """CSV ixracı üçün bütün hadisə jurnallarını xronoloji qaydada qaytarır."""
        with self._lock:
            cursor = self._conn.cursor()
            cursor.execute("SELECT * FROM incident_logs ORDER BY id DESC")
            return [dict(row) for row in cursor.fetchall()]
