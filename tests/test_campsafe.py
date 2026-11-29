import os
import unittest
import tempfile
import time
import database
from simulator import RoomSimulator
from config import (
    STATUS_NORMAL,
    STATUS_CRITICAL,
    STATUS_ACKNOWLEDGED,
    HAZARD_GAS,
    HAZARD_FIRE,
    DEFAULT_SIM_ROOM_ID
)


class TestCampSafeMonitoring(unittest.TestCase):
    def setUp(self):
        # Create temporary database file for isolated testing
        self.temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = self.temp_db.name
        self.temp_db.close()
        database.init_db(self.db_path)

    def tearDown(self):
        try:
            os.remove(self.db_path)
        except Exception:
            pass

    def test_default_simulation_room_initialized(self):
        """Yoxlayır ki, sistem işə düşəndə default Simulyasiya Otağı — 101 mövcuddur."""
        rooms = database.get_all_rooms_status(self.db_path)
        self.assertGreaterEqual(len(rooms), 1)
        sim_room = next((r for r in rooms if r["id"] == DEFAULT_SIM_ROOM_ID), None)
        self.assertIsNotNone(sim_room)
        self.assertTrue(sim_room["is_simulation"])
        self.assertEqual(sim_room["floor"], "1-ci Mərtəbə")

    def test_add_and_delete_room(self):
        """Otaq əlavə etmə və silmə əməliyyatlarının yoxlanışı."""
        room = database.add_room(
            room_id="204",
            name="İnformatika Laboratoriyası",
            floor="2-ci Mərtəbə",
            temp_threshold=45.0,
            gas_threshold=250.0,
            db_path=self.db_path
        )
        self.assertEqual(room["id"], "204")
        
        # Verify presence
        rooms = database.get_all_rooms_status(self.db_path)
        found = any(r["id"] == "204" for r in rooms)
        self.assertTrue(found)

        # Delete room
        deleted = database.delete_room("204", self.db_path)
        self.assertTrue(deleted)
        rooms_after = database.get_all_rooms_status(self.db_path)
        found_after = any(r["id"] == "204" for r in rooms_after)
        self.assertFalse(found_after)

    def test_telemetry_and_hazard_detection(self):
        """Qaz sızması və ya yüksək temperatur həddi aşıldıqda KRİTİK statusun formalaşması."""
        # 1. Normal telemetry
        database.record_telemetry("SIM-101", temperature=22.0, gas_ppm=40.0, db_path=self.db_path)
        status_norm = database.get_all_rooms_status(self.db_path)
        sim_room_norm = next(r for r in status_norm if r["id"] == "SIM-101")
        self.assertEqual(sim_room_norm["status"], STATUS_NORMAL)

        # 2. Critical Gas Hazard (> 300 PPM)
        res_gas = database.record_telemetry("SIM-101", temperature=23.0, gas_ppm=450.0, db_path=self.db_path)
        self.assertEqual(res_gas["hazard_type"], HAZARD_GAS)

        status_crit = database.get_all_rooms_status(self.db_path)
        sim_room_crit = next(r for r in status_crit if r["id"] == "SIM-101")
        self.assertEqual(sim_room_crit["status"], STATUS_CRITICAL)
        self.assertEqual(sim_room_crit["hazard_type"], HAZARD_GAS)

    def test_alarm_acknowledgement(self):
        """Kritik vəziyyətdə olan otağın həyəcan siqnalının təsdiqlənməsi (TƏSDİQLƏNİB)."""
        # Trigger fire hazard
        database.record_telemetry("SIM-101", temperature=68.0, gas_ppm=50.0, db_path=self.db_path)
        
        # Verify it is critical
        status_crit = database.get_all_rooms_status(self.db_path)
        sim_room = next(r for r in status_crit if r["id"] == "SIM-101")
        self.assertEqual(sim_room["status"], STATUS_CRITICAL)

        # Acknowledge alarm
        ack_success = database.acknowledge_alarm("SIM-101", user_name="Növbətçi Təhlükəsizlik Mühəndisi", db_path=self.db_path)
        self.assertTrue(ack_success)

        # Status should now be TƏSDİQLƏNİB without erasing sensor values
        status_ack = database.get_all_rooms_status(self.db_path)
        sim_room_ack = next(r for r in status_ack if r["id"] == "SIM-101")
        self.assertEqual(sim_room_ack["status"], STATUS_ACKNOWLEDGED)
        self.assertEqual(sim_room_ack["temperature"], 68.0)
        self.assertEqual(sim_room_ack["acknowledged_by"], "Növbətçi Təhlükəsizlik Mühəndisi")

    def test_simulator_background_pulse(self):
        """Simulyatorun 5 saniyəlik telemetriya generasiyası və idarəetmə metodları."""
        sim = RoomSimulator(room_id="SIM-TEST", interval=1, db_path=self.db_path)
        sim.start()
        self.assertTrue(sim.is_running)

        # Trigger gas spike
        res = sim.trigger_hazard("gas", duration_pulses=2)
        self.assertEqual(res["hazard_kind"], "gas")
        self.assertGreaterEqual(res["gas_ppm"], 300.0)

        # Reset to normal
        res_reset = sim.reset_to_normal()
        self.assertEqual(res_reset["status"], "reset")
        self.assertLess(res_reset["gas_ppm"], 100.0)

        sim.stop()
        self.assertFalse(sim.is_running)


if __name__ == "__main__":
    unittest.main()
