# CBSE Teaching Assistant 🎓

An AI-powered voice assistant for CBSE teachers that automatically tracks, explains, and provides implementation guidance for CBSE circulars and notifications.

## 🎯 Overview

The CBSE Teaching Assistant is a LiveKit-powered voice agent that:
- **Automatically crawls** the CBSE website daily for new circulars
- **Sends instant notifications** to teachers via Email when new circulars are published
- **Provides voice interaction** where teachers can ask questions about any circular
- **Explains circulars** in clear, teacher-friendly language
- **Suggests practical teaching implementations** based on circular changes
- **Uses RAG (Retrieval Augmented Generation)** with Pinecone for semantic search

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────┐
│         CBSE Official Website                    │
│  (https://cbseacademic.nic.in)                  │
└───────────────┬─────────────────────────────────┘
                │
                │ ← Cron Job (Every 24 hours at 2 AM)
                ↓
┌─────────────────────────────────────────────────┐
│         Multi-Level Crawler                      │
│  - Scrapes circular listings                    │
│  - Follows detail pages                         │
│  - Downloads all PDFs                           │
│  - Extracts embedded links                      │
└───────────────┬─────────────────────────────────┘
                │
                ↓
┌─────────────────────────────────────────────────┐
│      Document Processor                          │
│  - Parses PDFs (PyPDF2 + pdfplumber)           │
│  - Extracts text & metadata                     │
│  - Chunks content (1000 chars)                  │
│  - Generates OpenAI embeddings                  │
└───────────────┬─────────────────────────────────┘
                │
                ↓
┌─────────────────────────────────────────────────┐
│      Pinecone Vector Database                    │
│  - Stores circular embeddings                   │
│  - Semantic search across all circulars         │
│  - Metadata filtering (date, category)          │
└───────────────┬─────────────────────────────────┘
                │
                ├─────────────────────────────────┐
                ↓                                 ↓
┌─────────────────────────┐    ┌────────────────────────────┐
│  Notification Service    │    │  LiveKit Voice Agent       │
│  - Email (SendGrid)      │    │  - Natural conversation    │
│  - Email-only delivery   │    │  - RAG-powered search      │
│  - Delivery tracking     │    │  - Teaching guidance       │
└─────────────────────────┘    └────────────────────────────┘
```

## ✨ Key Features

### 1. **Automatic Circular Discovery**
- Daily automated crawling of CBSE website
- Multi-level scraping (listing → detail pages → PDFs)
- Extracts embedded links and annexures
- Deduplication by content hash

### 2. **Instant Notifications**
When a new circular is detected:
- 📧 Email notifications with HTML formatting
- Configurable per-teacher preferences

### 3. **Voice-Based Q&A**
Teachers can join a LiveKit video call and:
- Ask about any circular by topic or number
- Get explanations in plain, conversational language
- Receive teaching implementation ideas
- Ask follow-up questions naturally

### 4. **RAG-Powered Search**
- Pinecone vector database for semantic search
- Finds relevant circular content even with fuzzy queries
- Filters by category (assessment, curriculum, exams)
- Returns context with source citations

### 5. **Teaching Implementation Guidance**
Agent provides:
- Specific lesson plan adjustments
- Subject-specific implementation ideas
- Grade-appropriate suggestions
- Practical classroom examples

## 🚀 Quick Start

### Prerequisites

- Python 3.8+
- Node.js 18+ (for frontend)
- LiveKit Cloud account or self-hosted server
- API keys for:
  - OpenAI (embeddings + LLM)
  - Pinecone (vector database)
  - Deepgram (speech-to-text)
  - Cartesia (text-to-speech)
  - SendGrid (email) - optional

### Installation

1. **Clone the repository**
```bash
git clone <repository-url>
cd livekit-video
```

2. **Backend Setup**
```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Setup environment variables
cp .env.example .env
# Edit .env with your API keys
```

3. **Initialize Database**
```bash
python database.py
```

4. **Initialize Pinecone Index**
```bash
python -c "from rag_manager import RAGManager; RAGManager()"
```

5. **Upload Initial Circulars (Optional)**
Place PDF files in a folder and use the upload API:
```bash
curl -X POST http://localhost:8000/api/circulars/upload \
  -F "title=Assessment Guidelines 2026" \
  -F "circular_id=Acad-01/2026" \
  -F "category=assessment" \
  -F "date=2026-04-01" \
  -F "files=@circular1.pdf" \
  -F "files=@annexure1.pdf"
```

### Running the System

1. **Start the API Server**
```bash
cd backend
python api.py
```
API will run on `http://localhost:8000`

2. **Start the LiveKit Agent**
```bash
cd backend
python video_agent.py dev
```

3. **Start the Scheduler (for automatic crawling)**
```bash
cd backend
python scheduler.py
```

4. **Start the Frontend** (Optional)
```bash
cd frontend
npm install
npm run dev
```
Frontend will run on `http://localhost:5173`

### Testing the Crawler Manually

To run the crawler immediately (without waiting for cron):
```bash
cd backend
RUN_CRAWLER_NOW=true python scheduler.py
```

Or use Python directly:
```python
from cbse_crawler import CBSECrawler
import asyncio

crawler = CBSECrawler()
stats = asyncio.run(crawler.run_daily_check())
print(stats)
```

## 📋 API Endpoints

### Teacher Management
- `POST /api/teachers/register` - Register new teacher
- `GET /api/teachers/{teacher_id}` - Get teacher details
- `GET /api/teachers` - List all teachers

### Circular Management
- `GET /api/circulars` - List circulars (with filters)
- `GET /api/circulars/{circular_id}` - Get specific circular
- `POST /api/circulars/upload` - Manual circular upload
- `DELETE /api/circulars/{circular_id}` - Delete circular

### Search
- `GET /api/search?query=...` - Search circulars using RAG

### LiveKit
- `GET /api/get-token?participant=name&teacher_id=...` - Get room token

### System
- `GET /api/health` - Health check
- `GET /api/stats` - System statistics

## 🎤 Using the Voice Assistant

### 1. Register as a Teacher
```bash
curl -X POST http://localhost:8000/api/teachers/register \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Priya Sharma",
    "email": "priya@school.com",
    "subjects": ["Mathematics", "Physics"],
    "grades": ["Class 10", "Class 12"],
    "notification_channels": ["email"]
  }'
```

### 2. Get LiveKit Token
```bash
curl "http://localhost:8000/api/get-token?participant=Priya&teacher_id=<teacher_id>"
```

### 3. Join the Call
Use the frontend or LiveKit client to join the room with the token.

### 4. Example Conversation

**Teacher:** "Hi, can you tell me about the latest circulars?"

**Agent:** "Hello Priya! I'd be happy to help. Here are the 5 most recent circulars:
1. Updated Assessment Guidelines for Class 10 (April 6, 2026)
2. Term 2 Exam Schedule (April 5, 2026)
3. Digital Literacy Initiative (April 4, 2026)
...
Would you like me to explain any of these in detail?"

**Teacher:** "Tell me about the assessment guidelines"

**Agent:** "Sure! The new assessment guidelines introduce competency-based assessments. Key changes include:
- 40% weightage for practical activities
- Increased case-based questions
- Reduced multiple choice questions

For your mathematics teaching, here's how you can implement this:
1. Replace 2-3 theory problems per week with real-world scenarios...
2. For example, instead of 'solve 2x+3=7', create problems like 'A shopkeeper needs to calculate...'
3. Assess students on problem-solving approach, not just the final answer.

Would you like specific activity ideas for Class 10 math?"

## 🔧 Configuration

### Crawler Settings (`.env`)
```bash
# CBSE website URL
CBSE_BASE_URL=https://cbseacademic.nic.in

# Crawler behavior
CRAWLER_MAX_DEPTH=3          # Max recursive depth
CRAWLER_MAX_PDFS=20          # Max PDFs per circular
CRAWLER_TIMEOUT=30           # Request timeout (seconds)
CRAWLER_MAX_RETRIES=3        # Retry failed requests

# Schedule (cron format)
CRAWLER_HOUR=2               # Run at 2 AM
CRAWLER_MINUTE=0             # At :00 minutes
```

### Pinecone Settings
```bash
PINECONE_API_KEY=your_key
PINECONE_INDEX_NAME=cbse-circulars
PINECONE_CLOUD=aws
PINECONE_REGION=us-east-1
```

### Notification Settings
```bash
# Email
SENDGRID_API_KEY=your_key
SENDGRID_FROM_EMAIL=cbse-assistant@school.com

```

## 📊 Database Schema

### Teachers
- id, name, email, phone, whatsapp
- subjects[], grades[]
- notification_channels[]
- notify_enabled

### Circulars
- id, circular_id, title, date, category
- url, detail_page_url
- processed, notified

### CircularDocuments
- id, circular_id
- document_type (main, annexure, notice)
- url, file_path, content_hash
- text_content, embedded_links
- processed, embedded

### Notifications
- id, teacher_id, circular_id
- channel, title, message
- status, sent_at, delivered_at

### CrawlerLogs
- id, run_at, status
- circulars_found, new_circulars
- pdfs_downloaded, notifications_sent
- duration_seconds

## 🧪 Testing

### Test Crawler
```bash
python -c "from cbse_crawler import CBSECrawler; import asyncio; asyncio.run(CBSECrawler().run_daily_check())"
```

### Test RAG Search
```bash
python -c "from rag_manager import RAGManager; import asyncio; rag = RAGManager(); print(asyncio.run(rag.search_circulars('assessment')))"
```

### Test Notifications
```bash
# Add test teacher first, then:
python -c "from notification_service import NotificationService; import asyncio; ns = NotificationService(); # add test code"
```

## 🐛 Troubleshooting

### Crawler Issues
**Problem:** Crawler not finding circulars
**Solution:** 
- Check CBSE_BASE_URL in .env
- Verify website structure hasn't changed
- Check crawler logs in database

**Problem:** PDFs not downloading
**Solution:**
- Check DOWNLOAD_DIR permissions
- Verify network connectivity
- Check crawler timeout settings

### RAG Issues
**Problem:** Search not returning results
**Solution:**
- Verify Pinecone index exists: `pinecone-cli list-indexes`
- Check if embeddings were generated
- Verify PINECONE_API_KEY is correct

### Notification Issues
**Problem:** Emails not sending
**Solution:**
- Verify SENDGRID_API_KEY
- Check SendGrid account status
- Verify FROM email is verified in SendGrid

## 🔒 Security Considerations

1. **API Keys**: Never commit .env files. Use environment variables in production.
2. **Database**: Use PostgreSQL with proper authentication in production.
3. **CORS**: Update `allow_origins` in api.py for production domains.
4. **Rate Limiting**: Implement rate limiting for public APIs.
5. **Input Validation**: All PDF uploads should be scanned for malware.

## 📈 Scaling

### For Large Deployments

1. **Use PostgreSQL** instead of SQLite
2. **Deploy scheduler separately** from API server
3. **Use Redis** for caching search results
4. **Implement queue** (Celery/RQ) for PDF processing
5. **Use CDN** for serving downloaded PDFs
6. **Scale LiveKit agents** horizontally

## 🤝 Contributing

Contributions welcome! Areas for improvement:
- Support for more notification channels (Slack, Discord)
- Advanced circular analysis (sentiment, importance scoring)
- Multi-language support
- Teacher-specific circular filtering
- Analytics dashboard

## 📝 License

MIT License

## 🙏 Acknowledgments

- LiveKit for real-time infrastructure
- OpenAI for embeddings and LLM
- Pinecone for vector database
- CBSE for educational circulars

## 📞 Support

For issues or questions:
- GitHub Issues: [repository-url]/issues
- Email: support@yourschool.com

---

Built with ❤️ for CBSE teachers
