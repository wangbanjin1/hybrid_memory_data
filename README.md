# Hybrid Memory Data (`hybrid_memory_data`)

可配置化、高自动化的**“网元单据 + 多轮对话”双源混合记忆评测数据流水线**（对齐 13 项最小核心评测维度、表 1–表 5 统一规范及 `game_solving` 真实业务 KQI/MOS 口径）。

## 核心特性

1. **全参数声明式配置**：统一收敛于 `configs/default.json` + 覆盖式预设（`smoke_6.json` / `minimal_20.json` / `full_200.json`），支持 `--set` 命令行实时覆盖需/无需记忆比、正负例比、复合占比、三级求解复杂度目标、分区比例与 QC 阈值，未知配置键直接报错。
2. **双入口无痛维护维度**：`sync-registry` 自动检测参考 Excel 变更并同步到 `configs/dimensions_registry.json`，同时叠加 `configs/dimensions_override.json`（随时启停维度、调权或新增自定义维度，重同步 Excel 不覆盖局部修改）。
3. **真实业务规则真值引擎**：直接对齐 `game_solving` 6+2 业务大类、按业务分流的必选/可选 KQI 参数范围、`normal / vip / super_vip` 套餐基线与 `P1–P5` MOS 模型，随每次运行导出冻结 `read_only_env/`。
4. **结构化规格直出 + 两级自动质检**：`deepseek-v4.1-flash` 并发直出自然口语对话与问句，`text-embedding-v4` 执行同类提问余弦 `> 0.88` 自动重采样，`qwen3.7-plus` 执行异构 20% 语义清晰度抽检，失败带错因重试并触发缺口定向补采，严禁静默回退写死模板。
5. **双视图物理隔离导出 + 四板块交互式监控看板**：每次运行按 `run_id` 独立落盘 `agent_inputs/` 与 `eval_ground_truth/`（重载校验零泄题），并自动产出 `.lavish/runs/<run_id>/dashboard.html` 与跨批次趋势页 `.lavish/dashboard_index.html`。

## 快速运行

```bash
# 1. 同步 Excel 维度表至注册表
python -m src.pipeline sync-registry

# 2. 离线全链路骨架 + 质检 + 看板验证（零 API 费用）
python -m src.pipeline run --preset configs/presets/minimal_20.json --dry-run

# 3. 真实百炼 API 生成（需配置 DASHSCOPE_API_KEY 或仓库 .env）
python -m src.pipeline run --preset configs/presets/smoke_6.json
python -m src.pipeline run --preset configs/presets/minimal_20.json

# 4. 动态覆盖配比示例
python -m src.pipeline run --preset configs/presets/minimal_20.json --dry-run \
  --set ratios.requires_memory_ratio=0.6 --set ratios.positive_ratio=0.7

# 5. 运行全套单元测试
pytest -v
```

## Web 工作台服务器部署

工作台默认监听 **`8001`** 端口，支持普通用户（工号免密登录：浏览、筛选、下载批次与批注统一发送 GitHub Issue）与管理员（账号密码登录：草稿核验、在线编辑、回滚、发起生成任务、状态打标与 `git pull` 同步）双角色隔离。

### 1. 安装基础环境（Python 3.12+、Git、Node.js 与 npm）

- **Ubuntu / Debian**（推荐 Node.js 20 LTS，避免系统源旧版本过低导致 Vite 报错）：

```bash
sudo apt-get update && sudo apt-get install -y git python3 python3-pip python3-venv curl
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt-get install -y nodejs
node -v && npm -v
```

- **EulerOS / CentOS / Rocky Linux / RHEL**：

```bash
sudo dnf install -y git python3 python3-pip curl
curl -fsSL https://rpm.nodesource.com/setup_20.x | sudo bash -
sudo dnf install -y nodejs
node -v && npm -v
```

- **无 root 权限时（Linux 通用 `nvm` 安装 Node 20 LTS）**：

```bash
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.1/install.sh | bash
export NVM_DIR="$HOME/.nvm" && [ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
nvm install 20 && nvm use 20
node -v && npm -v
```

- **Windows（PowerShell）**：

```powershell
winget install OpenJS.NodeJS.LTS
# 安装后重开终端验证（Windows PowerShell 建议用 npm.cmd）
node -v; npm.cmd -v
```

### 2. 拉取代码、安装依赖并构建前端

```bash
git clone https://github.com/wangbanjin1/hybrid_memory_data.git
cd hybrid_memory_data

# 创建并激活虚拟环境（可选但推荐）
python3 -m venv .venv && source .venv/bin/activate

# 安装后端依赖（FastAPI、Uvicorn、Pydantic、HTTPX、OpenPyXL）
pip install -r requirements.txt

# 编译前端静态产物到 frontend/dist/
cd frontend
npm install
npm run build
cd ..
```

> 若部署机无法安装 Node.js，可在本地开发机执行 `cd frontend && npm install && npm run build`，将生成的 `frontend/dist/` 目录直接拷贝到服务器对应位置即可。

### 3. 配置 `.env` 并启动服务

```bash
cp .env.example .env
# 编辑 .env，按需填写：
# - EVALBENCH_ADMIN_USER / EVALBENCH_ADMIN_PASSWORD（管理员账号与密码）
# - EVALBENCH_GITHUB_TOKEN / EVALBENCH_GITHUB_REPO（Fine-grained PAT，仅勾目标仓库 Issues: Read & Write + Metadata: Read-only）
# - EVALBENCH_GITHUB_WEBHOOK_SECRET / EVALBENCH_GIT_BRANCH（可选：配置 GitHub Push Webhook 自动 git pull）
# - EVALBENCH_PUBLIC_BASE_URL=http://<服务器IP或域名>:8001

# 启动 Web 服务（默认端口 8001，--host 0.0.0.0 允许局域网/外部访问）
python -m src.web --host 0.0.0.0 --port 8001
```

### 4. 数据更新同步（`git pull` 与 Webhook）

- **手动同步**：使用管理员账号登录后，在「批次下载与管理」右上角点击 **「拉取仓库更新」**，系统自动执行 `git pull --ff-only` 并刷新批次列表与下载缓存（含 `SHA-256`）。
- **自动同步（可选）**：在 GitHub 仓库 `Settings -> Webhooks` 新增 Payload URL `http://<服务器地址>:8001/api/github/webhook`（Content type 选 `application/json`，Secret 填 `.env` 中的 `EVALBENCH_GITHUB_WEBHOOK_SECRET`，事件选 `Just the push event`），本地 `git push` 后服务器即自动拉取生效。

