import os
import json
from uuid import uuid4
from typing import List, Optional
from datetime import datetime

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, UploadFile, File, Form, Depends
from fastapi.middleware.cors import CORSMiddleware
from livekit.api import LiveKitAPI, AccessToken, VideoGrants, CreateRoomRequest
from pydantic import BaseModel, EmailStr, field_validator
from sqlalchemy.orm import Session
import uvicorn

from database import get_db, init_db, Teacher, Circular, CircularDocument
from document_processor import DocumentProcessor
from rag_manager import RAGManager

load_dotenv()

# Get LiveKit API key and secret from environment variables
api_key = os.environ.get('LIVEKIT_API_KEY')
api_secret = os.environ.get('LIVEKIT_API_SECRET')
livekit_url = os.environ.get('LIVEKIT_URL')

app = FastAPI(title="CBSE Teaching Assistant API")

# Initialize database on startup
@app.on_event("startup")
async def startup_event():
    init_db()

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For development, in production specify domains
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Services
doc_processor = DocumentProcessor()
rag_manager = RAGManager()

# Pydantic models
class TeacherCreate(BaseModel):
    name: str
    email: EmailStr
    phone: Optional[str] = None
    whatsapp: Optional[str] = None
    subjects: List[str] = []
    grades: List[str] = []
    notification_channels: List[str] = ["email"]

    @field_validator("notification_channels")
    @classmethod
    def validate_notification_channels(cls, channels: List[str]) -> List[str]:
        """Allow only email notifications in this deployment."""
        if not channels:
            return ["email"]

        normalized_channels = {channel.strip().lower() for channel in channels if channel and channel.strip()}
        if normalized_channels != {"email"}:
            raise ValueError("Only 'email' is supported for notification_channels")

        return ["email"]

class TeacherResponse(BaseModel):
    id: str
    name: str
    email: str
    phone: Optional[str]
    subjects: List[str]
    grades: List[str]
    notification_channels: List[str]
    created_at: datetime

class CircularResponse(BaseModel):
    id: str
    circular_id: str
    title: str
    date: datetime
    category: str
    url: str
    processed: bool
    created_at: datetime

# Routes

@app.get("/")
async def root():
    return {
        "message": "CBSE Teaching Assistant API",
        "version": "1.0",
        "endpoints": {
            "teacher_registration": "/api/teachers/register",
            "get_token": "/api/get-token",
            "list_circulars": "/api/circulars",
            "upload_circular": "/api/circulars/upload",
        }
    }

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "database": "connected",
        "pinecone": "connected" if rag_manager.index else "disconnected"
    }

# Teacher Management

@app.post("/api/teachers/register", response_model=TeacherResponse)
async def register_teacher(teacher_data: TeacherCreate, db: Session = Depends(get_db)):
    """Register a new teacher"""
    # Check if teacher already exists
    existing = db.query(Teacher).filter_by(email=teacher_data.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Teacher with this email already exists")

    # Create new teacher
    teacher = Teacher(
        id=str(uuid4()),
        name=teacher_data.name,
        email=teacher_data.email,
        phone=teacher_data.phone,
        whatsapp=teacher_data.whatsapp,
        subjects=teacher_data.subjects,
        grades=teacher_data.grades,
        notification_channels=teacher_data.notification_channels,
        notify_enabled=True
    )

    db.add(teacher)
    db.commit()
    db.refresh(teacher)

    return teacher

@app.get("/api/teachers/{teacher_id}", response_model=TeacherResponse)
async def get_teacher(teacher_id: str, db: Session = Depends(get_db)):
    """Get teacher by ID"""
    teacher = db.query(Teacher).filter_by(id=teacher_id).first()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found")
    return teacher

@app.get("/api/teachers", response_model=List[TeacherResponse])
async def list_teachers(db: Session = Depends(get_db)):
    """List all teachers"""
    teachers = db.query(Teacher).all()
    return teachers

# LiveKit Token Generation

@app.get("/api/get-token")
async def get_token(
    participant: str,
    teacher_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Generate LiveKit access token for teacher"""
    if not api_key or not api_secret:
        raise HTTPException(status_code=500, detail="LiveKit API credentials not configured")

    # Get teacher info if provided
    teacher_name = participant
    if teacher_id:
        teacher = db.query(Teacher).filter_by(id=teacher_id).first()
        if teacher:
            teacher_name = teacher.name

    # Create room
    room_name = f"cbse-assistant-{uuid4().hex}"
    async with LiveKitAPI() as client:
        room = await client.room.create_room(
            CreateRoomRequest(
                name=room_name,
                departure_timeout=60,
                metadata=json.dumps({
                    "teacher_id": teacher_id,
                    "teacher_name": teacher_name
                })
            ),
        )

    # Create token with metadata
    token = AccessToken(api_key, api_secret) \
        .with_identity(participant) \
        .with_name(teacher_name) \
        .with_grants(VideoGrants(
            room=room.name,
            room_join=True,
            can_subscribe=True,
            can_publish=True,
        )) \
        .with_metadata(json.dumps({
            "teacher_id": teacher_id,
            "teacher_name": teacher_name
        }))

    return {
        "token": token.to_jwt(),
        "url": livekit_url,
        "room_name": room.name
    }

# Circular Management

@app.get("/api/circulars", response_model=List[CircularResponse])
async def list_circulars(
    limit: int = Query(20, ge=1, le=100),
    category: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """List circulars with optional filtering"""
    query = db.query(Circular).order_by(Circular.date.desc())

    if category:
        query = query.filter_by(category=category)

    circulars = query.limit(limit).all()
    return circulars

@app.get("/api/circulars/{circular_id}", response_model=CircularResponse)
async def get_circular(circular_id: str, db: Session = Depends(get_db)):
    """Get circular by ID"""
    circular = db.query(Circular).filter_by(id=circular_id).first()
    if not circular:
        raise HTTPException(status_code=404, detail="Circular not found")
    return circular

@app.post("/api/circulars/upload")
async def upload_circular(
    title: str = Form(...),
    circular_id: str = Form(...),
    category: str = Form("general"),
    date: str = Form(...),
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db)
):
    """Manual upload of circular with PDFs"""

    # Check if circular already exists
    existing = db.query(Circular).filter_by(circular_id=circular_id).first()
    if existing:
        raise HTTPException(status_code=400, detail="Circular with this ID already exists")

    # Parse date
    try:
        circular_date = datetime.fromisoformat(date)
    except:
        circular_date = datetime.utcnow()

    # Create circular record
    circular = Circular(
        id=str(uuid4()),
        circular_id=circular_id,
        title=title,
        date=circular_date,
        category=category,
        url="manual_upload",
        processed=False
    )
    db.add(circular)

    # Process uploaded files
    download_dir = os.getenv("DOWNLOAD_DIR", "./downloads/circulars")
    os.makedirs(download_dir, exist_ok=True)

    all_chunks = []

    for file in files:
        # Save file
        file_path = os.path.join(download_dir, file.filename)
        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # Process PDF
        processed_data = await doc_processor.process_pdf(file_path)

        # Create document record
        document = CircularDocument(
            id=str(uuid4()),
            circular_id=circular.id,
            document_type="main",
            url=f"manual_upload/{file.filename}",
            file_path=file_path,
            content_hash=str(uuid4()),
            text_content=processed_data['text'],
            downloaded=True,
            processed=True,
            file_size_bytes=len(content)
        )
        db.add(document)

        # Collect chunks
        all_chunks.extend(processed_data['chunks'])

    # Add to Pinecone
    if all_chunks:
        await rag_manager.add_circular_chunks(
            circular_id=circular.id,
            chunks=all_chunks,
            metadata={
                'title': title,
                'date': circular_date.isoformat(),
                'category': category,
                'url': 'manual_upload'
            }
        )
        circular.processed = True

    db.commit()

    return {
        "message": "Circular uploaded successfully",
        "circular_id": circular.id,
        "files_processed": len(files),
        "chunks_created": len(all_chunks)
    }

@app.delete("/api/circulars/{circular_id}")
async def delete_circular(circular_id: str, db: Session = Depends(get_db)):
    """Delete a circular"""
    circular = db.query(Circular).filter_by(id=circular_id).first()
    if not circular:
        raise HTTPException(status_code=404, detail="Circular not found")

    # Delete from Pinecone
    rag_manager.delete_circular(circular_id)

    # Delete documents and circular from database
    db.query(CircularDocument).filter_by(circular_id=circular_id).delete()
    db.delete(circular)
    db.commit()

    return {"message": "Circular deleted successfully"}

# Search

@app.get("/api/search")
async def search_circulars(
    query: str = Query(..., min_length=3),
    category: Optional[str] = None,
    limit: int = Query(5, ge=1, le=20)
):
    """Search circulars using RAG"""
    filter_dict = {}
    if category:
        filter_dict['category'] = category

    results = await rag_manager.search_circulars(
        query=query,
        top_k=limit,
        filter_dict=filter_dict if filter_dict else None
    )

    return {
        "query": query,
        "results": results,
        "count": len(results)
    }

# Statistics

@app.get("/api/stats")
async def get_stats(db: Session = Depends(get_db)):
    """Get system statistics"""
    total_teachers = db.query(Teacher).count()
    total_circulars = db.query(Circular).count()
    processed_circulars = db.query(Circular).filter_by(processed=True).count()

    pinecone_stats = rag_manager.get_index_stats()

    return {
        "teachers": total_teachers,
        "circulars": total_circulars,
        "processed_circulars": processed_circulars,
        "pinecone_vectors": pinecone_stats.get('total_vectors', 0)
    }

if __name__ == "__main__":
    backend_port = int(os.environ.get("BACKEND_PORT", os.environ.get("PORT", "8001")))
    uvicorn.run("api:app", host="0.0.0.0", port=backend_port, reload=True)
