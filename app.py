import os
import secrets
from urllib.parse import urlencode
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import RedirectResponse, HTMLResponse, JSONResponse
from dotenv import load_dotenv
import httpx

load_dotenv()
app = FastAPI(title="NIFTY Signal Desk — Signal Only")

CLIENT_ID = os.getenv("UPSTOX_CLIENT_ID", "")
CLIENT_SECRET = os.getenv("UPSTOX_CLIENT_SECRET", "")
REDIRECT_URI = os.getenv("UPSTOX_REDIRECT_URI", "http://127.0.0.1:8000/auth/callback")
APP_BASE_URL = os.getenv("APP_BASE_URL", "http://127.0.0.1:8000")

# Local-development memory only. Replace with encrypted server-side persistence in production.
access_token = None
oauth_state = None

@app.get("/", response_class=HTMLResponse)
async def home():
    return open("static/index.html", encoding="utf-8").read()

@app.get("/auth/login")
async def login():
    global oauth_state
    if not CLIENT_ID or not CLIENT_SECRET:
        raise HTTPException(503, "Set UPSTOX_CLIENT_ID and UPSTOX_CLIENT_SECRET in .env first.")
    oauth_state = secrets.token_urlsafe(24)
    params = {
        "response_type": "code",
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "state": oauth_state,
    }
    return RedirectResponse("https://api.upstox.com/v2/login/authorization/dialog?" + urlencode(params))

@app.get("/auth/callback")
async def callback(request: Request, code: str = "", state: str = "", error: str = ""):
    global access_token, oauth_state
    if error:
        return HTMLResponse(f"<h2>Upstox authorization declined</h2><p>{error}</p>", status_code=400)
    if not code:
        raise HTTPException(400, "Missing authorization code.")
    if not oauth_state or not secrets.compare_digest(state, oauth_state):
        raise HTTPException(400, "OAuth state mismatch. Start login again.")
    oauth_state = None
    payload = {
        "code": code,
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
    }
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            "https://api.upstox.com/v2/login/authorization/token",
            data=payload,
            headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
        )
    if response.status_code != 200:
        raise HTTPException(response.status_code, "Upstox token exchange failed. Check app settings and redirect URI.")
    access_token = response.json().get("access_token")
    if not access_token:
        raise HTTPException(502, "Upstox response did not include an access token.")
    return RedirectResponse(APP_BASE_URL + "/?connected=1")

@app.get("/api/status")
async def status():
    return JSONResponse({
        "broker_connected": bool(access_token),
        "feed_connected": False,
        "signal": "WAIT",
        "reason": "Market feed and a verified strategy are not connected in this scaffold.",
        "orders_enabled": False,
    })

@app.post("/auth/logout")
async def logout():
    global access_token
    access_token = None
    return {"ok": True, "orders_enabled": False}
