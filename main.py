
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from .scraper import scrape_property_data
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from playwright.async_api import async_playwright
import os

# Lifespan event handler to manage browser resource
@asynccontextmanager
async def lifespan(app: FastAPI):
    print("[INFO] Starting up... Launching Browser")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        app.state.browser = browser
        yield
        print("[INFO] Shutting down... Closing Browser")
        await browser.close()

app = FastAPI(lifespan=lifespan)

# Enable CORS for the frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class AnalysisRequest(BaseModel):
    url: str
    api_key: str 

@app.get("/")
def read_root():
    return {"status": "ok", "message": "TuFicha Scraper API is running"}

@app.post("/analyze")
async def analyze_property(request: AnalysisRequest, fastapi_req: Request):
    try:
        # Reuse the browser instance from app state
        if not hasattr(fastapi_req.app.state, 'browser'):
             raise HTTPException(status_code=500, detail="Browser not initialized")
             
        data = await scrape_property_data(request.url, request.api_key, fastapi_req.app.state.browser)
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
