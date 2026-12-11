"""
ORM models:
- Job       : async crawl/search jobs (background task + polling).
- CacheEntry: URL->rendered HTML+MD cache with TTL.
- Extraction: saved user extraction results (optional persistence).
"""
from sqlalchemy import Column, Integer, String, Text, Float, DateTime, JSON
from datetime import datetime
from .database import Base


class Batch(Base):
    """Multi-URL concurrent scrape batch grouping N child Job rows."""
    __tablename__ = "batches"
    id = Column(String(36), primary_key=True)             # uuid
    name = Column(String(255), default="")
    status = Column(String(20), default="pending")        # pending|running|done|partial|error|cancelled
    concurrency = Column(Integer, default=3)
    total = Column(Integer, default=0)
    completed = Column(Integer, default=0)
    failed = Column(Integer, default=0)
    params = Column(JSON, default=dict)                   # shared default params
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Job(Base):
    __tablename__ = "jobs"
    id = Column(String(36), primary_key=True)             # uuid
    batch_id = Column(String(36), nullable=True, index=True)
    kind = Column(String(20), nullable=False)             # scrape|crawl|map|search
    status = Column(String(20), default="pending")        # pending|running|done|error|cancelled
    params = Column(JSON, default=dict)                   # input params
    progress = Column(Float, default=0.0)                 # 0..1
    message = Column(Text, default="")                    # latest status text
    result = Column(JSON, default=dict)                   # output payload
    error = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class CacheEntry(Base):
    __tablename__ = "cache"
    url_hash = Column(String(64), primary_key=True)       # sha256 of url + render opts
    url = Column(Text, nullable=False)
    html = Column(Text, default="")
    raw_html = Column(Text, default="")
    markdown = Column(Text, default="")
    title = Column(Text, default="")
    screenshot_path = Column(Text, default="")
    links = Column(JSON, default=list)
    meta = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)


class Extraction(Base):
    """Optional: persist user's extraction so they can re-download later."""
    __tablename__ = "extractions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    source_url = Column(Text)
    selectors = Column(JSON, default=dict)
    rows = Column(JSON, default=list)
    created_at = Column(DateTime, default=datetime.utcnow)
