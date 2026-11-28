"""CampSafe monitorinq sistemi üçün konfiqurasiya parametrləri və şəbəkə köməkçiləri."""

import socket

DB_FILE = "campsafe_system.db"
WIFI_HOST = "0.0.0.0"
WIFI_PORT = 5050
MOBILE_PORT = 8080
OFFLINE_TIMEOUT_SEC = 10

DEFAULT_TEMP_LIMIT = 45.0
DEFAULT_GAS_LIMIT = 300
DEFAULT_SMOKE_LIMIT = 300

STATUS_NORMAL = "NORMAL"
STATUS_OFFLINE = "OFFLINE"
STATUS_CRITICAL = "KRİTİK"
STATUS_ACKNOWLEDGED = "TƏSDİQLƏNİB"


def get_local_ip() -> str:
    """Lokal şəbəkədəki əsas IPv4 ünvanını müəyyən edir."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"
    finally:
        sock.close()
