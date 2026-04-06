"""
Setup script for CBSE Teaching Assistant
Initializes database and Pinecone index
"""
import asyncio
import os
import sys
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Check required environment variables
REQUIRED_ENV_VARS = [
    'OPENAI_API_KEY',
    'PINECONE_API_KEY',
    'LIVEKIT_API_KEY',
    'LIVEKIT_API_SECRET',
    'LIVEKIT_URL',
    'DEEPGRAM_API_KEY',
    'CARTESIA_API_KEY',
]

def check_env_vars():
    """Check if all required environment variables are set"""
    missing = []
    for var in REQUIRED_ENV_VARS:
        if not os.getenv(var):
            missing.append(var)

    if missing:
        print("❌ Missing required environment variables:")
        for var in missing:
            print(f"   - {var}")
        print("\nPlease set these in your .env file")
        return False

    print("✅ All required environment variables are set")
    return True

def init_database():
    """Initialize database"""
    print("\n📊 Initializing database...")
    try:
        from database import init_db
        init_db()
        print("✅ Database initialized successfully")
        return True
    except Exception as e:
        print(f"❌ Database initialization failed: {e}")
        return False

async def init_pinecone():
    """Initialize Pinecone index"""
    print("\n🔍 Initializing Pinecone index...")
    try:
        from rag_manager import RAGManager
        rag = RAGManager()
        stats = rag.get_index_stats()
        print(f"✅ Pinecone index initialized: {stats.get('total_vectors', 0)} vectors")
        return True
    except Exception as e:
        print(f"❌ Pinecone initialization failed: {e}")
        return False

def create_download_dir():
    """Create download directory"""
    print("\n📁 Creating download directory...")
    download_dir = os.getenv("DOWNLOAD_DIR", "./downloads/circulars")
    try:
        os.makedirs(download_dir, exist_ok=True)
        print(f"✅ Download directory created: {download_dir}")
        return True
    except Exception as e:
        print(f"❌ Failed to create download directory: {e}")
        return False

def create_sample_teacher():
    """Create a sample teacher for testing"""
    print("\n👤 Creating sample teacher...")
    try:
        from database import SessionLocal, Teacher
        from uuid import uuid4

        db = SessionLocal()

        # Check if sample teacher exists
        existing = db.query(Teacher).filter_by(email="sample@teacher.com").first()
        if existing:
            print("✅ Sample teacher already exists")
            db.close()
            return True

        # Create sample teacher
        teacher = Teacher(
            id=str(uuid4()),
            name="Sample Teacher",
            email="sample@teacher.com",
            phone="+91-9876543210",
            subjects=["Mathematics", "Science"],
            grades=["Class 10"],
            notification_channels=["email"],
            notify_enabled=True
        )

        db.add(teacher)
        db.commit()
        db.close()

        print(f"✅ Sample teacher created:")
        print(f"   Email: sample@teacher.com")
        print(f"   ID: {teacher.id}")
        return True
    except Exception as e:
        print(f"❌ Failed to create sample teacher: {e}")
        return False

async def main():
    """Main setup function"""
    print("🚀 CBSE Teaching Assistant Setup")
    print("=" * 50)

    # Step 1: Check environment variables
    if not check_env_vars():
        print("\n❌ Setup failed: Missing environment variables")
        print("Please copy .env.example to .env and fill in your API keys")
        sys.exit(1)

    # Step 2: Initialize database
    if not init_database():
        print("\n❌ Setup failed at database initialization")
        sys.exit(1)

    # Step 3: Initialize Pinecone
    if not await init_pinecone():
        print("\n❌ Setup failed at Pinecone initialization")
        sys.exit(1)

    # Step 4: Create download directory
    if not create_download_dir():
        print("\n❌ Setup failed at download directory creation")
        sys.exit(1)

    # Step 5: Create sample teacher
    if not create_sample_teacher():
        print("\n⚠️  Warning: Could not create sample teacher")

    print("\n" + "=" * 50)
    print("✅ Setup completed successfully!")
    print("\nNext steps:")
    print("1. Start the API server:    python api.py")
    print("2. Start the LiveKit agent: python video_agent.py dev")
    print("3. Start the scheduler:     python scheduler.py")
    print("\nOptional:")
    print("- Test crawler manually:    RUN_CRAWLER_NOW=true python scheduler.py")
    print("- Upload circulars via API: curl -X POST http://localhost:8000/api/circulars/upload")
    print("\nFor full documentation, see CBSE_README.md")

if __name__ == "__main__":
    asyncio.run(main())
