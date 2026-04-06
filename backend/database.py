"""
Database models and configuration for CBSE Teaching Assistant
"""
from datetime import datetime
from typing import List, Optional
from sqlalchemy import create_engine, Column, String, DateTime, Boolean, Text, ForeignKey, Integer, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./cbse_assistant.db")

engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Teacher(Base):
    """Teacher model - stores teacher information and notification preferences"""
    __tablename__ = "teachers"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    phone = Column(String)
    whatsapp = Column(String)
    slack_id = Column(String)

    # Teaching details
    subjects = Column(JSON, default=list)  # ["Mathematics", "Physics"]
    grades = Column(JSON, default=list)    # ["Class 10", "Class 12"]

    # Notification preferences
    notification_channels = Column(JSON, default=list)  # ["email"]
    notify_enabled = Column(Boolean, default=True)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    last_login = Column(DateTime)

    # Relationships
    notifications = relationship("Notification", back_populates="teacher")


class Circular(Base):
    """Circular model - stores CBSE circular metadata"""
    __tablename__ = "circulars"

    id = Column(String, primary_key=True)
    circular_id = Column(String, unique=True, nullable=False)  # Official CBSE ID
    title = Column(Text, nullable=False)
    date = Column(DateTime, nullable=False)
    category = Column(String)  # Assessment, Exam, Curriculum, etc.

    # URLs and paths
    url = Column(String, nullable=False)
    detail_page_url = Column(String)

    # Processing status
    processed = Column(Boolean, default=False)
    notified = Column(Boolean, default=False)

    # Content summary (for quick display)
    summary = Column(Text)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    documents = relationship("CircularDocument", back_populates="circular")
    notifications = relationship("Notification", back_populates="circular")


class CircularDocument(Base):
    """Document model - stores individual PDFs/documents for each circular"""
    __tablename__ = "circular_documents"

    id = Column(String, primary_key=True)
    circular_id = Column(String, ForeignKey("circulars.id"), nullable=False)

    # Document details
    document_type = Column(String)  # main, annexure, notice, form
    title = Column(String)
    url = Column(String, nullable=False)
    file_path = Column(String)

    # Content tracking
    content_hash = Column(String, unique=True)  # MD5 hash for deduplication
    text_content = Column(Text)  # Extracted text

    # Processing status
    downloaded = Column(Boolean, default=False)
    processed = Column(Boolean, default=False)
    embedded = Column(Boolean, default=False)  # Added to Pinecone

    # Embedded links found in this document
    embedded_links = Column(JSON, default=list)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    file_size_bytes = Column(Integer)

    # Relationships
    circular = relationship("Circular", back_populates="documents")


class Notification(Base):
    """Notification model - tracks notifications sent to teachers"""
    __tablename__ = "notifications"

    id = Column(String, primary_key=True)
    teacher_id = Column(String, ForeignKey("teachers.id"), nullable=False)
    circular_id = Column(String, ForeignKey("circulars.id"), nullable=False)

    # Notification details
    channel = Column(String, nullable=False)  # email
    title = Column(String, nullable=False)
    message = Column(Text, nullable=False)

    # Delivery status
    status = Column(String, default="pending")  # pending, sent, delivered, failed, read
    sent_at = Column(DateTime)
    delivered_at = Column(DateTime)
    read_at = Column(DateTime)

    # Error tracking
    error_message = Column(Text)
    retry_count = Column(Integer, default=0)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    teacher = relationship("Teacher", back_populates="notifications")
    circular = relationship("Circular", back_populates="notifications")


class CrawlerLog(Base):
    """Crawler log - tracks crawler runs and status"""
    __tablename__ = "crawler_logs"

    id = Column(String, primary_key=True)
    run_at = Column(DateTime, default=datetime.utcnow)
    status = Column(String)  # started, completed, failed

    # Statistics
    circulars_found = Column(Integer, default=0)
    new_circulars = Column(Integer, default=0)
    pdfs_downloaded = Column(Integer, default=0)
    notifications_sent = Column(Integer, default=0)

    # Timing
    duration_seconds = Column(Integer)

    # Errors
    error_message = Column(Text)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)


def init_db():
    """Initialize database - create all tables"""
    Base.metadata.create_all(bind=engine)
    print("Database initialized successfully!")


def get_db():
    """Get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


if __name__ == "__main__":
    # Initialize database when run directly
    init_db()
