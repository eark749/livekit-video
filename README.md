# CBSE Teaching Assistant 🎓

An AI-powered voice assistant for CBSE teachers that automatically tracks, explains, and provides implementation guidance for CBSE circulars and notifications.

## Features

- **Automated Circular Discovery**: Daily crawler scrapes CBSE website for new circulars
- **Instant Notifications**: Email alerts when new circulars are published
- **Voice-Based Q&A**: Natural conversation with LiveKit video agent
- **RAG-Powered Search**: Semantic search using Pinecone vector database
- **Teaching Implementation Guidance**: Practical classroom implementation ideas
- **Multi-Level Crawling**: Extracts main circulars, annexures, and embedded documents

## Architecture

The system consists of five main components:

1. **Frontend (React)**: User interface for teachers to connect with the voice agent
2. **Backend API (FastAPI)**: REST API for teacher registration, circular management, and search
3. **LiveKit Server**: Real-time voice infrastructure
4. **Voice Agent (LiveKit Agent)**: AI-powered agent with RAG capabilities
5. **Crawler & Scheduler**: Automated daily scraping and notification system

```mermaid
sequenceDiagram
    participant F as Frontend (React)
    participant API as Backend API (FastAPI)
    participant LK as LiveKit Server
    participant A as Video Agent (LiveKit Agent)

    F->>F: User enters name and clicks Connect
    F->>API: GET /api/get-token?participant=name
    API->>LK: Create room with UUID
    API->>API: Generate access token with room permissions
    API-->>F: Return {token, url}

    F->>LK: Connect to LiveKit room with token
    LK->>A: Agent detects new participant
    A->>A: Initialize VideoAgent with instructions
    A-->>F: Send greeting via TTS

    Note over F,A: Video Conference Session
    F->>LK: Share screen (optional)
    LK->>A: Subscribe to screen share track
    A->>A: Capture video frames (1 fps)

    F->>LK: Send audio (user speech)
    A->>A: STT - Convert speech to text
    A->>A: LLM - Process with video frames
    A->>A: TTS - Convert response to audio
    A-->>F: Send audio response via LiveKit

    F->>LK: Disconnect
    A->>A: Clean up resources and exit
```

## Quick Start

### Prerequisites

- Python 3.8+
- Node.js 18+ (for frontend)
- LiveKit server instance
- API keys for: OpenAI, Pinecone, Deepgram, Cartesia, Langfuse (optional)
- Optional: SendGrid (email)

### Environment Setup

1. Clone the repository:
```bash
git clone <repository-url>
cd livekit-video
```

2. Set up environment variables:
```bash
# Create .env file in the backend directory
cd backend
cp .env.example .env
# Edit .env with your API keys:
# - LIVEKIT credentials
# - OPENAI_API_KEY
# - PINECONE_API_KEY
# - DEEPGRAM_API_KEY
# - CARTESIA_API_KEY
# - SENDGRID_API_KEY (optional)
```

### Backend Setup

1. Navigate to the backend directory:
```bash
cd backend
```

2. Create and activate virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Run setup to initialize database and Pinecone:
```bash
python setup.py
```

5. Start the FastAPI server:
```bash
python api.py
```

6. In a separate terminal, start the LiveKit agent:
```bash
python video_agent.py dev
```

7. (Optional) In another terminal, start the scheduler for automatic crawling:
```bash
python scheduler.py
```

### Frontend Setup

1. Navigate to the frontend directory:
```bash
cd frontend
```

2. Install dependencies:
```bash
npm install
```

3. Start the development server:
```bash
npm run dev
```

4. Open your browser to `http://localhost:5173`

## Usage

### 1. Register as a Teacher
```bash
curl -X POST http://localhost:8000/api/teachers/register \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Your Name",
    "email": "your@email.com",
    "subjects": ["Mathematics"],
    "grades": ["Class 10"],
    "notification_channels": ["email"]
  }'
```

### 2. Upload Initial Circulars (Optional)
```bash
curl -X POST http://localhost:8000/api/circulars/upload \
  -F "title=Assessment Guidelines 2026" \
  -F "circular_id=Acad-01/2026" \
  -F "category=assessment" \
  -F "date=2026-04-01" \
  -F "files=@circular.pdf"
```

### 3. Connect to Voice Agent
1. **Get Token**: Visit `http://localhost:8000/api/get-token?participant=YourName`
2. **Join Room**: Use the frontend or LiveKit client with the token
3. **Start Talking**: Ask questions about CBSE circulars

### Example Conversation
- "What are the latest circulars?"
- "Tell me about the new assessment guidelines"
- "How can I implement these changes in my Class 10 math curriculum?"

The agent will search the knowledge base and provide practical teaching implementation ideas.

## Key Components

### Video Agent (`backend/video_agent.py`)

The core AI agent that handles:
- Integration with OpenAI's GPT-4 for conversation
- Speech-to-text with Deepgram
- Text-to-speech with Cartesia
- RAG-powered circular search using Pinecone
- Function tools for searching and retrieving circulars
- Langfuse observability tracking

### CBSE Crawler (`backend/cbse_crawler.py`)

Multi-level recursive crawler that:
- Scrapes CBSE website circular listings
- Follows detail page links
- Downloads all PDFs (main documents + annexures)
- Extracts embedded links from PDF content
- Deduplicates by URL and content hash
- Processes documents and adds to vector database

### RAG Manager (`backend/rag_manager.py`)

Manages Pinecone vector database:
- Generates OpenAI embeddings for circular chunks
- Stores embeddings with metadata in Pinecone
- Semantic search across all circulars
- Supports filtering by category, date, etc.

### Document Processor (`backend/document_processor.py`)

Processes PDF documents:
- Extracts text using PyPDF2 and pdfplumber
- Chunks text into 1000-character segments
- Extracts hyperlinks and circular references
- Cleans and normalizes text

### Notification Service (`backend/notification_service.py`)

Sends notifications to teachers:
- Email via SendGrid
- Tracks delivery status

### API Server (`backend/api.py`)

FastAPI server providing:
- Teacher registration and management
- Circular listing and search
- Manual circular upload
- LiveKit token generation with teacher metadata
- System statistics and health checks

### Scheduler (`backend/scheduler.py`)

Automated task scheduler:
- Runs daily crawler at 2 AM
- Triggers notifications for new circulars
- Logs execution statistics

### Frontend (`frontend/src/App.tsx`)

React application featuring:
- LiveKit room connection
- Voice interface for teachers
- Token-based authentication

## Configuration

See `backend/.env.example` for all configuration options including:
- LiveKit credentials
- AI service API keys (OpenAI, Deepgram, Cartesia)
- Pinecone configuration
- Notification service credentials (SendGrid)
- Crawler settings (schedule, timeouts, limits)

## Customization

### Changing Notification Channels

Update teacher preferences via API:
```bash
curl -X PUT http://localhost:8000/api/teachers/{id} \
  -d '{"notification_channels": ["email"]}'
```

### Adjusting Crawler Schedule

Modify in `.env`:
```bash
CRAWLER_HOUR=2        # Hour to run (0-23)
CRAWLER_MINUTE=0      # Minute to run (0-59)
```

### Customizing Agent Instructions

Update the `INSTRUCTIONS` constant in `video_agent.py` to change the agent's personality or focus.

## Observability

The application integrates with Langfuse for comprehensive observability:

- **Traces**: Complete conversation flows with timing
- **Spans**: Individual component performance (STT, LLM, TTS)
- **Generations**: LLM inputs/outputs with cost tracking
- **Error Tracking**: Detailed error logging and debugging

Access your Langfuse dashboard to monitor agent performance and optimize responses.

## Production Considerations

- **Environment Variables**: Secure API key management
- **Error Handling**: Comprehensive error recovery
- **Rate Limiting**: API quota management
- **Scaling**: LiveKit server cluster configuration
- **Security**: CORS configuration, token validation
- **Monitoring**: Langfuse integration for production insights

## API Dependencies

This project requires API keys from:

- **LiveKit**: Real-time voice infrastructure
- **OpenAI**: GPT-4 language model and embeddings
- **Pinecone**: Vector database for RAG
- **Deepgram**: Speech-to-text
- **Cartesia**: Text-to-speech
- **SendGrid**: Email notifications (optional)
- **Langfuse**: Observability (optional)

Most services offer free tiers for development and testing.

## Use Cases

This system can be adapted for:

- **Educational Institutions**: Automated circular tracking for any education board
- **Corporate Compliance**: Track and explain regulatory updates
- **Legal Teams**: Monitor and explain new legislation
- **Healthcare**: Track medical guidelines and protocol updates
- **Government Agencies**: Distribute and explain policy changes

## License

[Add your license information here]

## Contributing

[Add contribution guidelines here]

## Support

For detailed documentation, see `CBSE_README.md`.

For questions about LiveKit, visit the [LiveKit documentation](https://docs.livekit.io/).

## Acknowledgments

- LiveKit for real-time voice infrastructure
- OpenAI for embeddings and language models
- Pinecone for vector database
- CBSE for educational circulars