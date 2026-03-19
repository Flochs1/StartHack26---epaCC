"""epaCC Smart Health Data Mapping — FastAPI Application."""
import os
import yaml
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.models.database import init_db
from backend.api.routes import router

def load_config() -> dict:
    config_path = os.path.join(os.path.dirname(__file__), "config", "config.yaml")
    with open(config_path) as f:
        return yaml.safe_load(f)


config = load_config()

app = FastAPI(
    title="epaCC — Smart Health Data Mapping",
    description="Intelligent healthcare data harmonization pipeline",
    version="1.0.0",
)

# CORS for Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.get("server", {}).get("cors_origins", ["http://localhost:3000"]),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize database
db_path = os.path.join(os.path.dirname(__file__), config["database"]["path"])
init_db(db_path)

# Ensure upload directory exists
upload_dir = os.path.join(os.path.dirname(__file__), config["pipeline"]["upload_dir"])
os.makedirs(upload_dir, exist_ok=True)

rules_dir = os.path.join(os.path.dirname(__file__), config["pipeline"]["rules_dir"])
os.makedirs(rules_dir, exist_ok=True)

# Register routes under /api/v1
app.include_router(router, prefix="/api/v1")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host=config.get("server", {}).get("host", "0.0.0.0"),
        port=config.get("server", {}).get("port", 8000),
        reload=True,
    )
