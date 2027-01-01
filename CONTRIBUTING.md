# 参与 Ouki 开发

先看 [PLAN.md](PLAN.md) 中的功能范围、冻结模块和退役条件。普通试用请从 [Docker 启动指南](DOCKER.md) 开始。反馈问题时说明系统、版本、复现步骤和期望结果。不要公开密钥、私人正文、上传文件或未脱敏日志。

## 本地开发

准备 Python 3.12、PostgreSQL 16 和 Node.js 22。在仓库根目录创建并激活虚拟环境。安装后端依赖，复制 `backend/.env.example` 为 `backend/.env`，填入单独的本地数据库地址和随机的 `JWT_SECRET_KEY`。启动时会自动迁移，勿连接生产数据库。

```sh
python -m pip install -r backend/requirements-test.txt
cd backend
python -m uvicorn app.main:app --reload
```

另开终端回到仓库根目录。前端默认访问 `http://localhost:8000/api`。

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

## 验证与提交

- 先为改动补一个能复现问题的用例。后端测试须使用可清空的独立 PostgreSQL 数据库，名称以 `_ouki_test` 结尾。把连接串设置到当前终端的 `OUKI_TEST_DATABASE_URL`，从仓库根运行 `python -m pytest backend/tests -q`。禁止使用工作库或生产库。
- 前端运行 `npm --prefix frontend run build`。部署改动运行 `python scripts/test_deploy.py -v`，需要 Docker Compose、PowerShell、Bash 和 OpenSSL。再用独立目录和端口验证空卷启动、更新、重启和数据保留。记录未测试的平台。
- 修改凭据或设置页时，运行 `python -m pytest backend/tests/test_runtime_byok.py -q`。安装根目录 Playwright 和 Chromium，在独立终端运行 `npm --prefix frontend run dev -- --host 127.0.0.1 --port 4179 --strictPort`，再执行 `node scripts/byok-smoke.mjs`。测试拦截 API 请求并使用虚构 Key。
- 只用自制样本和模拟模型。角色卡和世界书兼容依据公开格式独立实现，注明规范和样本来源，禁止引入 SillyTavern 源码。不要把本篇私设写入原作事实。
- 提交前检查 `git diff --cached --stat`，只提交相关文件。提交说明写清行为变化、验证结果、数据迁移和回滚要求。涉及配置时同步示例和文档，真实凭据仅保存在私有环境。
