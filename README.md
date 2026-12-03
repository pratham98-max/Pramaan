# Pramaan

**Pramaan** (Hindi/Marathi: *"proof, evidence"*) is a Chrome Extension (MV3) and FastAPI backend that verifies social-media posts across text, image, and metadata in **Marathi, Hindi, Tamil, Bengali, and English**, returning a calibrated `0–100` veracity score, plain-language reasons, and validated credible source links.

## Documentation

- [PRD.md](PRD.md) — Product requirements, user flows, metrics, and scope
- [ARCHITECTURE.md](ARCHITECTURE.md) — Monorepo layout, data flow, and tech stack
- [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) — Visual tokens, typography, components, and accessibility
- [AGENTS.md](AGENTS.md) — Engineering standards, security boundaries, and commands
- [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) — Phased implementation roadmap

## Quickstart (Phase 0 Scaffold)

### Backend (FastAPI)

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn apps.api.main:app --reload --port 8000
```

### Extension (Chrome MV3)

```bash
cd apps/extension
npm ci
npm run build
```

Load `apps/extension/dist` as an unpacked extension in `chrome://extensions`.
