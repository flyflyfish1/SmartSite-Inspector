document.addEventListener("DOMContentLoaded", () => {
    const state = {
        token: "",
        alerts: [],
        devices: [],
        deviceRuntimes: [],
        rules: [],
        incidents: [],
        auditLogs: [],
        stats: null,
        overview: null,
        charts: {},
        polygonPoints: [],
        selectedPreviewDeviceId: null,
    };

    const TYPE_MAP = {
        no_helmet: "未佩戴安全帽",
        no_vest: "未穿工服",
        fire: "明火告警",
        smoke: "烟雾告警",
        unknown: "其他告警",
    };

    const STATUS_CLASS = {
        ok: "status-ok",
        online: "status-ok",
        configured: "status-ok",
        standby: "status-warn",
        maintenance: "status-warn",
        unconfigured: "status-warn",
        missing: "status-danger",
        offline: "status-danger",
        down: "status-danger",
    };

    const loginOverlay = document.getElementById("login-overlay");
    const appShell = document.getElementById("app-shell");

    const apiCall = async (url, options = {}) => {
        options.headers = options.headers || {};
        if (!(options.body instanceof FormData)) {
            options.headers["Content-Type"] = options.headers["Content-Type"] || "application/json";
        }
        options.headers.Authorization = `Bearer ${state.token}`;
        const response = await fetch(url, options);
        if (!response.ok) {
            const body = await response.text();
            throw new Error(body || `HTTP ${response.status}`);
        }
        return response.json();
    };

    function showError(elId, text, timeout = 3000) {
        const el = document.getElementById(elId);
        if (!el) return;
        el.textContent = text;
        if (timeout) {
            setTimeout(() => {
                el.textContent = "";
            }, timeout);
        }
    }

    function labelType(type) {
        return TYPE_MAP[type] || type || "未知";
    }

    function severityTag(severity) {
        const value = severity || "medium";
        const cls = value === "critical" ? "status-danger" : value === "high" ? "status-warn" : "status-ok";
        return `<span class="status-pill ${cls}">${value}</span>`;
    }

    function textStatus(value) {
        const cls = STATUS_CLASS[value] || "status-warn";
        return `<span class="status-pill ${cls}">${value}</span>`;
    }

    function switchPage(targetId) {
        document.querySelectorAll(".page").forEach((page) => page.classList.remove("active"));
        document.querySelectorAll(".nav-item").forEach((item) => item.classList.remove("active"));
        document.getElementById(targetId)?.classList.add("active");
        document.querySelector(`.nav-item[data-target="${targetId}"]`)?.classList.add("active");
        if (targetId === "page-overview") {
            renderOverview();
        }
        if (targetId === "page-settings") {
            loadSettings();
            loadModels();
            loadAuditLogs();
        }
    }

    async function login() {
        const username = document.getElementById("login-user").value.trim();
        const password = document.getElementById("login-pass").value.trim();
        try {
            const response = await fetch("/api/login", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ username, password }),
            });
            const data = await response.json();
            if (data.status !== "success") {
                showError("login-error", data.message || "登录失败", 2500);
                return;
            }
            state.token = data.token;
            loginOverlay.classList.remove("active");
            appShell.classList.remove("hidden");
            await bootstrap();
        } catch (error) {
            showError("login-error", "网络异常，无法登录", 2500);
            console.error(error);
        }
    }

    async function bootstrap() {
        bindEvents();
        setupCanvas();
        await Promise.all([
            loadOverviewData(),
            loadAlerts(),
            loadDevices(),
            loadRules(),
            loadIncidents(),
            loadAuditLogs(),
            loadModels(),
            loadSettings(),
        ]);
        switchPage("page-overview");
        setInterval(loadAlerts, 4000);
        setInterval(loadOverviewData, 12000);
    }

    function bindEvents() {
        document.getElementById("btn-logout").addEventListener("click", () => window.location.reload());
        document.querySelectorAll(".nav-item").forEach((item) => {
            item.addEventListener("click", () => switchPage(item.dataset.target));
        });
        document.getElementById("btn-refresh-overview").addEventListener("click", loadOverviewData);
        document.getElementById("btn-add-device").addEventListener("click", createDevice);
        document.getElementById("btn-add-rule").addEventListener("click", createRule);
        document.getElementById("btn-select-file").addEventListener("click", () => {
            document.getElementById("file-input").click();
        });
        document.getElementById("file-input").addEventListener("change", (event) => {
            if (event.target.files?.[0]) {
                uploadFile(event.target.files[0]);
            }
        });
        document.getElementById("upload-zone").addEventListener("dragover", (event) => {
            event.preventDefault();
            event.currentTarget.classList.add("drag-over");
        });
        document.getElementById("upload-zone").addEventListener("dragleave", (event) => {
            event.currentTarget.classList.remove("drag-over");
        });
        document.getElementById("upload-zone").addEventListener("drop", (event) => {
            event.preventDefault();
            event.currentTarget.classList.remove("drag-over");
            const file = event.dataTransfer?.files?.[0];
            if (file) {
                uploadFile(file);
            }
        });
        document.getElementById("btn-ai-ask").addEventListener("click", runAIQuery);
        document.getElementById("btn-ai-report").addEventListener("click", runAIReport);
        document.getElementById("btn-ai-report-wecom").addEventListener("click", sendAIReportToWeCom);
        document.querySelectorAll(".chip").forEach((chip) => {
            chip.addEventListener("click", () => {
                document.getElementById("ai-input").value = chip.dataset.q;
            });
        });
        document.getElementById("btn-switch-model").addEventListener("click", switchModel);
        document.getElementById("setting-conf").addEventListener("input", (event) => {
            document.getElementById("setting-conf-val").textContent = event.target.value;
        });
        document.getElementById("btn-wecom-test").addEventListener("click", sendWeComTest);
        document.getElementById("btn-save-settings").addEventListener("click", saveSettings);
        document.getElementById("btn-clear").addEventListener("click", async () => {
            state.polygonPoints = [];
            drawPolygon();
            await savePolygon([]);
        });
        document.getElementById("btn-save").addEventListener("click", async () => {
            await savePolygon(state.polygonPoints);
        });
    }

    async function loadOverviewData() {
        try {
            const [overviewRes, statsRes] = await Promise.all([
                apiCall("/api/platform/overview"),
                apiCall("/api/stats"),
            ]);
            state.overview = overviewRes.data;
            state.stats = statsRes.data;
            renderOverview();
        } catch (error) {
            console.error("loadOverviewData failed", error);
        }
    }

    async function loadAlerts() {
        try {
            const data = await apiCall("/api/alerts?limit=100");
            state.alerts = data.data || [];
            renderLiveAlerts();
            renderHistory();
        } catch (error) {
            console.error("loadAlerts failed", error);
        }
    }

    async function loadDevices() {
        try {
            const data = await apiCall("/api/platform/devices/runtime");
            state.devices = data.data || [];
            state.deviceRuntimes = data.data || [];
            if (!state.selectedPreviewDeviceId && state.devices.length) {
                const running = state.devices.find((item) => item.runtime_status === "running");
                state.selectedPreviewDeviceId = (running || state.devices[0]).id;
            }
            renderDeviceRuntimePanel();
            syncLegacyMonitorFeed();
        } catch (error) {
            console.error("loadDevices failed", error);
        }
    }

    async function loadRules() {
        try {
            const data = await apiCall("/api/platform/rules");
            state.rules = data.data || [];
            renderRules();
        } catch (error) {
            console.error("loadRules failed", error);
        }
    }

    async function loadIncidents() {
        try {
            const data = await apiCall("/api/platform/incidents?limit=100");
            state.incidents = data.data || [];
            renderIncidents();
        } catch (error) {
            console.error("loadIncidents failed", error);
        }
    }

    async function loadAuditLogs() {
        try {
            const data = await apiCall("/api/platform/audit-logs?limit=50");
            state.auditLogs = data.data || [];
            renderAuditLogs();
        } catch (error) {
            console.error("loadAuditLogs failed", error);
        }
    }

    function buildKpiCards() {
        const summary = state.overview?.summary || {};
        const cards = [
            ["在线设备", `${summary.device_online || 0} / ${summary.device_total || 0}`, "设备接入与状态管理"],
            ["启用规则", `${summary.rule_enabled || 0} / ${summary.rule_total || 0}`, "规则引擎配置规模"],
            ["处理中事件", `${summary.incident_open || 0}`, "事件工单闭环跟踪"],
            ["24h 审计量", `${summary.audit_events_24h || 0}`, "系统变更与操作留痕"],
        ];
        document.getElementById("overview-kpis").innerHTML = cards.map(([label, value, note]) => `
            <div class="kpi-card">
                <div class="kpi-label">${label}</div>
                <div class="kpi-value">${value}</div>
                <div class="kpi-note">${note}</div>
            </div>
        `).join("");
    }

    function ensureChart(domId) {
        const dom = document.getElementById(domId);
        if (!dom) return null;
        if (!state.charts[domId]) {
            state.charts[domId] = echarts.init(dom);
            window.addEventListener("resize", () => state.charts[domId]?.resize());
        }
        return state.charts[domId];
    }

    function renderOverview() {
        buildKpiCards();

        const health = state.overview?.health || {};
        document.getElementById("health-grid").innerHTML = Object.entries(health).map(([key, value]) => `
            <div class="health-item">
                <div class="health-key">${key}</div>
                <div class="health-value">${textStatus(String(value))}</div>
            </div>
        `).join("");

        document.getElementById("risk-zone-list").innerHTML = (state.overview?.risk_by_zone || []).map((item) => `
            <div class="metric-item">
                <div>
                    <div class="feed-title">${item.zone_name || "未命名区域"}</div>
                    <div class="feed-meta">${item.device_count} 台设备</div>
                </div>
                <div class="metric-value">${item.risk_score}</div>
            </div>
        `).join("") || `<div class="metric-item"><div>暂无数据</div></div>`;

        document.getElementById("top-device-list").innerHTML = (state.overview?.top_devices || []).map((item) => `
            <div class="metric-item">
                <div>
                    <div class="feed-title">${item.device_code}</div>
                    <div class="feed-meta">${item.name} · ${item.zone_name}</div>
                </div>
                <div class="metric-value">${item.risk_score}</div>
            </div>
        `).join("") || `<div class="metric-item"><div>暂无数据</div></div>`;

        document.getElementById("incident-status-list").innerHTML = (state.overview?.incident_status || []).map((item) => `
            <div class="metric-item">
                <div class="feed-title">${item.status}</div>
                <div class="metric-value">${item.total}</div>
            </div>
        `).join("") || `<div class="metric-item"><div>暂无数据</div></div>`;

        const trendChart = ensureChart("chart-trend");
        const typeChart = ensureChart("chart-types");
        const daily = state.stats?.daily || [];
        const byType = state.stats?.by_type || {};

        trendChart?.setOption({
            backgroundColor: "transparent",
            textStyle: { fontFamily: "IBM Plex Mono" },
            tooltip: { trigger: "axis" },
            xAxis: {
                type: "category",
                data: daily.map((item) => item.date),
                axisLine: { lineStyle: { color: "#8b7f72" } },
                axisLabel: { color: "#5e6a70" },
            },
            yAxis: {
                type: "value",
                axisLine: { show: false },
                splitLine: { lineStyle: { color: "rgba(16,24,32,0.08)" } },
                axisLabel: { color: "#5e6a70" },
            },
            series: [{
                type: "line",
                smooth: true,
                data: daily.map((item) => item.count),
                lineStyle: { color: "#bf5b2c", width: 3 },
                itemStyle: { color: "#bf5b2c" },
                areaStyle: { color: "rgba(191,91,44,0.12)" },
            }],
        });

        typeChart?.setOption({
            tooltip: { trigger: "item" },
            textStyle: { fontFamily: "IBM Plex Mono" },
            series: [{
                type: "pie",
                radius: ["44%", "74%"],
                data: Object.entries(byType).map(([key, value]) => ({ name: labelType(key), value })),
                label: { color: "#101820" },
                color: ["#bf5b2c", "#1f7a63", "#d27a1d", "#b23b2a", "#8f8c88"],
            }],
        });
    }

    function renderLiveAlerts() {
        const items = state.alerts.slice(0, 12);
        document.getElementById("live-alerts").innerHTML = items.map((item) => `
            <div class="feed-item">
                <div>
                    <div class="feed-title">${labelType(item.violation_type)}</div>
                    <div class="feed-meta">${item.description || ""}</div>
                </div>
                <div class="cell-code">${(item.timestamp || "").slice(11, 19)}</div>
            </div>
        `).join("") || `<div class="feed-item"><div>暂无实时告警</div></div>`;
    }

    function renderDevices() {
        const rows = state.devices.map((device) => `
            <tr>
                <td class="cell-code">${device.device_code}</td>
                <td>${device.name}<div class="feed-meta">${device.location || "-"}</div></td>
                <td>${device.zone_name || "-"}</td>
                <td>${textStatus(device.status)}</td>
                <td>${device.risk_score}</td>
                <td>${device.last_heartbeat || "-"}</td>
                <td>
                    <select class="mini-select" data-device-status="${device.id}">
                        <option value="online" ${device.status === "online" ? "selected" : ""}>online</option>
                        <option value="maintenance" ${device.status === "maintenance" ? "selected" : ""}>maintenance</option>
                        <option value="offline" ${device.status === "offline" ? "selected" : ""}>offline</option>
                    </select>
                </td>
                <td><button class="btn btn-secondary" data-device-save="${device.id}">保存</button></td>
            </tr>
        `).join("");

        document.getElementById("devices-table").innerHTML = `
            <table>
                <thead>
                    <tr>
                        <th>设备编号</th>
                        <th>设备信息</th>
                        <th>所属区域</th>
                        <th>状态</th>
                        <th>风险分</th>
                        <th>最近心跳</th>
                        <th>快速调整</th>
                        <th>操作</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
        `;

        document.querySelectorAll("[data-device-save]").forEach((button) => {
            button.addEventListener("click", async () => {
                const id = button.dataset.deviceSave;
                const status = document.querySelector(`[data-device-status="${id}"]`).value;
                await apiCall(`/api/platform/devices/${id}`, {
                    method: "PATCH",
                    body: JSON.stringify({ status }),
                });
                await Promise.all([loadDevices(), loadOverviewData(), loadAuditLogs()]);
            });
        });
    }

    function renderDeviceRuntimePanel() {
        const runtimeSummary = [
            {
                title: "运行中的设备",
                value: state.devices.filter((item) => item.runtime_status === "running").length,
                meta: "当前已启动的检测实例",
            },
            {
                title: "可用画面",
                value: state.devices.filter((item) => item.capture_open).length,
                meta: "视频源成功打开",
            },
            {
                title: "设备总数",
                value: state.devices.length,
                meta: "设备台账中的摄像头数量",
            },
        ];
        document.getElementById("device-runtime-summary").innerHTML = runtimeSummary.map((item) => `
            <div class="metric-item defense-metric-item">
                <div>
                    <div class="feed-title">${item.title}</div>
                    <div class="feed-meta">${item.meta}</div>
                </div>
                <div class="metric-value defense-metric-value">${item.value}</div>
            </div>
        `).join("");

        const rows = state.devices.map((device) => `
            <tr>
                <td class="cell-code">${device.device_code}</td>
                <td>${device.name}<div class="feed-meta">${device.location || "-"}</div></td>
                <td>${device.zone_name || "-"}</td>
                <td>${textStatus(device.status)}</td>
                <td>${textStatus(device.runtime_status || "stopped")}<div class="feed-meta">${device.capture_open ? "capture open" : "capture closed"}</div></td>
                <td>${device.risk_score}</td>
                <td>${device.last_heartbeat || "-"}</td>
                <td>
                    <select class="mini-select" data-device-status="${device.id}">
                        <option value="online" ${device.status === "online" ? "selected" : ""}>online</option>
                        <option value="maintenance" ${device.status === "maintenance" ? "selected" : ""}>maintenance</option>
                        <option value="offline" ${device.status === "offline" ? "selected" : ""}>offline</option>
                    </select>
                </td>
                <td>
                    <div class="runtime-actions">
                        <button class="btn btn-secondary" data-device-save="${device.id}">保存</button>
                        <button class="btn btn-secondary" data-device-start="${device.id}">启动</button>
                        <button class="btn btn-secondary" data-device-stop="${device.id}">停止</button>
                        <button class="btn btn-secondary" data-device-preview="${device.id}">预览</button>
                    </div>
                </td>
            </tr>
        `).join("");

        document.getElementById("devices-table").innerHTML = `
            <table>
                <thead>
                    <tr>
                        <th>设备编号</th>
                        <th>设备信息</th>
                        <th>所属区域</th>
                        <th>台账状态</th>
                        <th>运行状态</th>
                        <th>风险分</th>
                        <th>最近心跳</th>
                        <th>快速调整</th>
                        <th>操作</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
        `;

        document.querySelectorAll("[data-device-save]").forEach((button) => {
            button.addEventListener("click", async () => {
                const id = button.dataset.deviceSave;
                const status = document.querySelector(`[data-device-status="${id}"]`).value;
                await apiCall(`/api/platform/devices/${id}`, {
                    method: "PATCH",
                    body: JSON.stringify({ status }),
                });
                await Promise.all([loadDevices(), loadOverviewData(), loadAuditLogs()]);
            });
        });

        document.querySelectorAll("[data-device-start]").forEach((button) => {
            button.addEventListener("click", async () => {
                const id = button.dataset.deviceStart;
                await apiCall(`/api/platform/devices/${id}/start`, {
                    method: "POST",
                    body: JSON.stringify({ restart: true }),
                });
                await Promise.all([loadDevices(), loadAuditLogs()]);
            });
        });

        document.querySelectorAll("[data-device-stop]").forEach((button) => {
            button.addEventListener("click", async () => {
                const id = button.dataset.deviceStop;
                await apiCall(`/api/platform/devices/${id}/stop`, {
                    method: "POST",
                });
                if (String(state.selectedPreviewDeviceId) === String(id)) {
                    document.getElementById("device-preview-feed").src = "";
                    document.getElementById("device-preview-meta").textContent = "当前预览已停止，请重新选择运行中的设备";
                }
                await Promise.all([loadDevices(), loadAuditLogs()]);
            });
        });

        document.querySelectorAll("[data-device-preview]").forEach((button) => {
            button.addEventListener("click", () => {
                setDevicePreview(button.dataset.devicePreview);
            });
        });

        if (state.selectedPreviewDeviceId) {
            setDevicePreview(state.selectedPreviewDeviceId, false);
        }
    }

    function setDevicePreview(deviceId, forceReload = true) {
        const device = state.devices.find((item) => String(item.id) === String(deviceId));
        if (!device) return;
        state.selectedPreviewDeviceId = deviceId;
        const isRunning = device.runtime_status === "running" && device.capture_open;
        document.getElementById("device-preview-meta").textContent = isRunning
            ? `${device.device_code} | ${device.name} | ${device.runtime_status || "stopped"} | ${device.capture_open ? "capture open" : "capture closed"}`
            : `${device.device_code} | ${device.name} | 未启动真实视频流，请先点击“启动”`;
        const feed = document.getElementById("device-preview-feed");
        if (!isRunning) {
            feed.src = "";
            return;
        }
        if (forceReload || !feed.src) {
            feed.src = `/api/platform/devices/${deviceId}/stream?t=${Date.now()}`;
        }
    }

    function syncLegacyMonitorFeed() {
        const running = state.devices.find((item) => item.runtime_status === "running" && item.capture_open);
        const feed = document.getElementById("video-feed");
        if (!feed) return;
        if (!running) {
            feed.removeAttribute("src");
            return;
        }
        feed.src = `/video_feed?t=${Date.now()}`;
    }

    function renderRules() {
        const rows = state.rules.map((rule) => `
            <tr>
                <td class="cell-code">${rule.rule_code}</td>
                <td>${rule.name}<div class="feed-meta">${rule.condition_summary}</div></td>
                <td>${rule.category}</td>
                <td>${severityTag(rule.severity)}</td>
                <td>${rule.camera_scope}</td>
                <td>${rule.zone_name || "-"}</td>
                <td>${rule.priority}</td>
                <td>${rule.hit_count}</td>
                <td>
                    <select class="mini-select" data-rule-enabled="${rule.id}">
                        <option value="true" ${rule.enabled ? "selected" : ""}>enabled</option>
                        <option value="false" ${!rule.enabled ? "selected" : ""}>disabled</option>
                    </select>
                </td>
                <td><button class="btn btn-secondary" data-rule-save="${rule.id}">保存</button></td>
            </tr>
        `).join("");

        document.getElementById("rules-table").innerHTML = `
            <table>
                <thead>
                    <tr>
                        <th>规则编号</th>
                        <th>规则描述</th>
                        <th>类别</th>
                        <th>等级</th>
                        <th>摄像头范围</th>
                        <th>区域</th>
                        <th>优先级</th>
                        <th>命中次数</th>
                        <th>启停</th>
                        <th>操作</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
        `;

        document.querySelectorAll("[data-rule-save]").forEach((button) => {
            button.addEventListener("click", async () => {
                const id = button.dataset.ruleSave;
                const enabled = document.querySelector(`[data-rule-enabled="${id}"]`).value === "true";
                await apiCall(`/api/platform/rules/${id}`, {
                    method: "PATCH",
                    body: JSON.stringify({ enabled }),
                });
                await Promise.all([loadRules(), loadOverviewData(), loadAuditLogs()]);
            });
        });
    }

    function renderIncidents() {
        const rows = state.incidents.map((incident) => {
            const imageUrl = incident.image_path ? `/${String(incident.image_path).replace(/\\/g, "/")}` : "";
            return `
                <tr>
                    <td class="cell-code">${incident.incident_code}</td>
                    <td>${incident.title}<div class="feed-meta">${incident.description || ""}</div></td>
                    <td>${labelType(incident.violation_type)}</td>
                    <td>${severityTag(incident.severity)}</td>
                    <td>${incident.source_device_code}</td>
                    <td>${incident.zone_name || "-"}</td>
                    <td>
                        <select class="mini-select" data-incident-status="${incident.id}">
                            <option value="new" ${incident.status === "new" ? "selected" : ""}>new</option>
                            <option value="acknowledged" ${incident.status === "acknowledged" ? "selected" : ""}>acknowledged</option>
                            <option value="resolved" ${incident.status === "resolved" ? "selected" : ""}>resolved</option>
                            <option value="closed" ${incident.status === "closed" ? "selected" : ""}>closed</option>
                        </select>
                    </td>
                    <td><input class="mini-input" data-incident-owner="${incident.id}" value="${incident.owner_name || ""}" placeholder="处理人"></td>
                    <td><input class="mini-input" data-incident-note="${incident.id}" value="${incident.action_notes || ""}" placeholder="处理意见"></td>
                    <td>
                        ${imageUrl ? `<a href="${imageUrl}" target="_blank"><img src="${imageUrl}" class="archive-thumb" alt="snapshot"></a>` : "-"}
                    </td>
                    <td><button class="btn btn-secondary" data-incident-save="${incident.id}">更新</button></td>
                </tr>
            `;
        }).join("");

        document.getElementById("incidents-table").innerHTML = `
            <table>
                <thead>
                    <tr>
                        <th>事件编号</th>
                        <th>标题</th>
                        <th>类型</th>
                        <th>等级</th>
                        <th>设备</th>
                        <th>区域</th>
                        <th>状态</th>
                        <th>处理人</th>
                        <th>处理意见</th>
                        <th>抓拍</th>
                        <th>操作</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
        `;

        document.querySelectorAll("[data-incident-save]").forEach((button) => {
            button.addEventListener("click", async () => {
                const id = button.dataset.incidentSave;
                const status = document.querySelector(`[data-incident-status="${id}"]`).value;
                const owner_name = document.querySelector(`[data-incident-owner="${id}"]`).value;
                const action_notes = document.querySelector(`[data-incident-note="${id}"]`).value;
                await apiCall(`/api/platform/incidents/${id}`, {
                    method: "PATCH",
                    body: JSON.stringify({ status, owner_name, action_notes }),
                });
                await Promise.all([loadIncidents(), loadOverviewData(), loadAuditLogs()]);
            });
        });
    }

    function renderHistory() {
        const rows = state.alerts.map((alert) => {
            const imageUrl = alert.image_path ? `/${String(alert.image_path).replace(/\\/g, "/")}` : "";
            return `
                <tr>
                    <td>${imageUrl ? `<a href="${imageUrl}" target="_blank"><img src="${imageUrl}" class="archive-thumb" alt="snapshot"></a>` : "-"}</td>
                    <td>${alert.timestamp || "-"}</td>
                    <td>${labelType(alert.violation_type)}</td>
                    <td>${alert.description || "-"}</td>
                    <td>${severityTag(alert.severity || "medium")}</td>
                </tr>
            `;
        }).join("");

        document.getElementById("history-table").innerHTML = `
            <table>
                <thead>
                    <tr>
                        <th>抓拍</th>
                        <th>时间</th>
                        <th>类型</th>
                        <th>描述</th>
                        <th>等级</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
        `;
    }

    function renderAuditLogs() {
        const rows = state.auditLogs.map((item) => `
            <tr>
                <td>${item.created_at || "-"}</td>
                <td>${item.action_type}</td>
                <td>${item.target_type}</td>
                <td class="cell-code">${item.target_id}</td>
                <td>${item.actor_name}</td>
                <td>${item.detail_text || ""}</td>
            </tr>
        `).join("");

        document.getElementById("audit-table").innerHTML = `
            <table>
                <thead>
                    <tr>
                        <th>时间</th>
                        <th>动作</th>
                        <th>对象类型</th>
                        <th>对象ID</th>
                        <th>操作者</th>
                        <th>详情</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
        `;
    }

    async function createDevice() {
        const payload = {
            device_code: document.getElementById("device-code").value.trim(),
            name: document.getElementById("device-name").value.trim(),
            source: document.getElementById("device-source").value.trim(),
            location: document.getElementById("device-location").value.trim(),
            zone_name: document.getElementById("device-zone").value.trim(),
            device_group: document.getElementById("device-group").value.trim() || "production",
            risk_score: Number(document.getElementById("device-risk").value || 20),
            notes: document.getElementById("device-notes").value.trim(),
        };
        if (!payload.device_code || !payload.name || !payload.source) {
            alert("请填写设备编号、设备名称和真实视频源地址");
            return;
        }
        await apiCall("/api/platform/devices", {
            method: "POST",
            body: JSON.stringify(payload),
        });
        document.querySelectorAll("#page-devices .text-input, #page-devices .text-area").forEach((el) => el.value = "");
        await Promise.all([loadDevices(), loadOverviewData(), loadAuditLogs()]);
    }

    async function createRule() {
        const payload = {
            rule_code: document.getElementById("rule-code").value.trim(),
            name: document.getElementById("rule-name").value.trim(),
            category: document.getElementById("rule-category").value.trim() || "ppe",
            severity: document.getElementById("rule-severity").value.trim() || "medium",
            camera_scope: document.getElementById("rule-scope").value.trim() || "all",
            zone_name: document.getElementById("rule-zone").value.trim(),
            dwell_seconds: Number(document.getElementById("rule-dwell").value || 0),
            priority: Number(document.getElementById("rule-priority").value || 50),
            condition_summary: document.getElementById("rule-summary").value.trim() || "Custom rule",
        };
        if (!payload.rule_code || !payload.name) return;
        await apiCall("/api/platform/rules", {
            method: "POST",
            body: JSON.stringify(payload),
        });
        document.querySelectorAll("#page-rules .text-input, #page-rules .text-area").forEach((el) => el.value = "");
        await Promise.all([loadRules(), loadOverviewData(), loadAuditLogs()]);
    }

    async function uploadFile(file) {
        const status = document.getElementById("detect-status");
        const output = document.getElementById("detect-output");
        status.textContent = `正在分析 ${file.name} ...`;
        output.classList.add("hidden");

        const formData = new FormData();
        formData.append("file", file);

        try {
            const data = await apiCall("/api/upload", {
                method: "POST",
                body: formData,
            });
            const info = document.getElementById("detect-info");
            const image = document.getElementById("result-image");
            const video = document.getElementById("result-video");
            const videoSrc = document.getElementById("result-video-src");
            const download = document.getElementById("btn-download");

            output.classList.remove("hidden");
            status.textContent = "分析完成";
            info.textContent = data.type === "image"
                ? `图片检测完成，共检测到 ${data.detections} 个目标。`
                : `视频检测完成，共处理 ${data.frames} 帧，累计 ${data.detections} 次目标识别。`;

            if (data.type === "image") {
                image.src = `${data.output_url}?t=${Date.now()}`;
                image.classList.remove("hidden");
                video.classList.add("hidden");
            } else {
                videoSrc.src = `${data.output_url}?t=${Date.now()}`;
                video.load();
                video.classList.remove("hidden");
                image.classList.add("hidden");
            }
            download.href = data.output_url;
        } catch (error) {
            status.textContent = `检测失败: ${error.message}`;
        }
    }

    async function runAIQuery() {
        const question = document.getElementById("ai-input").value.trim();
        if (!question) return;
        document.getElementById("ai-output").textContent = "AI 正在分析中...";
        try {
            const data = await apiCall("/api/ai/query", {
                method: "POST",
                body: JSON.stringify({ question }),
            });
            document.getElementById("ai-output").textContent = JSON.stringify(data.data, null, 2);
        } catch (error) {
            document.getElementById("ai-output").textContent = `请求失败: ${error.message}`;
        }
    }

    async function runAIReport() {
        document.getElementById("ai-output").textContent = "正在生成近 7 天分析报告...";
        try {
            const data = await apiCall("/api/ai/report", {
                method: "POST",
                body: JSON.stringify({ days: 7 }),
            });
            document.getElementById("ai-output").textContent = data.data?.report || JSON.stringify(data.data, null, 2);
        } catch (error) {
            document.getElementById("ai-output").textContent = `报告生成失败: ${error.message}`;
        }
    }

    async function sendAIReportToWeCom() {
        document.getElementById("ai-output").textContent = "正在发送近 7 天 AI 报告到企业微信...";
        try {
            const data = await apiCall("/api/ai/report/wecom", {
                method: "POST",
                body: JSON.stringify({ days: 7 }),
            });
            document.getElementById("ai-output").textContent = `发送成功\n\n${data.data?.title || ""}\n\n${data.data?.report || ""}`;
        } catch (error) {
            document.getElementById("ai-output").textContent = `企业微信发送失败: ${error.message}`;
        }
    }

    async function loadModels() {
        try {
            const data = await apiCall("/api/models");
            const list = document.getElementById("model-list");
            list.innerHTML = (data.data || []).map((model) => `
                <label class="radio-card ${model.current ? "active" : ""}">
                    <input type="radio" name="model-choice" value="${model.key}" ${model.current ? "checked" : ""} ${!model.exists ? "disabled" : ""}>
                    <div>
                        <div>${model.label}</div>
                        <div class="feed-meta">${model.exists ? "权重可用" : "权重文件缺失"}</div>
                    </div>
                </label>
            `).join("");
        } catch (error) {
            console.error("loadModels failed", error);
        }
    }

    async function switchModel() {
        const selected = document.querySelector('input[name="model-choice"]:checked');
        if (!selected) return;
        showError("settings-msg", "正在切换模型...", 0);
        try {
            const data = await apiCall("/api/switch-model", {
                method: "POST",
                body: JSON.stringify({ model_key: selected.value }),
            });
            showError("settings-msg", data.message || "模型切换完成", 3000);
            syncLegacyMonitorFeed();
            await loadModels();
        } catch (error) {
            showError("settings-msg", `切换失败: ${error.message}`, 3000);
        }
    }

    async function loadSettings() {
        try {
            const data = await apiCall("/api/settings");
            const settings = data.data || {};
            document.getElementById("setting-email").value = settings.email || "";
            document.getElementById("setting-wecom-corp-id").value = settings.wecom_corp_id || "";
            document.getElementById("setting-wecom-agent-id").value = settings.wecom_agent_id || "";
            document.getElementById("setting-wecom-app-secret").value = settings.wecom_app_secret || "";
            document.getElementById("setting-wecom-touser").value = settings.wecom_touser || "";
            document.getElementById("setting-wecom-callback-token").value = settings.wecom_callback_token || "";
            document.getElementById("setting-wecom-callback-aes-key").value = settings.wecom_callback_aes_key || "";
            document.getElementById("setting-wecom-webhook").value = settings.wecom_webhook || "";
            document.getElementById("setting-wecom-mentions").value = settings.wecom_mentions || "";
            document.getElementById("setting-report-enabled").checked = Boolean(settings.report_enabled);
            document.getElementById("setting-report-time").value = settings.report_time || "09:00";
            document.getElementById("setting-report-days").value = settings.report_days || 1;
            document.getElementById("setting-callback-url").value = settings.callback_url || "";
            document.getElementById("setting-conf").value = settings.conf_threshold || 0.3;
            document.getElementById("setting-conf-val").textContent = settings.conf_threshold || 0.3;
        } catch (error) {
            console.error("loadSettings failed", error);
        }
    }

async function saveSettings() {
        const payload = {
            email: document.getElementById("setting-email").value.trim(),
            wecom_corp_id: document.getElementById("setting-wecom-corp-id").value.trim(),
            wecom_agent_id: document.getElementById("setting-wecom-agent-id").value.trim(),
            wecom_app_secret: document.getElementById("setting-wecom-app-secret").value.trim(),
            wecom_touser: document.getElementById("setting-wecom-touser").value.trim(),
            wecom_callback_token: document.getElementById("setting-wecom-callback-token").value.trim(),
            wecom_callback_aes_key: document.getElementById("setting-wecom-callback-aes-key").value.trim(),
            wecom_webhook: document.getElementById("setting-wecom-webhook").value.trim(),
            wecom_mentions: document.getElementById("setting-wecom-mentions").value.trim(),
            report_enabled: document.getElementById("setting-report-enabled").checked,
            report_time: document.getElementById("setting-report-time").value || "09:00",
            report_days: Number(document.getElementById("setting-report-days").value || 1),
            conf_threshold: Number(document.getElementById("setting-conf").value),
        };
        try {
            const data = await apiCall("/api/settings", {
                method: "POST",
                body: JSON.stringify(payload),
            });
            showError("settings-msg", data.message || "设置已保存", 2500);
            await loadSettings();
        } catch (error) {
            showError("settings-msg", `保存失败: ${error.message}`, 3000);
        }
    }

    async function sendWeComTest() {
        try {
            const data = await apiCall("/api/wecom/test", {
                method: "POST",
                body: JSON.stringify({}),
            });
            showError("settings-msg", data.message || "企业微信测试消息已发送", 3000);
        } catch (error) {
            showError("settings-msg", `企业微信测试失败: ${error.message}`, 3000);
        }
    }

    async function savePolygon(points) {
        try {
            await apiCall("/api/polygon", {
                method: "POST",
                body: JSON.stringify({ points }),
            });
            alert(points.length ? "围栏已部署" : "围栏已清除");
        } catch (error) {
            alert(`围栏保存失败: ${error.message}`);
        }
    }

    function setupCanvas() {
        const canvas = document.getElementById("interaction-canvas");
        const image = document.getElementById("video-feed");
        const ctx = canvas.getContext("2d");

        const resize = () => {
            canvas.width = image.clientWidth;
            canvas.height = image.clientHeight;
            drawPolygon();
        };

        const drawPoint = (x, y) => {
            ctx.beginPath();
            ctx.arc(x, y, 5, 0, Math.PI * 2);
            ctx.fillStyle = "#fff";
            ctx.fill();
        };

        window.drawPolygon = () => {
            ctx.clearRect(0, 0, canvas.width, canvas.height);
            if (!state.polygonPoints.length) return;
            ctx.beginPath();
            ctx.moveTo(state.polygonPoints[0].x * canvas.width, state.polygonPoints[0].y * canvas.height);
            state.polygonPoints.slice(1).forEach((point) => {
                ctx.lineTo(point.x * canvas.width, point.y * canvas.height);
            });
            if (state.polygonPoints.length > 2) ctx.closePath();
            ctx.strokeStyle = "#bf5b2c";
            ctx.lineWidth = 2;
            ctx.stroke();
            if (state.polygonPoints.length > 2) {
                ctx.fillStyle = "rgba(191,91,44,0.18)";
                ctx.fill();
            }
            state.polygonPoints.forEach((point) => drawPoint(point.x * canvas.width, point.y * canvas.height));
        };

        canvas.addEventListener("click", (event) => {
            const rect = canvas.getBoundingClientRect();
            state.polygonPoints.push({
                x: (event.clientX - rect.left) / canvas.width,
                y: (event.clientY - rect.top) / canvas.height,
            });
            drawPolygon();
        });

        new ResizeObserver(resize).observe(image);
        image.addEventListener("load", resize);
        resize();
    }

    const drawPolygon = () => window.drawPolygon?.();

    document.getElementById("btn-login").addEventListener("click", login);
});
