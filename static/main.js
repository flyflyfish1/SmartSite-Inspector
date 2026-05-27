document.addEventListener("DOMContentLoaded", () => {
    const state = {
        token: sessionStorage.getItem("workshopSafetyToken") || "",
        eventsBound: false,
        canvasReady: false,
        pollersStarted: false,
        alerts: [],
        devices: [],
        deviceRuntimes: [],
        rules: [],
        incidents: [],
        auditLogs: [],
        stats: null,
        overview: null,
        aiStatus: null,
        videoSummary: null,
        systemReadiness: null,
        charts: {},
        polygonPoints: [],
        selectedPreviewDeviceId: null,
        aiSessionId: sessionStorage.getItem("workshopAiSessionId") || `session-${Date.now()}`,
        aiMessages: [],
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
        ready: "status-ok",
        online: "status-ok",
        configured: "status-ok",
        standby: "status-warn",
        maintenance: "status-warn",
        unconfigured: "status-warn",
        warn: "status-warn",
        warning: "status-warn",
        blocked: "status-danger",
        error: "status-danger",
        missing: "status-danger",
        offline: "status-danger",
        down: "status-danger",
    };

    const loginOverlay = document.getElementById("login-overlay");
    const appShell = document.getElementById("app-shell");

    function escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, (char) => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            "\"": "&quot;",
            "'": "&#039;",
        }[char]));
    }

    function authUrl(url) {
        const target = new URL(url, window.location.origin);
        target.searchParams.set("access_token", state.token);
        return `${target.pathname}${target.search}`;
    }

    function safeAssetUrl(path) {
        const normalized = String(path || "").replace(/\\/g, "/").replace(/^\/+/, "");
        if (!/^(alerts|outputs)\//.test(normalized)) return "";
        return authUrl(`/${normalized.split("/").map(encodeURIComponent).join("/")}`);
    }

    function clearSession() {
        state.token = "";
        sessionStorage.removeItem("workshopSafetyToken");
        appShell.classList.add("hidden");
        loginOverlay.classList.add("active");
    }

    const apiCall = async (url, options = {}) => {
        options.headers = options.headers || {};
        if (!(options.body instanceof FormData)) {
            options.headers["Content-Type"] = options.headers["Content-Type"] || "application/json";
        }
        options.headers.Authorization = `Bearer ${state.token}`;
        const response = await fetch(url, options);
        if (!response.ok) {
            const contentType = response.headers.get("content-type") || "";
            const body = contentType.includes("application/json") ? await response.json() : await response.text();
            const message = typeof body === "string" ? body : (body.detail?.message || body.detail || body.message);
            if (response.status === 401) clearSession();
            throw new Error(typeof message === "string" ? message : JSON.stringify(message || `HTTP ${response.status}`));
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
        return escapeHtml(TYPE_MAP[type] || type || "未知");
    }

    function severityTag(severity) {
        const value = severity || "medium";
        const cls = value === "critical" ? "status-danger" : value === "high" ? "status-warn" : "status-ok";
        return `<span class="status-pill ${cls}">${escapeHtml(value)}</span>`;
    }

    function textStatus(value) {
        const cls = STATUS_CLASS[value] || "status-warn";
        return `<span class="status-pill ${cls}">${escapeHtml(value)}</span>`;
    }

    function boolStatus(value) {
        return value ? textStatus("configured") : textStatus("missing");
    }

    function setProbeMessage(message, tone = "") {
        const el = document.getElementById("device-probe-result");
        if (!el) return;
        el.className = `probe-result ${tone}`.trim();
        el.textContent = message;
    }

    function setButtonBusy(button, isBusy, busyText = "处理中...") {
        if (!button) return;
        if (isBusy) {
            button.dataset.originalText = button.textContent;
            button.textContent = busyText;
            button.disabled = true;
            return;
        }
        button.textContent = button.dataset.originalText || button.textContent;
        button.disabled = false;
    }

    function formatBytes(bytes) {
        const value = Number(bytes || 0);
        if (!value) return "0 B";
        if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
        return `${(value / 1024 / 1024).toFixed(1)} MB`;
    }

    function renderMetricList(containerId, items, emptyText = "") {
        const container = document.getElementById(containerId);
        if (!container) return;
        if (!items.length) {
            container.innerHTML = emptyText ? `<div class="metric-item"><div>${escapeHtml(emptyText)}</div></div>` : "";
            return;
        }
        container.innerHTML = items.map((item) => `
            <div class="metric-item">
                <div>
                    <div class="feed-title">${escapeHtml(item.title)}</div>
                    <div class="feed-meta">${escapeHtml(item.meta || "")}</div>
                </div>
                <div class="metric-value">${escapeHtml(item.value)}</div>
            </div>
        `).join("");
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
            loadSystemReadiness();
        }
        if (targetId === "page-monitor" || targetId === "page-detect" || targetId === "page-devices") {
            loadVideoSummary();
        }
        if (targetId === "page-ai") {
            loadAIStatus();
            loadAISessions();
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
            if (!response.ok) {
                const detail = data.detail || data.message || "登录失败";
                showError("login-error", typeof detail === "string" ? detail : JSON.stringify(detail), 3500);
                return;
            }
            if (data.status !== "success") {
                const suffix = Number.isFinite(data.remaining_attempts)
                    ? `，剩余 ${data.remaining_attempts} 次`
                    : "";
                showError("login-error", `${data.message || "登录失败"}${suffix}`, 2500);
                return;
            }
            state.token = data.token;
            sessionStorage.setItem("workshopSafetyToken", state.token);
            loginOverlay.classList.remove("active");
            appShell.classList.remove("hidden");
            await bootstrap();
        } catch (error) {
            showError("login-error", "网络异常，无法登录", 2500);
            console.error(error);
        }
    }

    async function bootstrap() {
        if (!state.eventsBound) bindEvents();
        if (!state.canvasReady) setupCanvas();
        await Promise.all([
            loadOverviewData(),
            loadAlerts(),
            loadDevices(),
            loadRules(),
            loadIncidents(),
            loadAuditLogs(),
            loadModels(),
            loadSettings(),
            loadSystemReadiness(),
            loadVideoSummary(),
            loadAIStatus(),
            loadAISessions(),
        ]);
        switchPage("page-overview");
        renderAIChat();
        document.getElementById("btn-export-alerts").href = authUrl("/api/export-alerts");
        if (!state.pollersStarted) {
            setInterval(loadAlerts, 4000);
            setInterval(loadOverviewData, 12000);
            state.pollersStarted = true;
        }
    }

    function bindEvents() {
        state.eventsBound = true;
        document.getElementById("btn-logout").addEventListener("click", clearSession);
        document.querySelectorAll(".nav-item").forEach((item) => {
            item.addEventListener("click", () => switchPage(item.dataset.target));
        });
        document.getElementById("btn-refresh-overview").addEventListener("click", loadOverviewData);
        document.getElementById("btn-refresh-video").addEventListener("click", async () => {
            await Promise.all([loadDevices(), loadVideoSummary()]);
        });
        document.getElementById("btn-refresh-devices").addEventListener("click", async () => {
            await Promise.all([loadDevices(), loadVideoSummary()]);
        });
        document.getElementById("btn-add-device").addEventListener("click", createDevice);
        document.getElementById("btn-probe-device-source").addEventListener("click", probeDeviceSource);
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
        document.getElementById("btn-ai-agent").addEventListener("click", runAIAgent);
        document.getElementById("btn-ai-report").addEventListener("click", runAIReport);
        document.getElementById("btn-ai-report-email").addEventListener("click", sendAIReportToEmail);
        document.getElementById("btn-ai-report-wecom").addEventListener("click", sendAIReportToWeCom);
        document.getElementById("btn-ai-new-session").addEventListener("click", newAISession);
        document.getElementById("btn-ai-refresh-sessions").addEventListener("click", loadAISessions);
        document.getElementById("btn-ai-delete-session").addEventListener("click", deleteCurrentAISession);
        document.querySelectorAll(".chip").forEach((chip) => {
            chip.addEventListener("click", () => {
                document.getElementById("ai-input").value = chip.dataset.q;
            });
        });
        document.getElementById("btn-switch-model").addEventListener("click", switchModel);
        document.getElementById("btn-refresh-readiness").addEventListener("click", loadSystemReadiness);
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

    async function loadVideoSummary() {
        try {
            const data = await apiCall("/api/platform/video/summary");
            state.videoSummary = data.data || {};
            renderVideoSummary();
        } catch (error) {
            console.error("loadVideoSummary failed", error);
        }
    }

    async function loadAIStatus() {
        try {
            const data = await apiCall("/api/ai/status");
            state.aiStatus = data.data || {};
            renderAIStatus();
        } catch (error) {
            console.error("loadAIStatus failed", error);
        }
    }

    async function loadSystemReadiness() {
        try {
            const data = await apiCall("/api/system/readiness");
            state.systemReadiness = data.data || {};
            renderSystemReadiness();
        } catch (error) {
            console.error("loadSystemReadiness failed", error);
        }
    }

    async function loadAISessions() {
        try {
            const data = await apiCall("/api/ai/sessions?limit=12");
            renderAISessions(data.data || []);
        } catch (error) {
            console.error("loadAISessions failed", error);
        }
    }

    async function loadAISessionMessages(sessionId) {
        try {
            const data = await apiCall(`/api/ai/sessions/${encodeURIComponent(sessionId)}/messages?limit=30`);
            state.aiSessionId = sessionId;
            sessionStorage.setItem("workshopAiSessionId", state.aiSessionId);
            state.aiMessages = (data.data || []).map((item) => ({
                role: item.role,
                content: item.content || "",
            }));
            renderAIChat();
            await loadAISessions();
        } catch (error) {
            console.error("loadAISessionMessages failed", error);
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

    function renderCompactKpis(containerId, cards) {
        const container = document.getElementById(containerId);
        if (!container) return;
        container.innerHTML = cards.map(([label, value, note]) => `
            <div class="kpi-card">
                <div class="kpi-label">${escapeHtml(label)}</div>
                <div class="kpi-value">${escapeHtml(value)}</div>
                <div class="kpi-note">${escapeHtml(note)}</div>
            </div>
        `).join("");
    }

    function renderVideoSummary() {
        const summary = state.videoSummary || {};
        const cards = [
            ["运行实例", summary.running_devices ?? 0, "当前检测线程"],
            ["可用画面", `${summary.capture_open ?? 0} / ${summary.runtime_total ?? 0}`, "视频源连通"],
            ["当前模型", summary.current_model_label || "-", summary.current_model_exists ? "权重可用" : "权重缺失"],
            ["识别阈值", summary.conf_threshold ?? "-", `队列待复核 ${summary.review_queue_count ?? 0}`],
        ];
        renderCompactKpis("video-summary-grid", cards);
        renderCompactKpis("detect-summary-grid", [
            ["上传上限", `${summary.max_upload_mb ?? "-"} MB`, "离线检测文件"],
            ["视频帧上限", summary.max_video_frames ?? "-", "超出会截断处理"],
            ["模型状态", summary.current_model_exists ? "可用" : "缺失", summary.current_model_path || "-"],
            ["待复核样本", summary.review_queue_count ?? 0, "低置信度告警"],
        ]);
        const empty = document.getElementById("monitor-empty");
        if (empty) {
            empty.classList.toggle("hidden", Boolean((summary.capture_open || 0) > 0));
        }
    }

    function renderAIStatus() {
        const status = state.aiStatus || {};
        renderCompactKpis("ai-status-grid", [
            ["LLM", status.llm_available ? "可用" : "未配置", status.agent_model || "-"],
            ["知识库", status.rag_available ? "可用" : "离线", "RAG 检索"],
            ["邮件", status.email_configured ? "已配置" : "未配置", "报告推送"],
            ["企业微信", status.wecom_configured ? "已配置" : "未配置", "告警/报告"],
        ]);
    }

    function renderSystemReadiness() {
        const readiness = state.systemReadiness || {};
        const summary = readiness.summary || {};
        renderCompactKpis("readiness-summary-grid", [
            ["上线状态", readiness.production_ready ? "可上线" : "待处理", readiness.environment || "-"],
            ["运行核心", readiness.runtime_ready ? "可用" : "异常", `阻塞项 ${summary.blocking ?? 0}`],
            ["检查通过", `${summary.ok ?? 0} / ${summary.total ?? 0}`, `告警 ${summary.warn ?? 0}`],
            ["检测限制", `${readiness.limits?.max_upload_mb ?? "-"} MB`, `视频 ${readiness.limits?.max_video_frames ?? "-"} 帧`],
        ]);

        const checkList = document.getElementById("readiness-check-list");
        if (checkList) {
            checkList.innerHTML = (readiness.checks || []).map((item) => `
                <div class="check-item">
                    <div>
                        <div class="feed-title">${escapeHtml(item.label)}</div>
                        <div class="feed-meta">${escapeHtml(item.category)} · ${escapeHtml(item.detail || "")}</div>
                    </div>
                    ${textStatus(item.status)}
                </div>
            `).join("") || `<div class="empty-state compact">暂无自检数据</div>`;
        }

        renderMetricList(
            "readiness-action-list",
            (readiness.actions || []).map((item) => ({
                title: item.label,
                value: item.blocking ? "阻塞" : "提醒",
                meta: item.action,
            })),
            "暂无待处理项"
        );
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
                <div class="health-key">${escapeHtml(key)}</div>
                <div class="health-value">${textStatus(String(value))}</div>
            </div>
        `).join("");

        document.getElementById("risk-zone-list").innerHTML = (state.overview?.risk_by_zone || []).map((item) => `
            <div class="metric-item">
                <div>
                    <div class="feed-title">${escapeHtml(item.zone_name || "未命名区域")}</div>
                    <div class="feed-meta">${escapeHtml(item.device_count)} 台设备</div>
                </div>
                <div class="metric-value">${escapeHtml(item.risk_score)}</div>
            </div>
        `).join("") || `<div class="metric-item"><div>暂无数据</div></div>`;

        document.getElementById("top-device-list").innerHTML = (state.overview?.top_devices || []).map((item) => `
            <div class="metric-item">
                <div>
                    <div class="feed-title">${escapeHtml(item.device_code)}</div>
                    <div class="feed-meta">${escapeHtml(item.name)} · ${escapeHtml(item.zone_name)}</div>
                </div>
                <div class="metric-value">${escapeHtml(item.risk_score)}</div>
            </div>
        `).join("") || `<div class="metric-item"><div>暂无数据</div></div>`;

        document.getElementById("incident-status-list").innerHTML = (state.overview?.incident_status || []).map((item) => `
            <div class="metric-item">
                <div class="feed-title">${escapeHtml(item.status)}</div>
                <div class="metric-value">${escapeHtml(item.total)}</div>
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
                axisLine: { lineStyle: { color: "#94a3b8" } },
                axisLabel: { color: "#64748b" },
            },
            yAxis: {
                type: "value",
                axisLine: { show: false },
                splitLine: { lineStyle: { color: "rgba(15,23,42,0.08)" } },
                axisLabel: { color: "#64748b" },
            },
            series: [{
                type: "line",
                smooth: true,
                data: daily.map((item) => item.count),
                lineStyle: { color: "#0f766e", width: 3 },
                itemStyle: { color: "#0f766e" },
                areaStyle: { color: "rgba(15,118,110,0.12)" },
            }],
        });

        typeChart?.setOption({
            tooltip: { trigger: "item" },
            textStyle: { fontFamily: "IBM Plex Mono" },
            series: [{
                type: "pie",
                radius: ["44%", "74%"],
                data: Object.entries(byType).map(([key, value]) => ({ name: labelType(key), value })),
                label: { color: "#111827" },
                color: ["#0f766e", "#2563eb", "#b45309", "#b91c1c", "#64748b"],
            }],
        });
    }

    function renderLiveAlerts() {
        const items = state.alerts.slice(0, 12);
        document.getElementById("live-alerts").innerHTML = items.map((item) => `
            <div class="feed-item">
                <div>
                    <div class="feed-title">${labelType(item.violation_type)}</div>
                    <div class="feed-meta">${escapeHtml(item.description || "")}</div>
                </div>
                <div class="cell-code">${escapeHtml((item.timestamp || "").slice(11, 19))}</div>
            </div>
        `).join("") || `<div class="feed-item"><div>暂无实时告警</div></div>`;
    }

    function renderDevices() {
        const rows = state.devices.map((device) => `
            <tr>
                <td class="cell-code">${escapeHtml(device.device_code)}</td>
                <td>${escapeHtml(device.name)}<div class="feed-meta">${escapeHtml(device.location || "-")}</div></td>
                <td>${escapeHtml(device.zone_name || "-")}</td>
                <td>${textStatus(device.status)}</td>
                <td>${escapeHtml(device.risk_score)}</td>
                <td>${escapeHtml(device.last_heartbeat || "-")}</td>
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
                    <div class="feed-title">${escapeHtml(item.title)}</div>
                    <div class="feed-meta">${escapeHtml(item.meta)}</div>
                </div>
                <div class="metric-value defense-metric-value">${escapeHtml(item.value)}</div>
            </div>
        `).join("");

        const rows = state.devices.map((device) => `
            <tr>
                <td class="cell-code">${escapeHtml(device.device_code)}</td>
                <td>${escapeHtml(device.name)}<div class="feed-meta">${escapeHtml(device.location || "-")}</div></td>
                <td>${escapeHtml(device.zone_name || "-")}</td>
                <td>${textStatus(device.status)}</td>
                <td>${textStatus(device.runtime_status || "stopped")}<div class="feed-meta">${device.capture_open ? "capture open" : "capture closed"}</div></td>
                <td>${escapeHtml(device.risk_score)}</td>
                <td>${escapeHtml(device.last_heartbeat || "-")}</td>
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
                        <button class="btn btn-secondary" data-device-probe="${device.id}">测试</button>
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
                await Promise.all([loadDevices(), loadVideoSummary(), loadAuditLogs()]);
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
                await Promise.all([loadDevices(), loadVideoSummary(), loadAuditLogs()]);
            });
        });

        document.querySelectorAll("[data-device-preview]").forEach((button) => {
            button.addEventListener("click", () => {
                setDevicePreview(button.dataset.devicePreview);
            });
        });

        document.querySelectorAll("[data-device-probe]").forEach((button) => {
            button.addEventListener("click", async () => {
                await probeDevice(button.dataset.deviceProbe);
            });
        });

        if (state.selectedPreviewDeviceId) {
            setDevicePreview(state.selectedPreviewDeviceId, false);
        }
    }

    async function probeDevice(deviceId) {
        const device = state.devices.find((item) => String(item.id) === String(deviceId));
        setProbeMessage(`正在测试 ${device?.device_code || deviceId} 的视频源...`);
        try {
            const data = await apiCall(`/api/platform/devices/${deviceId}/probe`, {
                method: "POST",
                body: JSON.stringify({ read_frame: true }),
            });
            const result = data.data || {};
            const statusText = result.source_open
                ? `视频源可用：${result.width || 0}x${result.height || 0}，FPS ${result.fps || 0}，读取帧 ${result.frame_read ? "成功" : "失败"}，耗时 ${result.elapsed_ms}ms`
                : `视频源不可用：${result.source || ""}`;
            setProbeMessage(statusText, result.source_open && result.frame_read ? "ok" : "warn");
        } catch (error) {
            setProbeMessage(`测试失败：${error.message}`, "danger");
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
            feed.src = authUrl(`/api/platform/devices/${deviceId}/stream?t=${Date.now()}`);
        }
    }

    function syncLegacyMonitorFeed() {
        const running = state.devices.find((item) => item.runtime_status === "running" && item.capture_open);
        const feed = document.getElementById("video-feed");
        if (!feed) return;
        if (!running) {
            feed.removeAttribute("src");
            document.getElementById("monitor-empty")?.classList.remove("hidden");
            return;
        }
        document.getElementById("monitor-empty")?.classList.add("hidden");
        feed.src = authUrl(`/video_feed?t=${Date.now()}`);
    }

    function renderRules() {
        const rows = state.rules.map((rule) => `
            <tr>
                <td class="cell-code">${escapeHtml(rule.rule_code)}</td>
                <td>${escapeHtml(rule.name)}<div class="feed-meta">${escapeHtml(rule.condition_summary)}</div></td>
                <td>${escapeHtml(rule.category)}</td>
                <td>${severityTag(rule.severity)}</td>
                <td>${escapeHtml(rule.camera_scope)}</td>
                <td>${escapeHtml(rule.zone_name || "-")}</td>
                <td>${escapeHtml(rule.priority)}</td>
                <td>${escapeHtml(rule.hit_count)}</td>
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
            const imageUrl = safeAssetUrl(incident.image_path);
            return `
                <tr>
                    <td class="cell-code">${escapeHtml(incident.incident_code)}</td>
                    <td>${escapeHtml(incident.title)}<div class="feed-meta">${escapeHtml(incident.description || "")}</div></td>
                    <td>${labelType(incident.violation_type)}</td>
                    <td>${severityTag(incident.severity)}</td>
                    <td>${escapeHtml(incident.source_device_code)}</td>
                    <td>${escapeHtml(incident.zone_name || "-")}</td>
                    <td>
                        <select class="mini-select" data-incident-status="${incident.id}">
                            <option value="new" ${incident.status === "new" ? "selected" : ""}>new</option>
                            <option value="acknowledged" ${incident.status === "acknowledged" ? "selected" : ""}>acknowledged</option>
                            <option value="resolved" ${incident.status === "resolved" ? "selected" : ""}>resolved</option>
                            <option value="closed" ${incident.status === "closed" ? "selected" : ""}>closed</option>
                        </select>
                    </td>
                    <td><input class="mini-input" data-incident-owner="${incident.id}" value="${escapeHtml(incident.owner_name || "")}" placeholder="处理人"></td>
                    <td><input class="mini-input" data-incident-note="${incident.id}" value="${escapeHtml(incident.action_notes || "")}" placeholder="处理意见"></td>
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
            const imageUrl = safeAssetUrl(alert.image_path);
            return `
                <tr>
                    <td>${imageUrl ? `<a href="${imageUrl}" target="_blank"><img src="${imageUrl}" class="archive-thumb" alt="snapshot"></a>` : "-"}</td>
                    <td>${escapeHtml(alert.timestamp || "-")}</td>
                    <td>${labelType(alert.violation_type)}</td>
                    <td>${escapeHtml(alert.description || "-")}</td>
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
                <td>${escapeHtml(item.created_at || "-")}</td>
                <td>${escapeHtml(item.action_type)}</td>
                <td>${escapeHtml(item.target_type)}</td>
                <td class="cell-code">${escapeHtml(item.target_id)}</td>
                <td>${escapeHtml(item.actor_name)}</td>
                <td>${escapeHtml(item.detail_text || "")}</td>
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

    async function probeDeviceSource() {
        const source = document.getElementById("device-source").value.trim();
        const button = document.getElementById("btn-probe-device-source");
        if (!source) {
            setProbeMessage("请先填写真实视频源，例如 RTSP / HTTP / 本机摄像头编号 0。", "warn");
            return;
        }
        setProbeMessage("正在测试待新增设备的视频源...");
        setButtonBusy(button, true, "测试中...");
        try {
            const data = await apiCall("/api/platform/video/probe", {
                method: "POST",
                body: JSON.stringify({ source, read_frame: true }),
            });
            const result = data.data || {};
            const message = result.source_open
                ? `视频源可用：${result.width || 0}x${result.height || 0}，FPS ${result.fps || 0}，读取帧 ${result.frame_read ? "成功" : "失败"}，耗时 ${result.elapsed_ms}ms`
                : "视频源无法打开，请检查地址、账号密码、网络或摄像头占用状态。";
            setProbeMessage(message, result.source_open && result.frame_read ? "ok" : "warn");
        } catch (error) {
            setProbeMessage(`视频源测试失败：${error.message}`, "danger");
        } finally {
            setButtonBusy(button, false);
        }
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
        const selectButton = document.getElementById("btn-select-file");
        status.textContent = `正在分析 ${file.name} ...`;
        output.classList.add("hidden");
        renderMetricList("detect-result-summary", []);
        renderMetricList("detect-class-list", []);
        setButtonBusy(selectButton, true, "识别中...");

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
            const summary = data.summary || {};
            const classCounts = summary.class_counts || [];

            output.classList.remove("hidden");
            status.textContent = "分析完成";
            info.textContent = data.type === "image"
                ? `图片检测完成，共检测到 ${data.detections} 个目标。`
                : `视频检测完成，共处理 ${data.frames} 帧，累计 ${data.detections} 次目标识别。${data.truncated ? " 视频较长，已按系统帧数上限截断。" : ""}`;
            renderMetricList("detect-result-summary", [
                { title: "源文件", value: summary.source_name || file.name, meta: formatBytes(summary.file_size_bytes || file.size) },
                { title: "模型", value: summary.model_label || "-", meta: `阈值 ${summary.conf_threshold ?? "-"}` },
                { title: "画面", value: `${summary.width || "-"} x ${summary.height || "-"}`, meta: data.type === "video" ? `${summary.fps || "-"} FPS / ${summary.processed_seconds || "-"} 秒` : "图片尺寸" },
                { title: "处理耗时", value: `${summary.processing_seconds ?? "-"} 秒`, meta: data.truncated ? "已截断" : "完整处理" },
            ]);
            renderMetricList(
                "detect-class-list",
                classCounts.map((item) => ({
                    title: item.label,
                    value: item.count,
                    meta: "识别类别统计",
                })),
                "未检测到目标类别"
            );

            if (data.type === "image") {
                image.src = authUrl(`${data.output_url}?t=${Date.now()}`);
                image.classList.remove("hidden");
                video.classList.add("hidden");
            } else {
                videoSrc.src = authUrl(`${data.output_url}?t=${Date.now()}`);
                video.load();
                video.classList.remove("hidden");
                image.classList.add("hidden");
            }
            download.href = authUrl(data.output_url);
        } catch (error) {
            status.textContent = `检测失败: ${error.message}`;
        } finally {
            document.getElementById("file-input").value = "";
            setButtonBusy(selectButton, false);
        }
    }

    function getReportDays() {
        const value = Number(document.getElementById("ai-report-days")?.value || 7);
        return Math.max(1, Math.min(value || 7, 30));
    }

    function newAISession() {
        state.aiSessionId = `session-${Date.now()}`;
        state.aiMessages = [];
        sessionStorage.setItem("workshopAiSessionId", state.aiSessionId);
        renderAIChat();
        loadAISessions();
    }

    async function deleteCurrentAISession() {
        const button = document.getElementById("btn-ai-delete-session");
        setButtonBusy(button, true, "清空中...");
        try {
            await apiCall(`/api/ai/sessions/${encodeURIComponent(state.aiSessionId)}`, {
                method: "DELETE",
            });
            state.aiMessages = [];
            renderAIChat();
            await loadAISessions();
        } catch (error) {
            appendAIMessage("assistant", `清空会话失败：${error.message}`);
        } finally {
            setButtonBusy(button, false);
        }
    }

    function appendAIMessage(role, content = "") {
        state.aiMessages.push({ role, content });
        renderAIChat();
        return state.aiMessages.length - 1;
    }

    function updateAIMessage(index, content) {
        if (!state.aiMessages[index]) return;
        state.aiMessages[index].content = content;
        renderAIChat();
    }

    function renderAIChat() {
        const output = document.getElementById("ai-output");
        if (!output) return;
        if (!state.aiMessages.length) {
            output.innerHTML = `<div class="empty-state">当前会话暂无消息，可以直接提问或生成报告。</div>`;
            return;
        }
        output.innerHTML = state.aiMessages.map((message) => `
            <div class="chat-message ${message.role === "user" ? "user" : "assistant"}">
                <div class="chat-role">${message.role === "user" ? "你" : "AI"}</div>
                <div class="chat-content">${escapeHtml(message.content || "").replace(/\n/g, "<br>")}</div>
            </div>
        `).join("");
        output.scrollTop = output.scrollHeight;
    }

    function renderAISessions(sessions) {
        const list = document.getElementById("ai-session-list");
        if (!list) return;
        list.innerHTML = sessions.map((session) => `
            <button class="session-item ${session.session_id === state.aiSessionId ? "active" : ""}" data-ai-session="${escapeHtml(session.session_id)}">
                <span>${escapeHtml(session.preview || session.session_id)}</span>
                <small>${escapeHtml(session.ts || "")}</small>
            </button>
        `).join("") || `<div class="empty-state compact">暂无历史会话</div>`;
        document.querySelectorAll("[data-ai-session]").forEach((button) => {
            button.addEventListener("click", () => loadAISessionMessages(button.dataset.aiSession));
        });
    }

    async function streamPost(url, payload, onEvent) {
        const response = await fetch(url, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                Authorization: `Bearer ${state.token}`,
            },
            body: JSON.stringify(payload),
        });
        if (!response.ok) {
            const body = await response.text();
            throw new Error(body || `HTTP ${response.status}`);
        }
        const reader = response.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";
        while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const events = buffer.split("\n\n");
            buffer = events.pop() || "";
            for (const eventText of events) {
                const line = eventText.split("\n").find((item) => item.startsWith("data:"));
                if (!line) continue;
                const raw = line.slice(5).trim();
                if (raw === "[DONE]") return;
                onEvent(JSON.parse(raw));
            }
        }
    }

    async function runAIQuery() {
        const input = document.getElementById("ai-input");
        const question = input.value.trim();
        if (!question) return;
        appendAIMessage("user", question);
        input.value = "";
        let answer = "";
        const assistantIndex = appendAIMessage("assistant", "正在分析...");
        try {
            await streamPost("/api/ai/query/stream", { question, session_id: state.aiSessionId }, (event) => {
                if (event.type === "status") {
                    updateAIMessage(assistantIndex, event.message || "正在分析...");
                } else if (event.type === "text") {
                    answer += event.delta || "";
                    updateAIMessage(assistantIndex, answer);
                } else if (event.type === "table") {
                    const tableText = `\n\n数据行：\n${JSON.stringify(event.rows || [], null, 2)}`;
                    updateAIMessage(assistantIndex, `${answer}${tableText}`);
                } else if (event.type === "citations") {
                    const citations = (event.items || []).map((item) => `${item.id}: ${item.title}`).join("\n");
                    updateAIMessage(assistantIndex, `${answer}\n\n引用：\n${citations}`);
                } else if (event.type === "error") {
                    updateAIMessage(assistantIndex, `请求失败：${event.message}`);
                }
            });
            await loadAISessions();
        } catch (error) {
            updateAIMessage(assistantIndex, `请求失败：${error.message}`);
        }
    }

    async function runAIAgent() {
        const input = document.getElementById("ai-input");
        const task = input.value.trim();
        if (!task) return;
        appendAIMessage("user", task);
        input.value = "";
        const assistantIndex = appendAIMessage("assistant", "正在进行综合分析...");
        try {
            const data = await apiCall("/api/ai/agent/run", {
                method: "POST",
                body: JSON.stringify({ task, session_id: state.aiSessionId, use_rag: true, use_sql: true }),
            });
            updateAIMessage(assistantIndex, data.data?.final_answer || JSON.stringify(data.data, null, 2));
            await loadAISessions();
        } catch (error) {
            updateAIMessage(assistantIndex, `综合分析失败：${error.message}`);
        }
    }

    async function runAIReport() {
        const days = getReportDays();
        let report = "";
        const assistantIndex = appendAIMessage("assistant", `正在生成近 ${days} 天安全报告...`);
        try {
            await streamPost("/api/ai/report/stream", { days, session_id: state.aiSessionId }, (event) => {
                if (event.type === "text") {
                    report += event.delta || "";
                    updateAIMessage(assistantIndex, report);
                } else if (event.type === "error") {
                    updateAIMessage(assistantIndex, `报告生成失败：${event.message}`);
                }
            });
            document.getElementById("ai-report-meta").textContent = `近 ${days} 天报告已生成。`;
            await loadAISessions();
        } catch (error) {
            updateAIMessage(assistantIndex, `报告生成失败：${error.message}`);
        }
    }

    async function sendAIReportToEmail() {
        const days = getReportDays();
        document.getElementById("ai-report-meta").textContent = "正在发送报告到邮箱...";
        try {
            await apiCall("/api/ai/report/email", {
                method: "POST",
                body: JSON.stringify({ days, session_id: state.aiSessionId }),
            });
            document.getElementById("ai-report-meta").textContent = "报告已发送到配置邮箱。";
        } catch (error) {
            document.getElementById("ai-report-meta").textContent = `邮箱发送失败：${error.message}`;
        }
    }

    async function sendAIReportToWeCom() {
        const days = getReportDays();
        document.getElementById("ai-report-meta").textContent = "正在发送报告到企业微信...";
        try {
            await apiCall("/api/ai/report/wecom", {
                method: "POST",
                body: JSON.stringify({ days, session_id: state.aiSessionId }),
            });
            document.getElementById("ai-report-meta").textContent = "报告已发送到企业微信。";
        } catch (error) {
            document.getElementById("ai-report-meta").textContent = `企业微信发送失败：${error.message}`;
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
                        <div>${escapeHtml(model.label)}</div>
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
            await loadSystemReadiness();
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
            await Promise.all([loadSettings(), loadSystemReadiness(), loadAIStatus(), loadVideoSummary()]);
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
        state.canvasReady = true;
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
            ctx.strokeStyle = "#0f766e";
            ctx.lineWidth = 2;
            ctx.stroke();
            if (state.polygonPoints.length > 2) {
                ctx.fillStyle = "rgba(15,118,110,0.18)";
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
    if (state.token) {
        loginOverlay.classList.remove("active");
        appShell.classList.remove("hidden");
        bootstrap().catch((error) => {
            console.error("bootstrap failed", error);
            clearSession();
            showError("login-error", "登录已失效，请重新登录", 2500);
        });
    }
});
