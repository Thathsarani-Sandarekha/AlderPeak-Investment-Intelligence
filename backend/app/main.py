"""FastAPI entrypoint for AlderPeak Residential Intelligence."""
import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import OperationalError
from fastapi.responses import JSONResponse

load_dotenv()
from app.api.routes import router as preview_router  # noqa: E402
from app.api.persistence import router as storage_router  # noqa: E402
from app.api.agents import router as agents_router  # noqa: E402
from app.api.reviews import router as review_router  # noqa: E402
from app.api.rent_scenarios import router as rent_scenarios_router  # noqa: E402

app = FastAPI(title="AlderPeak Residential Intelligence API", version="1.0.0",
              description="Synthetic property underwriting, single-LLM analyst and deterministic evidence safeguards.")
origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if origin.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"])


@app.exception_handler(OperationalError)
def db_unavailable(request, exc):
    # Do not expose database credentials or internal exception strings to clients.
    return JSONResponse(status_code=503, content={"detail": "Database unavailable. Check DATABASE_URL and run Alembic migrations."})


app.include_router(preview_router)
app.include_router(storage_router)

app.include_router(agents_router)

app.include_router(review_router)

app.include_router(rent_scenarios_router)
