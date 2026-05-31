from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Load workflows/.env into the process environment before importing routers/service.
# ChatOpenAI (and the OpenAI SDK) read OPENAI_API_KEY from os.environ; the backend
# does not otherwise auto-load .env. Path is anchored to this file, not the cwd.
load_dotenv(Path(__file__).resolve().parent.parent / '.env')

from .routers import router

app = FastAPI(title='Workflow Execution Service')

# Add CORS middleware
app.add_middleware(
	CORSMiddleware,
	allow_origins=['http://localhost:5173'],
	allow_credentials=True,
	allow_methods=['*'],
	allow_headers=['*'],
)

# Include routers
app.include_router(router)


# Optional standalone runner
if __name__ == '__main__':
	uvicorn.run('api:app', host='127.0.0.1', port=8000, log_level='info')
