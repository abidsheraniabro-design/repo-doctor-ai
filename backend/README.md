# Repo Doctor AI backend

The analysis core, FastAPI application and CLI for [Repo Doctor AI](../README.md).

```bash
pip install -r requirements-dev.txt   # or requirements.txt for runtime only
uvicorn repo_doctor.main:app --reload
python3 -m repo_doctor.cli scan ../samples/vulnerable-demo --offline
```

The core package has no FastAPI/Pydantic dependency at import time. The API layer is in
`repo_doctor/main.py`.
