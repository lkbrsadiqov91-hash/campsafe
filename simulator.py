import time
import random
import threading
from typing import Optional, Dict, Any
from config import (
    DEFAULT_SIM_ROOM_ID,
    DEFAULT_TEMP_THRESHOLD,
    DEFAULT_GAS_THRESHOLD,
    TELEMETRY_INTERVAL_SECONDS
)
import database


class RoomSimulator:
    """
    Background online simulator for the built-in simulation room.
    Sends realistic temperature (°C) and gas/smoke (PPM) telemetry every 5 seconds.
    Can inject test spikes for gas leaks and fire/overheating.
    """
    def __init__(self, room_id: str = DEFAULT_SIM_ROOM_ID, interval: int = TELEMETRY_INTERVAL_SECONDS, db_path: Optional[str] = None):
        self.room_id = room_id
        self.interval = interval
        self.db_path = db_path
        self.is_running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # Telemetry state
        self.current_temp = 22.5
        self.current_gas = 45.0

        # Forced spike mode ("gas", "fire", "normal")
        self.forced_mode: Optional[str] = None
        self.spike_ticks_remaining = 0

    def start(self) -> None:
        with self._lock:
            if not self.is_running:
                self.is_running = True
                self._thread = threading.Thread(target=self._run_loop, daemon=True)
                self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self.is_running = False

    def trigger_hazard(self, hazard_kind: str = "gas", duration_pulses: int = 4) -> Dict[str, Any]:
        """
        Trigger an immediate hazard spike:
        - 'gas': Spikes gas PPM to 450-600 PPM (threshold is 300 PPM)
        - 'fire': Spikes temperature to 65-80 °C (threshold is 50 °C)
        - 'combined': Spikes both
        """
        with self._lock:
            self.forced_mode = hazard_kind
            self.spike_ticks_remaining = duration_pulses
            if hazard_kind == "gas":
                self.current_gas = random.uniform(420.0, 580.0)
                self.current_temp = random.uniform(22.0, 26.0)
            elif hazard_kind == "fire":
                self.current_temp = random.uniform(62.0, 78.0)
                self.current_gas = random.uniform(50.0, 95.0)
            elif hazard_kind == "combined":
                self.current_temp = random.uniform(65.0, 80.0)
                self.current_gas = random.uniform(450.0, 600.0)
            
            # Immediately record to database
            result = database.record_telemetry(
                room_id=self.room_id,
                temperature=round(self.current_temp, 1),
                gas_ppm=round(self.current_gas, 1),
                db_path=self.db_path
            )
            return {
                "status": "triggered",
                "hazard_kind": hazard_kind,
                "temperature": self.current_temp,
                "gas_ppm": self.current_gas,
                "hazard_type": result.get("hazard_type")
            }

    def reset_to_normal(self) -> Dict[str, Any]:
        with self._lock:
            self.forced_mode = None
            self.spike_ticks_remaining = 0
            self.current_temp = round(random.uniform(21.0, 23.5), 1)
            self.current_gas = round(random.uniform(35.0, 60.0), 1)
            result = database.record_telemetry(
                room_id=self.room_id,
                temperature=self.current_temp,
                gas_ppm=self.current_gas,
                db_path=self.db_path
            )
            return {
                "status": "reset",
                "temperature": self.current_temp,
                "gas_ppm": self.current_gas,
                "hazard_type": result.get("hazard_type")
            }

    def get_status(self) -> Dict[str, Any]:
        return {
            "room_id": self.room_id,
            "is_running": self.is_running,
            "interval_seconds": self.interval,
            "current_temp": round(self.current_temp, 1),
            "current_gas": round(self.current_gas, 1),
            "forced_mode": self.forced_mode,
            "spike_ticks_remaining": self.spike_ticks_remaining
        }

    def _run_loop(self) -> None:
        while self.is_running:
            with self._lock:
                if self.spike_ticks_remaining > 0:
                    self.spike_ticks_remaining -= 1
                    if self.forced_mode == "gas":
                        self.current_gas = round(random.uniform(430.0, 570.0), 1)
                        self.current_temp = round(self.current_temp + random.uniform(-0.3, 0.3), 1)
                    elif self.forced_mode == "fire":
                        self.current_temp = round(random.uniform(64.0, 78.0), 1)
                        self.current_gas = round(self.current_gas + random.uniform(-2.0, 2.0), 1)
                    elif self.forced_mode == "combined":
                        self.current_temp = round(random.uniform(65.0, 82.0), 1)
                        self.current_gas = round(random.uniform(450.0, 620.0), 1)
                else:
                    self.forced_mode = None
                    # Natural drift towards normal comfort range: 20-25°C, 30-70 PPM
                    target_temp = 22.5
                    target_gas = 45.0
                    self.current_temp += (target_temp - self.current_temp) * 0.2 + random.uniform(-0.4, 0.4)
                    self.current_gas += (target_gas - self.current_gas) * 0.2 + random.uniform(-3.0, 3.0)
                    self.current_temp = round(max(15.0, min(35.0, self.current_temp)), 1)
                    self.current_gas = round(max(10.0, min(120.0, self.current_gas)), 1)

                temp_val = self.current_temp
                gas_val = self.current_gas

            # Save telemetry to database
            try:
                database.record_telemetry(
                    room_id=self.room_id,
                    temperature=temp_val,
                    gas_ppm=gas_val,
                    db_path=self.db_path
                )
            except Exception as e:
                print(f"[SIMULATOR ERROR] Failed to record telemetry: {e}")

            # Sleep in small slices for responsiveness during shutdown
            for _ in range(self.interval * 10):
                if not self.is_running:
                    break
                time.sleep(0.1)


# Global singleton instance for the app
global_simulator = RoomSimulator()
