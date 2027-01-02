# Ouki (偶记)

An open-source fanfiction writing tool. Self-host Ouki and bring your own model key.

[Roadmap](PLAN.md) · [Docker guide](DOCKER.md) · [Contributing](CONTRIBUTING.md) · [中文](README.md)

## 📖 Project Overview

Use the editor to develop characters, draft chapters and revise scenes. Self-hosted installs can enable the reader and import character cards and world books. The [implementation plan](docs/superpowers/plans/2026-12-30-ouki-fanfiction-reader.md) covers the upcoming workspace mode selector and export. The [free demo](https://ouki.go.altare.global) has no uptime guarantee. You pay your model provider directly.

## Single-chapter stories (API)

Set `"mode": "short"` on `POST /api/canon/stories` or inside `selection.story` on `POST /api/canon/assets/apply`. Put your premise in `wish`. Start generation with `POST /api/reading/runs` using the returned project and chapter IDs. Runs inherit the project's mode by default. Existing projects default to `serial`. Reuse the original request ID and mode for a network retry.

The reader checks for an end signal, closing punctuation and obvious sequel teasers. A missing signal may flag a complete story as unfinished. Retry or edit the draft, review the ending and choose **保存全文**. Saving a short story never starts another chapter.

## Check and edit while reading

The reader checks the first paragraph immediately and groups up to three subsequent paragraphs when they are already available. It keeps their order and asks for confirmation before accepting unverified text. **取消生成** stops new text from appearing while the server processes the cancellation.

After generation, **深度检查** makes one optional call to your provider. It sends the current reading context, excerpts from up to 12 earlier accepted chapters and the last 8,000 characters of the visible candidate or saved draft. You can keep editing. Suggestions never overwrite your text and are discarded after edits.

## Review sources and reuse a revision

In **资料与版本**, select **角色卡与世界书** to [import a V2 or V3 card or a World Info file](docs/character-card-preview.md). With reading enabled, **用角色卡开篇** starts a private story without a canon library. Entries stay out of prompts until you set their visibility. Preview, save and removal make no model calls. Choose an opening and press **开始试读** to generate a draft.

Open **资料与版本** in the reader. Paste material or upload a TXT or Markdown file up to 500 KB. The server retains the source for preview. The default scope applies only to this story after confirmation. Choose **更正原作资料** explicitly to propose a library revision. Check the original paragraph, conflicts and affected chapters before confirming.

Existing stories keep their pinned revision. Switch or roll back explicitly for the next generation. Saved prose stays intact. With reading enabled, **新故事** starts a separate story from a confirmed revision without copying private notes, wishes or chapters. Legacy projects offer a read-only migration preview.

## ✨ Core Features

### 🖥️ Workspace Architecture
- **Global Workspace**: Primary global navigation + secondary project outline + right-side auxiliary drawer
- **Dashboard**: Recent progress board + high-density project list + quick creation entry
- **Project Workspace**: Chapter manager + character binding + creative dynamic graph

### ✍️ Intelligent Editor
- **Tiptap Editor Base**: Modern rich-text editing experience
- **In-editor Intelligent Interactions**:
  - Bubble Menu for quick actions
  - Slash Command panel
  - Mention characters
  - Character hover cards
- **Immersive Text Container**: Focus-optimized writing area

### 🤖 AI Capabilities
- **AI Rewriting & Diff Loop**: Select text → Rewriting → Diff comparison → Accept/Reject
- **AI Toolbox**: Input and output side-by-side layout + task type hierarchy + generation history
- **Context Injection**: Project settings, character information, and worldbuilding联动

### 📚 Asset Management
- **Character Library**: Structured character cards + master/slave views
- **Worldbuilding**: Project-level setting management
- **Chapter Management**: Version history + sorting + status tracking

## 🛠️ Technology Stack

### Frontend
- React 19 + TypeScript
- Vite (build tool)
- shadcn/ui component library
- Tiptap editor
- React Router (routing)

### Backend
- Python 3.12 + FastAPI
- SQLAlchemy (ORM)
- Alembic (database migrations)
- OpenAI/Anthropic API integration

### Infrastructure
- Docker + Docker Compose
- PostgreSQL database
- Nginx (production reverse proxy)

## 🚀 Quick Start

Install and start Docker Desktop or Docker Engine with Compose v2 supporting `up --wait`. Extract the repository and run one command from its root. No local Node or Python installation is required.

**Upgrading an existing installation?** Back up `.env.docker` outside the repository before pulling. Git may remove previously tracked copies. Keep your existing Compose project name, database credentials, ports and volumes. Add an independent random `JWT_SECRET_KEY` if missing. See the [upgrade and backup guide](DOCKER.md#升级与备份) before proceeding.

Windows PowerShell

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

macOS / Linux with OpenSSL

```sh
sh scripts/start.sh
```

The first run creates private database and JWT secrets, builds images, applies migrations, and waits for all three services. Open [127.0.0.1:3001](http://127.0.0.1:3001), register and start editing without a key.

If the reader is enabled, enter the source title and your story idea on the dashboard. Choose an edition if prompted. When you start reading, enter a trusted OpenAI-compatible endpoint, model ID and personal key in the setup dialog. Saving your first configuration activates it. The optional connection test and generation may incur provider charges. Return to your draft and start reading again. You can edit the first passage before accepting it. Unverified passages require explicit confirmation.

**Keys are stored in plaintext in the server database.** Administrators and people with backup access may be able to read them. Prefer self-hosting with a separate, revocable key with a spending limit.

Each request uses a single personal configuration. Changing the provider or address requires a new key. A blank key keeps the existing one for the same destination. Clearing a key or deleting an active configuration never selects another credential. Requests already sent to a provider cannot be recalled. Before upgrading, check existing destinations and keys. Custom gateways require the operator to add their exact base URLs to `OUKI_TRUSTED_MODEL_URLS` (comma-separated) and restart the backend. See the [provider guide](DOCKER.md#模型地址与个人凭据).

Run the same command to update. Use `docker compose --env-file .env.docker down` to stop while preserving volumes. Check [API health](http://127.0.0.1:3001/api/health) and `docker compose --env-file .env.docker ps`. For port conflicts, edit `FRONTEND_PORT`, `BACKEND_PORT` or `POSTGRES_PORT` in `.env.docker` and restart. See [troubleshooting](DOCKER.md#常见问题) and [local development](CONTRIBUTING.md).

## 📁 Project Structure

```
ouki/
├── backend/                 # Python FastAPI backend
│   ├── app/
│   │   ├── api/           # API routes
│   │   ├── core/          # Core configuration
│   │   ├── models/        # Data models
│   │   ├── schemas/       # Pydantic schemas
│   │   └── services/     # Business services
│   ├── alembic/           # Database migrations
│   └── requirements.txt
│
├── frontend/               # React frontend
│   ├── src/
│   │   ├── components/   # Components
│   │   ├── pages/        # Pages
│   │   ├── services/     # API services
│   │   ├── lib/          # Utility libraries
│   │   └── types/        # TypeScript types
│   ├── public/           # Static assets
│   └── package.json
│
├── docker-compose.yml    # Docker composition
├── DOCKER.md             # Docker documentation
└── PLAN.md               # Project roadmap
```

## 🔄 Development Guidelines

### Git Commit Guidelines
Use Chinese commit messages in format: `type: description`

Valid types:
- `feat`: New feature
- `fix`: Bug fix
- `refactor`: Code refactoring
- `docs`: Documentation update
- `style`: Code formatting
- `test`: Test-related changes
- `chore`: Build/tooling changes

### Code Style Guidelines
- Frontend: ESLint + TypeScript strict mode
- Backend: Python type hints + Pydantic validation

## 📋 Current Progress

As per req-022 implementation plan, the following have been completed:

- ✅ Workspace shell structure finalized
- ✅ Editor base migrated to Tiptap
- ✅ In-editor AI loop functional
- ✅ AI Toolbox integrated into workspace

Pending items:
- Responsive design and main workflow validation
- Runtime blocking issues
- Final documentation polishing

See details at [the roadmap](PLAN.md)

## 🤝 Contribution Guidelines

Issues and Pull Requests are welcome!

1. Fork this repository
2. Create a feature branch (`git checkout -b feature/xxx`)
3. Commit your changes (`git commit -m 'feat: xxx'`)
4. Push to the branch (`git push origin feature/xxx`)
5. Create a Pull Request

## 📄 License

[MIT License](LICENSE)

---

*Make creation freer, make stories more brilliant*
