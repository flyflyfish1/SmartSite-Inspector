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
        correctiveActions: [],
        verificationReviews: [],
        dispatchRecommendations: [],
        accountabilityEscalations: [],
        reviewQueue: [],
        incidentTimeline: [],
        incidentAccountability: null,
        governanceSummary: null,
        maintenanceHealth: null,
        modelRolloutEvents: [],
        modelReleaseReviews: [],
        defenseSnapshot: null,
        teamSafetyScores: [],
        teamScoreHistory: [],
        riskTrendAnomalies: null,
        crossCameraClusters: [],
        zoneResponsibilityProfiles: [],
        stats: null,
        overview: null,
        aiStatus: null,
        videoSummary: null,
        systemReadiness: null,
        charts: {},
        polygonPoints: [],
        selectedPreviewDeviceId: null,
        selectedIncidentId: null,
        aiSessionId: sessionStorage.getItem("workshopAiSessionId") || `session-${Date.now()}`,
        aiMessages: [],
    };

    const TYPE_MAP = {
        no_helmet: "未佩戴安全帽",
        no_vest: "未穿工服",
        fire: "明火告警",
        smoke: "烟雾告警",
        loitering: "重点区域滞留",
        wandering: "异常徘徊",
        deep_entry: "重点区域闯入",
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

    function getSelectedIncident() {
        return state.incidents.find((item) => String(item.id) === String(state.selectedIncidentId)) || null;
    }

    function ensureSelectedIncident() {
        const incident = getSelectedIncident();
        if (!incident) {
            alert("请先选择一条事件工单");
            return null;
        }
        return incident;
    }

    function switchPage(targetId) {
        document.querySelectorAll(".page").forEach((page) => page.classList.remove("active"));
        document.querySelectorAll(".nav-item").forEach((item) => item.classList.remove("active"));
        document.getElementById(targetId)?.classList.add("active");
        document.querySelector(`.nav-item[data-target="${targetId}"]`)?.classList.add("active");
        if (targetId === "page-overview") {
            renderOverview();
            loadCommandCenterData();
        }
        if (targetId === "page-settings") {
            loadSettings();
            loadModels();
            loadAuditLogs();
            loadSystemReadiness();
            loadGovernanceData();
        }
        if (targetId === "page-monitor" || targetId === "page-detect" || targetId === "page-devices") {
            loadVideoSummary();
        }
        if (targetId === "page-incidents") {
            loadIncidents();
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
        const requestedPage = new URLSearchParams(window.location.search).get("page");
        await Promise.all([
            loadOverviewData(),
            loadCommandCenterData(),
            loadAlerts(),
            loadDevices(),
            loadRules(),
            loadIncidents(),
            loadAuditLogs(),
            loadModels(),
            loadSettings(),
            loadSystemReadiness(),
            loadGovernanceData(),
            loadVideoSummary(),
            loadAIStatus(),
            loadAISessions(),
        ]);
        switchPage(requestedPage || "page-overview");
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
        document.getElementById("btn-refresh-overview").addEventListener("click", async () => {
            await Promise.all([loadOverviewData(), loadCommandCenterData()]);
        });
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
        document.getElementById("btn-incident-refresh-suggestion").addEventListener("click", refreshIncidentSuggestion);
        document.getElementById("btn-incident-review-approve").addEventListener("click", () => reviewIncident(true));
        document.getElementById("btn-incident-review-reject").addEventListener("click", () => reviewIncident(false));
        document.getElementById("btn-incident-sync-corrective").addEventListener("click", syncIncidentCorrectiveAction);
        document.getElementById("btn-incident-sync-verification").addEventListener("click", syncIncidentVerificationReview);
        document.getElementById("btn-incident-sync-dispatch").addEventListener("click", syncIncidentDispatchRecommendation);
        document.querySelectorAll(".chip").forEach((chip) => {
            chip.addEventListener("click", () => {
                document.getElementById("ai-input").value = chip.dataset.q;
            });
        });
        document.getElementById("btn-switch-model").addEventListener("click", switchModel);
        document.getElementById("btn-sync-model-registry").addEventListener("click", syncModelRegistry);
        document.getElementById("btn-refresh-readiness").addEventListener("click", loadSystemReadiness);
        document.getElementById("btn-maintenance-preview").addEventListener("click", previewMaintenanceRun);
        document.getElementById("btn-maintenance-sync-incidents").addEventListener("click", runIncidentSyncMaintenance);
        document.getElementById("btn-run-overdue-scan").addEventListener("click", runOverdueScan);
        document.getElementById("btn-run-cross-camera-scan").addEventListener("click", runCrossCameraScan);
        document.getElementById("btn-run-accountability-scan").addEventListener("click", runAccountabilityScan);
        document.getElementById("btn-snapshot-team-score").addEventListener("click", snapshotTeamScores);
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
            if (state.selectedIncidentId && !state.incidents.some((item) => String(item.id) === String(state.selectedIncidentId))) {
                state.selectedIncidentId = null;
            }
            if (!state.selectedIncidentId && state.incidents.length) {
                state.selectedIncidentId = state.incidents[0].id;
            }
            renderIncidents();
            await loadIncidentWorkbench();
        } catch (error) {
            console.error("loadIncidents failed", error);
        }
    }

    async function loadIncidentWorkbench() {
        const incident = getSelectedIncident();
        if (!incident) {
            state.correctiveActions = [];
            state.verificationReviews = [];
            state.dispatchRecommendations = [];
            state.accountabilityEscalations = [];
            state.reviewQueue = [];
            state.incidentTimeline = [];
            state.incidentAccountability = null;
            renderIncidentWorkbench();
            return;
        }
        try {
            const incidentId = encodeURIComponent(incident.id);
            const [
                timelineRes,
                accountabilityRes,
                correctiveRes,
                verificationRes,
                dispatchRes,
                escalationRes,
                reviewQueueRes,
            ] = await Promise.all([
                apiCall(`/api/platform/incidents/${incidentId}/timeline`),
                apiCall(`/api/platform/incidents/${incidentId}/accountability-chain`),
                apiCall("/api/platform/corrective-actions?limit=200"),
                apiCall("/api/platform/verification-reviews?limit=200"),
                apiCall("/api/platform/dispatch-recommendations?limit=200"),
                apiCall("/api/platform/accountability-escalations?limit=200"),
                apiCall("/api/platform/review-queue?limit=50"),
            ]);
            state.incidentTimeline = timelineRes.data || [];
            state.incidentAccountability = accountabilityRes.data || null;
            state.correctiveActions = (correctiveRes.data || []).filter((item) => String(item.incident_id) === String(incident.id));
            state.verificationReviews = (verificationRes.data || []).filter((item) => String(item.incident_id) === String(incident.id));
            state.dispatchRecommendations = (dispatchRes.data || []).filter((item) => String(item.incident_id) === String(incident.id));
            state.accountabilityEscalations = (escalationRes.data || []).filter((item) => String(item.related_incident_id) === String(incident.id));
            state.reviewQueue = reviewQueueRes.data || [];
            renderIncidentWorkbench();
        } catch (error) {
            console.error("loadIncidentWorkbench failed", error);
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

    async function loadCommandCenterData() {
        try {
            const [defenseRes, teamRes, anomalyRes] = await Promise.all([
                apiCall("/api/platform/defense"),
                apiCall("/api/platform/team-safety-scores"),
                apiCall("/api/platform/risk-trend-anomalies"),
            ]);
            state.defenseSnapshot = defenseRes.data || {};
            state.teamSafetyScores = teamRes.data || [];
            state.riskTrendAnomalies = anomalyRes.data || {};
            renderDefenseSnapshot();
        } catch (error) {
            console.error("loadCommandCenterData failed", error);
        }
    }

    async function loadGovernanceData() {
        try {
            const [
                governanceRes,
                maintenanceRes,
                rolloutRes,
                releaseRes,
                historyRes,
                clusterRes,
                zoneResponsibilityRes,
            ] = await Promise.all([
                apiCall("/api/platform/model-governance-summary"),
                apiCall("/api/platform/maintenance/health"),
                apiCall("/api/platform/model-rollout-events?limit=20"),
                apiCall("/api/platform/model-release-reviews?limit=20"),
                apiCall("/api/platform/team-safety-scores/history?limit=12"),
                apiCall("/api/platform/cross-camera-clusters?limit=20"),
                apiCall("/api/platform/zone-responsibility-profiles"),
            ]);
            state.governanceSummary = governanceRes.data || {};
            state.maintenanceHealth = maintenanceRes.data || {};
            state.modelRolloutEvents = rolloutRes.data || [];
            state.modelReleaseReviews = releaseRes.data || [];
            state.teamScoreHistory = historyRes.data || [];
            state.crossCameraClusters = clusterRes.data || [];
            state.zoneResponsibilityProfiles = zoneResponsibilityRes.data || [];
            renderGovernancePanels();
        } catch (error) {
            console.error("loadGovernanceData failed", error);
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

    function renderDefenseSnapshot() {
        const defense = state.defenseSnapshot || {};
        const summary = defense.summary || {};
        renderCompactKpis("defense-summary-grid", [
            ["告警总量", summary.alerts_total ?? 0, `近7天 ${summary.alerts_7d ?? 0}`],
            ["事件总量", summary.incidents_total ?? 0, `闭环率 ${summary.closure_rate ?? 0}%`],
            ["平均响应", `${summary.avg_ack_minutes ?? 0} 分钟`, "认领时效"],
            ["平均处置", `${summary.avg_resolve_hours ?? 0} 小时`, "闭环时效"],
        ]);
        renderMetricList(
            "defense-talking-points",
            (defense.talking_points || []).map((item, index) => ({
                title: `要点 ${index + 1}`,
                value: "ready",
                meta: item,
            })),
            "暂无答辩要点"
        );
        const workflow = document.getElementById("defense-workflow");
        if (workflow) {
            workflow.innerHTML = (defense.workflow || []).map((item) => `
                <div class="check-item vertical">
                    <div>
                        <div class="feed-title">${escapeHtml(item.step || "")} · ${escapeHtml(item.title || "")}</div>
                        <div class="feed-meta">${escapeHtml(item.detail || "")}</div>
                    </div>
                    ${textStatus("ready")}
                </div>
            `).join("") || '<div class="empty-state compact">暂无链路数据</div>';
        }

        const zones = state.riskTrendAnomalies?.zones || [];
        const hotTeam = state.teamSafetyScores[0] || null;
        renderCompactKpis("risk-intelligence-kpis", [
            ["班组数", state.teamSafetyScores.length, hotTeam ? `最高分 ${hotTeam.score}` : "暂无评分"],
            ["区域异常", zones.length, "24h 趋势异常区域"],
            ["热点规则", defense.top_rule?.rule_name || "-", `命中 ${defense.top_rule?.total ?? 0}`],
            ["高风险区域", defense.top_zone?.zone_name || "-", `风险 ${defense.top_zone?.risk_score ?? 0}`],
        ]);
        renderMetricList(
            "team-safety-list",
            state.teamSafetyScores.slice(0, 5).map((item) => ({
                title: `#${item.rank} ${item.team_name}`,
                value: item.score,
                meta: `等级 ${item.level} | 事件 ${item.incidents_7d} | 关闭率 ${item.closure_rate}%`,
            })),
            "暂无班组评分"
        );
        renderMetricList(
            "risk-anomaly-list",
            zones.slice(0, 5).map((item) => ({
                title: item.zone_name,
                value: item.anomaly_score,
                meta: `24h ${item.alerts_1d} | 倍数 ${item.surge_ratio} | critical ${item.critical_3d}`,
            })),
            "暂无趋势异常"
        );
    }

    function renderGovernancePanels() {
        const governance = state.governanceSummary || {};
        const maintenance = state.maintenanceHealth || {};
        const activeModel = governance.active_model || {};
        renderCompactKpis("governance-kpis", [
            ["当前模型", activeModel.model_key || activeModel.name || "-", activeModel.version_code || "未同步"],
            ["版本数", governance.total_versions ?? 0, `灰度 ${governance.gray_rollouts ?? 0}`],
            ["评审通过", governance.approved_reviews ?? 0, `驳回 ${governance.rejected_reviews ?? 0}`],
            ["回滚事件", governance.rollback_events ?? 0, governance.latest_rollout?.rollout_code || "暂无"],
        ]);

        const healthList = document.getElementById("maintenance-health-list");
        if (healthList) {
            const tableCounts = maintenance.table_counts || {};
            const items = [
                { label: "数据库", detail: maintenance.database?.name || "-", status: maintenance.database?.status || "down" },
                { label: "Schema 标记", detail: maintenance.schema_marker_path || "-", status: maintenance.schema_marker_exists ? "ok" : "warn" },
                { label: "alerts / incidents", detail: `${tableCounts.alerts ?? 0} / ${tableCounts.incident_cases ?? 0}`, status: "ok" },
                { label: "devices / rules", detail: `${tableCounts.devices ?? 0} / ${tableCounts.rules ?? 0}`, status: "ok" },
                { label: "model versions", detail: `${tableCounts.model_versions ?? 0}`, status: Number(tableCounts.model_versions ?? 0) > 0 ? "ok" : "warn" },
            ];
            healthList.innerHTML = items.map((item) => `
                <div class="check-item">
                    <div>
                        <div class="feed-title">${escapeHtml(item.label)}</div>
                        <div class="feed-meta">${escapeHtml(item.detail)}</div>
                    </div>
                    ${textStatus(item.status)}
                </div>
            `).join("");
        }

        document.getElementById("rollout-events-table").innerHTML = buildRolloutEventsTable();
        document.getElementById("release-reviews-table").innerHTML = buildReleaseReviewsTable();
        document.getElementById("zone-responsibility-table").innerHTML = buildZoneResponsibilityTable();
        document.getElementById("cross-camera-table").innerHTML = buildCrossCameraTable();
        document.getElementById("team-score-history-table").innerHTML = buildTeamScoreHistoryTable();
    }

    function buildZoneResponsibilityTable() {
        if (!state.zoneResponsibilityProfiles.length) {
            return '<div class="empty-state compact">暂无区域责任档案</div>';
        }
        const rows = state.zoneResponsibilityProfiles.map((item) => `
            <tr>
                <td class="cell-code">${escapeHtml(item.zone_name || "-")}</td>
                <td><input class="mini-input" data-zone-team="${escapeHtml(item.zone_name || "")}" value="${escapeHtml(item.team_name || "")}" placeholder="责任班组"></td>
                <td><input class="mini-input" data-zone-owner="${escapeHtml(item.zone_name || "")}" value="${escapeHtml(item.owner_name || "")}" placeholder="责任人"></td>
                <td><input class="mini-input" data-zone-phone="${escapeHtml(item.zone_name || "")}" value="${escapeHtml(item.owner_phone || "")}" placeholder="联系电话"></td>
                <td><input class="mini-input" data-zone-wecom="${escapeHtml(item.zone_name || "")}" value="${escapeHtml(item.owner_wecom_userid || "")}" placeholder="企业微信 UserID"></td>
                <td>
                    <label class="check-row compact-check">
                        <input type="checkbox" data-zone-urgent="${escapeHtml(item.zone_name || "")}" ${item.urgent_notify_enabled ? "checked" : ""}>
                        <span>高危直达</span>
                    </label>
                </td>
                <td><button class="btn btn-secondary" data-zone-save="${escapeHtml(item.zone_name || "")}">保存</button></td>
            </tr>
        `).join("");
        setTimeout(bindZoneResponsibilityActions, 0);
        return `
            <table>
                <thead><tr><th>区域</th><th>责任班组</th><th>责任人</th><th>电话</th><th>企业微信</th><th>通知</th><th>操作</th></tr></thead>
                <tbody>${rows}</tbody>
            </table>
        `;
    }

    function bindZoneResponsibilityActions() {
        document.querySelectorAll("[data-zone-save]").forEach((button) => {
            button.onclick = async () => {
                const zoneName = button.dataset.zoneSave || "";
                const payload = {
                    zone_name: zoneName,
                    team_name: document.querySelector(`[data-zone-team="${zoneName}"]`)?.value?.trim() || "",
                    owner_name: document.querySelector(`[data-zone-owner="${zoneName}"]`)?.value?.trim() || "",
                    owner_phone: document.querySelector(`[data-zone-phone="${zoneName}"]`)?.value?.trim() || "",
                    owner_wecom_userid: document.querySelector(`[data-zone-wecom="${zoneName}"]`)?.value?.trim() || "",
                    urgent_notify_enabled: Boolean(document.querySelector(`[data-zone-urgent="${zoneName}"]`)?.checked),
                    notify_enabled: true,
                };
                try {
                    await apiCall("/api/platform/zone-responsibility-profiles", {
                        method: "POST",
                        body: JSON.stringify(payload),
                    });
                    showError("settings-msg", `已保存 ${zoneName} 责任映射`, 2500);
                    await Promise.all([loadGovernanceData(), loadIncidents()]);
                } catch (error) {
                    showError("settings-msg", `保存失败: ${error.message}`, 3000);
                }
            };
        });
    }

    function buildRolloutEventsTable() {
        if (!state.modelRolloutEvents.length) {
            return '<div class="empty-state compact">暂无模型发布记录</div>';
        }
        const rows = state.modelRolloutEvents.map((item) => `
            <tr>
                <td class="cell-code">${escapeHtml(item.rollout_code || "-")}</td>
                <td>${escapeHtml(item.target_model_key || "-")}<div class="feed-meta">${escapeHtml(item.model_name || "")}</div></td>
                <td>${escapeHtml(item.rollout_type || "-")}</td>
                <td>${textStatus(item.status || "planned")}</td>
                <td>${escapeHtml(item.executed_at || item.updated_at || "-")}</td>
            </tr>
        `).join("");
        return `
            <table>
                <thead><tr><th>编号</th><th>目标模型</th><th>类型</th><th>状态</th><th>时间</th></tr></thead>
                <tbody>${rows}</tbody>
            </table>
        `;
    }

    function buildReleaseReviewsTable() {
        if (!state.modelReleaseReviews.length) {
            return '<div class="empty-state compact">暂无发布评审</div>';
        }
        const rows = state.modelReleaseReviews.map((item) => `
            <tr>
                <td class="cell-code">${escapeHtml(item.review_code || "-")}</td>
                <td>${escapeHtml(item.model_key || "-")}</td>
                <td>${textStatus(item.decision || "pending")}</td>
                <td>${escapeHtml(item.reviewer || "-")}</td>
                <td>${escapeHtml(item.updated_at || "-")}</td>
            </tr>
        `).join("");
        return `
            <table>
                <thead><tr><th>评审编号</th><th>模型</th><th>结论</th><th>评审人</th><th>更新时间</th></tr></thead>
                <tbody>${rows}</tbody>
            </table>
        `;
    }

    function buildCrossCameraTable() {
        if (!state.crossCameraClusters.length) {
            return '<div class="empty-state compact">暂无跨镜头关联事件</div>';
        }
        const rows = state.crossCameraClusters.map((item) => `
            <tr>
                <td class="cell-code">${escapeHtml(item.cluster_code || "-")}</td>
                <td>${escapeHtml(item.zone_name || "-")}</td>
                <td>${escapeHtml(item.device_count ?? 0)}</td>
                <td>${escapeHtml(item.incident_count ?? 0)}</td>
                <td>${textStatus(item.status || "open")}</td>
            </tr>
        `).join("");
        return `
            <table>
                <thead><tr><th>聚类编号</th><th>区域</th><th>设备数</th><th>事件数</th><th>状态</th></tr></thead>
                <tbody>${rows}</tbody>
            </table>
        `;
    }

    function buildTeamScoreHistoryTable() {
        if (!state.teamScoreHistory.length) {
            return '<div class="empty-state compact">暂无班组历史快照</div>';
        }
        const rows = state.teamScoreHistory.map((item) => `
            <tr>
                <td>${escapeHtml(item.snapshot_date || "-")}</td>
                <td>${escapeHtml(item.team_name || "-")}</td>
                <td>${escapeHtml(item.score ?? 0)}</td>
                <td>${escapeHtml(item.level || "-")}</td>
                <td>${escapeHtml(item.closure_rate ?? 0)}%</td>
            </tr>
        `).join("");
        return `
            <table>
                <thead><tr><th>日期</th><th>班组</th><th>得分</th><th>等级</th><th>关闭率</th></tr></thead>
                <tbody>${rows}</tbody>
            </table>
        `;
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
            const isActive = String(incident.id) === String(state.selectedIncidentId);
            return `
                <tr class="${isActive ? "table-row-active" : ""}">
                    <td class="cell-code">${escapeHtml(incident.incident_code)}</td>
                    <td>${escapeHtml(incident.title)}<div class="feed-meta">${escapeHtml(incident.description || "")}</div></td>
                    <td>${labelType(incident.violation_type)}</td>
                    <td>${severityTag(incident.severity)}</td>
                    <td>${escapeHtml(incident.source_device_code)}</td>
                    <td>${escapeHtml(incident.zone_name || "-")}</td>
                    <td>${textStatus(incident.review_status || "pending_review")}</td>
                    <td>
                        <select class="mini-select" data-incident-status="${incident.id}">
                            <option value="new" ${incident.status === "new" ? "selected" : ""}>new</option>
                            <option value="acknowledged" ${incident.status === "acknowledged" ? "selected" : ""}>acknowledged</option>
                            <option value="resolved" ${incident.status === "resolved" ? "selected" : ""}>resolved</option>
                            <option value="closed" ${incident.status === "closed" ? "selected" : ""}>closed</option>
                        </select>
                    </td>
                    <td><input class="mini-input" data-incident-owner="${incident.id}" value="${escapeHtml(incident.owner_name || "")}" placeholder="处理人"><div class="feed-meta">${escapeHtml(incident.responsible_team || "-")}</div></td>
                    <td><input class="mini-input" data-incident-note="${incident.id}" value="${escapeHtml(incident.action_notes || "")}" placeholder="处理意见"></td>
                    <td>
                        ${imageUrl ? `<a href="${imageUrl}" target="_blank"><img src="${imageUrl}" class="archive-thumb" alt="snapshot"></a>` : "-"}
                    </td>
                    <td>
                        <div class="inline-actions">
                            <button class="btn btn-secondary" data-incident-open="${incident.id}">查看</button>
                            <button class="btn btn-secondary" data-incident-save="${incident.id}">更新</button>
                        </div>
                    </td>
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
                        <th>审核</th>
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
                state.selectedIncidentId = id;
                await Promise.all([loadIncidents(), loadOverviewData(), loadAuditLogs()]);
            });
        });

        document.querySelectorAll("[data-incident-open]").forEach((button) => {
            button.addEventListener("click", async () => {
                state.selectedIncidentId = button.dataset.incidentOpen;
                renderIncidents();
                await loadIncidentWorkbench();
            });
        });
    }

    function renderIncidentWorkbench() {
        const incident = getSelectedIncident();
        const summaryEl = document.getElementById("incident-detail-summary");
        if (!incident) {
            summaryEl.textContent = "当前没有可处理的事件工单。";
            renderCompactKpis("incident-closure-kpis", []);
            document.getElementById("incident-timeline").innerHTML = '<div class="empty-state compact">暂无时间线</div>';
            document.getElementById("incident-accountability-chain").innerHTML = '<div class="empty-state compact">暂无责任链数据</div>';
            document.getElementById("incident-review-queue").innerHTML = '<div class="empty-state compact">暂无待复核样本</div>';
            document.getElementById("incident-corrective-table").innerHTML = '<div class="empty-state compact">暂无整改任务</div>';
            document.getElementById("incident-verification-table").innerHTML = '<div class="empty-state compact">暂无复核任务</div>';
            document.getElementById("incident-dispatch-table").innerHTML = '<div class="empty-state compact">暂无调度建议</div>';
            document.getElementById("incident-escalation-table").innerHTML = '<div class="empty-state compact">暂无责任升级</div>';
            return;
        }

        summaryEl.textContent = `${incident.incident_code} | ${incident.title} | ${labelType(incident.violation_type)} | 审核 ${incident.review_status || "pending_review"} | 状态 ${incident.status || "new"} | 责任班组 ${incident.responsible_team || incident.zone_name || "待分配"} | 责任人 ${incident.owner_name || incident.suggested_owner || "待分配"}${incident.owner_phone ? ` | 电话 ${incident.owner_phone}` : ""}${incident.agent_summary ? `\n${incident.agent_summary}` : ""}${incident.suggested_actions ? `\n整改建议：${incident.suggested_actions}` : ""}`;

        const chain = state.incidentAccountability || {};
        const gate = chain.closure_gate || {};
        renderCompactKpis("incident-closure-kpis", [
            ["事件状态", incident.status || "new", incident.severity || "medium"],
            ["整改任务", state.correctiveActions.length, gate.has_corrective_action ? "已生成" : "待生成"],
            ["复核任务", state.verificationReviews.length, gate.has_verification_review ? "已生成" : "待生成"],
            ["闭环闸门", gate.can_close ? "可关闭" : "未通过", "采集-识别-告警-AI分析-处置-复盘"],
        ]);

        const timelineItems = state.incidentTimeline || [];
        document.getElementById("incident-timeline").innerHTML = timelineItems.length ? timelineItems.map((item) => `
            <div class="timeline-item">
                <div class="timeline-meta">
                    <span>${escapeHtml(item.kind || "event")}</span>
                    <span>${escapeHtml(item.timestamp || "-")}</span>
                </div>
                <div class="timeline-title">${escapeHtml(item.title || "-")}</div>
                <div class="timeline-detail">${escapeHtml(item.detail || "")}</div>
            </div>
        `).join("") : '<div class="empty-state compact">暂无时间线</div>';

        renderMetricList(
            "incident-accountability-chain",
            (chain.responsibility_chain || []).map((item) => ({
                title: `${item.role || "owner"} · ${item.owner || "未分配"}`,
                meta: [item.action_code, item.review_code, item.due_at].filter(Boolean).join(" | "),
                value: item.status || "-",
            })),
            "暂无责任链数据"
        );

        renderMetricList(
            "incident-review-queue",
            state.reviewQueue.slice(0, 6).map((item) => ({
                title: `${item.incident_code || "-"} · ${labelType(item.violation_type)}`,
                meta: `${item.zone_name || "-"} | conf ${Number(item.detection_confidence || 0).toFixed(2)}`,
                value: item.review_status || "pending_review",
            })),
            "暂无待复核样本"
        );

        document.getElementById("incident-corrective-table").innerHTML = buildCorrectiveTable();
        document.getElementById("incident-verification-table").innerHTML = buildVerificationTable();
        document.getElementById("incident-dispatch-table").innerHTML = buildDispatchTable();
        document.getElementById("incident-escalation-table").innerHTML = buildEscalationTable();
        bindIncidentWorkbenchActions();
    }

    function buildCorrectiveTable() {
        if (!state.correctiveActions.length) {
            return '<div class="empty-state compact">暂无整改任务，点击“生成整改任务”即可基于当前事件补齐。</div>';
        }
        const rows = state.correctiveActions.map((item) => `
            <tr>
                <td class="cell-code">${escapeHtml(item.action_code || "-")}</td>
                <td>${escapeHtml(item.title || "-")}<div class="feed-meta">${escapeHtml(item.root_cause || "")}</div></td>
                <td>
                    <select class="mini-select" data-corrective-status="${item.id}">
                        <option value="open" ${item.status === "open" ? "selected" : ""}>open</option>
                        <option value="in_progress" ${item.status === "in_progress" ? "selected" : ""}>in_progress</option>
                        <option value="completed" ${item.status === "completed" ? "selected" : ""}>completed</option>
                        <option value="closed" ${item.status === "closed" ? "selected" : ""}>closed</option>
                    </select>
                </td>
                <td><input class="mini-input" data-corrective-assignee="${item.id}" value="${escapeHtml(item.assignee || "")}" placeholder="责任人"></td>
                <td><input class="mini-input" data-corrective-measures="${item.id}" value="${escapeHtml(item.measures_text || "")}" placeholder="整改措施"></td>
                <td>${escapeHtml(item.due_at || "-")}</td>
                <td><button class="btn btn-secondary" data-corrective-save="${item.id}">保存</button></td>
            </tr>
        `).join("");
        return `
            <table>
                <thead>
                    <tr>
                        <th>整改编号</th>
                        <th>任务</th>
                        <th>状态</th>
                        <th>责任人</th>
                        <th>整改措施</th>
                        <th>到期时间</th>
                        <th>操作</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
        `;
    }

    function buildVerificationTable() {
        if (!state.verificationReviews.length) {
            return '<div class="empty-state compact">暂无复核任务，整改完成后可生成复核任务。</div>';
        }
        const rows = state.verificationReviews.map((item) => `
            <tr>
                <td class="cell-code">${escapeHtml(item.review_code || "-")}</td>
                <td>${escapeHtml(item.corrective_title || item.action_code || "-")}</td>
                <td>
                    <select class="mini-select" data-verification-result="${item.id}">
                        <option value="pending" ${item.result === "pending" ? "selected" : ""}>pending</option>
                        <option value="passed" ${item.result === "passed" ? "selected" : ""}>passed</option>
                        <option value="rejected" ${item.result === "rejected" ? "selected" : ""}>rejected</option>
                    </select>
                </td>
                <td><input class="mini-input" data-verification-reviewer="${item.id}" value="${escapeHtml(item.reviewer || "")}" placeholder="复核人"></td>
                <td><input class="mini-input" data-verification-score="${item.id}" value="${escapeHtml(item.score ?? 0)}" placeholder="评分"></td>
                <td><input class="mini-input" data-verification-note="${item.id}" value="${escapeHtml(item.evidence_note || "")}" placeholder="证据说明"></td>
                <td><button class="btn btn-secondary" data-verification-save="${item.id}">保存</button></td>
            </tr>
        `).join("");
        return `
            <table>
                <thead>
                    <tr>
                        <th>复核编号</th>
                        <th>关联整改</th>
                        <th>结果</th>
                        <th>复核人</th>
                        <th>评分</th>
                        <th>证据说明</th>
                        <th>操作</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
        `;
    }

    function buildDispatchTable() {
        if (!state.dispatchRecommendations.length) {
            return '<div class="empty-state compact">暂无调度建议，可按事件风险自动推荐应急资源。</div>';
        }
        const rows = state.dispatchRecommendations.map((item) => `
            <tr>
                <td class="cell-code">${escapeHtml(item.recommendation_code || "-")}</td>
                <td>${escapeHtml(item.primary_resource_name || "-")}<div class="feed-meta">${escapeHtml(item.backup_resource_name || "无备用资源")}</div></td>
                <td>${severityTag(item.priority || "medium")}</td>
                <td>${escapeHtml(item.dispatch_score ?? "-")}</td>
                <td>${escapeHtml(item.rationale_text || "-")}</td>
                <td>
                    <select class="mini-select" data-dispatch-status="${item.id}">
                        <option value="open" ${item.status === "open" ? "selected" : ""}>open</option>
                        <option value="confirmed" ${item.status === "confirmed" ? "selected" : ""}>confirmed</option>
                        <option value="closed" ${item.status === "closed" ? "selected" : ""}>closed</option>
                    </select>
                </td>
                <td><button class="btn btn-secondary" data-dispatch-save="${item.id}">保存</button></td>
            </tr>
        `).join("");
        return `
            <table>
                <thead>
                    <tr>
                        <th>建议编号</th>
                        <th>主备资源</th>
                        <th>优先级</th>
                        <th>得分</th>
                        <th>推荐理由</th>
                        <th>状态</th>
                        <th>操作</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
        `;
    }

    function buildEscalationTable() {
        if (!state.accountabilityEscalations.length) {
            return '<div class="empty-state compact">暂无责任升级项，系统会对逾期整改和逾期复核自动拉起追踪。</div>';
        }
        const rows = state.accountabilityEscalations.map((item) => `
            <tr>
                <td class="cell-code">${escapeHtml(item.escalation_code || "-")}</td>
                <td>${escapeHtml(item.owner_name || "-")}<div class="feed-meta">${escapeHtml(item.action_required || "")}</div></td>
                <td>${severityTag(item.severity || "medium")}</td>
                <td>${escapeHtml(item.reason_text || "-")}</td>
                <td>${escapeHtml(item.due_at || "-")}</td>
                <td>
                    <select class="mini-select" data-escalation-status="${item.id}">
                        <option value="open" ${item.status === "open" ? "selected" : ""}>open</option>
                        <option value="tracking" ${item.status === "tracking" ? "selected" : ""}>tracking</option>
                        <option value="closed" ${item.status === "closed" ? "selected" : ""}>closed</option>
                    </select>
                </td>
                <td><button class="btn btn-secondary" data-escalation-save="${item.id}">保存</button></td>
            </tr>
        `).join("");
        return `
            <table>
                <thead>
                    <tr>
                        <th>升级编号</th>
                        <th>责任人</th>
                        <th>等级</th>
                        <th>原因</th>
                        <th>处理时限</th>
                        <th>状态</th>
                        <th>操作</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
        `;
    }

    function bindIncidentWorkbenchActions() {
        document.querySelectorAll("[data-corrective-save]").forEach((button) => {
            button.addEventListener("click", async () => {
                const id = button.dataset.correctiveSave;
                await apiCall(`/api/platform/corrective-actions/${id}`, {
                    method: "PATCH",
                    body: JSON.stringify({
                        status: document.querySelector(`[data-corrective-status="${id}"]`).value,
                        assignee: document.querySelector(`[data-corrective-assignee="${id}"]`).value,
                        measures_text: document.querySelector(`[data-corrective-measures="${id}"]`).value,
                    }),
                });
                await Promise.all([loadIncidentWorkbench(), loadAuditLogs(), loadOverviewData()]);
            });
        });

        document.querySelectorAll("[data-verification-save]").forEach((button) => {
            button.addEventListener("click", async () => {
                const id = button.dataset.verificationSave;
                await apiCall(`/api/platform/verification-reviews/${id}`, {
                    method: "PATCH",
                    body: JSON.stringify({
                        result: document.querySelector(`[data-verification-result="${id}"]`).value,
                        reviewer: document.querySelector(`[data-verification-reviewer="${id}"]`).value,
                        score: Number(document.querySelector(`[data-verification-score="${id}"]`).value || 0),
                        evidence_note: document.querySelector(`[data-verification-note="${id}"]`).value,
                    }),
                });
                await Promise.all([loadIncidents(), loadAuditLogs(), loadOverviewData()]);
            });
        });

        document.querySelectorAll("[data-dispatch-save]").forEach((button) => {
            button.addEventListener("click", async () => {
                const id = button.dataset.dispatchSave;
                await apiCall(`/api/platform/dispatch-recommendations/${id}`, {
                    method: "PATCH",
                    body: JSON.stringify({
                        status: document.querySelector(`[data-dispatch-status="${id}"]`).value,
                    }),
                });
                await Promise.all([loadIncidentWorkbench(), loadAuditLogs()]);
            });
        });

        document.querySelectorAll("[data-escalation-save]").forEach((button) => {
            button.addEventListener("click", async () => {
                const id = button.dataset.escalationSave;
                await apiCall(`/api/platform/accountability-escalations/${id}`, {
                    method: "PATCH",
                    body: JSON.stringify({
                        status: document.querySelector(`[data-escalation-status="${id}"]`).value,
                    }),
                });
                await Promise.all([loadIncidentWorkbench(), loadAuditLogs()]);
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

    async function refreshIncidentSuggestion() {
        const incident = ensureSelectedIncident();
        if (!incident) return;
        await apiCall(`/api/platform/incidents/${incident.id}/refresh-suggestion`, { method: "POST", body: JSON.stringify({ incident_id: Number(incident.id) }) });
        await Promise.all([loadIncidents(), loadAuditLogs()]);
    }

    async function reviewIncident(approved) {
        const incident = ensureSelectedIncident();
        if (!incident) return;
        const reviewer = window.prompt("审核人", incident.owner_name || "Safety Supervisor") || "";
        const note = window.prompt(approved ? "通过说明" : "驳回原因", approved ? "确认告警有效，进入处置流程。" : "疑似误报，需要人工复核。") || "";
        await apiCall(`/api/platform/incidents/${incident.id}/review`, {
            method: "POST",
            body: JSON.stringify({ approved, reviewer, note }),
        });
        await Promise.all([loadIncidents(), loadOverviewData(), loadAuditLogs()]);
    }

    async function syncIncidentCorrectiveAction() {
        const incident = ensureSelectedIncident();
        if (!incident) return;
        await apiCall(`/api/platform/incidents/${incident.id}/corrective-action`, { method: "POST" });
        await Promise.all([loadIncidentWorkbench(), loadAuditLogs()]);
    }

    async function syncIncidentVerificationReview() {
        const incident = ensureSelectedIncident();
        if (!incident) return;
        await apiCall(`/api/platform/incidents/${incident.id}/verification-review`, { method: "POST" });
        await Promise.all([loadIncidentWorkbench(), loadAuditLogs()]);
    }

    async function syncIncidentDispatchRecommendation() {
        const incident = ensureSelectedIncident();
        if (!incident) return;
        await apiCall(`/api/platform/incidents/${incident.id}/dispatch-recommendation`, { method: "POST" });
        await Promise.all([loadIncidentWorkbench(), loadAuditLogs()]);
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

    function setMaintenanceResult(message, tone = "") {
        const el = document.getElementById("maintenance-result");
        if (!el) return;
        el.className = `probe-result ${tone}`.trim();
        el.textContent = message;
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
            await loadGovernanceData();
        } catch (error) {
            showError("settings-msg", `切换失败: ${error.message}`, 3000);
        }
    }

    async function syncModelRegistry() {
        showError("settings-msg", "正在同步模型注册表...", 0);
        try {
            const data = await apiCall("/api/platform/model-versions/sync", {
                method: "POST",
                body: JSON.stringify({ activate_current: true }),
            });
            showError("settings-msg", `已同步 ${data.data?.synced?.length || 0} 个模型版本`, 3000);
            await Promise.all([loadModels(), loadGovernanceData(), loadAuditLogs()]);
        } catch (error) {
            showError("settings-msg", `同步失败: ${error.message}`, 3000);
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
            await Promise.all([loadSettings(), loadSystemReadiness(), loadAIStatus(), loadVideoSummary(), loadGovernanceData()]);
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

    async function previewMaintenanceRun() {
        setMaintenanceResult("正在生成维护预演结果...");
        try {
            const data = await apiCall("/api/platform/maintenance/run", {
                method: "POST",
                body: JSON.stringify({
                    seed_platform: true,
                    seed_templates: true,
                    sync_incidents: true,
                    operator_name: "console",
                    dry_run: true,
                }),
            });
            setMaintenanceResult(JSON.stringify(data.data || {}, null, 2), "ok");
            await loadGovernanceData();
        } catch (error) {
            setMaintenanceResult(`维护预演失败：${error.message}`, "danger");
        }
    }

    async function runIncidentSyncMaintenance() {
        setMaintenanceResult("正在补齐历史告警到事件工单...");
        try {
            const data = await apiCall("/api/platform/maintenance/run", {
                method: "POST",
                body: JSON.stringify({
                    sync_incidents: true,
                    operator_name: "console",
                    dry_run: false,
                    confirm_high_risk: true,
                }),
            });
            setMaintenanceResult(JSON.stringify(data.data || {}, null, 2), "ok");
            await Promise.all([loadIncidents(), loadOverviewData(), loadCommandCenterData(), loadGovernanceData(), loadAuditLogs()]);
        } catch (error) {
            setMaintenanceResult(`补齐失败：${error.message}`, "danger");
        }
    }

    async function runOverdueScan() {
        setMaintenanceResult("正在运行超时事件扫描...");
        try {
            const data = await apiCall("/api/platform/risk-engine/run-overdue-scan", { method: "POST" });
            setMaintenanceResult(JSON.stringify(data.data || {}, null, 2), "ok");
            await Promise.all([loadIncidents(), loadOverviewData(), loadCommandCenterData(), loadAuditLogs()]);
        } catch (error) {
            setMaintenanceResult(`扫描失败：${error.message}`, "danger");
        }
    }

    async function runCrossCameraScan() {
        setMaintenanceResult("正在运行跨镜头聚类...");
        try {
            const data = await apiCall("/api/platform/cross-camera-clusters/run-scan?window_hours=24&bucket_minutes=10", { method: "POST" });
            setMaintenanceResult(JSON.stringify(data.data || {}, null, 2), "ok");
            await Promise.all([loadGovernanceData(), loadAuditLogs()]);
        } catch (error) {
            setMaintenanceResult(`聚类失败：${error.message}`, "danger");
        }
    }

    async function runAccountabilityScan() {
        setMaintenanceResult("正在运行责任追踪扫描...");
        try {
            const data = await apiCall("/api/platform/accountability-escalations/run-scan", { method: "POST" });
            setMaintenanceResult(JSON.stringify(data.data || {}, null, 2), "ok");
            await Promise.all([loadIncidentWorkbench(), loadGovernanceData(), loadAuditLogs()]);
        } catch (error) {
            setMaintenanceResult(`责任扫描失败：${error.message}`, "danger");
        }
    }

    async function snapshotTeamScores() {
        setMaintenanceResult("正在生成班组评分快照...");
        try {
            const data = await apiCall("/api/platform/team-safety-scores/snapshot", { method: "POST" });
            setMaintenanceResult(JSON.stringify(data.data || {}, null, 2), "ok");
            await Promise.all([loadGovernanceData(), loadCommandCenterData(), loadAuditLogs()]);
        } catch (error) {
            setMaintenanceResult(`生成快照失败：${error.message}`, "danger");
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
    const deepLinkToken = new URLSearchParams(window.location.search).get("token");
    if (deepLinkToken) {
        state.token = deepLinkToken;
        sessionStorage.setItem("workshopSafetyToken", state.token);
    }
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
