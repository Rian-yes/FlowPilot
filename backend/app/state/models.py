import datetime
from sqlalchemy import Column, Integer, String, DateTime, JSON, Boolean, ForeignKey
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

def utc_now():
    return datetime.datetime.now(datetime.timezone.utc)

class Target(Base):
    """A registered web monitoring target URL."""
    __tablename__ = "targets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False)
    url = Column(String(1024), nullable=False)
    session_name = Column(String(128), nullable=True)
    is_active = Column(Boolean, default=True)
    interval_minutes = Column(Integer, default=30)
    extraction_schema = Column(JSON, nullable=False)  # Serialization of ExtractionSchema
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    snapshots = relationship("Snapshot", back_populates="target", cascade="all, delete-orphan")
    diff_events = relationship("DiffEvent", back_populates="target", cascade="all, delete-orphan")

class Snapshot(Base):
    """Historical snapshot of an extraction cycle."""
    __tablename__ = "snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    target_id = Column(Integer, ForeignKey("targets.id"), nullable=False)
    content_hash = Column(String(64), nullable=False)
    extracted_data = Column(JSON, nullable=False)
    screenshot_path = Column(String(512), nullable=True)
    created_at = Column(DateTime, default=utc_now)

    target = relationship("Target", back_populates="snapshots")

class DiffEvent(Base):
    """Verified differential state change between two snapshots."""
    __tablename__ = "diff_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    target_id = Column(Integer, ForeignKey("targets.id"), nullable=False)
    previous_snapshot_id = Column(Integer, ForeignKey("snapshots.id"), nullable=True)
    current_snapshot_id = Column(Integer, ForeignKey("snapshots.id"), nullable=False)
    changes = Column(JSON, nullable=False)  # Dict of changed keys: {"old": ..., "new": ...}
    created_at = Column(DateTime, default=utc_now)

    target = relationship("Target", back_populates="diff_events")

class UserProfile(Base):
    """Stored persona/user profile for automated form filling."""
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False, unique=True)
    is_default = Column(Boolean, default=False)
    data = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

class LearnedFieldMapping(Base):
    """User-taught domain-specific CSS selector -> profile_key mapping."""
    __tablename__ = "learned_field_mappings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    domain = Column(String(256), nullable=False, index=True)
    selector = Column(String(512), nullable=False)
    profile_key = Column(String(128), nullable=False)
    field_label = Column(String(256), nullable=True)
    created_at = Column(DateTime, default=utc_now)

