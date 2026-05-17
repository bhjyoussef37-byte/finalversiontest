/**
 * script.js — Smart Security ALPR Dashboard Controller
 *
 * Handles:
 *  - Navigation between sections
 *  - Polling the Flask API for live status, stats, logs
 *  - Adding / deleting authorized plates
 *  - Live clock
 */

const API_BASE = "http://127.0.0.1:5000/api";
const POLL_INTERVAL = 2000; // Poll every 2 seconds

// ==============================================================================
// DOM REFERENCES
// ==============================================================================
const elements = {
    // Navigation
    navButtons: document.querySelectorAll(".nav-btn"),
    sections: document.querySelectorAll(".content-section"),
    pageTitle: document.getElementById("page-title"),
    menuToggle: document.getElementById("menu-toggle"),
    sidebar: document.getElementById("sidebar"),

    // Live status
    statusCard: document.getElementById("live-status-card"),
    statusText: document.getElementById("live-status-text"),
    statusPlate: document.getElementById("live-status-plate"),
    statusTime: document.getElementById("live-status-time"),

    // Stats
    statPlates: document.getElementById("stat-val-plates"),
    statToday: document.getElementById("stat-val-today"),
    statGranted: document.getElementById("stat-val-granted"),
    statDenied: document.getElementById("stat-val-denied"),

    // Dashboard recent table
    recentCount: document.getElementById("recent-count"),
    recentTableBody: document.getElementById("recent-table-body"),

    // Plates section
    addPlateForm: document.getElementById("add-plate-form"),
    inputLeft: document.getElementById("input-left"),
    inputLetter: document.getElementById("input-letter"),
    inputRight: document.getElementById("input-right"),
    inputOwner: document.getElementById("input-owner"),
    formMsg: document.getElementById("form-msg"),
    platesCount: document.getElementById("plates-count"),
    platesTableBody: document.getElementById("plates-table-body"),

    // Plates export
    btnExportPlates: document.getElementById("btn-export-plates"),

    // Logs section
    logsTableBody: document.getElementById("logs-table-body"),
    btnRefreshLogs: document.getElementById("btn-refresh-logs"),
    btnExportLogs: document.getElementById("btn-export-logs"),

    // Server status
    serverIndicator: document.getElementById("server-status-indicator"),

    // Clock
    liveClock: document.getElementById("live-clock"),

    // Parking & Gate Controls
    statParking: document.getElementById("stat-val-parking"),
    controlParking: document.getElementById("control-val-parking"),
    btnResetParking: document.getElementById("btn-reset-parking"),
    btnManualOpen: document.getElementById("btn-manual-open"),
};

// ==============================================================================
// NAVIGATION
// ==============================================================================
const sectionTitles = {
    dashboard: "Dashboard",
    plates: "Plate Management",
    logs: "Entry Logs",
    analytics: "Analytics",
};

function switchSection(sectionName) {
    // Update nav buttons
    elements.navButtons.forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.section === sectionName);
    });

    // Update sections
    elements.sections.forEach((sec) => {
        sec.classList.toggle("active", sec.id === `section-${sectionName}`);
    });

    // Update title
    elements.pageTitle.textContent = sectionTitles[sectionName] || "Dashboard";

    // Close sidebar on mobile
    elements.sidebar.classList.remove("open");

    // Load data for the section
    if (sectionName === "plates") loadPlates();
    if (sectionName === "logs") loadLogs();
    if (sectionName === "analytics") loadAnalytics();
}

elements.navButtons.forEach((btn) => {
    btn.addEventListener("click", () => switchSection(btn.dataset.section));
});

elements.menuToggle.addEventListener("click", () => {
    elements.sidebar.classList.toggle("open");
});

// ==============================================================================
// API HELPERS
// ==============================================================================
async function apiFetch(endpoint, options = {}) {
    try {
        const res = await fetch(`${API_BASE}${endpoint}`, {
            headers: { "Content-Type": "application/json" },
            ...options,
        });
        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            throw new Error(errData.error || `HTTP ${res.status}`);
        }
        return await res.json();
    } catch (err) {
        if (err.message === "Failed to fetch") {
            updateServerStatus(false);
            throw err;
        }
        throw err;
    }
}

function updateServerStatus(online) {
    const dot = elements.serverIndicator.querySelector(".status-dot");
    const label = elements.serverIndicator.querySelector(".status-label");
    dot.classList.toggle("online", online);
    dot.classList.toggle("offline", !online);
    label.textContent = online ? "Server Online" : "Server Offline";
}

// ==============================================================================
// LIVE STATUS POLLING
// ==============================================================================
let lastStatus = "";

async function pollStatus() {
    try {
        const data = await apiFetch("/status");
        updateServerStatus(true);

        // Update banner
        const status = data.status || "WAITING...";
        elements.statusText.textContent = status;
        elements.statusPlate.textContent = data.last_plate || "—";
        elements.statusTime.textContent = data.last_update || "—";

        // Set card class for color
        elements.statusCard.classList.remove("granted", "denied");
        if (status === "GRANTED") elements.statusCard.classList.add("granted");
        else if (status === "DENIED") elements.statusCard.classList.add("denied");

    } catch {
        /* server offline — already handled */
    }
}

async function pollStats() {
    try {
        const data = await apiFetch("/stats");

        animateValue(elements.statPlates, data.total_plates);
        animateValue(elements.statToday, data.today_entries);
        animateValue(elements.statGranted, data.granted);
        animateValue(elements.statDenied, data.denied);
    } catch {
        /* ignore */
    }
}

async function pollParking() {
    try {
        const data = await apiFetch("/parking");
        animateValue(elements.statParking, data.cars_in_parking);
        animateValue(elements.controlParking, data.cars_in_parking);
    } catch {
        /* ignore */
    }
}

async function pollRecentLogs() {
    try {
        const logs = await apiFetch("/logs?limit=10");
        elements.recentCount.textContent = logs.length;

        if (logs.length === 0) {
            elements.recentTableBody.innerHTML =
                '<tr><td colspan="4" class="empty-state">No entries yet</td></tr>';
            return;
        }

        elements.recentTableBody.innerHTML = logs
            .map(
                (log) => `
            <tr>
                <td>${formatTime(log.timestamp)}</td>
                <td>${log.left_numbers} | ${log.arabic_letter} | ${log.right_numbers}</td>
                <td>${(log.confidence * 100).toFixed(0)}%</td>
                <td><span class="status-badge ${log.status.toLowerCase()}">${log.status === "GRANTED" ? "✅" : "🚫"} ${log.status}</span></td>
            </tr>`
            )
            .join("");
    } catch {
        /* ignore */
    }
}

// ==============================================================================
// PLATES MANAGEMENT
// ==============================================================================
async function loadPlates() {
    try {
        const plates = await apiFetch("/plates");
        elements.platesCount.textContent = plates.length;

        if (plates.length === 0) {
            elements.platesTableBody.innerHTML =
                '<tr><td colspan="7" class="empty-state">No authorized plates</td></tr>';
            return;
        }

        elements.platesTableBody.innerHTML = plates
            .map(
                (p) => `
            <tr>
                <td>${p.id}</td>
                <td>${p.left_numbers}</td>
                <td>${p.arabic_letter}</td>
                <td>${p.right_numbers}</td>
                <td>${p.owner_name || "—"}</td>
                <td>${formatTime(p.created_at)}</td>
                <td><button class="btn btn-danger" onclick="deletePlate(${p.id})">✕ Remove</button></td>
            </tr>`
            )
            .join("");
    } catch {
        elements.platesTableBody.innerHTML =
            '<tr><td colspan="7" class="empty-state">Failed to load — is the server running?</td></tr>';
    }
}

async function deletePlate(id) {
    if (!confirm("Are you sure you want to remove this authorized plate?")) return;

    try {
        await apiFetch(`/plates/${id}`, { method: "DELETE" });
        showFormMsg("Plate removed successfully", "success");
        loadPlates();
        pollStats();
    } catch (err) {
        showFormMsg(err.message, "error");
    }
}

// Make deletePlate available globally (called from inline onclick)
window.deletePlate = deletePlate;

elements.addPlateForm.addEventListener("submit", async (e) => {
    e.preventDefault();

    const payload = {
        left: elements.inputLeft.value.trim(),
        letter: elements.inputLetter.value,
        right: elements.inputRight.value.trim(),
        owner: elements.inputOwner.value.trim(),
    };

    if (!payload.left || !payload.letter || !payload.right) {
        showFormMsg("Please fill in all required fields", "error");
        return;
    }

    try {
        await apiFetch("/plates", {
            method: "POST",
            body: JSON.stringify(payload),
        });
        showFormMsg("✅ Plate added successfully!", "success");
        elements.addPlateForm.reset();
        loadPlates();
        pollStats();
    } catch (err) {
        showFormMsg(err.message, "error");
    }
});

// ==============================================================================
// LOGS
// ==============================================================================
async function loadLogs() {
    try {
        const logs = await apiFetch("/logs?limit=100");

        if (logs.length === 0) {
            elements.logsTableBody.innerHTML =
                '<tr><td colspan="5" class="empty-state">No entries yet</td></tr>';
            return;
        }

        elements.logsTableBody.innerHTML = logs
            .map(
                (log) => `
            <tr>
                <td>${log.id}</td>
                <td>${formatTime(log.timestamp)}</td>
                <td>${log.left_numbers} | ${log.arabic_letter} | ${log.right_numbers}</td>
                <td>${(log.confidence * 100).toFixed(0)}%</td>
                <td><span class="status-badge ${log.status.toLowerCase()}">${log.status === "GRANTED" ? "✅" : "🚫"} ${log.status}</span></td>
            </tr>`
            )
            .join("");
    } catch {
        elements.logsTableBody.innerHTML =
            '<tr><td colspan="5" class="empty-state">Failed to load — is the server running?</td></tr>';
    }
}

elements.btnRefreshLogs.addEventListener("click", loadLogs);

// Export listeners
elements.btnExportPlates.addEventListener("click", () => {
    window.location.href = `${API_BASE}/exports/plates`;
});

elements.btnExportLogs.addEventListener("click", () => {
    window.location.href = `${API_BASE}/exports/logs`;
});

// Parking & Gate Control listeners
elements.btnResetParking.addEventListener("click", async () => {
    if (confirm("Are you sure you want to reset the parking counter to 0?")) {
        try {
            await apiFetch("/parking/reset", { method: "POST" });
            pollParking();
        } catch (err) {
            console.error("Failed to reset parking:", err);
        }
    }
});

elements.btnManualOpen.addEventListener("click", async () => {
    try {
        elements.btnManualOpen.disabled = true;
        const originalText = elements.btnManualOpen.innerHTML;
        elements.btnManualOpen.innerHTML = "⏳ Opening...";
        
        await apiFetch("/gate/open", { method: "POST" });
        
        setTimeout(() => {
            elements.btnManualOpen.disabled = false;
            elements.btnManualOpen.innerHTML = originalText;
        }, 3000); // disable button for 3s while gate operates
    } catch (err) {
        console.error("Failed to trigger gate manual open:", err);
        elements.btnManualOpen.disabled = false;
    }
});

// ==============================================================================
// UTILITY FUNCTIONS
// ==============================================================================
function formatTime(timestamp) {
    if (!timestamp) return "—";
    const d = new Date(timestamp);
    if (isNaN(d.getTime())) return timestamp;
    return d.toLocaleString("en-GB", {
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
    });
}

function showFormMsg(msg, type) {
    elements.formMsg.textContent = msg;
    elements.formMsg.className = `form-msg ${type}`;
    setTimeout(() => {
        elements.formMsg.textContent = "";
        elements.formMsg.className = "form-msg";
    }, 4000);
}

function animateValue(el, newVal) {
    const current = parseInt(el.textContent) || 0;
    if (current === newVal) return;
    el.textContent = newVal;
    el.style.transform = "scale(1.15)";
    el.style.transition = "transform 0.2s ease";
    setTimeout(() => {
        el.style.transform = "scale(1)";
    }, 200);
}

// Live clock
function updateClock() {
    const now = new Date();
    elements.liveClock.textContent = now.toLocaleTimeString("en-GB", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
    });
}

// ==============================================================================
// INIT & POLLING LOOP
// ==============================================================================

// Chart.js instances (kept globally so we can destroy/rebuild them)
let chartRatio = null;
let chartHourly = null;
let chartDaily = null;

// Chart.js global defaults for dark theme
function configureChartDefaults() {
    if (typeof Chart === "undefined") return;
    Chart.defaults.color = "#94a3b8";
    Chart.defaults.borderColor = "rgba(255,255,255,0.06)";
    Chart.defaults.font.family = "'Inter', sans-serif";
}

async function loadAnalytics() {
    try {
        const data = await apiFetch("/analytics");
        configureChartDefaults();
        renderRatioChart(data.ratio);
        renderHourlyChart(data.hourly);
        renderDailyChart(data.daily_trend);
        renderTopPlates(data.top_plates);
    } catch {
        /* server offline */
    }
}

function renderRatioChart(ratio) {
    const ctx = document.getElementById("chart-ratio");
    if (!ctx) return;
    if (chartRatio) chartRatio.destroy();

    const total = ratio.granted + ratio.denied;
    chartRatio = new Chart(ctx, {
        type: "doughnut",
        data: {
            labels: ["Granted", "Denied"],
            datasets: [{
                data: [ratio.granted, ratio.denied],
                backgroundColor: ["#34d399", "#f87171"],
                borderColor: ["rgba(52,211,153,0.3)", "rgba(248,113,113,0.3)"],
                borderWidth: 2,
                hoverOffset: 8,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "68%",
            plugins: {
                legend: { position: "bottom", labels: { padding: 16, usePointStyle: true, pointStyleWidth: 10 } },
                tooltip: {
                    callbacks: {
                        label: (ctx) => {
                            const pct = total > 0 ? ((ctx.raw / total) * 100).toFixed(1) : 0;
                            return ` ${ctx.label}: ${ctx.raw} (${pct}%)`;
                        }
                    }
                }
            },
        },
    });
}

function renderHourlyChart(hourly) {
    const ctx = document.getElementById("chart-hourly");
    if (!ctx) return;
    if (chartHourly) chartHourly.destroy();

    const labels = Array.from({ length: 24 }, (_, i) => `${String(i).padStart(2, "0")}:00`);

    chartHourly = new Chart(ctx, {
        type: "bar",
        data: {
            labels: labels,
            datasets: [{
                label: "Entries",
                data: hourly,
                backgroundColor: "rgba(129,140,248,0.5)",
                borderColor: "#818cf8",
                borderWidth: 1,
                borderRadius: 4,
                maxBarThickness: 24,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
            },
            scales: {
                x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 12 } },
                y: { beginAtZero: true, ticks: { stepSize: 1 } },
            },
        },
    });
}

function renderDailyChart(dailyTrend) {
    const ctx = document.getElementById("chart-daily");
    if (!ctx) return;
    if (chartDaily) chartDaily.destroy();

    const labels = dailyTrend.map((d) => {
        const dt = new Date(d.day);
        return dt.toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
    });
    const values = dailyTrend.map((d) => d.count);

    chartDaily = new Chart(ctx, {
        type: "line",
        data: {
            labels: labels,
            datasets: [{
                label: "Entries",
                data: values,
                borderColor: "#818cf8",
                backgroundColor: "rgba(129,140,248,0.1)",
                borderWidth: 2.5,
                pointBackgroundColor: "#818cf8",
                pointBorderColor: "#1e293b",
                pointBorderWidth: 2,
                pointRadius: 5,
                pointHoverRadius: 7,
                fill: true,
                tension: 0.35,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
            },
            scales: {
                x: { grid: { display: false } },
                y: { beginAtZero: true, ticks: { stepSize: 1 } },
            },
        },
    });
}

function renderTopPlates(topPlates) {
    const tbody = document.getElementById("top-plates-body");
    if (!tbody) return;

    if (topPlates.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" class="empty-state">No data yet</td></tr>';
        return;
    }

    tbody.innerHTML = topPlates
        .map(
            (p, i) => `
        <tr>
            <td><span class="rank-cell">${i + 1}</span></td>
            <td>${p.left_numbers} | ${p.arabic_letter} | ${p.right_numbers}</td>
            <td>${p.total_count}</td>
            <td><span class="status-badge granted">${p.granted_count}</span></td>
            <td><span class="status-badge denied">${p.denied_count}</span></td>
            <td>${formatTime(p.last_seen)}</td>
        </tr>`
        )
        .join("");
}

function init() {
    updateClock();
    setInterval(updateClock, 1000);

    // Initial data load
    pollStatus();
    pollStats();
    pollParking();
    pollRecentLogs();

    // Continuous polling
    setInterval(() => {
        pollStatus();
        pollStats();
        pollParking();
        pollRecentLogs();
    }, POLL_INTERVAL);
}

init();
