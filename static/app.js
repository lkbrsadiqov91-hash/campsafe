/**
 * CampSafe — 5 Saniyəlik Canlı Monitorinq və PWA İdarəetmə Skripti
 */

// State
let roomsData = [];
let activeFilter = 'ALL';
let searchQuery = '';
let secondsRemaining = 5;
let timerInterval = null;
let deferredPrompt = null;

// DOM Elements
const banner = document.getElementById('criticalHazardBanner');
const bannerFloor = document.getElementById('bannerFloor');
const bannerHazardType = document.getElementById('bannerHazardType');
const bannerProtocolText = document.getElementById('bannerProtocolText');
const bannerActiveCount = document.getElementById('bannerActiveCount');
const bannerAcknowledgeBtn = document.getElementById('bannerAcknowledgeBtn');

const totalRoomsCount = document.getElementById('totalRoomsCount');
const normalRoomsCount = document.getElementById('normalRoomsCount');
const criticalRoomsCount = document.getElementById('criticalRoomsCount');
const ackRoomsCount = document.getElementById('ackRoomsCount');
const offlineRoomsCount = document.getElementById('offlineRoomsCount');

const countdownBadge = document.getElementById('countdownBadge');
const lastSyncLabel = document.getElementById('lastSyncLabel');
const roomsGrid = document.getElementById('roomsGrid');
const incidentsTableBody = document.getElementById('incidentsTableBody');

const simStateLabel = document.getElementById('simStateLabel');
const simToggleBtn = document.getElementById('simToggleBtn');
const simGasSpikeBtn = document.getElementById('simGasSpikeBtn');
const simFireSpikeBtn = document.getElementById('simFireSpikeBtn');
const simCombinedSpikeBtn = document.getElementById('simCombinedSpikeBtn');
const simResetBtn = document.getElementById('simResetBtn');

const pwaInstallBtn = document.getElementById('pwaInstallBtn');
const addRoomBtn = document.getElementById('addRoomBtn');
const addRoomModal = document.getElementById('addRoomModal');
const closeModalBtn = document.getElementById('closeModalBtn');
const cancelAddRoomBtn = document.getElementById('cancelAddRoomBtn');
const addRoomForm = document.getElementById('addRoomForm');
const exportCsvBtn = document.getElementById('exportCsvBtn');
const refreshLogsBtn = document.getElementById('refreshLogsBtn');

const roomSearchInput = document.getElementById('roomSearchInput');
const filterPills = document.querySelectorAll('.filter-pill');

// --- PWA Service Worker & Install Support ---
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js')
      .then((reg) => console.log('[PWA] Service Worker qeydiyyatdan keçdi:', reg.scope))
      .catch((err) => console.log('[PWA] Service Worker xətası:', err));
  });
}

window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  deferredPrompt = e;
  if (pwaInstallBtn) {
    pwaInstallBtn.classList.remove('hidden');
  }
});

pwaInstallBtn?.addEventListener('click', async () => {
  if (deferredPrompt) {
    deferredPrompt.prompt();
    const { outcome } = await deferredPrompt.userChoice;
    console.log(`[PWA] İstifadəçi cavabı: ${outcome}`);
    deferredPrompt = null;
    pwaInstallBtn.classList.add('hidden');
  }
});

window.addEventListener('appinstalled', () => {
  showToast('CampSafe tətbiqi ana ekranınıza uğurla əlavə edildi!', 'success');
  pwaInstallBtn?.classList.add('hidden');
});

// --- Fetch Telemetry & Rooms Data (Every 5s) ---
async function fetchRooms() {
  try {
    const res = await fetch('/api/rooms');
    if (!res.ok) throw new Error('Otaq məlumatları alına bilmədi');
    const data = await res.json();
    roomsData = data.rooms || [];

    updateMetrics(data.summary);
    updateCriticalBanner(roomsData);
    renderRooms();

    const now = new Date();
    lastSyncLabel.textContent = `Son yenilənmə: ${now.toLocaleTimeString('az-AZ')}`;
  } catch (err) {
    console.error('[MƏLUMAT XƏTASI]', err);
  }
}

// Update Top Metrics
function updateMetrics(summary) {
  if (!summary) return;
  totalRoomsCount.textContent = summary.total_rooms;
  normalRoomsCount.textContent = summary.normal;
  criticalRoomsCount.textContent = summary.critical;
  ackRoomsCount.textContent = summary.acknowledged;
  offlineRoomsCount.textContent = summary.offline;
}

// Update Fixed Critical Top Banner
function updateCriticalBanner(rooms) {
  const criticalRooms = rooms.filter(r => r.status === 'KRİTİK');
  if (criticalRooms.length === 0) {
    banner.classList.add('hidden');
    return;
  }

  banner.classList.remove('hidden');
  bannerActiveCount.textContent = `${criticalRooms.length} Aktiv Təhlükəli Otaq`;

  // Display details for the first critical room
  const primary = criticalRooms[0];
  bannerFloor.textContent = `${primary.floor} (${primary.name})`;
  bannerHazardType.textContent = primary.hazard_type;

  // Specific Action Guidance
  if (primary.hazard_type.includes('Qaz')) {
    bannerProtocolText.textContent = 'DƏRHAL QAZ VƏ ELEKTRİK TƏCHİZATINI KƏSİN! Otaq pəncərələrini açın, qığılcım yarada biləcək cihazları işə salmayın və mərtəbəni təxliyə edin!';
  } else if (primary.hazard_type.includes('Yanğın')) {
    bannerProtocolText.textContent = 'YANĞIN HƏYƏCANI! Dərhal yanğınsöndürmə sistemini yoxlayın, təxliyə çıxışlarına yönəlin və 112 FHN xidmətinə zəng vurun!';
  } else {
    bannerProtocolText.textContent = 'Bütün heyəti dərhal təxliyə edin və təhlükəsizlik xidmətinə məlumat verin!';
  }

  bannerAcknowledgeBtn.onclick = () => acknowledgeAlarm(primary.id);
}

// Render Rooms Grid
function renderRooms() {
  let filtered = roomsData.filter(room => {
    // Status filter
    if (activeFilter !== 'ALL' && room.status !== activeFilter) {
      return false;
    }
    // Search query filter
    if (searchQuery.trim() !== '') {
      const q = searchQuery.toLowerCase();
      const matchName = (room.name || '').toLowerCase().includes(q);
      const matchId = (room.id || '').toLowerCase().includes(q);
      const matchFloor = (room.floor || '').toLowerCase().includes(q);
      return matchName || matchId || matchFloor;
    }
    return true;
  });

  if (filtered.length === 0) {
    roomsGrid.innerHTML = `
      <div class="loading-state">
        <p>Axtarışa uyğun otaq tapılmadı.</p>
      </div>
    `;
    return;
  }

  roomsGrid.innerHTML = filtered.map(room => {
    const isCritical = room.status === 'KRİTİK';
    const isAck = room.status === 'TƏSDİQLƏNİB';
    const isOffline = room.status === 'OFFLINE';

    let cardClass = 'room-card status-normal';
    let badgeClass = 'badge-normal';
    if (isCritical) {
      cardClass = 'room-card status-critical';
      badgeClass = 'badge-critical';
    } else if (isAck) {
      cardClass = 'room-card status-ack';
      badgeClass = 'badge-ack';
    } else if (isOffline) {
      cardClass = 'room-card status-offline';
      badgeClass = 'badge-offline';
    }

    const tempDisplay = room.temperature !== null ? `${room.temperature}°C` : '--';
    const gasDisplay = room.gas_ppm !== null ? `${room.gas_ppm} PPM` : '--';

    const tempIsHigh = room.temperature !== null && room.temperature >= room.temp_threshold;
    const gasIsHigh = room.gas_ppm !== null && room.gas_ppm >= room.gas_threshold;

    return `
      <div class="${cardClass}" data-room-id="${room.id}">
        <div class="room-top">
          <div class="room-info">
            <h4>${escapeHtml(room.name)} ${room.is_simulation ? '<span class="room-sim-tag">CANLI TEST</span>' : ''}</h4>
            <span class="room-floor">${escapeHtml(room.floor)} • ID: ${escapeHtml(room.id)}</span>
          </div>
          <span class="status-badge ${badgeClass}">${room.status}</span>
        </div>

        <div class="sensor-readings-row">
          <div class="sensor-box">
            <span class="sensor-box-label">🌡️ Temperatur</span>
            <span class="sensor-box-value ${tempIsHigh ? 'val-crit' : 'val-norm'}">${tempDisplay}</span>
            <small style="font-size:10px; color:var(--text-muted)">Hədd: ${room.temp_threshold}°C</small>
          </div>
          <div class="sensor-box">
            <span class="sensor-box-label">💨 Qaz / Tüstü</span>
            <span class="sensor-box-value ${gasIsHigh ? 'val-crit' : 'val-norm'}">${gasDisplay}</span>
            <small style="font-size:10px; color:var(--text-muted)">Hədd: ${room.gas_threshold} PPM</small>
          </div>
        </div>

        <!-- Mini Trend Canvas -->
        <div class="mini-trend-box">
          <div class="mini-trend-label">
            <span>5s Telemetriya Dinamikası</span>
            <span>${room.hazard_type !== 'Təhlükə yoxdur' ? '<b style="color:#ef4444">' + escapeHtml(room.hazard_type) + '</b>' : 'Stabil'}</span>
          </div>
          <canvas id="trend-${escapeHtml(room.id)}" class="sparkline-canvas" width="280" height="36"></canvas>
        </div>

        <div class="room-bottom">
          <span class="sync-ticker">
            ${isOffline ? '❌ Əlaqə Kəsilib' : (room.seconds_since_last_seen !== null ? `${room.seconds_since_last_seen} san əvvəl` : 'Yeni')}
          </span>
          <div class="room-actions">
            ${isCritical ? `<button class="btn-ack" onclick="acknowledgeAlarm('${escapeHtml(room.id)}')">🛡️ Təsdiq Et</button>` : ''}
            ${!room.is_simulation ? `<button class="btn-delete-room" onclick="deleteRoom('${escapeHtml(room.id)}')">🗑️</button>` : ''}
          </div>
        </div>
      </div>
    `;
  }).join('');

  // Draw trend canvas for each room
  filtered.forEach(room => {
    drawSparkline(`trend-${room.id}`, room.history || []);
  });
}

// Sparkline Canvas Drawer
function drawSparkline(canvasId, history) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  if (!history || history.length < 2) {
    ctx.fillStyle = '#64748b';
    ctx.font = '10px sans-serif';
    ctx.fillText('Məlumat toplanır...', 10, 22);
    return;
  }

  // Draw temperature curve (Blue/Orange)
  const temps = history.map(p => p.temperature);
  const minT = Math.min(...temps, 15);
  const maxT = Math.max(...temps, 35);
  const rangeT = maxT - minT || 1;

  ctx.beginPath();
  ctx.strokeStyle = '#38bdf8';
  ctx.lineWidth = 2;
  history.forEach((pt, idx) => {
    const x = (idx / (history.length - 1)) * (w - 10) + 5;
    const y = h - ((pt.temperature - minT) / rangeT) * (h - 10) - 5;
    if (idx === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();

  // Draw Gas PPM line (Red dashed)
  const gases = history.map(p => p.gas_ppm);
  const minG = Math.min(...gases, 20);
  const maxG = Math.max(...gases, 200);
  const rangeG = maxG - minG || 1;

  ctx.beginPath();
  ctx.strokeStyle = '#f87171';
  ctx.setLineDash([3, 3]);
  ctx.lineWidth = 1.5;
  history.forEach((pt, idx) => {
    const x = (idx / (history.length - 1)) * (w - 10) + 5;
    const y = h - ((pt.gas_ppm - minG) / rangeG) * (h - 10) - 5;
    if (idx === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();
  ctx.setLineDash([]);
}

// Acknowledge Alarm
window.acknowledgeAlarm = async function(roomId) {
  try {
    const res = await fetch('/api/acknowledge', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ room_id: roomId, user_name: 'Növbətçi Təhlükəsizlik Mühəndisi' })
    });
    const result = await res.json();
    showToast(result.message || 'Siqnal təsdiqləndi', 'success');
    fetchRooms();
    fetchIncidents();
  } catch (err) {
    showToast('Siqnal təsdiqlənərkən xəta baş verdi', 'error');
  }
};

// Delete Room
window.deleteRoom = async function(roomId) {
  if (!confirm(`${roomId} nömrəli otağı silmək istədiyinizə əminsiniz?`)) return;
  try {
    const res = await fetch(`/api/rooms/${roomId}`, { method: 'DELETE' });
    const result = await res.json();
    if (!res.ok) throw new Error(result.detail || 'Otaq silinmədi');
    showToast(result.message, 'info');
    fetchRooms();
  } catch (err) {
    showToast(err.message, 'error');
  }
};

// --- Incident Logs ---
async function fetchIncidents() {
  try {
    const res = await fetch('/api/incidents?limit=25');
    if (!res.ok) return;
    const logs = await res.json();

    if (logs.length === 0) {
      incidentsTableBody.innerHTML = `
        <tr>
          <td colspan="8" class="text-center" style="color:var(--text-muted); padding:20px;">Hələlik heç bir kritik hadisə qeydə alınmayıb.</td>
        </tr>
      `;
      return;
    }

    incidentsTableBody.innerHTML = logs.map(item => {
      return `
        <tr>
          <td>${escapeHtml(item.timestamp || '-')}</td>
          <td><strong>${escapeHtml(item.room_name || item.room_id)}</strong></td>
          <td>${escapeHtml(item.floor || '-')}</td>
          <td><span style="color:${item.hazard_type.includes('Qaz') ? '#ef4444' : '#f97316'}; font-weight:700;">${escapeHtml(item.hazard_type)}</span></td>
          <td>${item.temperature}°C</td>
          <td>${item.gas_ppm} PPM</td>
          <td><span class="status-badge ${item.status === 'KRİTİK' ? 'badge-critical' : 'badge-ack'}">${escapeHtml(item.status)}</span></td>
          <td>${item.acknowledged_by ? `${escapeHtml(item.acknowledged_by)} <br><small style="color:var(--text-muted)">${item.acknowledged_at}</small>` : '-'}</td>
        </tr>
      `;
    }).join('');
  } catch (err) {
    console.error('[HADİSƏ XƏTASI]', err);
  }
}

// --- Simulator Control Handlers ---
async function triggerHazard(kind) {
  try {
    const res = await fetch('/api/simulator/hazard', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ hazard_kind: kind, duration_pulses: 5 })
    });
    const result = await res.json();
    showToast(`Canlı təhlükə sınağı başladı: ${kind.toUpperCase()}`, 'error');
    fetchRooms();
    fetchIncidents();
  } catch (err) {
    showToast('Simulyasiya xətası', 'error');
  }
}

simGasSpikeBtn?.addEventListener('click', () => triggerHazard('gas'));
simFireSpikeBtn?.addEventListener('click', () => triggerHazard('fire'));
simCombinedSpikeBtn?.addEventListener('click', () => triggerHazard('combined'));

simResetBtn?.addEventListener('click', async () => {
  try {
    const res = await fetch('/api/simulator/reset', { method: 'POST' });
    const result = await res.json();
    showToast('Simulyasiya otağı normal vəziyyətə gətirildi', 'success');
    fetchRooms();
  } catch (err) {
    showToast('Sıfırlama xətası', 'error');
  }
});

simToggleBtn?.addEventListener('click', async () => {
  try {
    const res = await fetch('/api/simulator/toggle', { method: 'POST' });
    const data = await res.json();
    if (data.is_running) {
      simStateLabel.textContent = 'Aktiv (5s)';
      simStateLabel.className = 'sim-status-active';
      simToggleBtn.textContent = 'Dayandır';
    } else {
      simStateLabel.textContent = 'Dayandırılıb';
      simStateLabel.className = 'sim-status-paused';
      simToggleBtn.textContent = 'Başlat';
    }
    showToast(data.message, 'info');
  } catch (err) {
    showToast('Simulyator keçidi xətası', 'error');
  }
});

// --- Modal & Room Addition ---
addRoomBtn?.addEventListener('click', () => {
  addRoomModal.classList.remove('hidden');
});

closeModalBtn?.addEventListener('click', () => addRoomModal.classList.add('hidden'));
cancelAddRoomBtn?.addEventListener('click', () => addRoomModal.classList.add('hidden'));

addRoomForm?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const roomId = document.getElementById('roomIdInput').value.trim();
  const roomName = document.getElementById('roomNameInput').value.trim();
  const roomFloor = document.getElementById('roomFloorInput').value.trim();
  const tempThresh = parseFloat(document.getElementById('tempThreshInput').value);
  const gasThresh = parseFloat(document.getElementById('gasThreshInput').value);

  try {
    const res = await fetch('/api/rooms', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        id: roomId,
        name: roomName,
        floor: roomFloor,
        temp_threshold: tempThresh,
        gas_threshold: gasThresh
      })
    });
    const result = await res.json();
    if (!res.ok) throw new Error(result.detail || 'Otaq əlavə edilmədi');
    showToast(result.message, 'success');
    addRoomModal.classList.add('hidden');
    addRoomForm.reset();
    fetchRooms();
  } catch (err) {
    showToast(err.message, 'error');
  }
});

// --- Search & Filters ---
roomSearchInput?.addEventListener('input', (e) => {
  searchQuery = e.target.value;
  renderRooms();
});

filterPills.forEach(pill => {
  pill.addEventListener('click', () => {
    filterPills.forEach(p => p.classList.remove('active'));
    pill.classList.add('active');
    activeFilter = pill.dataset.filter;
    renderRooms();
  });
});

// CSV Export
exportCsvBtn?.addEventListener('click', () => {
  window.location.href = '/api/export/csv';
});

refreshLogsBtn?.addEventListener('click', () => {
  fetchIncidents();
  showToast('Hadisə qeydləri yeniləndi', 'info');
});

// --- 5-Second Real-Time Pulse Engine ---
function startCountdown() {
  secondsRemaining = 5;
  countdownBadge.textContent = `${secondsRemaining}s`;

  if (timerInterval) clearInterval(timerInterval);

  timerInterval = setInterval(() => {
    secondsRemaining--;
    if (secondsRemaining <= 0) {
      secondsRemaining = 5;
      fetchRooms();
      fetchIncidents();
    }
    countdownBadge.textContent = `${secondsRemaining}s`;
  }, 1000);
}

// Toast Helper
function showToast(message, type = 'info') {
  const container = document.getElementById('toastContainer');
  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    setTimeout(() => toast.remove(), 300);
  }, 3500);
}

// Helper: Escape HTML
function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

// Initial Boot
fetchRooms();
fetchIncidents();
startCountdown();
