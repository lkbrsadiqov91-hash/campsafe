"""CampSafe real vaxt otaq temperaturu və qaz/tüstü monitorinq tətbiqi."""

import csv
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
import socket
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional, Tuple

if __package__ is None or __package__ == "":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import (
    DEFAULT_GAS_LIMIT,
    DEFAULT_SMOKE_LIMIT,
    DEFAULT_TEMP_LIMIT,
    MOBILE_PORT,
    OFFLINE_TIMEOUT_SEC,
    STATUS_ACKNOWLEDGED,
    STATUS_CRITICAL,
    STATUS_NORMAL,
    STATUS_OFFLINE,
    WIFI_HOST,
    WIFI_PORT,
    get_local_ip,
)
from src.database import DatabaseManager

CSV_HEADERS = [
    "ID",
    "Tarix və Saat",
    "Cihaz ID",
    "Otaq Adı",
    "Mərtəbə",
    "Hadisə Növü",
    "Temperatur (°C)",
    "Qaz (PPM)",
    "Tüstü (PPM)",
    "Mesaj",
]

MOBILE_DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="az">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>CampSafe — Mobil Monitorinq Paneli</title>
  <style>
    :root {
      --bg: #0f172a;
      --card: #1e293b;
      --border: #334155;
      --text: #f8fafc;
      --muted: #94a3b8;
      --normal: #16a34a;
      --critical: #dc2626;
      --ack: #d97706;
      --offline: #475569;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      padding: 14px;
      line-height: 1.4;
    }
    .container { max-width: 960px; margin: 0 auto; }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 14px;
    }
    h1 { font-size: 1.25rem; font-weight: 700; }
    .meta { font-size: 0.85rem; color: var(--muted); }
    .banner {
      padding: 14px 16px;
      border-radius: 10px;
      font-weight: 700;
      margin-bottom: 14px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
    }
    .banner.normal { background: #14532d; border: 1px solid #22c55e; }
    .banner.critical { background: #7f1d1d; border: 1px solid #ef4444; }
    .banner.ack { background: #78350f; border: 1px solid #f59e0b; }
    .banner.offline { background: #1e293b; border: 1px solid #64748b; }
    .btn {
      border: none;
      border-radius: 8px;
      padding: 9px 14px;
      font-weight: 600;
      cursor: pointer;
      color: #fff;
      background: #2563eb;
      font-size: 0.9rem;
    }
    .btn:hover { opacity: 0.92; }
    .btn-ack { background: #ea580c; }
    .kpis {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
      gap: 10px;
      margin-bottom: 16px;
    }
    .kpi {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 12px;
    }
    .kpi-label { font-size: 0.78rem; color: var(--muted); }
    .kpi-val { font-size: 1.35rem; font-weight: 700; margin-top: 2px; }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 12px;
      margin-bottom: 18px;
    }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px;
    }
    .card-head {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 8px;
      margin-bottom: 10px;
    }
    .room-name { font-weight: 700; font-size: 1.05rem; }
    .room-sub { font-size: 0.8rem; color: var(--muted); }
    .badge {
      padding: 4px 9px;
      border-radius: 999px;
      font-size: 0.75rem;
      font-weight: 700;
      white-space: nowrap;
    }
    .badge.NORMAL { background: var(--normal); }
    .badge.KRİTİK { background: var(--critical); }
    .badge.TƏSDİQLƏNİB { background: var(--ack); }
    .badge.OFFLINE { background: var(--offline); }
    .metrics {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 8px;
      margin-bottom: 10px;
    }
    .metric {
      background: #0f172a;
      border-radius: 8px;
      padding: 8px;
      text-align: center;
    }
    .metric-label { font-size: 0.72rem; color: var(--muted); }
    .metric-val { font-size: 1rem; font-weight: 700; margin-top: 2px; }
    .card-foot {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-size: 0.78rem;
      color: var(--muted);
    }
    .logs-box {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px;
    }
    .logs-box h2 { font-size: 1rem; margin-bottom: 10px; }
    .log-item {
      border-top: 1px solid var(--border);
      padding: 8px 0;
      font-size: 0.84rem;
    }
    .log-item:first-child { border-top: none; }
    .log-time { color: var(--muted); font-size: 0.76rem; }
    .feedback { font-size: 0.85rem; margin-bottom: 10px; color: #38bdf8; min-height: 1.2em; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>CampSafe — Mobil Monitorinq Paneli</h1>
        <div class="meta">Real vaxt rejimində temperatur, qaz və tüstü nəzarəti</div>
      </div>
      <div class="meta" id="serverTime">Yenilənir...</div>
    </header>

    <div id="banner" class="banner normal">
      <span id="bannerText">Məlumatlar yüklənir...</span>
      <button id="ackAllBtn" class="btn btn-ack" style="display:none;" onclick="acknowledgeAlarm(null)">
        Bütün Həyəcanları Təsdiqlə
      </button>
    </div>

    <div class="feedback" id="feedback"></div>

    <div class="kpis">
      <div class="kpi"><div class="kpi-label">Cəmi Otaqlar</div><div class="kpi-val" id="kpiTotal">0</div></div>
      <div class="kpi"><div class="kpi-label">NORMAL</div><div class="kpi-val" id="kpiNormal">0</div></div>
      <div class="kpi"><div class="kpi-label">KRİTİK</div><div class="kpi-val" id="kpiCritical">0</div></div>
      <div class="kpi"><div class="kpi-label">TƏSDİQLƏNİB</div><div class="kpi-val" id="kpiAck">0</div></div>
      <div class="kpi"><div class="kpi-label">OFFLINE</div><div class="kpi-val" id="kpiOffline">0</div></div>
    </div>

    <div class="grid" id="roomsGrid"></div>

    <div class="logs-box">
      <h2>Son Hadisə Jurnalı</h2>
      <div id="logsList">Jurnal yüklənir...</div>
    </div>
  </div>

  <script>
    function escapeHtml(text) {
      return String(text ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    async function acknowledgeAlarm(roomId) {
      const feedback = document.getElementById("feedback");
      try {
        const res = await fetch("/api/ack", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(roomId === null ? {} : { room_id: roomId })
        });
        const data = await res.json();
        feedback.textContent = data.message || "Sorğu icra olundu.";
        await refreshStatus();
      } catch (err) {
        feedback.textContent = "Xəta: Serverlə əlaqə yaradıla bilmədi.";
      }
    }

    async function refreshStatus() {
      try {
        const res = await fetch("/api/status");
        const data = await res.json();

        document.getElementById("serverTime").textContent = "Son yenilənmə: " + data.server_time;
        const banner = document.getElementById("banner");
        banner.className = "banner " + data.banner.level;
        document.getElementById("bannerText").textContent = data.banner.text;

        const ackAllBtn = document.getElementById("ackAllBtn");
        ackAllBtn.style.display = data.summary.critical > 0 ? "inline-block" : "none";

        document.getElementById("kpiTotal").textContent = data.summary.total;
        document.getElementById("kpiNormal").textContent = data.summary.normal;
        document.getElementById("kpiCritical").textContent = data.summary.critical;
        document.getElementById("kpiAck").textContent = data.summary.acknowledged;
        document.getElementById("kpiOffline").textContent = data.summary.offline;

        const grid = document.getElementById("roomsGrid");
        if (!data.rooms.length) {
          grid.innerHTML = "<div class='card'>Qeydiyyatda otaq yoxdur.</div>";
        } else {
          grid.innerHTML = data.rooms.map(r => {
            const ackBtn = r.status === "KRİTİK"
              ? `<button class="btn btn-ack" onclick="acknowledgeAlarm(${r.id})">Təsdiqlə</button>`
              : "";
            return `
              <div class="card">
                <div class="card-head">
                  <div>
                    <div class="room-name">${escapeHtml(r.name)}</div>
                    <div class="room-sub">${escapeHtml(r.floor)} · ${escapeHtml(r.device_id)}</div>
                  </div>
                  <span class="badge ${escapeHtml(r.status)}">${escapeHtml(r.status)}</span>
                </div>
                <div class="metrics">
                  <div class="metric">
                    <div class="metric-label">Temperatur</div>
                    <div class="metric-val">${Number(r.temp).toFixed(1)} °C</div>
                  </div>
                  <div class="metric">
                    <div class="metric-label">Qaz</div>
                    <div class="metric-val">${r.gas} PPM</div>
                  </div>
                  <div class="metric">
                    <div class="metric-label">Tüstü</div>
                    <div class="metric-val">${r.smoke} PPM</div>
                  </div>
                </div>
                <div class="card-foot">
                  <span>Yeniləndi: ${escapeHtml(r.updated_at || "-")}</span>
                  ${ackBtn}
                </div>
              </div>
            `;
          }).join("");
        }

        const logsList = document.getElementById("logsList");
        if (!data.logs.length) {
          logsList.innerHTML = "<div class='log-item'>Hələlik hadisə qeydi yoxdur.</div>";
        } else {
          logsList.innerHTML = data.logs.slice(0, 15).map(l => `
            <div class="log-item">
              <div><strong>[${escapeHtml(l.event_type)}]</strong> ${escapeHtml(l.room_name)} (${escapeHtml(l.device_id)}) — ${escapeHtml(l.message)}</div>
              <div class="log-time">${escapeHtml(l.timestamp)} · ${escapeHtml(l.floor)}</div>
            </div>
          `).join("");
        }
      } catch (err) {
        document.getElementById("feedback").textContent = "Məlumat yenilənərkən xəta baş verdi.";
      }
    }

    refreshStatus();
    setInterval(refreshStatus, 2000);
  </script>
</body>
</html>
"""


def _build_mobile_handler(app: "CampSafeApp") -> type:
    """HTTP mobil panel sorğularını emal edən handler sinfini yaradır."""

    class MobileDashboardHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status_code: int, payload: Dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/" or self.path.startswith("/?"):
                body = MOBILE_DASHBOARD_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if self.path == "/api/status":
                self._send_json(HTTPStatus.OK, app.get_status_snapshot())
                return

            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"ok": False, "message": "Axtarılan ünvan tapılmadı."},
            )

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/api/ack":
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "message": "Axtarılan ünvan tapılmadı."},
                )
                return

            content_length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"
            room_id: Optional[int] = None

            try:
                parsed = json.loads(raw_body.decode("utf-8") or "{}")
                if not isinstance(parsed, dict):
                    raise ValueError("JSON obyekt formatında olmalıdır.")
                if "room_id" in parsed and parsed["room_id"] is not None:
                    if isinstance(parsed["room_id"], bool):
                        raise ValueError("Yanlış otaq ID dəyəri.")
                    room_id = int(parsed["room_id"])
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "message": "Yanlış sorğu formatı göndərildi."},
                )
                return

            count = app.acknowledge_alarm(room_id=room_id, source="Mobil Panel")
            if count > 0:
                msg = f"{count} kritik həyəcan təsdiqləndi."
            else:
                msg = "Təsdiqlənəcək aktiv kritik həyəcan tapılmadı."
            self._send_json(
                HTTPStatus.OK,
                {"ok": True, "acknowledged_count": count, "message": msg},
            )

    return MobileDashboardHandler


class RoomFormDialog(tk.Toplevel):
    """Otaq əlavə etmək və ya redaktə etmək üçün dialoq pəncərəsi."""

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        initial: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(parent)
        self.title(title)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.result: Optional[Dict[str, Any]] = None

        data = initial or {}
        frame = ttk.Frame(self, padding=16)
        frame.grid(row=0, column=0, sticky="nsew")

        fields = [
            ("Cihaz ID:", "device_id", str(data.get("device_id", ""))),
            ("Otaq Adı:", "name", str(data.get("name", ""))),
            ("Mərtəbə:", "floor", str(data.get("floor", ""))),
            (
                "Temperatur Həddi (°C):",
                "temp_limit",
                str(data.get("temp_limit", DEFAULT_TEMP_LIMIT)),
            ),
            (
                "Qaz Həddi (PPM):",
                "gas_limit",
                str(data.get("gas_limit", DEFAULT_GAS_LIMIT)),
            ),
            (
                "Tüstü Həddi (PPM):",
                "smoke_limit",
                str(data.get("smoke_limit", DEFAULT_SMOKE_LIMIT)),
            ),
        ]

        self._vars: Dict[str, tk.StringVar] = {}
        for row_idx, (label_text, key, default_val) in enumerate(fields):
            ttk.Label(frame, text=label_text).grid(
                row=row_idx, column=0, sticky="w", pady=4, padx=(0, 10)
            )
            var = tk.StringVar(value=default_val)
            entry = ttk.Entry(frame, textvariable=var, width=28)
            entry.grid(row=row_idx, column=1, sticky="ew", pady=4)
            self._vars[key] = var

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=len(fields), column=0, columnspan=2, pady=(12, 0), sticky="e")

        ttk.Button(btn_frame, text="Ləğv et", command=self.destroy).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(btn_frame, text="Yadda saxla", command=self._on_save).pack(
            side="right"
        )

    def _on_save(self) -> None:
        device_id = self._vars["device_id"].get().strip()
        name = self._vars["name"].get().strip()
        floor = self._vars["floor"].get().strip()

        if not device_id or not name or not floor:
            messagebox.showerror(
                "Xəta",
                "Cihaz ID, Otaq Adı və Mərtəbə sahələri boş buraxıla bilməz.",
                parent=self,
            )
            return

        try:
            temp_limit = float(self._vars["temp_limit"].get().strip())
            gas_limit = int(self._vars["gas_limit"].get().strip())
            smoke_limit = int(self._vars["smoke_limit"].get().strip())
        except ValueError:
            messagebox.showerror(
                "Xəta",
                "Hədd dəyərləri düzgün rəqəm formatında daxil edilməlidir.",
                parent=self,
            )
            return

        if not math.isfinite(temp_limit) or temp_limit <= 0 or gas_limit <= 0 or smoke_limit <= 0:
            messagebox.showerror(
                "Xəta",
                "Hədd dəyərləri sıfırdan böyük olmalıdır.",
                parent=self,
            )
            return

        self.result = {
            "device_id": device_id,
            "name": name,
            "floor": floor,
            "temp_limit": temp_limit,
            "gas_limit": gas_limit,
            "smoke_limit": smoke_limit,
        }
        self.destroy()


class CampSafeApp:
    """CampSafe masaüstü monitorinq tətbiqi və şəbəkə serverləri."""

    def __init__(
        self,
        root: tk.Tk,
        db: Optional[DatabaseManager] = None,
        start_servers: bool = True,
    ) -> None:
        self.root = root
        self.db = db or DatabaseManager()
        self.local_ip = get_local_ip()

        self._stop_event = threading.Event()
        self._tcp_socket: Optional[socket.socket] = None
        self._http_server: Optional[ThreadingHTTPServer] = None
        self._refresh_job: Optional[str] = None

        self.root.title("CampSafe — Otaq Temperaturu və Qaz/Tüstü Monitorinq Sistemi")
        self.root.geometry("1120x700")
        self.root.minsize(940, 580)
        self.root.protocol("WM_DELETE_WINDOW", self.shutdown)

        self._build_ui()
        self.refresh_ui()

        if start_servers:
            self._start_tcp_server()
            self._start_http_server()

        self._schedule_refresh()

    def _build_ui(self) -> None:
        """Bütün tkinter interfeys elementlərini qurur."""
        self.root.configure(bg="#0f172a")

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("Treeview", rowheight=26, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))

        self.banner_frame = tk.Frame(self.root, bg="#14532d", padx=14, pady=10)
        self.banner_frame.pack(fill="x", padx=12, pady=(10, 8))

        self.banner_label = tk.Label(
            self.banner_frame,
            text="SİSTEM NORMAL REJİMDƏDİR — Bütün otaqlar nəzarət altındadır",
            bg="#14532d",
            fg="#ffffff",
            font=("Segoe UI", 11, "bold"),
            anchor="w",
        )
        self.banner_label.pack(side="left", fill="x", expand=True)

        self.banner_ack_btn = tk.Button(
            self.banner_frame,
            text="Həyəcanı Təsdiqlə",
            bg="#ea580c",
            fg="#ffffff",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=12,
            pady=4,
            command=self._on_acknowledge_all,
        )

        kpi_frame = tk.Frame(self.root, bg="#0f172a")
        kpi_frame.pack(fill="x", padx=12, pady=(0, 8))

        self._kpi_vars: Dict[str, tk.StringVar] = {}
        kpi_defs = [
            ("total", "Cəmi Otaqlar", "#1e293b"),
            ("normal", "NORMAL", "#14532d"),
            ("critical", "KRİTİK", "#7f1d1d"),
            ("ack", "TƏSDİQLƏNİB", "#78350f"),
            ("offline", "OFFLINE", "#334155"),
        ]
        for key, label_text, bg_color in kpi_defs:
            card = tk.Frame(kpi_frame, bg=bg_color, padx=12, pady=8)
            card.pack(side="left", fill="x", expand=True, padx=4)
            tk.Label(
                card,
                text=label_text,
                bg=bg_color,
                fg="#cbd5e1",
                font=("Segoe UI", 8, "bold"),
            ).pack(anchor="w")
            val_var = tk.StringVar(value="0")
            self._kpi_vars[key] = val_var
            tk.Label(
                card,
                textvariable=val_var,
                bg=bg_color,
                fg="#ffffff",
                font=("Segoe UI", 14, "bold"),
            ).pack(anchor="w")

        toolbar = tk.Frame(self.root, bg="#0f172a")
        toolbar.pack(fill="x", padx=12, pady=(0, 8))

        buttons = [
            ("Yeni Otaq Əlavə Et", "#2563eb", self._on_add_room),
            ("Otağı Redaktə Et", "#0284c7", self._on_edit_room),
            ("Otağı Sil", "#b91c1c", self._on_delete_room),
            ("Seçilmiş Həyəcanı Təsdiqlə", "#d97706", self._on_acknowledge_selected),
            ("Jurnalı CSV İxrac Et", "#059669", self._on_export_csv),
        ]
        for text, bg_color, cmd in buttons:
            tk.Button(
                toolbar,
                text=text,
                bg=bg_color,
                fg="#ffffff",
                font=("Segoe UI", 9, "bold"),
                relief="flat",
                padx=10,
                pady=6,
                command=cmd,
            ).pack(side="left", padx=(0, 8))

        tk.Label(
            toolbar,
            text=f"Wi-Fi TCP: {WIFI_PORT} | Mobil Panel: http://{self.local_ip}:{MOBILE_PORT}",
            bg="#0f172a",
            fg="#94a3b8",
            font=("Segoe UI", 9),
        ).pack(side="right")

        rooms_label = tk.Label(
            self.root,
            text="Otaqlar və Real Vaxt Göstəriciləri",
            bg="#0f172a",
            fg="#f8fafc",
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        )
        rooms_label.pack(fill="x", padx=14, pady=(2, 4))

        rooms_container = ttk.Frame(self.root)
        rooms_container.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        room_cols = (
            "id",
            "device_id",
            "name",
            "floor",
            "temp",
            "gas",
            "smoke",
            "status",
            "updated_at",
        )
        self.rooms_tree = ttk.Treeview(
            rooms_container, columns=room_cols, show="headings", selectmode="browse"
        )
        room_headings = {
            "id": ("ID", 50),
            "device_id": ("Cihaz ID", 110),
            "name": ("Otaq Adı", 170),
            "floor": ("Mərtəbə", 130),
            "temp": ("Temperatur (°C)", 120),
            "gas": ("Qaz (PPM)", 100),
            "smoke": ("Tüstü (PPM)", 100),
            "status": ("Status", 120),
            "updated_at": ("Son Yenilənmə", 160),
        }
        for col_id, (heading, width) in room_headings.items():
            self.rooms_tree.heading(col_id, text=heading)
            self.rooms_tree.column(col_id, width=width, anchor="center")

        rooms_scroll = ttk.Scrollbar(
            rooms_container, orient="vertical", command=self.rooms_tree.yview
        )
        self.rooms_tree.configure(yscrollcommand=rooms_scroll.set)
        self.rooms_tree.pack(side="left", fill="both", expand=True)
        rooms_scroll.pack(side="right", fill="y")

        self.rooms_tree.tag_configure(STATUS_NORMAL, background="#dcfce7", foreground="#14532d")
        self.rooms_tree.tag_configure(STATUS_CRITICAL, background="#fee2e2", foreground="#7f1d1d")
        self.rooms_tree.tag_configure(STATUS_ACKNOWLEDGED, background="#fef3c7", foreground="#78350f")
        self.rooms_tree.tag_configure(STATUS_OFFLINE, background="#e2e8f0", foreground="#334155")

        logs_label = tk.Label(
            self.root,
            text="Hadisə və Həyəcan Jurnalı",
            bg="#0f172a",
            fg="#f8fafc",
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        )
        logs_label.pack(fill="x", padx=14, pady=(2, 4))

        logs_container = ttk.Frame(self.root)
        logs_container.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        log_cols = ("timestamp", "device_id", "room_name", "floor", "event_type", "message")
        self.logs_tree = ttk.Treeview(
            logs_container, columns=log_cols, show="headings", height=7
        )
        log_headings = {
            "timestamp": ("Tarix/Saat", 145),
            "device_id": ("Cihaz ID", 100),
            "room_name": ("Otaq", 140),
            "floor": ("Mərtəbə", 120),
            "event_type": ("Hadisə Növü", 120),
            "message": ("Mesaj", 420),
        }
        for col_id, (heading, width) in log_headings.items():
            self.logs_tree.heading(col_id, text=heading)
            anchor = "w" if col_id == "message" else "center"
            self.logs_tree.column(col_id, width=width, anchor=anchor)

        logs_scroll = ttk.Scrollbar(
            logs_container, orient="vertical", command=self.logs_tree.yview
        )
        self.logs_tree.configure(yscrollcommand=logs_scroll.set)
        self.logs_tree.pack(side="left", fill="both", expand=True)
        logs_scroll.pack(side="right", fill="y")

        self.status_bar_var = tk.StringVar(
            value="Sistem hazırdır. Wi-Fi sensor bağlantısı gözlənilir..."
        )
        tk.Label(
            self.root,
            textvariable=self.status_bar_var,
            bg="#1e293b",
            fg="#cbd5e1",
            anchor="w",
            padx=12,
            pady=5,
            font=("Segoe UI", 9),
        ).pack(fill="x", side="bottom")

    def process_wifi_json(self, raw_payload: str) -> Tuple[bool, str]:
        """Gələn Wi-Fi JSON paketini yoxlayır və verilənlər bazasını yeniləyir."""
        if not isinstance(raw_payload, str) or not raw_payload.strip():
            return False, "Boş məlumat paketi qəbul edildi."

        try:
            data = json.loads(raw_payload)
        except json.JSONDecodeError:
            return False, "Yanlış JSON formatı qəbul edildi."

        if not isinstance(data, dict):
            return False, "JSON məlumatı obyekt formatında olmalıdır."

        device_id = data.get("device_id")
        if not isinstance(device_id, str) or not device_id.strip():
            return False, "Etibarlı 'device_id' sahəsi tələb olunur."
        clean_device_id = device_id.strip()
        if len(clean_device_id) > 64:
            return False, "'device_id' uzunluğu maksimum 64 simvol ola bilər."

        for key in ("temp", "gas", "smoke"):
            if key not in data or isinstance(data[key], bool):
                return False, "'temp', 'gas' və 'smoke' sahələri rəqəm formatında olmalıdır."

        try:
            temp = float(data["temp"])
            gas_raw = float(data["gas"])
            smoke_raw = float(data["smoke"])
        except (TypeError, ValueError):
            return False, "'temp', 'gas' və 'smoke' sahələri rəqəm formatında olmalıdır."

        if (
            not math.isfinite(temp)
            or not math.isfinite(gas_raw)
            or not math.isfinite(smoke_raw)
        ):
            return False, "Sensor göstəriciləri sonlu ədədlər olmalıdır."

        if not (-50.0 <= temp <= 250.0):
            return False, "Temperatur göstəricisi icazə verilən aralıqdan kənardır."

        gas = int(round(gas_raw))
        smoke = int(round(smoke_raw))
        if not (0 <= gas <= 100000) or not (0 <= smoke <= 100000):
            return False, "Qaz və ya tüstü göstəricisi icazə verilən aralıqdan kənardır."

        room_name = data.get("room") or data.get("room_name")
        floor = data.get("floor")
        if room_name is not None and not isinstance(room_name, str):
            room_name = str(room_name)
        if floor is not None and not isinstance(floor, str):
            floor = str(floor)

        room, _ = self.db.update_telemetry(
            device_id=clean_device_id,
            temp=temp,
            gas=gas,
            smoke=smoke,
            room_name=room_name,
            floor=floor,
        )
        return True, f"{room['name']} ({clean_device_id}) yeniləndi."

    def acknowledge_alarm(
        self, room_id: Optional[int] = None, source: str = "Masaüstü Panel"
    ) -> int:
        """Kritik həyəcanı real göstəriciləri dəyişmədən təsdiqləyir."""
        return self.db.acknowledge_room(room_id=room_id, source=source)

    def get_status_snapshot(self) -> Dict[str, Any]:
        """Masaüstü və mobil panel üçün ümumi sistem vəziyyətini qaytarır."""
        self.db.mark_offline_rooms(OFFLINE_TIMEOUT_SEC)
        rooms = self.db.get_all_rooms()
        logs = self.db.get_incident_logs(limit=50)

        normal_count = sum(1 for r in rooms if r["status"] == STATUS_NORMAL)
        critical_rooms = [r for r in rooms if r["status"] == STATUS_CRITICAL]
        ack_rooms = [r for r in rooms if r["status"] == STATUS_ACKNOWLEDGED]
        offline_count = sum(1 for r in rooms if r["status"] == STATUS_OFFLINE)

        if critical_rooms:
            names = ", ".join(r["name"] for r in critical_rooms)
            banner = {
                "level": "critical",
                "text": f"DİQQƏT! KRİTİK HƏYƏCAN: {names}",
            }
        elif ack_rooms:
            names = ", ".join(r["name"] for r in ack_rooms)
            banner = {
                "level": "ack",
                "text": f"HƏYƏCAN TƏSDİQLƏNDİ — Nəzarət davam edir ({names})",
            }
        elif rooms and offline_count == len(rooms):
            banner = {
                "level": "offline",
                "text": "Bütün sensorlar OFFLINE vəziyyətindədir — Wi-Fi bağlantısı gözlənilir",
            }
        else:
            banner = {
                "level": "normal",
                "text": "SİSTEM NORMAL REJİMDƏDİR — Bütün aktiv otaqlar təhlükəsizdir",
            }

        return {
            "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "banner": banner,
            "summary": {
                "total": len(rooms),
                "normal": normal_count,
                "critical": len(critical_rooms),
                "acknowledged": len(ack_rooms),
                "offline": offline_count,
            },
            "rooms": rooms,
            "logs": logs,
        }

    def write_logs_to_csv(self, file_path: str) -> int:
        """Hadisə jurnallarını Azərbaycan başlıqları ilə CSV faylına yazır."""
        logs = self.db.get_all_incident_logs()
        with open(file_path, "w", newline="", encoding="utf-8-sig") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(CSV_HEADERS)
            for row in logs:
                writer.writerow(
                    [
                        row["id"],
                        row["timestamp"],
                        row["device_id"],
                        row["room_name"],
                        row["floor"],
                        row["event_type"],
                        "" if row["temp"] is None else row["temp"],
                        "" if row["gas"] is None else row["gas"],
                        "" if row["smoke"] is None else row["smoke"],
                        row["message"],
                    ]
                )
        return len(logs)

    def _schedule_refresh(self) -> None:
        if not self._stop_event.is_set():
            self._refresh_job = self.root.after(1000, self._periodic_refresh)

    def _periodic_refresh(self) -> None:
        if self._stop_event.is_set():
            return
        self.refresh_ui()
        self._schedule_refresh()

    def refresh_ui(self) -> None:
        """Cədvəlləri, KPI kartlarını və xəbərdarlıq bannerini yeniləyir."""
        snapshot = self.get_status_snapshot()
        summary = snapshot["summary"]
        banner = snapshot["banner"]

        self._kpi_vars["total"].set(str(summary["total"]))
        self._kpi_vars["normal"].set(str(summary["normal"]))
        self._kpi_vars["critical"].set(str(summary["critical"]))
        self._kpi_vars["ack"].set(str(summary["acknowledged"]))
        self._kpi_vars["offline"].set(str(summary["offline"]))

        banner_colors = {
            "normal": "#14532d",
            "critical": "#991b1b",
            "ack": "#92400e",
            "offline": "#334155",
        }
        bg_color = banner_colors.get(banner["level"], "#14532d")
        self.banner_frame.configure(bg=bg_color)
        self.banner_label.configure(bg=bg_color, text=banner["text"])

        if summary["critical"] > 0:
            if not self.banner_ack_btn.winfo_ismapped():
                self.banner_ack_btn.pack(side="right")
        else:
            if self.banner_ack_btn.winfo_ismapped():
                self.banner_ack_btn.pack_forget()

        selected_items = self.rooms_tree.selection()
        selected_id = selected_items[0] if selected_items else None

        self.rooms_tree.delete(*self.rooms_tree.get_children())
        for room in snapshot["rooms"]:
            iid = str(room["id"])
            self.rooms_tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    room["id"],
                    room["device_id"],
                    room["name"],
                    room["floor"],
                    f"{room['temp']:.1f}",
                    room["gas"],
                    room["smoke"],
                    room["status"],
                    room["updated_at"] or "-",
                ),
                tags=(room["status"],),
            )

        if selected_id and self.rooms_tree.exists(selected_id):
            self.rooms_tree.selection_set(selected_id)

        self.logs_tree.delete(*self.logs_tree.get_children())
        for log in snapshot["logs"]:
            self.logs_tree.insert(
                "",
                "end",
                values=(
                    log["timestamp"],
                    log["device_id"],
                    log["room_name"],
                    log["floor"],
                    log["event_type"],
                    log["message"],
                ),
            )

    def _get_selected_room_id(self) -> Optional[int]:
        selection = self.rooms_tree.selection()
        if not selection:
            return None
        return int(selection[0])

    def _on_add_room(self) -> None:
        dialog = RoomFormDialog(self.root, "Yeni Otaq Əlavə Et")
        self.root.wait_window(dialog)
        if dialog.result is None:
            return

        if self.db.get_room_by_device_id(dialog.result["device_id"]) is not None:
            messagebox.showerror(
                "Xəta",
                "Bu Cihaz ID artıq başqa otağa təyin edilib.",
                parent=self.root,
            )
            return

        room = self.db.create_room(**dialog.result)
        self.db.add_incident_log(
            device_id=room["device_id"],
            room_name=room["name"],
            floor=room["floor"],
            event_type="SİSTEM",
            message="Yeni otaq əl ilə əlavə edildi.",
            room_id=room["id"],
        )
        self.status_bar_var.set(f"Otaq əlavə edildi: {room['name']} ({room['device_id']})")
        self.refresh_ui()

    def _on_edit_room(self) -> None:
        room_id = self._get_selected_room_id()
        if room_id is None:
            messagebox.showwarning(
                "Xəbərdarlıq",
                "Redaktə etmək üçün cədvəldən bir otaq seçin.",
                parent=self.root,
            )
            return

        existing = self.db.get_room_by_id(room_id)
        if existing is None:
            return

        dialog = RoomFormDialog(self.root, "Otağı Redaktə Et", initial=existing)
        self.root.wait_window(dialog)
        if dialog.result is None:
            return

        duplicate = self.db.get_room_by_device_id(dialog.result["device_id"])
        if duplicate is not None and duplicate["id"] != room_id:
            messagebox.showerror(
                "Xəta",
                "Bu Cihaz ID artıq başqa otağa təyin edilib.",
                parent=self.root,
            )
            return

        updated = self.db.update_room(room_id=room_id, **dialog.result)
        if updated:
            self.status_bar_var.set(f"Otaq yeniləndi: {updated['name']}")
            self.refresh_ui()

    def _on_delete_room(self) -> None:
        room_id = self._get_selected_room_id()
        if room_id is None:
            messagebox.showwarning(
                "Xəbərdarlıq",
                "Silmək üçün cədvəldən bir otaq seçin.",
                parent=self.root,
            )
            return

        room = self.db.get_room_by_id(room_id)
        if room is None:
            return

        confirmed = messagebox.askyesno(
            "Silməni Təsdiqlə",
            f"'{room['name']}' otağını silmək istədiyinizə əminsiniz?",
            parent=self.root,
        )
        if not confirmed:
            return

        if self.db.delete_room(room_id):
            self.db.add_incident_log(
                device_id=room["device_id"],
                room_name=room["name"],
                floor=room["floor"],
                event_type="SİSTEM",
                message="Otaq sistemdən silindi.",
            )
            self.status_bar_var.set(f"Otaq silindi: {room['name']}")
            self.refresh_ui()

    def _on_acknowledge_selected(self) -> None:
        room_id = self._get_selected_room_id()
        if room_id is None:
            messagebox.showwarning(
                "Xəbərdarlıq",
                "Təsdiqləmək üçün cədvəldən kritik statuslu otaq seçin.",
                parent=self.root,
            )
            return

        count = self.acknowledge_alarm(room_id=room_id, source="Masaüstü Panel")
        if count > 0:
            self.status_bar_var.set("Seçilmiş otağın həyəcanı təsdiqləndi.")
        else:
            messagebox.showinfo(
                "Məlumat",
                "Seçilmiş otaqda təsdiqlənəcək aktiv kritik həyəcan yoxdur.",
                parent=self.root,
            )
        self.refresh_ui()

    def _on_acknowledge_all(self) -> None:
        count = self.acknowledge_alarm(room_id=None, source="Masaüstü Panel")
        if count > 0:
            self.status_bar_var.set(f"{count} kritik həyəcan təsdiqləndi.")
        self.refresh_ui()

    def _on_export_csv(self) -> None:
        default_name = f"campsafe_jurnal_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        file_path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Hadisə Jurnalını CSV Olaraq Saxla",
            defaultextension=".csv",
            initialfile=default_name,
            filetypes=[("CSV faylları", "*.csv"), ("Bütün fayllar", "*.*")],
        )
        if not file_path:
            return

        try:
            row_count = self.write_logs_to_csv(file_path)
            messagebox.showinfo(
                "Uğurlu İxrac",
                f"{row_count} jurnal qeydi CSV faylına ixrac edildi.",
                parent=self.root,
            )
            self.status_bar_var.set(f"CSV ixracı tamamlandı: {file_path}")
        except OSError as exc:
            messagebox.showerror(
                "İxrac Xətası",
                f"CSV faylı yazılarkən xəta baş verdi: {exc}",
                parent=self.root,
            )

    def _start_tcp_server(self) -> None:
        thread = threading.Thread(
            target=self._tcp_accept_loop, name="wifi-tcp-listener", daemon=True
        )
        thread.start()

    def _tcp_accept_loop(self) -> None:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind((WIFI_HOST, WIFI_PORT))
            server.listen(16)
            server.settimeout(1.0)
            self._tcp_socket = server
        except OSError as exc:
            self._set_status_async(
                f"Xəta: Wi-Fi TCP dinləyicisi ({WIFI_PORT}) başladıla bilmədi: {exc}"
            )
            server.close()
            return

        while not self._stop_event.is_set():
            try:
                client_sock, client_addr = server.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            client_thread = threading.Thread(
                target=self._handle_tcp_client,
                args=(client_sock, client_addr),
                daemon=True,
            )
            client_thread.start()

    def _handle_tcp_client(self, client_sock: socket.socket, client_addr: Tuple[str, int]) -> None:
        client_sock.settimeout(2.0)
        buffer = ""
        try:
            with client_sock:
                while not self._stop_event.is_set():
                    try:
                        chunk = client_sock.recv(4096)
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    if not chunk:
                        break

                    buffer += chunk.decode("utf-8", errors="replace")
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        cleaned = line.strip()
                        if not cleaned:
                            continue
                        ok, msg = self.process_wifi_json(cleaned)
                        if not ok:
                            self._set_status_async(
                                f"Xəbərdarlıq ({client_addr[0]}): {msg}"
                            )
        except Exception as exc:  # noqa: BLE001
            self._set_status_async(f"Wi-Fi bağlantı xətası ({client_addr[0]}): {exc}")

    def _start_http_server(self) -> None:
        handler_cls = _build_mobile_handler(self)
        try:
            self._http_server = ThreadingHTTPServer((WIFI_HOST, MOBILE_PORT), handler_cls)
        except OSError as exc:
            self._set_status_async(
                f"Xəta: Mobil HTTP paneli ({MOBILE_PORT}) başladıla bilmədi: {exc}"
            )
            return

        thread = threading.Thread(
            target=self._http_server.serve_forever,
            name="mobile-http-server",
            daemon=True,
        )
        thread.start()

    def _set_status_async(self, text: str) -> None:
        if not self._stop_event.is_set():
            try:
                self.root.after(0, lambda: self.status_bar_var.set(text))
            except tk.TclError:
                pass

    def shutdown(self) -> None:
        """Bütün serverləri, taymerləri və verilənlər bazasını təmiz bağlayır."""
        self._stop_event.set()
        if self._refresh_job is not None:
            try:
                self.root.after_cancel(self._refresh_job)
            except tk.TclError:
                pass
            self._refresh_job = None

        if self._tcp_socket is not None:
            try:
                self._tcp_socket.close()
            except OSError:
                pass
            self._tcp_socket = None

        if self._http_server is not None:
            try:
                self._http_server.shutdown()
                self._http_server.server_close()
            except OSError:
                pass
            self._http_server = None

        self.db.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main() -> None:
    """Tətbiqin əsas giriş nöqtəsi."""
    root = tk.Tk()
    CampSafeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
