"""
╔══════════════════════════════════════════════════════════════════════╗
║           DARYO.UZ YANGILIKLAR API — Professional FastAPI            ║
║           O'zbekiston va Jahon yangiliklari qidiruv tizimi           ║
╚══════════════════════════════════════════════════════════════════════╝

Ishga tushirish:
    pip install fastapi uvicorn httpx
    uvicorn main:app --reload --host 0.0.0.0 --port 8000

Swagger UI: http://localhost:8000/docs
ReDoc:       http://localhost:8000/redoc
"""

from fastapi import FastAPI, Query, Path, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.openapi.utils import get_openapi
from pydantic import BaseModel, Field
from typing import Optional, List, Any
import httpx
import re
from datetime import datetime

# ─────────────────────────────────────────────
#  App yaratish
# ─────────────────────────────────────────────
app = FastAPI(
    title="🇺🇿 O'zbekiston & Jahon Yangiliklari API",
    description="""
## 📰 Daryo.uz ma'lumotlar bazasidan real yangiliklar

Bu API **daryo.uz** saytidan O'zbekiston va jahon bo'yicha yangilik qidiruv va ko'rsatish imkonini beradi.

### 🔑 Asosiy imkoniyatlar:
- 🔍 **Qidiruv** — istalgan mavzu bo'yicha yangilik qidirish
- 📋 **Ro'yxat** — yangiliklar sahifalab chiqarish (pagination)
- 📄 **Batafsil** — har bir yangilik slug orqali to'liq ko'rish
- 🖼️ **Rasm URL** — to'liq rasm manzili
- 🏷️ **Kategoriya** — mavzular bo'yicha filterlash
- 📊 **Statistika** — ko'rishlar soni va ma'lumotlar

### 🌐 Ma'lumot manbai:
> Barcha yangiliklar **data.daryo.uz** orqali olinadi va haqiqiy ma'lumotlar asosida ko'rsatiladi.
    """,
    version="2.0.0",
    contact={
        "name": "API Support",
        "url": "https://daryo.uz",
        "email": "info@daryo.uz",
    },
    license_info={
        "name": "Daryo.uz © 2026",
        "url": "https://daryo.uz",
    },
    docs_url="/docs",
    redoc_url="/redoc",
)

# ─────────────────────────────────────────────
#  CORS — barcha domenlardan ruxsat
# ─────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────
#  Konstantalar
# ─────────────────────────────────────────────
DARYO_API_BASE = "https://data.daryo.uz/api/v1/site"
DARYO_IMG_BASE = "https://images.daryo.uz/"
DARYO_NEWS_BASE = "https://daryo.uz/"
DEFAULT_TIMEOUT = 15.0

# ─────────────────────────────────────────────
#  Pydantic modellari (Response schema)
# ─────────────────────────────────────────────

class NewsItem(BaseModel):
    id: int = Field(..., description="Yangilik unikal ID raqami")
    title: str = Field(..., description="Yangilik sarlavhasi")
    slug: str = Field(..., description="Yangilik URL slug (noyob identifikator)")
    short_content: str = Field("", description="Qisqa mazmun (HTML formatda bo'lishi mumkin)")
    short_content_plain: str = Field("", description="Qisqa mazmun (HTML teglarsiz, toza matn)")
    category: str = Field("", description="Kategoriya nomi")
    category_slug: str = Field("", description="Kategoriya slug")
    image_url: str = Field("", description="Yangilik rasmi to'liq URL manzili")
    news_url: str = Field("", description="Yangilik daryo.uz saytidagi to'liq URL")
    views: int = Field(0, description="Ko'rishlar soni")
    date: str = Field("", description="Nashr sanasi (YYYY-MM-DD HH:MM:SS)")
    date_formatted: str = Field("", description="Nashr sanasi (o'qilishi qulay format)")
    type: str = Field("news", description="Yangilik turi (news, article, ...)")
    is_important: bool = Field(False, description="Muhim yangilikmi?")
    has_video: bool = Field(False, description="Video bormi?")
    has_audio: bool = Field(False, description="Audio bormi?")
    author: str = Field("", description="Muallif ismi")
    status: str = Field("publish", description="Nashr holati")


class NewsListResponse(BaseModel):
    success: bool = Field(True, description="So'rov muvaffaqiyatli bajarildi")
    query: str = Field("", description="Qidiruv so'rovi")
    total: int = Field(0, description="Jami topilgan yangiliklar soni")
    limit: int = Field(27, description="Bir sahifadagi yangiliklar soni")
    offset: int = Field(0, description="Boshlang'ich pozitsiya (sahifalash)")
    page: int = Field(1, description="Joriy sahifa raqami")
    total_pages: int = Field(1, description="Jami sahifalar soni")
    data: List[NewsItem] = Field([], description="Yangiliklar ro'yxati")


class NewsDetailResponse(BaseModel):
    success: bool = Field(True, description="So'rov muvaffaqiyatli bajarildi")
    data: NewsItem = Field(..., description="Yangilik batafsil ma'lumoti")


class ErrorResponse(BaseModel):
    success: bool = Field(False, description="Xatolik yuz berdi")
    error: str = Field(..., description="Xatolik tavsifi")
    detail: str = Field("", description="Qo'shimcha xatolik ma'lumoti")


class HealthResponse(BaseModel):
    status: str = Field("ok", description="API holati")
    message: str = Field("", description="Xabar")
    version: str = Field("2.0.0", description="API versiyasi")
    source: str = Field("data.daryo.uz", description="Ma'lumot manbai")
    timestamp: str = Field("", description="Hozirgi vaqt")


# ─────────────────────────────────────────────
#  Yordamchi funksiyalar
# ─────────────────────────────────────────────

def strip_html(text: str) -> str:
    """HTML teglarini olib tashlash"""
    if not text:
        return ""
    clean = re.sub(r'<[^>]+>', '', text)
    clean = re.sub(r'&nbsp;', ' ', clean)
    clean = re.sub(r'&amp;', '&', clean)
    clean = re.sub(r'&lt;', '<', clean)
    clean = re.sub(r'&gt;', '>', clean)
    clean = re.sub(r'&quot;', '"', clean)
    clean = re.sub(r'&#39;', "'", clean)
    clean = re.sub(r'\s+', ' ', clean).strip()
    return clean


def format_date(date_str: str) -> str:
    """Sanani o'qilishi qulay formatga o'girish"""
    if not date_str:
        return ""
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")
        months_uz = [
            "Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun",
            "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"
        ]
        return f"{dt.day} {months_uz[dt.month - 1]} {dt.year}, {dt.strftime('%H:%M')}"
    except Exception:
        return date_str


def build_image_url(img_path: str) -> str:
    """Rasm yo'lidan to'liq URL yaratish"""
    if not img_path:
        return ""
    if img_path.startswith("http"):
        return img_path
    return f"{DARYO_IMG_BASE}{img_path}"


def build_news_url(slug: str) -> str:
    """Yangilik to'liq URL manzili"""
    if not slug:
        return ""
    return f"{DARYO_NEWS_BASE}news/{slug}"


def parse_news_item(raw: dict) -> NewsItem:
    """Xom API ma'lumotini NewsItem modeliga o'girish"""
    short_raw = raw.get("short_content") or raw.get("content") or ""
    slug = raw.get("slug") or ""
    return NewsItem(
        id=raw.get("id", 0),
        title=raw.get("title") or "Sarlavhasiz",
        slug=slug,
        short_content=short_raw,
        short_content_plain=strip_html(short_raw),
        category=raw.get("category") or "",
        category_slug=raw.get("category_slug") or "",
        image_url=build_image_url(raw.get("img") or ""),
        news_url=build_news_url(slug),
        views=raw.get("views") or 0,
        date=raw.get("date") or raw.get("created_at") or "",
        date_formatted=format_date(raw.get("date") or raw.get("created_at") or ""),
        type=raw.get("type") or "news",
        is_important=raw.get("is_important") or False,
        has_video=raw.get("has_video") or False,
        has_audio=raw.get("has_audio") or False,
        author=raw.get("author") or raw.get("author_name") or raw.get("author_fio") or "",
        status=raw.get("status") or "publish",
    )


async def fetch_daryo(endpoint: str, params: dict = None) -> dict:
    """Daryo API ga HTTP so'rov yuborish"""
    url = f"{DARYO_API_BASE}{endpoint}"
    async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
        try:
            response = await client.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except httpx.TimeoutException:
            raise HTTPException(
                status_code=504,
                detail="Daryo API dan javob kelmadi (timeout). Keyinroq urinib ko'ring."
            )
        except httpx.HTTPStatusError as e:
            raise HTTPException(
                status_code=e.response.status_code,
                detail=f"Daryo API xatosi: {e.response.status_code}"
            )
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Kutilmagan xatolik: {str(e)}"
            )


# ─────────────────────────────────────────────
#  ENDPOINTLAR
# ─────────────────────────────────────────────

# 1️⃣  Bosh sahifa — API haqida ma'lumot
@app.get(
    "/",
    response_class=HTMLResponse,
    summary="API bosh sahifasi",
    tags=["🏠 Umumiy"],
    include_in_schema=False,
)
async def root():
    html = """
    <!DOCTYPE html>
    <html lang="uz">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>🇺🇿 O'zbekiston Yangiliklari API</title>
        <style>
            * { margin: 0; padding: 0; box-sizing: border-box; }
            body {
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
                min-height: 100vh;
                display: flex;
                align-items: center;
                justify-content: center;
                padding: 20px;
            }
            .container {
                background: rgba(255,255,255,0.05);
                backdrop-filter: blur(20px);
                border: 1px solid rgba(255,255,255,0.1);
                border-radius: 24px;
                padding: 50px;
                max-width: 900px;
                width: 100%;
                color: white;
                box-shadow: 0 25px 50px rgba(0,0,0,0.4);
            }
            .flag { font-size: 60px; text-align: center; margin-bottom: 10px; }
            h1 {
                text-align: center;
                font-size: 2.2rem;
                font-weight: 700;
                background: linear-gradient(90deg, #00b4d8, #48cae4, #90e0ef);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
                margin-bottom: 8px;
            }
            .subtitle {
                text-align: center;
                color: rgba(255,255,255,0.6);
                font-size: 1rem;
                margin-bottom: 40px;
            }
            .version-badge {
                display: inline-block;
                background: #00b4d8;
                color: white;
                padding: 3px 12px;
                border-radius: 20px;
                font-size: 0.8rem;
                font-weight: 600;
                margin-left: 8px;
                vertical-align: middle;
            }
            .endpoints {
                display: grid;
                gap: 16px;
                margin: 30px 0;
            }
            .endpoint {
                background: rgba(255,255,255,0.06);
                border: 1px solid rgba(255,255,255,0.08);
                border-radius: 14px;
                padding: 20px 24px;
                transition: all 0.3s ease;
            }
            .endpoint:hover {
                background: rgba(255,255,255,0.1);
                border-color: rgba(0,180,216,0.4);
                transform: translateX(4px);
            }
            .method {
                display: inline-block;
                padding: 3px 10px;
                border-radius: 6px;
                font-size: 0.75rem;
                font-weight: 700;
                margin-right: 10px;
            }
            .get { background: #10b981; color: white; }
            .path {
                font-family: 'Courier New', monospace;
                font-size: 0.95rem;
                color: #90e0ef;
                font-weight: 600;
            }
            .desc {
                color: rgba(255,255,255,0.55);
                font-size: 0.85rem;
                margin-top: 8px;
                line-height: 1.5;
            }
            .actions {
                display: flex;
                gap: 16px;
                justify-content: center;
                margin-top: 40px;
                flex-wrap: wrap;
            }
            .btn {
                padding: 14px 32px;
                border-radius: 12px;
                text-decoration: none;
                font-weight: 600;
                font-size: 1rem;
                transition: all 0.3s ease;
                display: inline-flex;
                align-items: center;
                gap: 8px;
            }
            .btn-primary {
                background: linear-gradient(135deg, #00b4d8, #0077b6);
                color: white;
                box-shadow: 0 4px 15px rgba(0,180,216,0.4);
            }
            .btn-secondary {
                background: rgba(255,255,255,0.1);
                color: white;
                border: 1px solid rgba(255,255,255,0.2);
            }
            .btn:hover { transform: translateY(-2px); box-shadow: 0 8px 25px rgba(0,180,216,0.5); }
            .divider {
                border: none;
                border-top: 1px solid rgba(255,255,255,0.08);
                margin: 30px 0;
            }
            .footer {
                text-align: center;
                color: rgba(255,255,255,0.35);
                font-size: 0.8rem;
                margin-top: 30px;
            }
            .tag {
                display: inline-block;
                background: rgba(0,180,216,0.15);
                border: 1px solid rgba(0,180,216,0.3);
                color: #90e0ef;
                padding: 2px 8px;
                border-radius: 6px;
                font-size: 0.72rem;
                margin-left: 8px;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="flag">🇺🇿</div>
            <h1>O'zbekiston Yangiliklari API <span class="version-badge">v2.0</span></h1>
            <p class="subtitle">Daryo.uz ma'lumotlar bazasidan real vaqt yangiliklar • FastAPI powered</p>

            <div class="endpoints">
                <div class="endpoint">
                    <span class="method get">GET</span>
                    <span class="path">/api/search?q={so'rov}</span>
                    <span class="tag">🔍 Qidiruv</span>
                    <div class="desc">Istalgan mavzu bo'yicha yangilik qidirish. O'zbekiston, jahon, iqtisodiyot, sport va boshqalar. <code>limit</code> va <code>offset</code> orqali sahifalash.</div>
                </div>
                <div class="endpoint">
                    <span class="method get">GET</span>
                    <span class="path">/api/news?q={so'rov}&limit=&offset=</span>
                    <span class="tag">📋 Ro'yxat</span>
                    <div class="desc">Yangiliklar ro'yxati — sahifalab chiqarish imkoniyati bilan. Umumiy sonni ham qaytaradi.</div>
                </div>
                <div class="endpoint">
                    <span class="method get">GET</span>
                    <span class="path">/api/news/{slug}</span>
                    <span class="tag">📄 Batafsil</span>
                    <div class="desc">Slug orqali alohida yangilikni batafsil ko'rish — rasm, mazmun, sana, muallif va boshqalar.</div>
                </div>
                <div class="endpoint">
                    <span class="method get">GET</span>
                    <span class="path">/api/uzbekistan?limit=&offset=</span>
                    <span class="tag">🏠 O'zbekiston</span>
                    <div class="desc">O'zbekiston haqidagi so'nggi yangiliklar (avtomatik qidiruv: "O'zbekiston").</div>
                </div>
                <div class="endpoint">
                    <span class="method get">GET</span>
                    <span class="path">/api/world?limit=&offset=</span>
                    <span class="tag">🌍 Jahon</span>
                    <div class="desc">Jahon yangiliklari (avtomatik qidiruv: "jahon").</div>
                </div>
                <div class="endpoint">
                    <span class="method get">GET</span>
                    <span class="path">/health</span>
                    <span class="tag">💚 Status</span>
                    <div class="desc">API va ma'lumot manbaiga ulanish holatini tekshirish.</div>
                </div>
            </div>

            <hr class="divider">

            <div class="actions">
                <a href="/docs" class="btn btn-primary">📖 Swagger UI — Interaktiv hujjat</a>
                <a href="/redoc" class="btn btn-secondary">📑 ReDoc hujjati</a>
            </div>

            <div class="footer">
                <p>Ma'lumot manbai: <strong>daryo.uz</strong> | Built with ❤️ FastAPI | © 2026</p>
            </div>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html)


# 2️⃣  Sog'lom holat tekshiruvi
@app.get(
    "/health",
    response_model=HealthResponse,
    summary="API holati tekshiruvi",
    description="API va daryo.uz manbaiga ulanish holatini tekshirish.",
    tags=["🏠 Umumiy"],
)
async def health_check():
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(
                f"{DARYO_API_BASE}/search",
                params={"q": "test", "limit": 1, "offset": 0}
            )
            source_status = "ok" if r.status_code == 200 else "error"
    except Exception:
        source_status = "unreachable"

    return HealthResponse(
        status="ok" if source_status == "ok" else "degraded",
        message=f"API ishlamoqda | Daryo API: {source_status}",
        version="2.0.0",
        source="data.daryo.uz",
        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )


# 3️⃣  Umumiy qidiruv
@app.get(
    "/api/search",
    response_model=NewsListResponse,
    summary="Yangilik qidirish",
    description="""
## 🔍 Yangilik qidiruv

Istalgan so'z bo'yicha daryo.uz yangiliklari bazasidan qidirish.

**Qidiruv misollari:**
- `O'zbekiston` — O'zbekistonga oid yangiliklar
- `jahon` — Jahon yangiliklari
- `iqtisodiyot` — Iqtisodiy yangiliklar
- `sport` — Sport yangiliklari
- `texnologiya` — Texnologiya yangiliklari
- `siyosat` — Siyosiy yangiliklar
    """,
    tags=["🔍 Qidiruv"],
    responses={
        200: {"description": "Muvaffaqiyatli natija"},
        500: {"model": ErrorResponse, "description": "Server xatosi"},
        504: {"model": ErrorResponse, "description": "Daryo API timeout"},
    }
)
async def search_news(
    q: str = Query(
        ...,
        min_length=1,
        max_length=200,
        description="Qidiruv so'rovi (masalan: O'zbekiston, jahon, sport)",
        example="O'zbekiston",
    ),
    limit: int = Query(
        27,
        ge=1,
        le=100,
        description="Bir sahifadagi natijalar soni (1-100, standart: 27)",
    ),
    offset: int = Query(
        0,
        ge=0,
        description="Boshlang'ich pozitsiya, sahifalash uchun (standart: 0)",
    ),
):
    raw = await fetch_daryo("/search", params={"q": q, "limit": limit, "offset": offset})

    items_raw = raw.get("data") or []
    total = raw.get("total") or len(items_raw)
    items = [parse_news_item(item) for item in items_raw]
    page = (offset // limit) + 1 if limit > 0 else 1
    total_pages = max(1, -(-total // limit)) if limit > 0 else 1  # ceiling division

    return NewsListResponse(
        success=True,
        query=q,
        total=total,
        limit=limit,
        offset=offset,
        page=page,
        total_pages=total_pages,
        data=items,
    )


# 4️⃣  Yangiliklar ro'yxati (qidiruv bilan)
@app.get(
    "/api/news",
    response_model=NewsListResponse,
    summary="Yangiliklar ro'yxati",
    description="""
## 📋 Yangiliklar ro'yxati

Yangiliklar ro'yxatini sahifalab ko'rish. Standart qidiruv: **"yangilik"**.

**Sahifalash qo'llanmasi:**
- 1-sahifa: `offset=0`
- 2-sahifa: `offset=27` (limit=27 bo'lsa)
- 3-sahifa: `offset=54`
- Formula: `offset = (page - 1) * limit`
    """,
    tags=["📰 Yangiliklar"],
)
async def get_news_list(
    q: str = Query(
        "yangilik",
        description="Qidiruv so'rovi (standart: 'yangilik')",
        example="O'zbekiston",
    ),
    limit: int = Query(27, ge=1, le=100, description="Bir sahifadagi yangiliklar soni"),
    offset: int = Query(0, ge=0, description="Boshlang'ich pozitsiya"),
):
    raw = await fetch_daryo("/search", params={"q": q, "limit": limit, "offset": offset})
    items_raw = raw.get("data") or []
    total = raw.get("total") or len(items_raw)
    items = [parse_news_item(item) for item in items_raw]
    page = (offset // limit) + 1 if limit > 0 else 1
    total_pages = max(1, -(-total // limit)) if limit > 0 else 1

    return NewsListResponse(
        success=True,
        query=q,
        total=total,
        limit=limit,
        offset=offset,
        page=page,
        total_pages=total_pages,
        data=items,
    )


# 5️⃣  Yangilikni slug orqali batafsil ko'rish
@app.get(
    "/api/news/{slug}",
    response_model=NewsDetailResponse,
    summary="Yangilikni batafsil ko'rish",
    description="""
## 📄 Yangilikni batafsil ko'rish

Yangilik **slug** orqali topish va batafsil ma'lumotlarini ko'rish.

**Slug nima?** — yangilik URL dagi noyob identifikator.

Masalan: `https://daryo.uz/news/ozbekiston-iqtisodiyoti-2026`  
Slug: `ozbekiston-iqtisodiyoti-2026`

**Qanday olish mumkin?**  
`/api/search` yoki `/api/news` endpointidan har bir yangilikda `slug` field keladi.
    """,
    tags=["📰 Yangiliklar"],
    responses={
        200: {"description": "Yangilik topildi"},
        404: {"model": ErrorResponse, "description": "Yangilik topilmadi"},
    }
)
async def get_news_detail(
    slug: str = Path(
        ...,
        description="Yangilik slug identifikatori",
        example="ozbekiston-iqtisodiyoti-2026",
    ),
    q: str = Query(
        None,
        description="Qidiruv so'rovi (slug bilan birga qidiruv aniqligini oshiradi)",
        include_in_schema=False,
    ),
):
    # Slug bo'yicha qidiruv: slug so'zlarini qidiruv uchun ishlatamiz
    # Chunki daryo API to'g'ridan slug endpoint bermaydi,
    # biz qidiruv orqali topamiz va slug bo'yicha filtrlaymiz
    search_term = slug.replace("-", " ")[:50]  # slug-dan qidiruv so'zi

    raw = await fetch_daryo("/search", params={"q": search_term, "limit": 50, "offset": 0})
    items_raw = raw.get("data") or []

    # Slug bo'yicha aniq moslikni topish
    matched = None
    for item in items_raw:
        if item.get("slug") == slug:
            matched = item
            break

    # Agar aniq topilmasa, birinchisini qaytarish
    if not matched and items_raw:
        # Qo'shimcha keng qidiruv
        search_term2 = " ".join(slug.split("-")[:3])
        raw2 = await fetch_daryo("/search", params={"q": search_term2, "limit": 100, "offset": 0})
        items_raw2 = raw2.get("data") or []
        for item in items_raw2:
            if item.get("slug") == slug:
                matched = item
                break

    if not matched:
        raise HTTPException(
            status_code=404,
            detail=f"'{slug}' slug bilan yangilik topilmadi. Avval /api/search orqali qidiring."
        )

    return NewsDetailResponse(success=True, data=parse_news_item(matched))


# 6️⃣  O'zbekiston yangiliklari
@app.get(
    "/api/uzbekistan",
    response_model=NewsListResponse,
    summary="O'zbekiston yangiliklari",
    description="""
## 🇺🇿 O'zbekiston yangiliklari

O'zbekistonga oid so'nggi yangiliklar — siyosat, iqtisodiyot, ijtimoiy hayot va boshqalar.

Avtomatik ravishda **"O'zbekiston"** kalit so'zi bilan qidiriladi.
    """,
    tags=["🇺🇿 O'zbekiston"],
)
async def get_uzbekistan_news(
    limit: int = Query(27, ge=1, le=100, description="Bir sahifadagi yangiliklar soni"),
    offset: int = Query(0, ge=0, description="Boshlang'ich pozitsiya"),
):
    raw = await fetch_daryo("/search", params={"q": "O'zbekiston", "limit": limit, "offset": offset})
    items_raw = raw.get("data") or []
    total = raw.get("total") or len(items_raw)
    items = [parse_news_item(item) for item in items_raw]
    page = (offset // limit) + 1 if limit > 0 else 1
    total_pages = max(1, -(-total // limit)) if limit > 0 else 1

    return NewsListResponse(
        success=True,
        query="O'zbekiston",
        total=total,
        limit=limit,
        offset=offset,
        page=page,
        total_pages=total_pages,
        data=items,
    )


# 7️⃣  Jahon yangiliklari
@app.get(
    "/api/world",
    response_model=NewsListResponse,
    summary="Jahon yangiliklari",
    description="""
## 🌍 Jahon yangiliklari

Dunyo bo'ylab so'nggi yangiliklar — xalqaro munosabatlar, jahon siyosati va boshqalar.

Avtomatik ravishda **"jahon"** kalit so'zi bilan qidiriladi.
    """,
    tags=["🌍 Jahon"],
)
async def get_world_news(
    limit: int = Query(27, ge=1, le=100, description="Bir sahifadagi yangiliklar soni"),
    offset: int = Query(0, ge=0, description="Boshlang'ich pozitsiya"),
):
    raw = await fetch_daryo("/search", params={"q": "jahon", "limit": limit, "offset": offset})
    items_raw = raw.get("data") or []
    total = raw.get("total") or len(items_raw)
    items = [parse_news_item(item) for item in items_raw]
    page = (offset // limit) + 1 if limit > 0 else 1
    total_pages = max(1, -(-total // limit)) if limit > 0 else 1

    return NewsListResponse(
        success=True,
        query="jahon",
        total=total,
        limit=limit,
        offset=offset,
        page=page,
        total_pages=total_pages,
        data=items,
    )


# 8️⃣  Sport yangiliklari
@app.get(
    "/api/sport",
    response_model=NewsListResponse,
    summary="Sport yangiliklari",
    description="Sport yangiliklari: futbol, boks, shaxmat va boshqa sport turlari.",
    tags=["⚽ Sport"],
)
async def get_sport_news(
    limit: int = Query(27, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    raw = await fetch_daryo("/search", params={"q": "sport", "limit": limit, "offset": offset})
    items_raw = raw.get("data") or []
    total = raw.get("total") or len(items_raw)
    items = [parse_news_item(item) for item in items_raw]
    page = (offset // limit) + 1 if limit > 0 else 1
    total_pages = max(1, -(-total // limit)) if limit > 0 else 1
    return NewsListResponse(success=True, query="sport", total=total, limit=limit, offset=offset, page=page, total_pages=total_pages, data=items)


# 9️⃣  Iqtisodiyot yangiliklari
@app.get(
    "/api/economy",
    response_model=NewsListResponse,
    summary="Iqtisodiyot yangiliklari",
    description="Iqtisodiyot, biznes, investitsiya va moliya yangiliklari.",
    tags=["💰 Iqtisodiyot"],
)
async def get_economy_news(
    limit: int = Query(27, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    raw = await fetch_daryo("/search", params={"q": "iqtisodiyot", "limit": limit, "offset": offset})
    items_raw = raw.get("data") or []
    total = raw.get("total") or len(items_raw)
    items = [parse_news_item(item) for item in items_raw]
    page = (offset // limit) + 1 if limit > 0 else 1
    total_pages = max(1, -(-total // limit)) if limit > 0 else 1
    return NewsListResponse(success=True, query="iqtisodiyot", total=total, limit=limit, offset=offset, page=page, total_pages=total_pages, data=items)


# 🔟  Texnologiya yangiliklari
@app.get(
    "/api/tech",
    response_model=NewsListResponse,
    summary="Texnologiya yangiliklari",
    description="IT, texnologiya, sun'iy intellekt va innovatsiya yangiliklari.",
    tags=["💻 Texnologiya"],
)
async def get_tech_news(
    limit: int = Query(27, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    raw = await fetch_daryo("/search", params={"q": "texnologiya", "limit": limit, "offset": offset})
    items_raw = raw.get("data") or []
    total = raw.get("total") or len(items_raw)
    items = [parse_news_item(item) for item in items_raw]
    page = (offset // limit) + 1 if limit > 0 else 1
    total_pages = max(1, -(-total // limit)) if limit > 0 else 1
    return NewsListResponse(success=True, query="texnologiya", total=total, limit=limit, offset=offset, page=page, total_pages=total_pages, data=items)


# ─────────────────────────────────────────────
#  Global xato ushlovchi
# ─────────────────────────────────────────────
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": str(exc.detail),
            "detail": f"HTTP {exc.status_code} xatosi yuz berdi",
        },
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": "Kutilmagan server xatosi",
            "detail": str(exc),
        },
    )


# ─────────────────────────────────────────────
#  OpenAPI schema sozlamalari
# ─────────────────────────────────────────────
def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
        contact=app.contact,
        license_info=app.license_info,
    )
    schema["info"]["x-logo"] = {"url": "https://daryo.uz/favicon.ico"}
    app.openapi_schema = schema
    return app.openapi_schema


app.openapi = custom_openapi


# ─────────────────────────────────────────────
#  Ishga tushirish
# ─────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
