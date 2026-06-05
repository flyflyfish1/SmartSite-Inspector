# 车间安全智能监控系统

基于 YOLOv8 + 电子围栏的工厂安全管控平台，支持实时安全帽/工服违规检测、烟火告警和历史记录查询。

## 功能特性

- 🎥 **实时视频监控**：MJPEG 流推送，低延迟
- 🔷 **电子围栏**：Web 端拖拽绘制多边形禁区
- ⛑️ **安全帽 & 工服检测**：YOLOv8 + 时序平滑，减少误报
- 🔥 **烟火检测**：支持 CV 模式和轻量 ML 模型双模式
- 📊 **数据大盘**：ECharts 可视化违规趋势
- 📧 **邮件告警**：违规实时推送 QQ 邮箱
- 🔐 **Token 鉴权**：登录后所有 API 均需 Bearer Token

## 快速开始

### 1. 克隆项目

```bash
git clone <repo_url>
cd bishe
```

### 2. 安装依赖

> **注意**：PyTorch + CUDA 需单独安装，请参考 [PyTorch 官网](https://pytorch.org/get-started/locally/)。

```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
pip install -r requirements.txt
```

### 3. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填写真实的 MySQL 密码、QQ 邮件授权码和 API Token
```

`.env` 关键字段说明：

| 变量 | 说明 |
|------|------|
| `DB_HOST` / `DB_USER` / `DB_PASSWORD` | MySQL 连接信息 |
| `EMAIL_SENDER` / `EMAIL_PASSWORD` | QQ 邮箱及 SMTP 授权码 |
| `API_TOKEN` | 后端接口鉴权 Token（任意强随机字符串） |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | Web 登录账号密码 |

### 4. 启动 MySQL

确保本地 MySQL 服务正在运行，项目启动时会自动创建数据库和表。

### 5. 下载模型权重

```bash
# 原始安全帽检测模型（YOLOv8n 标准版）
# 将训练好的 best.pt 放到：
# runs/detect/workshop_safety_model6/weights/best.pt

# 烟火检测模型（可选）
# 将 fire_smoke.pt 放到：
# models/fire_smoke.pt
```

### 6. 运行

```bash
python app.py
```

浏览器访问 [http://localhost:8000](http://localhost:8000)，默认账号：`admin` / `admin123`（可在 `.env` 修改）。

## 生产部署

上线前先把 `.env` 中这些值改成真实配置：

- `APP_ENV=production`
- `API_TOKEN`：24 位以上强随机字符串
- `ADMIN_USERNAME` / `ADMIN_PASSWORD`：不要使用默认账号密码
- `DB_HOST` / `DB_USER` / `DB_PASSWORD` / `DB_NAME`：生产 MySQL
- `WORKSHOP_MODEL_PATH`：训练好的安全帽/工服检测模型路径
- `EMAIL_*` 或 `WECOM_*`：至少配置一种告警通道

执行上线前检查：

```bash
# Windows
.\.venv\Scripts\python.exe scripts\production_check.py

# Linux / macOS
python scripts/production_check.py
```

如果检查提示仍在使用默认 `API_TOKEN` 或 `ADMIN_PASSWORD`，可以先生成生产密钥：

```bash
# Windows
.\.venv\Scripts\python.exe scripts\init_production_env.py --env-file .env

# Linux / macOS
python scripts/init_production_env.py --env-file .env
```

脚本会先备份 `.env`，然后写入 `APP_ENV=production`、强随机 `API_TOKEN`、强随机 `ADMIN_PASSWORD` 和登录限流参数。管理员密码只会在终端显示一次，请立即保存到密码管理器。需要查看 API Token 时再追加 `--show-token`。

检查通过后启动服务：

```bash
# Windows
.\.venv\Scripts\python.exe -m uvicorn app:app --host 0.0.0.0 --port 8000 --workers 1

# Linux / macOS
python -m uvicorn app:app --host 0.0.0.0 --port 8000 --workers 1
```

健康检查端点：

- `GET /healthz`：进程存活检查，不依赖数据库和模型
- `GET /readyz`：上线就绪检查，会验证数据库和当前模型文件
- `GET /api/system/readiness`：登录后可查看完整上线自检，包括凭据、存储、AI、通知、视频和基础数据

完整业务链路验收：

```bash
# Windows
.\.venv\Scripts\python.exe scripts\delivery_e2e_check.py --base-url http://127.0.0.1:8012 --json-output tmp\delivery_e2e_report.json
```

脚本会验证登录、系统自检、模型治理、离线识别、告警/事件、审核闭环、AI 问答、AI 报告和多轮会话，并输出结构化验收报告。

默认会以本地可用链路运行 AI 问答与报告，确保离线或受限网络环境也能稳定通过验收；如需启用远程大模型增强，请显式设置 `AI_REMOTE_ENABLED=1`，并同时提供可用的 `OPENAI_API_KEY` / `OPENAI_BASE_URL`。

生产环境建议放在 Nginx / Caddy 等反向代理后面，启用 HTTPS，并限制仅内网或可信域名访问后台。实时视频流、离线检测、模型切换和 CSV 导出都已经走登录后的 token 鉴权；登录接口默认启用 `LOGIN_MAX_ATTEMPTS` / `LOGIN_WINDOW_SECONDS` 限流。

## 训练自定义模型

```bash
# 训练安全帽/工服改进模型（P2-CBAM）
python train_improved.py

# 训练烟火检测模型（FASDD 数据集）
python train_fire.py
```

训练前后可以跑模型质量门禁：

```bash
.\.venv\Scripts\python.exe scripts\model_quality_gate.py --json-output tmp\model_quality_report.json
```

当前门禁会分别检查：

- 安全帽/工服模型：`runs/detect/workshop_safety_model6/weights/best.pt`
- 烟火模型：`models/fire_smoke.pt`

烟火模型续训支持环境变量覆盖，便于在显存不足或想先小批量试跑时调整：

```powershell
$env:FIRE_EPOCHS="80"
$env:FIRE_BATCH="4"
$env:FIRE_IMG_SIZE="640"
$env:FIRE_FRACTION="1.0"
$env:FIRE_RUN_NAME="fire_smoke_model_v2"
.\.venv\Scripts\python.exe train_fire.py
```

训练完成后脚本会把最佳权重复制到 `models/fire_smoke.pt`，实时检测模块会优先加载这个烟火深度学习模型。

## 常见错误

| 错误信息 | 解决方案 |
|----------|----------|
| `Access denied for user 'root'` | 检查 `.env` 中的 `DB_PASSWORD` 是否正确 |
| `无法打开视频源: 0` | 确认摄像头已连接，或修改 `lifespan` 中的 `source=0` |
| `401 Unauthorized` | Token 已过期，刷新页面重新登录 |
| `ModuleNotFoundError: CBAM` | 使用改进模型时，`core/cbam.py` 必须存在 |

## 项目结构

```
bishe/
├── app.py                  # FastAPI 主入口
├── .env                    # 本地环境配置（不提交）
├── .env.example            # 环境变量模板
├── requirements.txt        # Python 依赖
├── train_improved.py       # 改进模型（P2-CBAM）训练脚本
├── train_fire.py           # 烟火模型训练脚本
├── core/
│   ├── detector.py         # 视频检测主逻辑
│   ├── alert_manager.py    # MySQL 告警管理
│   ├── fire_detector.py    # 烟火检测器
│   ├── notifier.py         # 邮件通知
│   ├── temporal_smoother.py# 时序平滑模块
│   └── cbam.py             # CBAM 注意力模块
├── models/                 # 模型权重目录
├── static/                 # 前端文件
└── datasets/               # 训练数据集（不提交）
```
