# 在自己的电脑运行 Ouki（偶记）

准备 Docker Desktop 或 Docker Engine 和带 `up --wait` 的 Docker Compose v2 及以上版本。启动 Docker，切换到 Linux 容器。首次构建需要网络和磁盘空间。使用 macOS 或 Linux 时还需 OpenSSL。无需在本机安装 Python、Node 或 PostgreSQL。

**旧版用户请在拉取更新前先看[升级与备份](#升级与备份)。** 新版本不再跟踪 `.env.docker`，Git 更新可能移除旧的已跟踪文件。

## 新安装

下载并解压仓库，或克隆要使用的分支。在含 `docker-compose.yml` 的目录选择一条命令。

Windows PowerShell

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

macOS / Linux

```sh
sh scripts/start.sh
```

首次运行会从 [.env.docker.example](.env.docker.example) 创建本机专用的 `.env.docker`，为 PostgreSQL 和 JWT 分别生成随机密钥。再次运行保留已有文件。若需先改端口，在 Windows 命令末尾追加 `-InitOnly`，或在 macOS / Linux 命令末尾追加 `--init-only`，编辑生成的文件后再正常启动。避免在终端中导出同名变量，它们优先于文件。

看到 `Ouki is ready` 后打开终端给出的地址。默认端口仅绑定本机。

| 服务 | 默认地址 | 验证方式 |
|---|---|---|
| 写作页面 | [127.0.0.1:3001](http://127.0.0.1:3001) | 打开首页并注册账号 |
| 同源 API | [健康检查](http://127.0.0.1:3001/api/health) | 返回 `{"status":"ok"}` |
| 阅读能力 | [试读开关](http://127.0.0.1:3001/api/reading/capabilities) | 新装本地版返回 `{"enabled":true}`，表示后端已开放接口，阅读页仍在开发 |
| 后端直连 | `127.0.0.1:8001` | 排查代理时访问 `/api/health` |
| PostgreSQL | `127.0.0.1:5433` | 仅供本机维护，容器内部使用 `db:5432` |

在网页的模型设置中创建个人配置，填写可信任的 OpenAI 兼容服务地址、自己的 Key 和模型，设为活跃配置，再到项目编辑器尝试续写。模型提供商可能收费。Key 目前以明文存入服务端数据库，管理员和备份访问者可能读取。建议自部署，并使用单独、有限额、可撤销的 Key。不要在不信任的站点输入凭据。不同服务的配置都应填写自己的 Key。

## 模型地址与个人凭据

新装使用仓库启动脚本时，示例配置默认开启试读。已有实例请核对 `OUKI_READER_ENABLED` 的实际值。开关关闭时仍可编辑已保存的正文。开关由部署者管理，个人 Key 在网页内配置。

工作台点击「开始试读」时，缺 Key 会先打开配置窗口。测试失败后可直接返回，原作、分歧点、版本和愿望保留在当前页面，刷新或关页会丢失还没提交的表单。模型测试和启动试读都要单独点击。若提示 Key 无效，请编辑当前配置重新填写。额度不足请检查提供商账户，限流请稍后重试。模型不可用时核对模型 ID 和权限，连接超时则检查网络及完整服务地址。

- 在「设置 → 基础配置」选择提供商，输入模型 ID。使用 OpenAI 兼容服务时请明确填写完整 Base URL。保存后可在编辑该配置时刷新模型列表。检测能力或运行诊断会向所选服务发起真实请求，可能产生费用。
- 更换供应商或地址需要重新填写 Key。保留地址并留空 Key 可沿用本配置原值。清除 Key 或删除配置不会改用其他配置或环境变量。排队后配置失效，请确认配置后重新发起。已经发送的请求无法撤回。清除服务器保存的 Key 不会撤销供应商签发的凭据。
- 升级不会自动改写或删除既有记录。请核对旧配置的服务商与地址，特别是曾经切换网关或依赖全局 Key 的配置。有疑问请在提供商处轮换密钥，再分别填写。头像生成只允许百炼官方地址。
- 默认只允许内置公开服务地址。添加额外网关时，在 `.env.docker` 中设置 `OUKI_TRUSTED_MODEL_URLS=https://gateway.example.org/v1` 并重新运行启动脚本。多个完整地址用英文逗号隔开，末尾斜线忽略。路径必须匹配，不允许地址里包含凭据、查询参数或片段。禁止自动重定向。额外地址对该实例的所有账号开放，公共站点请仅加入已核验的 HTTPS 地址，不要加入内网服务。
- 每个后端进程限制每个账号同时 4 个模型请求、每分钟 60 次，全进程同时 24 个、每分钟 600 次。流式响应占用并发名额直到结束。多个进程或实例独立计数，公共部署可在入口另做统一限流。演示站不提供共享付费额度。

## 启动过程

脚本执行 `docker compose --env-file .env.docker up -d --build --wait --wait-timeout 240`。等待 PostgreSQL 就绪后，FastAPI 启动时通过 [init_db](backend/app/core/init_db.py) 自动执行 Alembic 升级。旧无版本表的数据库走兼容引导。后端通过 HTTP 与数据库连接检查后才启动 Nginx。前端从同源 `/api` 转发请求，关闭流式响应缓冲。无需另开迁移进程。

根目录 Compose 不向后端传入全局模型 Key 或宿主机 `DATABASE_URL`。容器连接串由 `POSTGRES_USER`、`POSTGRES_PASSWORD`、`POSTGRES_DB` 构造，使用 URL 安全字符，建议保留自动生成的十六进制口令。演示站和[独立服务器部署](deploy/production/README.md)使用各自的配置。请勿直接把本机端口公开到互联网。

## 升级与备份

1. **更新前**把 `.env.docker` 备份到仓库外的私有位置。记下 `docker compose ls -a` 显示的旧项目名、实际端口、数据库用户和数据卷。旧版若没有使用 `--env-file`，以运行中服务实际采用的参数为准。旧配置中的模型密钥如曾公开，先在提供商撤销并检查用量。
2. 暂停写作，在旧服务仍运行时备份数据库和上传文件。下面的命令在容器内生成二进制备份，再复制到上级目录。使用独立的备份目录或文件名，避免覆盖已有备份。备份可能含正文和模型 Key，请加密保管并在独立环境验证恢复。

```sh
docker compose --env-file .env.docker exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /tmp/ouki.dump'
docker compose --env-file .env.docker cp db:/tmp/ouki.dump ../ouki.dump
docker compose --env-file .env.docker cp backend:/app/data ../ouki-data
docker compose --env-file .env.docker down
```

3. 在原目录更新代码。保留旧项目名和 `postgres_data`、`backend_data` 卷。目录改名时把 `COMPOSE_PROJECT_NAME=原项目名` 写入 `.env.docker`。容器名称改由 Compose 分配，维护命令使用 `db`、`backend`、`frontend` 服务名。
4. 如果旧文件被 Git 移除，从私有备份恢复数据库参数、端口和已有 JWT 密钥。删除不再使用的全局模型配置和独立连接串。若缺少 `JWT_SECRET_KEY`，用密码管理器生成独立的 64 位十六进制随机值，或运行 `openssl rand -hex 32`，只填入本机文件。变更 JWT 会要求重新登录。需要本地阅读接口时显式添加 `OUKI_READER_ENABLED=true`。
5. 重新运行启动命令，核对账号、项目和章节。日常停止使用 `docker compose --env-file .env.docker down`，数据卷保留。**不要加 `-v`**。回退数据库前先在独立项目和空卷中恢复备份并核对内容。

## 常见问题

```sh
docker compose --env-file .env.docker ps
docker compose --env-file .env.docker logs --tail 80 db backend frontend
```

| 现象 | 处理 |
|---|---|
| Docker 无法连接、未知 `--wait` | 启动 Docker Desktop，运行 `docker info` 和 `docker compose version`，检查 Linux 容器与 Compose 版本。 |
| 端口被占用 | 在 `.env.docker` 修改 `FRONTEND_PORT`、`BACKEND_PORT` 或 `POSTGRES_PORT`，重新运行。只改宿主机端口。 |
| 构建失败 | 检查磁盘、代理和网络能否访问镜像仓库与依赖源。修复第一条构建错误后重跑。 |
| 缺少密码或 JWT | 不要直接复制空白示例启动。新装先运行脚本，已有配置按升级步骤补齐。 |
| 数据库拒绝登录或项目消失 | 核对旧项目名、卷和首次初始化时的口令。改文件不会重设已有数据库口令。不要删卷。 |
| 迁移失败或启动等待超时 | 查看后端第一条迁移错误，确认数据库可用、备份完整。修复后重跑脚本，勿手动跳过版本。 |
| 502 或页面连不上 | 先测后端直连，再测同源健康检查。后端单独重建后可执行 `docker compose --env-file .env.docker restart frontend` 刷新代理。 |
| 无 Key 或模型报错 | 在网页填入自己的 Key，检查提供商、服务地址、模型权限与账户余额。注册和编辑不需要模型。 |

反馈问题时请删除日志中的私人资料、Key 和数据库连接串。请勿公开 `.env.docker` 或 `docker compose config` 输出。
