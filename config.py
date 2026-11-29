import os
from pathlib import Path

# Base Paths
BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = os.getenv("CAMPSAFE_DB_PATH", str(BASE_DIR / "campsafe.db"))

# Server Network Configuration
SERVER_HOST = os.getenv("CAMPSAFE_HOST", "0.0.0.0")
SERVER_PORT = int(os.getenv("CAMPSAFE_PORT", 8000))
TCP_INGESTION_PORT = int(os.getenv("CAMPSAFE_TCP_PORT", 5050))
ENABLE_TCP_INGESTION = os.getenv("CAMPSAFE_ENABLE_TCP", "true").lower() in ("true", "1", "yes")

# Telemetry and Timing (in seconds)
TELEMETRY_INTERVAL_SECONDS = 5
OFFLINE_TIMEOUT_SECONDS = 15  # 3 missing telemetry pulses mark room as OFFLINE

# Safety Thresholds
DEFAULT_TEMP_THRESHOLD = 50.0   # °C
DEFAULT_GAS_THRESHOLD = 300.0   # PPM

# Simulation Room Defaults
DEFAULT_SIM_ROOM_ID = "SIM-101"
DEFAULT_SIM_ROOM_NAME = "Simulyasiya Otağı — 101"
DEFAULT_SIM_FLOOR = "1-ci Mərtəbə"

# Azerbaijani Status Definitions
STATUS_NORMAL = "NORMAL"
STATUS_OFFLINE = "OFFLINE"
STATUS_CRITICAL = "KRİTİK"
STATUS_ACKNOWLEDGED = "TƏSDİQLƏNİB"

# Azerbaijani Hazard Types
HAZARD_NONE = "Təhlükə yoxdur"
HAZARD_GAS = "Qaz Sızması"
HAZARD_FIRE = "Yanğın / Yüksək Temperatur"
HAZARD_COMBINED = "Qaz Sızması və Yanğın Təhlükəsi"
