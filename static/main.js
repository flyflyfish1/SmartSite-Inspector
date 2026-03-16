document.addEventListener("DOMContentLoaded", () => {
    // --- 1. Audio Setup ---
    const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    function playSiren() {
        if (audioCtx.state === 'suspended') audioCtx.resume();
        const osc = audioCtx.createOscillator();
        const gain = audioCtx.createGain();
        osc.connect(gain);
        gain.connect(audioCtx.destination);
        osc.type = 'square';
        osc.frequency.setValueAtTime(800, audioCtx.currentTime);
        osc.frequency.exponentialRampToValueAtTime(1200, audioCtx.currentTime + 0.3);
        osc.frequency.exponentialRampToValueAtTime(800, audioCtx.currentTime + 0.6);
        gain.gain.setValueAtTime(0.1, audioCtx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.01, audioCtx.currentTime + 0.8);
        osc.start();
        osc.stop(audioCtx.currentTime + 0.8);
    }

    // --- 2. Login Flow ---
    const loginOverlay = document.getElementById("login-overlay");
    const appContainer = document.getElementById("app-container");
    const btnLogin = document.getElementById("btn-login");

    // Always clear stale token and force manual login
    localStorage.removeItem("adminToken");

    btnLogin.addEventListener("click", async () => {
        const user = document.getElementById("login-user").value;
        const pass = document.getElementById("login-pass").value;
        const err = document.getElementById("login-error");

        try {
            const res = await fetch("/api/login", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ username: user, password: pass })
            });
            const data = await res.json();
            if (data.status === "success") {
                localStorage.setItem("adminToken", data.token);
                doLoginSuccess();
            } else {
                err.innerText = data.message;
            }
        } catch (e) { err.innerText = "Network Error"; }
    });

    document.getElementById("btn-logout").addEventListener("click", () => {
        localStorage.removeItem("adminToken");
        location.reload();
    });

    let appInited = false;
    function doLoginSuccess() {
        loginOverlay.classList.remove("active");
        appContainer.classList.remove("hidden");
        if (!appInited) { appInited = true; initApp(); }
    }

    // ── 统一 API 请求封装（自动注入 Authorization 头）────────────────
    function getToken() { return localStorage.getItem("adminToken") || ""; }
    function getSessionId() {
        let sid = localStorage.getItem("aiSessionId");
        if (!sid) {
            sid = `sess_${Date.now()}_${Math.random().toString(36).slice(2,8)}`;
            localStorage.setItem("aiSessionId", sid);
        }
        return sid;
    }
    function setSessionId(sid) {
        localStorage.setItem("aiSessionId", sid);
    }
    function newSessionId() {
        const sid = `sess_${Date.now()}_${Math.random().toString(36).slice(2,8)}`;
        localStorage.setItem("aiSessionId", sid);
        return sid;
    }
    async function apiCall(url, options = {}) {
        options.headers = options.headers || {};
        options.headers["Authorization"] = `Bearer ${getToken()}`;
        return fetch(url, options);
    }

    // --- 3. Navigation ---
    function switchSection(targetId) {
        // Hide all sections, show only target
        document.querySelectorAll(".page-section").forEach(sec => sec.classList.remove("active"));
        const target = document.getElementById(targetId);
        if (target) target.classList.add("active");

        // Update nav highlight
        document.querySelectorAll(".nav-item").forEach(n => {
            n.classList.toggle("active", n.getAttribute("data-target") === targetId);
        });

        // Trigger ECharts resize when dashboard is shown
        if (targetId === "sec-dashboard") {
            setTimeout(() => {
                if (window.echartsInstances) window.echartsInstances.forEach(c => c.resize());
                fetchStats();
            }, 50);
        }
        // Refresh history when history tab opened
        if (targetId === "sec-history") fetchAlerts();
    }

    document.querySelectorAll(".nav-item").forEach(item => {
        item.addEventListener("click", () => switchSection(item.getAttribute("data-target")));
    });

    // --- 4. Main App Logic ---
    let lastAlertCount = 0;

    function initApp() {
        setupCanvas();
        fetchAlerts();
        fetchStats();
        setInterval(fetchAlerts, 2000);
        setupUploader();
        loadModelList(); // 登录后立即加载模型列表
        loadAISessions(); // 加载会话列表
    }

    // --- 5. 离线文件上传检测 ---
    function setupUploader() {
        const fileInput = document.getElementById("file-input");
        const btnSelect = document.getElementById("btn-select-file");
        const uploadZone = document.getElementById("upload-zone");
        if (!fileInput || !btnSelect) return;

        btnSelect.addEventListener("click", () => fileInput.click());
        fileInput.addEventListener("change", () => {
            if (fileInput.files[0]) runDetection(fileInput.files[0]);
        });

        // 拖拽支持
        uploadZone.addEventListener("dragover", e => { e.preventDefault(); uploadZone.classList.add("drag-over"); });
        uploadZone.addEventListener("dragleave", () => uploadZone.classList.remove("drag-over"));
        uploadZone.addEventListener("drop", e => {
            e.preventDefault();
            uploadZone.classList.remove("drag-over");
            if (e.dataTransfer.files[0]) runDetection(e.dataTransfer.files[0]);
        });
    }

    async function runDetection(file) {
        const status = document.getElementById("detect-status");
        const output = document.getElementById("detect-output");
        const info = document.getElementById("detect-info");
        const imgEl = document.getElementById("result-image");
        const vidEl = document.getElementById("result-video");
        const vidSrc = document.getElementById("result-video-src");
        const dlBtn = document.getElementById("btn-download");

        // 显示 loading 状态
        output.style.display = "none";
        status.style.display = "flex";
        status.innerHTML = `<span class="detect-status-icon spin">⚙️</span><p>AI 正在分析 <b>${file.name}</b>，请稍候...</p>`;

        const formData = new FormData();
        formData.append("file", file);

        try {
            const res = await apiCall("/api/upload", { method: "POST", body: formData });
            const data = await res.json();

            if (data.status === "success") {
                status.style.display = "none";
                output.style.display = "block";

                if (data.type === "image") {
                    info.innerHTML = `<span class="badge">图片检测完成</span>  共检测到 <b>${data.detections}</b> 个目标`;
                    imgEl.src = data.output_url + "?t=" + Date.now();
                    imgEl.style.display = "block";
                    vidEl.style.display = "none";
                    dlBtn.href = data.output_url;
                    dlBtn.download = "result_image.jpg";
                } else {
                    info.innerHTML = `<span class="badge">视频检测完成</span>  共处理 <b>${data.frames}</b> 帧 · 检测到 <b>${data.detections}</b> 次目标`;
                    vidSrc.src = data.output_url + "?t=" + Date.now();
                    vidEl.load();
                    vidEl.style.display = "block";
                    imgEl.style.display = "none";
                    dlBtn.href = data.output_url;
                    dlBtn.download = "result_video.mp4";
                }
                dlBtn.style.display = "inline-block";
            } else {
                status.innerHTML = `<span class="detect-status-icon">❌</span><p>检测失败：${data.message}</p>`;
            }
        } catch (e) {
            status.innerHTML = `<span class="detect-status-icon">❌</span><p>上传出错，请检查网络连接</p>`;
        }
    }

    // --- Stats & ECharts ---
    window.echartsInstances = [];
    async function fetchStats() {
        try {
            const res = await apiCall("/api/stats");
            const data = await res.json();
            if (data.status === "success") {
                renderCharts(data.data);
                updateKpis(data.data);
            }
        } catch (e) { console.error("Stats error", e); }
    }

    function updateKpis(stats) {
        const todayEl = document.getElementById("kpi-today");
        const weekEl = document.getElementById("kpi-7d");
        const peakEl = document.getElementById("kpi-peak");
        const topEl = document.getElementById("kpi-top");

        const daily = stats.daily || [];
        const total7d = daily.reduce((s, d) => s + (d.count || 0), 0);
        const peak = daily.reduce((m, d) => Math.max(m, d.count || 0), 0);
        const today = daily.length ? daily[daily.length - 1].count || 0 : 0;

        const byType = stats.by_type || {};
        const topType = Object.entries(byType).sort((a, b) => (b[1]||0) - (a[1]||0))[0];
        const topLabel = topType ? `${(TYPE_MAP[topType[0]] || topType[0])} (${topType[1]})` : "-";

        if (todayEl) todayEl.textContent = today;
        if (weekEl) weekEl.textContent = total7d;
        if (peakEl) peakEl.textContent = peak;
        if (topEl) topEl.textContent = topLabel;
    }

    function renderCharts(stats) {
        const pieDom = document.getElementById("chart-pie");
        const lineDom = document.getElementById("chart-line");
        if (!pieDom || !lineDom) return;

        let pieChart = echarts.getInstanceByDom(pieDom) || echarts.init(pieDom);
        let lineChart = echarts.getInstanceByDom(lineDom) || echarts.init(lineDom);

        if (!window.echartsInstances.length) {
            window.echartsInstances.push(pieChart, lineChart);
            window.addEventListener('resize', () => { pieChart.resize(); lineChart.resize(); });
        }

        // Pie Chart Configuration
        const pieData = Object.entries(stats.by_type).map(([name, value]) => ({ name, value }));
        pieChart.setOption({
            tooltip: { trigger: 'item' },
            legend: { top: '5%', left: 'center', textStyle: { color: '#fff' } },
            series: [{
                type: 'pie', radius: ['40%', '70%'],
                itemStyle: { borderRadius: 5, borderColor: '#000', borderWidth: 2 },
                label: { show: false },
                data: pieData,
                color: ['#ff2a2a', '#ff9900', '#00d1ff']
            }]
        });

        // Line Chart Configuration
        const days = stats.daily.map(d => d.date);
        const counts = stats.daily.map(d => d.count);
        lineChart.setOption({
            tooltip: { trigger: 'axis' },
            xAxis: { type: 'category', data: days, axisLabel: { color: '#8fa3b8' } },
            yAxis: { type: 'value', axisLabel: { color: '#8fa3b8' }, splitLine: { lineStyle: { color: 'rgba(255,255,255,0.1)' } } },
            series: [{
                data: counts, type: 'bar',
                itemStyle: { color: '#00d1ff', borderRadius: [4, 4, 0, 0] }
            }]
        });
    }

    // --- Alerts List & History Grid ---
    async function fetchAlerts() {
        try {
            const res = await apiCall("/api/alerts");
            const data = await res.json();
            if (data.status === "success") {
                if (data.data.length > lastAlertCount) {
                    if (lastAlertCount > 0) playSiren();
                    lastAlertCount = data.data.length;
                    document.getElementById("live-alert-count").innerText = lastAlertCount;
                }
                renderLiveAlerts(data.data.slice(0, 10)); // Just recent 10 for sidebar
                renderHistoryGrid(data.data); // All for history page
                renderDashboardRecent(data.data.slice(0, 6));
            }
        } catch (e) {
            console.error("Alert fetch failed", e);
        }
    }

    function renderDashboardRecent(alerts) {
        const box = document.getElementById("dashboard-recent");
        if (!box) return;
        if (!alerts.length) {
            box.innerHTML = `<div class="ai-history-empty">暂无记录</div>`;
            return;
        }
        box.innerHTML = alerts.map(a => {
            const ts = (a.timestamp || "").replace("T", " ").substring(0, 19);
            const desc = (a.description || "").slice(0, 60);
            return `<div class="recent-item">
                <div class="recent-title">${desc || "违规记录"}</div>
                <div class="recent-time">${ts}</div>
            </div>`;
        }).join("");
    }

    function renderLiveAlerts(alerts) {
        const list = document.getElementById("alerts-list");
        list.innerHTML = "";
        alerts.forEach(a => {
            const div = document.createElement("div");
            div.className = "alert-card";
            div.innerHTML = `
                <span class="alert-time">${a.timestamp}</span>
                <span class="alert-desc">${a.description}</span>
            `;
            list.appendChild(div);
        });
    }

    let historyPage = 0;
    const PAGE_SIZE = 12;
    let allAlerts = [];

    function renderHistoryGrid(alerts) {
        allAlerts = alerts;
        historyPage = 0;
        // 更新标题旁的总数角标
        const badge = document.getElementById("history-total-badge");
        if (badge) badge.textContent = alerts.length ? `（共 ${alerts.length} 条）` : "";
        renderHistoryPage();
    }

    function renderHistoryPage() {
        const grid = document.getElementById("history-grid");
        if (!grid) return;

        const start = historyPage * PAGE_SIZE;
        const pageAlerts = allAlerts.slice(start, start + PAGE_SIZE);
        const total = allAlerts.length;
        const maxPage = Math.ceil(total / PAGE_SIZE) || 1;

        if (total === 0) {
            grid.innerHTML = `<div style="grid-column:1/-1;text-align:center;color:#4a5c75;padding:3rem;">暂无违章记录</div>`;
            return;
        }

        // 表格垃布局（替代图片网格）
        let rows = pageAlerts.map((a, i) => {
            const cleanPath = a.image_path.replace(/\\/g, '/');
            const imgUrl = cleanPath.startsWith('/') ? cleanPath : '/' + cleanPath;

            let badge = "⚠️ 安全违规", badgeColor = "#f59e0b";
            if (a.description.includes("安全帽") || a.description.includes("Helmet")) {
                badge = "⛑️ 未戴安全帽"; badgeColor = "#ef4444";
            } else if (a.description.includes("工作服") || a.description.includes("Vest")) {
                badge = "🦺 未穿工作服"; badgeColor = "#f97316";
            } else if (a.description.includes("火") || a.description.includes("Fire")) {
                badge = "🔥 明火告警"; badgeColor = "#dc2626";
            } else if (a.description.includes("烟") || a.description.includes("Smoke")) {
                badge = "💨 烟雾告警"; badgeColor = "#6b7280";
            }

            const ts = (a.timestamp || "").replace("T", " ").substring(0, 19);
            const rowBg = i % 2 === 0 ? "rgba(255,255,255,0.02)" : "transparent";

            return `
            <tr style="border-bottom:1px solid var(--border-color);background:${rowBg};">
                <td style="padding:8px 12px;width:90px;">
                    <img src="${imgUrl}" style="width:80px;height:55px;object-fit:cover;border-radius:4px;cursor:pointer;"
                         loading="lazy" onerror="this.style.opacity='0.2'"
                         onclick="window.open('${imgUrl}','_blank')" title="点击放大">
                </td>
                <td style="padding:8px 12px;white-space:nowrap;">
                    <span style="background:${badgeColor};color:#fff;font-size:0.72rem;
                                 padding:2px 8px;border-radius:20px;font-weight:600;">
                        ${badge}
                    </span>
                </td>
                <td style="padding:8px 12px;font-size:0.82rem;color:#00e5ff;font-family:var(--font-mono);white-space:nowrap;">
                    ${ts}
                </td>
                <td style="padding:8px 12px;font-size:0.83rem;color:#8fa3b8;">
                    ${a.description}
                </td>
            </tr>`;
        }).join("");

        grid.innerHTML = `
        <div style="grid-column:1/-1;overflow-x:auto;">
            <table style="width:100%;border-collapse:collapse;">
                <thead>
                    <tr style="border-bottom:2px solid var(--border-color);">
                        <th style="padding:10px 12px;text-align:left;color:#4a5c75;font-size:0.8rem;font-weight:600;">抓拍</th>
                        <th style="padding:10px 12px;text-align:left;color:#4a5c75;font-size:0.8rem;font-weight:600;">违规类型</th>
                        <th style="padding:10px 12px;text-align:left;color:#4a5c75;font-size:0.8rem;font-weight:600;">发生时间</th>
                        <th style="padding:10px 12px;text-align:left;color:#4a5c75;font-size:0.8rem;font-weight:600;">详细描述</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
            <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 0;margin-top:4px;">
                <span style="color:#4a5c75;font-size:0.83rem;">共 ${total} 条记录</span>
                <div style="display:flex;gap:0.6rem;align-items:center;">
                    <button onclick="window._historyPrev()" style="padding:5px 14px;background:var(--panel-bg);
                        border:1px solid var(--border-color);color:#8fa3b8;border-radius:4px;cursor:pointer;"
                        ${historyPage === 0 ? "disabled style='opacity:0.4'" : ""}>◀ 上一页</button>
                    <span style="color:#8fa3b8;font-size:0.83rem;">第 ${historyPage + 1} / ${maxPage} 页</span>
                    <button onclick="window._historyNext()" style="padding:5px 14px;background:var(--panel-bg);
                        border:1px solid var(--border-color);color:#8fa3b8;border-radius:4px;cursor:pointer;"
                        ${historyPage >= maxPage - 1 ? "disabled style='opacity:0.4'" : ""}}>下一页 ▶</button>
                </div>
            </div>
        </div>`;
    }

    window._historyPrev = () => { if (historyPage > 0) { historyPage--; renderHistoryPage(); } };
    window._historyNext = () => {
        if (historyPage < Math.ceil(allAlerts.length / PAGE_SIZE) - 1) { historyPage++; renderHistoryPage(); }
    };


    // --- Settings Logic ---
    const emailInput = document.getElementById("setting-email");
    const confSlider = document.getElementById("setting-conf");
    const confVal = document.getElementById("setting-conf-val");

    confSlider.addEventListener("input", e => { confVal.innerText = e.target.value; });

    document.getElementById("btn-save-settings").addEventListener("click", async () => {
        try {
            const res = await apiCall("/api/settings", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ email: emailInput.value, conf_threshold: parseFloat(confSlider.value) })
            });
            const data = await res.json();
            const msg = document.getElementById("settings-msg");
            msg.innerText = data.message;
            setTimeout(() => msg.innerText = "", 3000);
        } catch (e) { }
    });

    // --- Canvas Polygon Logic (From V1) ---
    const canvas = document.getElementById("interaction-canvas");
    const ctx = canvas.getContext("2d");
    let points = [];

    function setupCanvas() {
        const img = document.getElementById("video-feed");
        // Update canvas size matches visual image bounds
        const updateSize = () => {
            canvas.width = img.clientWidth;
            canvas.height = img.clientHeight;
            drawPolygon();
        };
        img.onload = updateSize;
        new ResizeObserver(updateSize).observe(img);

        canvas.addEventListener("click", (e) => {
            const rect = canvas.getBoundingClientRect();
            // normalized coords
            points.push({
                x: (e.clientX - rect.left) / canvas.width,
                y: (e.clientY - rect.top) / canvas.height
            });
            drawPolygon();
        });

        document.getElementById("btn-clear").addEventListener("click", () => {
            points = [];
            ctx.clearRect(0, 0, canvas.width, canvas.height);
            sendPolygon([]);
        });

        document.getElementById("btn-save").addEventListener("click", () => {
            sendPolygon(points);
        });
    }

    function drawPolygon() {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        if (points.length === 0) return;

        ctx.beginPath();
        ctx.moveTo(points[0].x * canvas.width, points[0].y * canvas.height);
        for (let i = 1; i < points.length; i++) {
            ctx.lineTo(points[i].x * canvas.width, points[i].y * canvas.height);
        }
        if (points.length > 2) ctx.closePath();

        ctx.strokeStyle = "#00d1ff";
        ctx.lineWidth = 2;
        ctx.stroke();

        ctx.fillStyle = "rgba(0, 209, 255, 0.2)";
        if (points.length > 2) ctx.fill();

        points.forEach(p => {
            ctx.beginPath();
            ctx.arc(p.x * canvas.width, p.y * canvas.height, 4, 0, 2 * Math.PI);
            ctx.fillStyle = "#ffffff";
            ctx.fill();
        });
    }

    async function sendPolygon(polyPoints) {
        try {
            await apiCall("/api/polygon", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ points: polyPoints })
            });
            alert(polyPoints.length > 0 ? "围栏已部署！" : "围栏已清除。");
        } catch (e) {
            console.error("Failed to update polygon", e);
        }
    }

    // --- 模型切换功能 ---
    async function loadModelList() {
        const container = document.getElementById("model-list");
        if (!container) return;
        try {
            const res = await apiCall("/api/models");
            const data = await res.json();
            if (data.status !== "success") return;
            container.innerHTML = "";
            data.data.forEach(m => {
                const row = document.createElement("label");
                row.style.cssText = "display:flex;align-items:center;gap:0.8rem;padding:0.8rem 1rem;border-radius:6px;cursor:pointer;border:1px solid var(--border-color);background:var(--panel-bg);";
                if (m.current) row.style.borderColor = "var(--primary-color)";
                row.innerHTML = `
                    <input type="radio" name="model-select" value="${m.key}" ${m.current ? "checked" : ""} ${!m.exists ? "disabled" : ""} style="accent-color:var(--primary-color)">
                    <div>
                        <div style="font-size:0.95rem;color:${m.exists ? '#c0d5e8' : '#4a5c75'}">${m.label}</div>
                        <div style="font-size:0.75rem;color:#4a5c75;font-family:var(--font-mono)">
                            ${m.current ? "▶ 当前运行中" : (m.exists ? "可用" : "⚠️ 权重文件不存在")}
                        </div>
                    </div>
                `;
                container.appendChild(row);
            });
        } catch (e) {
            container.innerHTML = `<div style="color:#f66">加载失败: ${e}</div>`;
        }
    }

    document.getElementById("btn-switch-model")?.addEventListener("click", async () => {
        const selected = document.querySelector("input[name='model-select']:checked");
        if (!selected) return;
        const msg = document.getElementById("switch-model-msg");
        msg.style.color = "#8fa3b8";
        msg.textContent = "⏳ 正在切换模型，摄像头将短暂断开...";

        try {
            const res = await apiCall("/api/switch-model", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ model_key: selected.value })
            });
            const data = await res.json();
            if (data.status === "success") {
                msg.style.color = "#00e5ff";
                msg.textContent = "✅ " + data.message;
                // 重新连接视频流
                const feed = document.getElementById("video-feed");
                if (feed) {
                    setTimeout(() => {
                        feed.src = "/video_feed?t=" + Date.now();
                    }, 2000);
                }
                loadModelList(); // 刷新列表
            } else {
                msg.style.color = "#f66";
                msg.textContent = "❌ " + data.message;
            }
        } catch (e) {
            msg.style.color = "#f66";
            msg.textContent = "❌ 请求失败：" + e;
        }
    });

    // 进入设置页时自动刷新模型列表（登录后才触发，避免初始加载失败）
    document.querySelectorAll(".nav-item").forEach(item => {
        if (item.getAttribute("data-target") === "sec-settings") {
            item.addEventListener("click", loadModelList);
        }
    });
    // 注意：不在此处立即调用 loadModelList()，避免登录前 fetch 失败报错

    // ──────────────────────────────────────────────────────────────
    // AI 聊天助手（气泡样式）
    // ──────────────────────────────────────────────────────────────
    const LABELS = {
        violation_type:"违规类型", cnt:"数量", count:"数量",
        day:"日期", timestamp:"时间", description:"描述", id:"ID", total:"总计"
    };
    const TYPE_MAP = {
        no_helmet:"⛑️ 未戴安全帽", no_vest:"🦺 未穿工作服",
        fire:"🔥 明火", smoke:"💨 烟雾", unknown:"❓ 其他"
    };

    function chatScroll() {
        const box = document.getElementById("ai-chat-messages");
        if (box) box.scrollTop = box.scrollHeight;
    }

    function addUserMsg(text) {
        const box = document.getElementById("ai-chat-messages");
        if (!box) return;
        const div = document.createElement("div");
        div.className = "chat-msg user-msg";
        div.innerHTML = `<div class="chat-avatar">👤</div>
                         <div class="chat-bubble">${text}</div>`;
        box.appendChild(div);
        chatScroll();
    }

    function addAIMsg(htmlContent) {
        const box = document.getElementById("ai-chat-messages");
        if (!box) return;
        const div = document.createElement("div");
        div.className = "chat-msg ai-msg";
        div.innerHTML = `<div class="chat-avatar">🤖</div>
                         <div class="chat-bubble">${htmlContent}</div>`;
        box.appendChild(div);
        chatScroll();
        return div;
    }

    function showTyping() {
        const box = document.getElementById("ai-chat-messages");
        if (!box) return null;
        const div = document.createElement("div");
        div.className = "chat-msg ai-msg";
        div.id = "ai-typing";
        div.innerHTML = `<div class="chat-avatar">🤖</div>
                         <div class="chat-bubble">
                           <span class="typing-indicator">
                             <span></span><span></span><span></span>
                           </span>
                         </div>`;
        box.appendChild(div);
        chatScroll();
        return div;
    }

    function buildTable(rows) {
        if (!rows || rows.length === 0) return "<p style='color:#4a5c75'>该时间段内暂无数据。</p>";
        const keys = Object.keys(rows[0]);
        let html = `<table><thead><tr>${keys.map(k => `<th>${LABELS[k]||k}</th>`).join("")}</tr></thead><tbody>`;
        rows.forEach(r => {
            html += "<tr>" + keys.map(k => {
                let v = r[k];
                if (k === "violation_type") v = TYPE_MAP[v] || v;
                return `<td>${v ?? ""}</td>`;
            }).join("") + "</tr>";
        });
        return html + "</tbody></table>";
    }

    async function loadAIHistory() {
        const list = document.getElementById("ai-history-list");
        if (!list) return;
        try {
            const res = await apiCall("/api/ai/logs");
            const data = await res.json();
            if (data.status !== "success") return;
            const logs = data.data || [];
            list.innerHTML = "";
            if (!logs.length) {
                list.innerHTML = `<div class="ai-history-empty">暂无记录</div>`;
                return;
            }
            logs.forEach(item => {
                const btn = document.createElement("div");
                btn.className = "ai-history-item";
                btn.title = item.question || "";
                btn.innerHTML = `
                    <span class="ai-history-text">${item.question || "（无问题文本）"}</span>
                    <button class="ai-history-del" title="删除">✕</button>
                `;
                btn.addEventListener("click", (e) => {
                    if (e.target && e.target.classList.contains("ai-history-del")) return;
                    const box = document.getElementById("ai-chat-messages");
                    if (box) box.innerHTML = "";
                    addUserMsg(item.question || "");
                    addAIMsg(item.answer || "");
                });
                const delBtn = btn.querySelector(".ai-history-del");
                delBtn.addEventListener("click", async (e) => {
                    e.stopPropagation();
                    if (!confirm("删除这条历史记录？")) return;
                    try {
                        const res = await apiCall(`/api/ai/logs/${item.id}`, { method: "DELETE" });
                        if (!res.ok) throw new Error(`HTTP ${res.status}`);
                        btn.remove();
                        if (!list.children.length) {
                            list.innerHTML = `<div class="ai-history-empty">暂无记录</div>`;
                        }
                    } catch (err) {
                        addAIMsg(`❌ 删除失败：${err}`);
                    }
                });
                list.appendChild(btn);
            });
        } catch (e) {
            list.innerHTML = `<div class="ai-history-empty">加载失败</div>`;
        }
    }

    async function loadAISessions() {
        const list = document.getElementById("ai-history-list");
        if (!list) return;
        try {
            const res = await apiCall("/api/ai/sessions");
            const data = await res.json();
            if (data.status !== "success") return;
            const sessions = data.data || [];
            list.innerHTML = "";
            if (!sessions.length) {
                list.innerHTML = `<div class="ai-history-empty">暂无对话</div>`;
                return;
            }
            const current = getSessionId();
            sessions.forEach(item => {
                const btn = document.createElement("div");
                btn.className = "ai-history-item";
                if (item.session_id === current) btn.classList.add("active");
                btn.title = item.preview || "";
                btn.innerHTML = `
                    <span class="ai-history-text">${item.preview || "（无内容）"}</span>
                    <span class="ai-history-time">${item.ts || ""}</span>
                `;
                btn.addEventListener("click", async () => {
                    setSessionId(item.session_id);
                    document.querySelectorAll(".ai-history-item").forEach(el => el.classList.remove("active"));
                    btn.classList.add("active");
                    await loadSessionMessages(item.session_id);
                });
                list.appendChild(btn);
            });
        } catch (e) {
            list.innerHTML = `<div class="ai-history-empty">加载失败</div>`;
        }
    }

    async function loadSessionMessages(sessionId) {
        const box = document.getElementById("ai-chat-messages");
        if (!box) return;
        box.innerHTML = "";
        try {
            const res = await apiCall(`/api/ai/sessions/${sessionId}/messages?limit=30`);
            const data = await res.json();
            if (data.status !== "success") return;
            const msgs = data.data || [];
            if (!msgs.length) {
                addAIMsg("已加载会话，但暂无消息。");
                return;
            }
            msgs.forEach(m => {
                if (m.role === "user") addUserMsg(m.content || "");
                else addAIMsg(m.content || "");
            });
        } catch (e) {
            addAIMsg(`❌ 加载会话失败：${e}`);
        }
    }

    function addAIStreamMsg() {
        const box = document.getElementById("ai-chat-messages");
        if (!box) return null;
        const div = document.createElement("div");
        div.className = "chat-msg ai-msg";
        div.innerHTML = `<div class="chat-avatar">🤖</div>
                         <div class="chat-bubble"><div class="stream-text" style="white-space:pre-wrap;line-height:1.8"></div></div>`;
        box.appendChild(div);
        chatScroll();
        return div.querySelector(".stream-text");
    }

    function createSentenceState(container) {
        return {
            container,
            currentSpan: null,
            buffer: "",
            queue: [],
            timer: null
        };
    }

    function isSentenceEnd(ch) {
        return ["。", "！", "？", ".", "!", "?", "\n"].includes(ch);
    }

    function appendStreamText(state, delta) {
        for (const ch of delta) {
            if (!state.currentSpan) {
                state.currentSpan = document.createElement("span");
                state.currentSpan.className = "fade-sentence";
                state.container.appendChild(state.currentSpan);
            }
            state.currentSpan.textContent += ch;
            if (isSentenceEnd(ch)) {
                state.currentSpan = null;
            }
        }
    }

    function startStreamRenderer(state) {
        if (state.timer) return;
        state.timer = setInterval(() => {
            if (!state.queue.length) {
                clearInterval(state.timer);
                state.timer = null;
                return;
            }
            const step = Math.min(4, state.queue.length);
            const chunk = state.queue.splice(0, step).join("");
            appendStreamText(state, chunk);
            chatScroll();
        }, 30);
    }

    function enqueueStreamDelta(state, delta) {
        for (const ch of delta) state.queue.push(ch);
        startStreamRenderer(state);
    }

    async function streamAI(url, payload, onEvent) {
        const res = await apiCall(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        if (!res.ok || !res.body) {
            throw new Error(`HTTP ${res.status}`);
        }
        const reader = res.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";
        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const parts = buffer.split("\n\n");
            buffer = parts.pop() || "";
            for (const part of parts) {
                const line = part.split("\n").find(l => l.startsWith("data:"));
                if (!line) continue;
                const data = line.slice(5).trim();
                if (!data) continue;
                if (data === "[DONE]") { onEvent({ type: "done" }); return; }
                try {
                    onEvent(JSON.parse(data));
                } catch (e) {
                    onEvent({ type: "text", delta: data });
                }
            }
        }
        onEvent({ type: "done" });
    }

    async function sendChatMessage(question) {
        if (!question.trim()) return;
        const input = document.getElementById("ai-chat-input");
        if (input) input.value = "";

        addUserMsg(question);
        const streamEl = addAIStreamMsg();
        if (!streamEl) return;
        const sentenceState = createSentenceState(streamEl);

        // 特殊命令：生成报告（流式）
        if (question.trim() === "生成报告") {
            let reportText = "";
            try {
                await streamAI("/api/ai/report/stream", { days: 7, session_id: getSessionId() }, evt => {
                    if (evt.type === "text") {
                        reportText += evt.delta;
                        enqueueStreamDelta(sentenceState, evt.delta);
                    } else if (evt.type === "error") {
                        streamEl.textContent = `❌ ${evt.message}`;
                    } else if (evt.type === "done") {
                        const btn = document.createElement("button");
                        btn.className = "report-copy-btn";
                        btn.textContent = "📋 复制";
                        btn.onclick = () => {
                            navigator.clipboard.writeText(reportText);
                            btn.textContent = "✅ 已复制";
                            setTimeout(() => (btn.textContent = "📋 复制"), 2000);
                        };
                        streamEl.parentElement.appendChild(btn);
                        loadAISessions();
                    }
                });
            } catch (e) {
                streamEl.textContent = `❌ 请求失败：${e}`;
            }
            return;
        }

        // 普通自然语言查询（流式）
        try {
            await streamAI("/api/ai/query/stream", { question, session_id: getSessionId() }, evt => {
                if (evt.type === "text") {
                    enqueueStreamDelta(sentenceState, evt.delta);
                } else if (evt.type === "table") {
                    const tableHtml = buildTable(evt.rows || []);
                    const wrapper = document.createElement("div");
                    wrapper.innerHTML = `
                        <div style="margin-top:0.8rem;">
                            <button class="report-copy-btn" data-toggle="table">展开表格</button>
                            <div class="ai-table-wrap" style="display:none;margin-top:0.6rem;">${tableHtml}</div>
                        </div>
                    `;
                    streamEl.parentElement.appendChild(wrapper);
                    const btn = wrapper.querySelector("[data-toggle='table']");
                    const wrap = wrapper.querySelector(".ai-table-wrap");
                    btn.onclick = () => {
                        const show = wrap.style.display === "none";
                        wrap.style.display = show ? "block" : "none";
                        btn.textContent = show ? "收起表格" : "展开表格";
                    };
                    chatScroll();
                } else if (evt.type === "error") {
                    streamEl.textContent = `❌ ${evt.message}`;
                }
            });
            loadAISessions();
        } catch (e) {
            streamEl.textContent = `❌ 请求失败：${e}`;
        }
    }

    // 发送按钮 & Enter
    document.getElementById("btn-ai-send")?.addEventListener("click", () => {
        sendChatMessage(document.getElementById("ai-chat-input").value);
    });
    document.getElementById("ai-chat-input")?.addEventListener("keydown", e => {
        if (e.key === "Enter") sendChatMessage(e.target.value);
    });

    document.getElementById("btn-ai-new")?.addEventListener("click", () => {
        const box = document.getElementById("ai-chat-messages");
        if (box) box.innerHTML = "";
        newSessionId();
        addAIMsg("已开启新对话。请输入你的问题。");
        loadAISessions();
    });

    document.getElementById("btn-ai-clear")?.addEventListener("click", async () => {
        if (!confirm("确定要清空所有历史记录吗？")) return;
        try {
            const res = await apiCall("/api/ai/logs", { method: "DELETE" });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const list = document.getElementById("ai-history-list");
            if (list) list.innerHTML = `<div class="ai-history-empty">暂无记录</div>`;
        } catch (e) {
            addAIMsg(`❌ 清空失败：${e}`);
        }
    });

    // 快捷芯片按钮
    document.querySelectorAll(".ai-quick-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const q = btn.dataset.q;
            const inputEl = document.getElementById("ai-chat-input");
            if (inputEl) inputEl.value = q;
            sendChatMessage(q);
        });
    });

});

