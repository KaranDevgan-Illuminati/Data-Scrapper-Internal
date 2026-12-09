"""Pydantic I/O schemas for 4 core endpoints + jobs + extraction."""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime  # noqa: F401


# ---------- Common render options ---------- #
class RenderOptions(BaseModel):
    engine: str = Field("chromium", description="chromium|firefox|webkit")
    wait_until: str = Field("networkidle", description="load|domcontentloaded|networkidle")
    wait_for_selector: Optional[str] = None
    wait_ms: int = Field(0, ge=0, le=30000)
    timeout_ms: int = Field(30000, ge=1000, le=120000)
    user_agent: Optional[str] = None
    extra_http_headers: Optional[Dict[str, str]] = None
    stealth: bool = True
    screenshot: bool = False
    full_page_screenshot: bool = False
    proxy: Optional[str] = None                      # override; else uses rotation pool
    block_resources: bool = False                    # block image/font/media/stylesheet
    ignore_https_errors: bool = False
    retries: int = Field(2, ge=0, le=5)
    retry_backoff_ms: int = Field(1200, ge=100, le=10000)
    use_cache: bool = True
    cache_ttl_seconds: int = 3600


# ---------- /scrape ---------- #
class ScrapeRequest(BaseModel):
    url: str
    render: RenderOptions = RenderOptions()
    formats: List[str] = Field(default_factory=lambda: ["markdown", "html", "links"])
    include_tags: Optional[List[str]] = None   # only keep these tags
    exclude_tags: Optional[List[str]] = None   # drop these tags
    only_main_content: bool = True


class ScrapeResponse(BaseModel):
    url: str
    title: str = ""
    markdown: Optional[str] = None
    html: Optional[str] = None
    raw_html: Optional[str] = None
    links: List[str] = []
    screenshot_url: Optional[str] = None
    sections: List[Dict[str, Any]] = []     # [{id, level, heading, anchor, md}]
    meta: Dict[str, Any] = {}
    cached: bool = False


# ---------- /crawl ---------- #
class CrawlRequest(BaseModel):
    url: str
    max_depth: int = Field(2, ge=0, le=5)
    max_pages: int = Field(25, ge=1, le=500)
    same_domain: bool = True
    include_patterns: List[str] = []    # regex; URL must match ONE if non-empty
    exclude_patterns: List[str] = []
    use_sitemap: bool = True
    render: RenderOptions = RenderOptions()


# ---------- /map ---------- #
class MapRequest(BaseModel):
    url: str
    include_subdomains: bool = False
    limit: int = Field(500, ge=1, le=5000)
    search: Optional[str] = None  # substring filter


class MapResponse(BaseModel):
    url: str
    total: int
    urls: List[str]
    sources: Dict[str, int] = {}  # {sitemap: N, robots: N, html: N}


# ---------- /search ---------- #
class SearchRequest(BaseModel):
    query: str
    limit: int = Field(5, ge=1, le=20)
    region: str = "wt-wt"
    scrape_results: bool = True
    render: RenderOptions = RenderOptions()


class SearchResultItem(BaseModel):
    title: str
    url: str
    snippet: str = ""
    markdown: Optional[str] = None
    scrape_error: Optional[str] = None


# ---------- Jobs ---------- #
class JobCreateResponse(BaseModel):
    job_id: str
    status: str


class JobStatus(BaseModel):
    id: str
    kind: str
    status: str
    progress: float
    message: str
    error: str = ""
    result: Any = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# ---------- Extraction (section/selector picker) ---------- #
class SectionPick(BaseModel):
    id: str                                # section id from scrape output
    label: Optional[str] = None            # column name override


class SelectorPick(BaseModel):
    css: str
    label: str
    attr: Optional[str] = None             # if set, extract attribute instead of text
    multi: bool = False                    # multiple elements -> list


class ExtractionRequest(BaseModel):
    url: str
    use_cache: bool = True
    sections: List[SectionPick] = []
    selectors: List[SelectorPick] = []
    render: RenderOptions = RenderOptions()


class ExtractionResponse(BaseModel):
    url: str
    rows: List[Dict[str, Any]]             # typically single-row aggregate; list for multi selectors
    columns: List[str]


class ExportRequest(BaseModel):
    rows: List[Dict[str, Any]]
    columns: Optional[List[str]] = None
    format: str = Field("csv", pattern="^(csv|json|xlsx|md)$")
    filename: Optional[str] = None
