# MedRAG-Insight

`MedRAG-Insight` is a medical-domain RAG project derived from `Langchain-Chatchat`. This repository focuses on the server-side part of the system, including medical knowledge retrieval, graph-enhanced retrieval, personalized RAG, and supporting backend services.

## Repository Scope

This repository mainly includes:

- Server source code in `chatchat/`, `langchain_chatchat/`, and `langchain_chatRAG/`
- Deployment and helper scripts in `deploy/` and `scripts/`
- Documentation and tests in `docs/` and `tests/`
- Project configuration files such as `pyproject.toml`, `poetry.lock`, and `*.yaml`

## Not Included In GitHub Upload

The following local artifacts are intentionally ignored:

- Local environment files such as `.env`, `.venv/`, and `node_modules/`
- Runtime logs and temporary files
- Local knowledge base databases and vector indexes
- Local model weights, checkpoints, and large binary assets

After cloning the repository, prepare your own runtime environment, model files, and knowledge base data before running the project.

## Quick Start

```powershell
poetry install
```

Then update local configuration files such as `basic_settings.yaml`, `model_settings.yaml`, and `kb_settings.yaml` for your environment.

## Attribution

This project is based on [Langchain-Chatchat](https://github.com/chatchat-space/Langchain-Chatchat) and extends it for a medical RAG use case.
