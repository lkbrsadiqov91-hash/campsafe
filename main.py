import io
import csv
import json
import asyncio
from typing import Optional, List
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import config
import database
from simulator import global_simulator


# --- Pydantic Request Models ---
class TelemetryIn(BaseModel):
    room_id: str = Field(..., description="Otağın unikal identifikatoru")
    temperature: float = Field(..., description="Temperatur göstəricisi (°C)")
    gas_ppm: float = Field(..., description="Qaz / tüstü konsentrasiyası (PPM)")


class RoomCreateIn(BaseModel):
    id: str = Field(..., description="Otağın nömrəsi və ya ID-si (məs: '204')")
    name: str = Field(..., description="Otağın adı (məs: 'Mühazirə Zalı 204')")
    floor: str = Field(..., description="Yerləşdiyi mərtəbə (məs: '2-ci Mərtəbə')")
    temp_threshold: float = Field(config.DEFAULT_TEMP_THRESHOLD, description="Maksimum icazə verilən temperatur")
    gas_threshold: float = Field(config.DEFAULT_GAS_THRESHOLD, description="Maksimum icazə verilən qaz PPM həddi")


class AcknowledgeIn(BaseModel):
    room_id: str = Field(..., description="Həyəcan siqnalı təsdiqlənən otaq ID-si")
    user_name: str = Field("Növbətçi Menecer", description="Həyəcan siqnalını qəbul edən şəxsin adı")


class SimHazardIn(BaseModel):
    hazard_kind: str = Field(..., description="'gas', 'fire', və ya 'combined'")
    duration_pulses: int = Field(4, description="Simulyasiyanın davam edəcəyi 5 saniyəlik puls sayı")


# Optional TCP Server for ESP32/Hardware devices sending raw JSON
async def handle_tcp_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    try:
        data = await reader.read(1024)
        if data:
            message = data.decode("utf-8").strip()
            payload = json.loads(message)
            room_id = str(payload.get("room_id", "TCP-UNKNOWN"))
            temp = float(payload.get("temperature", 20.0))
            gas = float(payload.get("gas_ppm", 40.0))
            database.record_telemetry(room_id, temp, gas)
            writer.write(b'{"status":"ok","message":"Telemetry ingested"}\n')
            await writer.drain()
    except Exception as e:
        print(f"[TCP INGESTION ERROR] {e}")
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize Database and run Simulator
    database.init_db()
    global_simulator.start()
    tcp_server = None
    if config.ENABLE_TCP_INGESTION:
        try:
            tcp_server = await asyncio.start_server(
                handle_tcp_client,
                config.SERVER_HOST,
                config.TCP_INGESTION_PORT
            )
            print(f"[TCP INGESTION] Listening on {config.SERVER_HOST}:{config.TCP_INGESTION_PORT}")
        except Exception as err:
            print(f"[TCP INGESTION WARNING] Could not start TCP server: {err}")

    yield

    # Shutdown: Stop simulator and TCP server
    global_simulator.stop()
    if tcp_server:
        tcp_server.close()
        await tcp_server.wait_closed()


app = FastAPI(
    title="CampSafe Monitoring",
    description="Tələbə şəhərciyi, yataqxana və binalar üçün 5 saniyəlik canlı yanğın və qaz sızması monitorinq sistemi",
    version="2.0.0",
    lifespan=lifespan
)

# Mount Static Files
app.mount("/static", StaticFiles(directory=str(config.BASE_DIR / "static")), name="static")


@app.get("/", response_class=FileResponse)
def serve_index():
    return FileResponse(str(config.BASE_DIR / "static" / "index.html"))


@app.get("/manifest.json", response_class=FileResponse)
def serve_manifest():
    return FileResponse(str(config.BASE_DIR / "static" / "manifest.json"), media_type="application/manifest+json")


@app.get("/sw.js", response_class=FileResponse)
def serve_sw():
    return FileResponse(str(config.BASE_DIR / "static" / "sw.js"), media_type="application/javascript")


# --- API Routes ---

@app.get("/api/rooms")
def get_rooms():
    """Bütün otaqların 5 saniyəlik cari statusu və son oxunuşları."""
    rooms = database.get_all_rooms_status()
    # Summary calculation
    total = len(rooms)
    critical_count = sum(1 for r in rooms if r["status"] == config.STATUS_CRITICAL)
    acknowledged_count = sum(1 for r in rooms if r["status"] == config.STATUS_ACKNOWLEDGED)
    offline_count = sum(1 for r in rooms if r["status"] == config.STATUS_OFFLINE)
    normal_count = sum(1 for r in rooms if r["status"] == config.STATUS_NORMAL)

    return {
        "summary": {
            "total_rooms": total,
            "critical": critical_count,
            "acknowledged": acknowledged_count,
            "offline": offline_count,
            "normal": normal_count,
            "system_status": "KRİTİK" if critical_count > 0 else ("TƏSDİQLƏNİB" if acknowledged_count > 0 else "NORMAL")
        },
        "rooms": rooms
    }


@app.post("/api/rooms")
def create_room(room: RoomCreateIn):
    """Yeni otaq əlavə etmək."""
    try:
        new_room = database.add_room(
            room_id=room.id.strip(),
            name=room.name.strip(),
            floor=room.floor.strip(),
            temp_threshold=room.temp_threshold,
            gas_threshold=room.gas_threshold,
            is_simulation=False
        )
        return {"status": "success", "message": "Otaq uğurla əlavə edildi", "room": new_room}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Otaq əlavə edilərkən xəta: {str(e)}")


@app.delete("/api/rooms/{room_id}")
def remove_room(room_id: str):
    """Otağı silmək."""
    if room_id == config.DEFAULT_SIM_ROOM_ID:
        raise HTTPException(status_code=400, detail="Quraşdırılmış simulyasiya otağı silinə bilməz.")
    deleted = database.delete_room(room_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Otaq tapılmadı.")
    return {"status": "success", "message": f"{room_id} nömrəli otaq silindi."}


@app.post("/api/telemetry")
def ingest_telemetry(payload: TelemetryIn):
    """Hər 5 saniyədən bir sensorlar və ya aparatlar tərəfindən göndərilən telemetriya qəbulu."""
    res = database.record_telemetry(
        room_id=payload.room_id.strip(),
        temperature=payload.temperature,
        gas_ppm=payload.gas_ppm
    )
    return {"status": "received", "data": res}


@app.post("/api/acknowledge")
def acknowledge_room_alarm(payload: AcknowledgeIn):
    """Kritik vəziyyətdə olan otağın həyəcan siqnalının məsul şəxs tərəfindən təsdiqlənməsi."""
    success = database.acknowledge_alarm(payload.room_id.strip(), payload.user_name.strip())
    if not success:
        return {"status": "info", "message": "Təsdiqlənəcək aktiv kritik həyəcan siqnalı tapılmadı."}
    return {
        "status": "success",
        "message": f"{payload.room_id} nömrəli otaq üçün siqnal təsdiqləndi (Qəbul edən: {payload.user_name})"
    }


@app.get("/api/simulator/status")
def get_simulator_status():
    """Simulyatorun cari vəziyyətini gətirir."""
    return global_simulator.get_status()


@app.post("/api/simulator/toggle")
def toggle_simulator():
    """Simulyasiya otağının telemetriya axınını dayandırmaq və ya başlatmaq."""
    if global_simulator.is_running:
        global_simulator.stop()
        msg = "Simulyasiya dayandırıldı (Otaq 15 saniyə sonra OFFLINE rejiminə keçəcək)."
    else:
        global_simulator.start()
        msg = "Simulyasiya aktivləşdirildi (Hər 5 saniyədən bir telemetriya göndərilir)."
    return {"is_running": global_simulator.is_running, "message": msg}


@app.post("/api/simulator/hazard")
def trigger_simulator_hazard(payload: SimHazardIn):
    """Sınaq üçün simulyasiya otağında qaz və ya yanğın təhlükəsi yaratmaq."""
    result = global_simulator.trigger_hazard(payload.hazard_kind, payload.duration_pulses)
    return {"status": "success", "message": "Sınaq təhlükəsi göndərildi", "result": result}


@app.post("/api/simulator/reset")
def reset_simulator_hazard():
    """Simulyasiya otağını normal təhlükəsiz vəziyyətə qaytarmaq."""
    result = global_simulator.reset_to_normal()
    return {"status": "success", "message": "Simulyasiya otağı normal vəziyyətə qaytarıldı", "result": result}


@app.get("/api/incidents")
def get_incidents(limit: int = Query(50, ge=1, le=200)):
    """Son baş vermiş hadisə və həyəcan siqnalı qeydləri."""
    return database.get_incident_logs(limit=limit)


@app.get("/api/export/csv")
def export_incidents_csv():
    """Hadisə və sensor tarixçəsinin CSV formatında ixracı."""
    logs = database.get_incident_logs(limit=500)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Hadise ID",
        "Otaq ID",
        "Otaq Adi",
        "Mertebe",
        "Tehluke Novu",
        "Temperatur (C)",
        "Qaz (PPM)",
        "Status",
        "Tesdiqleyen",
        "Tesdiqleme Tarixi",
        "Qeyd Tarixi"
    ])
    for row in logs:
        writer.writerow([
            row.get("id"),
            row.get("room_id"),
            row.get("room_name"),
            row.get("floor"),
            row.get("hazard_type"),
            row.get("temperature"),
            row.get("gas_ppm"),
            row.get("status"),
            row.get("acknowledged_by") or "-",
            row.get("acknowledged_at") or "-",
            row.get("timestamp")
        ])

    csv_data = output.getvalue().encode("utf-8-sig")  # BOM for Excel compatibility with Azerbaijani characters
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=campsafe_hadiseler_hesabat.csv"}
    )
