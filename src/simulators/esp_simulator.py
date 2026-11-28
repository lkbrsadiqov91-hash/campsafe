"""ESP8266/ESP32 Wi-Fi temperatur və qaz/tüstü sensoru TCP simulyatoru."""

import argparse
import json
import os
import random
import socket
import sys
import time
from typing import Any, Dict, Optional, Tuple
import urllib.error
import urllib.request

if __package__ is None or __package__ == "":
    sys.path.insert(
        0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    )

from src.config import WIFI_PORT


def build_telemetry_payload(
    step: int, device_id: str, room_name: str, floor: str
) -> Dict[str, Any]:
    """Addım nömrəsinə əsasən normal və ya hər 5-ci addımda kritik sensor paketi yaradır."""
    is_critical_spike = step % 5 == 0
    if is_critical_spike:
        temp = round(random.uniform(51.0, 59.5), 1)
        gas = random.randint(420, 560)
        smoke = random.randint(390, 520)
    else:
        temp = round(random.uniform(21.5, 26.8), 1)
        gas = random.randint(55, 145)
        smoke = random.randint(35, 110)

    return {
        "device_id": device_id,
        "room": room_name,
        "floor": floor,
        "temp": temp,
        "gas": gas,
        "smoke": smoke,
    }


def send_http_telemetry(
    http_url: str,
    payload: Dict[str, Any],
    api_key: Optional[str] = None,
) -> Tuple[bool, str]:
    """HTTP/HTTPS POST vasitəsilə Netlify və ya veb serverə telemetriya göndərir."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if api_key:
        headers["x-api-key"] = api_key

    req = urllib.request.Request(http_url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            resp_data = json.loads(resp.read().decode("utf-8"))
            return bool(resp_data.get("ok", True)), str(resp_data.get("message", "OK"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        return False, f"HTTP {exc.code}: {err_body}"
    except OSError as exc:
        return False, str(exc)


def run_simulator(
    host: str,
    port: int,
    device_id: str,
    room_name: str,
    floor: str,
    interval: float,
    steps: int,
    dry_run: bool = False,
    http_url: Optional[str] = None,
    api_key: Optional[str] = None,
) -> None:
    """TCP və ya HTTP/HTTPS üzərindən sensor məlumatları göndərir."""
    if dry_run:
        mode_text = "SINAQ REJİMİ (bağlantısız)"
    elif http_url:
        mode_text = f"HTTP Ünvanı: {http_url}"
    else:
        mode_text = f"TCP Ünvanı: {host}:{port}"

    print(
        f"[SİMULYATOR] Başladılır -> Cihaz: {device_id} | Otaq: {room_name} ({floor}) | "
        f"{mode_text}"
    )

    step = 0
    sock: Optional[socket.socket] = None

    try:
        while steps <= 0 or step < steps:
            if not dry_run and not http_url and sock is None:
                try:
                    sock = socket.create_connection((host, port), timeout=5.0)
                    print(f"[BAĞLANTI] Serverə qoşululdu: {host}:{port}")
                except OSError as exc:
                    print(
                        f"[XƏTA] Serverə qoşulmaq mümkün olmadı ({exc}). "
                        f"{interval:.1f} saniyə sonra yenidən cəhd ediləcək..."
                    )
                    if interval > 0:
                        time.sleep(interval)
                    continue

            step += 1
            payload = build_telemetry_payload(step, device_id, room_name, floor)
            line = json.dumps(payload, ensure_ascii=False) + "\n"
            level_label = "KRİTİK SIÇRAYIŞ" if step % 5 == 0 else "NORMAL"

            if dry_run:
                print(
                    f"[ADDIM {step}] [{level_label}] Sınaq paketi -> "
                    f"{line.strip()}"
                )
            elif http_url:
                ok, msg = send_http_telemetry(http_url, payload, api_key=api_key)
                if ok:
                    print(
                        f"[ADDIM {step}] [{level_label}] HTTP Göndərildi -> "
                        f"Temp: {payload['temp']} °C | Qaz: {payload['gas']} PPM | "
                        f"Tüstü: {payload['smoke']} PPM ({msg})"
                    )
                else:
                    print(f"[XƏTA] HTTP göndərişi uğursuz oldu: {msg}")
            else:
                try:
                    assert sock is not None
                    sock.sendall(line.encode("utf-8"))
                    print(
                        f"[ADDIM {step}] [{level_label}] Göndərildi -> "
                        f"Temp: {payload['temp']} °C | Qaz: {payload['gas']} PPM | "
                        f"Tüstü: {payload['smoke']} PPM"
                    )
                except OSError as exc:
                    print(f"[XƏTA] Məlumat göndərilərkən bağlantı kəsildi: {exc}")
                    try:
                        if sock is not None:
                            sock.close()
                    except OSError:
                        pass
                    sock = None

            if (steps <= 0 or step < steps) and interval > 0:
                time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[SİMULYATOR] İstifadəçi tərəfindən dayandırıldı.")
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        print("[SİMULYATOR] İş başa çatdı.")


def parse_args() -> argparse.Namespace:
    """Komanda sətri parametrlərini oxuyur."""
    parser = argparse.ArgumentParser(
        description="CampSafe ESP8266/ESP32 Wi-Fi sensor TCP simulyatoru"
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="CampSafe serverinin IP ünvanı (standart: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=WIFI_PORT,
        help=f"Wi-Fi TCP dinləmə portu (standart: {WIFI_PORT})",
    )
    parser.add_argument(
        "--device-id",
        default="ESP-101",
        help="Sensor cihazının identifikatoru (standart: ESP-101)",
    )
    parser.add_argument(
        "--room",
        default="Otaq 101",
        help="Otaq adı (standart: Otaq 101)",
    )
    parser.add_argument(
        "--floor",
        default="1-ci mərtəbə",
        help="Mərtəbə adı (standart: 1-ci mərtəbə)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
        help="Göndərişlər arasındakı gecikmə saniyə ilə (standart: 2.0)",
    )
    parser.add_argument(
        "--steps",
        type=int,
        default=0,
        help="Göndəriləcək paket sayı, 0 limitsiz deməkdir (standart: 0)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="TCP/HTTP bağlantısı açmadan paketləri konsola çap edir",
    )
    parser.add_argument(
        "--http-url",
        default=None,
        help="Netlify və ya veb serverin /api/telemetry ünvanı",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="İstəyə bağlı telemetriya API açarı (x-api-key)",
    )
    return parser.parse_args()


def main() -> None:
    """Simulyatorun giriş nöqtəsi."""
    args = parse_args()
    run_simulator(
        host=args.host,
        port=args.port,
        device_id=args.device_id,
        room_name=args.room,
        floor=args.floor,
        interval=args.interval,
        steps=args.steps,
        dry_run=args.dry_run,
        http_url=args.http_url,
        api_key=args.api_key,
    )


if __name__ == "__main__":
    main()
