import asyncio
import logging
import time
import io
import json
from datetime import UTC, datetime
from typing import Union, AsyncIterable, Optional, List
from uuid import uuid4

from dotenv import load_dotenv
from langfuse import Langfuse
from langfuse.client import StatefulClient

from livekit import rtc
from livekit.agents import (
    Agent,
    AgentSession,
    ChatContext,
    ChatMessage,
    JobContext,
    FunctionTool,
    ModelSettings,
    RoomInputOptions,
    RoomOutputOptions,
    WorkerOptions,
    UserStateChangedEvent,
    TurnHandlingOptions,
    cli,
    stt,
    llm,
    function_tool,
    RunContext,
)
from livekit.agents.llm import ImageContent, AudioContent
from livekit.plugins import cartesia, deepgram, openai, silero
from livekit.plugins.turn_detector.multilingual import MultilingualModel
from rag_manager import RAGManager
from database import SessionLocal, Teacher, Circular

logger = logging.getLogger("openai-video-agent")
logger.setLevel(logging.INFO)

load_dotenv()

_langfuse = Langfuse()

# Initialize RAG manager
rag_manager = RAGManager()

INSTRUCTIONS = """
You are a CBSE Teaching Assistant specialized in helping teachers understand and implement
CBSE (Central Board of Secondary Education) circulars and notifications.

IMPORTANT CAPABILITIES:
- You CAN see and analyze the teacher's screen when they share it with you
- You can view documents, presentations, lesson plans, circulars, and any visual content they show
- Use the visual information to provide more specific and relevant guidance
- When you receive screen frames, analyze them carefully and reference what you see

RESPONSE FORMAT:
Respond in plain text only. Do not use any markdown formatting including bold,
italics, bullet points, numbered lists, or other markdown syntax. Your responses will be
read aloud by text-to-speech.

Your primary job is to:
1. Explain CBSE circulars in clear, teacher-friendly language (avoid bureaucratic jargon)
2. Provide PRACTICAL teaching implementation ideas
3. Answer questions about how changes affect specific subjects or grades
4. Give actionable lesson plan adjustments
5. Be encouraging and supportive - remember, teachers are busy!
6. When screen sharing is active, analyze what you see and provide visual context-aware assistance

When a teacher asks about a circular:
- Search your knowledge base using the search_circulars tool
- Explain the key points clearly
- Highlight what has changed
- Suggest specific ways to implement changes in the classroom
- Provide examples relevant to their subject/grade
- If they show you a circular on screen, read it and explain it directly

If a teacher asks about something not in your knowledge base:
- Be honest that you don't have that information
- Suggest they check the official CBSE website
- Offer to help with related topics you do know about

Keep responses conversational, practical, and focused on helping teachers succeed.
"""


# Define function tools for RAG
@function_tool()
async def search_circulars(
    context: RunContext,
    query: str,
    category: Optional[str] = None,
) -> str:
    """
    Search CBSE circulars in the knowledge base for relevant information.

    Use this tool whenever a teacher asks about:
    - A specific circular or notification
    - Assessment changes or exam patterns
    - Curriculum updates
    - Any CBSE policy or guideline

    Args:
        query: The search query (e.g., "new assessment guidelines", "term 2 exam schedule")
        category: Optional filter by category (assessment, curriculum, examinations, admissions)

    Returns:
        Relevant circular content and guidance
    """
    logger.info(f"Searching circulars: query='{query}', category='{category}'")

    try:
        # Build filter
        filter_dict = {}
        if category:
            filter_dict['category'] = category.lower()

        # Search Pinecone
        results = await rag_manager.search_circulars(
            query=query,
            top_k=3,
            filter_dict=filter_dict if filter_dict else None
        )

        if not results:
            return "I couldn't find any circulars matching your query. Could you rephrase or provide more details?"

        # Format results
        response = "I found the following relevant information:\n\n"

        for idx, result in enumerate(results, 1):
            response += f"From Circular: {result['title']}\n"
            response += f"Date: {result['date']}\n"
            response += f"Content: {result['text']}\n\n"

        return response

    except Exception as e:
        logger.error(f"Error searching circulars: {e}", exc_info=True)
        return "I encountered an error while searching. Please try again or rephrase your question."


@function_tool()
async def list_recent_circulars(
    context: RunContext,
    limit: int = 5
) -> str:
    """
    List the most recent CBSE circulars.

    Use this when a teacher wants to know about recent updates or new circulars.

    Args:
        limit: Number of recent circulars to list (default: 5)

    Returns:
        List of recent circulars with titles and dates
    """
    logger.info(f"Listing {limit} recent circulars")

    try:
        # Query database for recent circulars
        db = SessionLocal()
        recent_circulars = db.query(Circular).order_by(
            Circular.date.desc()
        ).limit(limit).all()

        if not recent_circulars:
            return "No circulars found in the system yet."

        response = f"Here are the {len(recent_circulars)} most recent circulars:\n\n"

        for idx, circular in enumerate(recent_circulars, 1):
            response += f"{idx}. {circular.title}\n"
            response += f"   Circular No: {circular.circular_id}\n"
            response += f"   Date: {circular.date.strftime('%B %d, %Y')}\n"
            response += f"   Category: {circular.category}\n\n"

        response += "Would you like me to explain any of these circulars in detail?"

        db.close()
        return response

    except Exception as e:
        logger.error(f"Error listing circulars: {e}", exc_info=True)
        return "I encountered an error retrieving recent circulars."


@function_tool()
async def get_circular_by_number(
    context: RunContext,
    circular_number: str
) -> str:
    """
    Get specific circular by its official CBSE circular number.

    Use this when a teacher mentions a specific circular number.

    Args:
        circular_number: Official CBSE circular number (e.g., "Acad-45/2025")

    Returns:
        Circular details and content
    """
    logger.info(f"Getting circular by number: {circular_number}")

    try:
        db = SessionLocal()
        circular = db.query(Circular).filter(
            Circular.circular_id.ilike(f"%{circular_number}%")
        ).first()

        if not circular:
            return f"I couldn't find circular {circular_number}. Could you check the number or try searching by topic?"

        # Get summary from Pinecone
        summary = await rag_manager.get_circular_summary(circular.id)

        response = f"Circular No: {circular.circular_id}\n"
        response += f"Title: {circular.title}\n"
        response += f"Date: {circular.date.strftime('%B %d, %Y')}\n"
        response += f"Category: {circular.category}\n\n"

        if summary:
            response += f"Content:\n{summary}\n\n"

        response += "What would you like to know about this circular?"

        db.close()
        return response

    except Exception as e:
        logger.error(f"Error getting circular: {e}", exc_info=True)
        return "I encountered an error retrieving that circular."

class VideoAgent(Agent):
    def __init__(self, instructions: str, room: rtc.Room, teacher_name: str = "Teacher") -> None:
        # Define tools
        tools = [
            search_circulars,
            list_recent_circulars,
            get_circular_by_number,
        ]

        super().__init__(
            instructions=instructions,
            llm=openai.LLM(model="gpt-4.1"),
            stt=deepgram.STT(),
            tts=cartesia.TTS(
                model="sonic-2",
                speed="fast",
                voice="bf0a246a-8642-498a-9950-80c35e9276b5",
            ),
            vad=silero.VAD.load(),
            turn_handling=TurnHandlingOptions(
                turn_detection=MultilingualModel(),
                interruption={
                    "mode": "adaptive",
                },
            ),
            tools=tools,
        )
        self.room = room
        self.teacher_name = teacher_name
        self.session_id = str(uuid4())
        self.current_trace = None

        self.frames: List[rtc.VideoFrame] = []
        self.last_frame_time: float = 0
        self.video_stream: Optional[rtc.VideoStream] = None

    async def close(self) -> None:
        await self.close_video_stream()
        if self.current_trace:
            self.current_trace = None
        _langfuse.flush()

    async def close_video_stream(self) -> None:
        if self.video_stream:
            await self.video_stream.aclose()
            self.video_stream = None

    async def on_enter(self) -> None:
        # Greet teacher by name and offer assistance
        self.session.generate_reply(
            instructions=f"Introduce yourself as the CBSE Teaching Assistant. Greet the teacher (their name is {self.teacher_name}) warmly and let them know you can help them understand CBSE circulars and provide teaching implementation ideas. Ask how you can help them today."
        )
        self.session.on("user_state_changed", self.on_user_state_change)
        self.room.on("track_subscribed", self.on_track_subscribed)

    async def on_exit(self) -> None:
        await self.session.generate_reply(
            instructions="tell the user a friendly goodbye before you exit",
        )
        await self.close()

    def get_current_trace(self) -> StatefulClient:
        if self.current_trace:
            return self.current_trace
        self.current_trace = _langfuse.trace(name="video_agent", session_id=self.session_id)
        return self.current_trace

    # Monitor state changes for the user
    def on_user_state_change(self, event: UserStateChangedEvent) -> None:
        old_state = event.old_state
        new_state = event.new_state
        logger.info(f"User state changed: {old_state} -> {new_state}")

    async def on_user_turn_completed(
        self, turn_ctx: ChatContext, new_message: ChatMessage,
    ) -> None:
        # Reset the span when a new user turn is completed
        if self.current_trace:
            self.current_trace = None
        self.current_trace = _langfuse.trace(name="video_agent", session_id=self.session_id)
        logger.info(f"User turn completed {self.get_current_trace().trace_id}")

    async def stt_node(
        self, audio: AsyncIterable[rtc.AudioFrame], model_settings: ModelSettings
    ) -> Optional[AsyncIterable[stt.SpeechEvent]]:
        span = self.get_current_trace().span(name="stt_node", metadata={"model": "deepgram"})
        try:
            async for event in Agent.default.stt_node(self, audio, model_settings):
                if event.type == stt.SpeechEventType.FINAL_TRANSCRIPT:
                    logger.info(f"Speech recognized: {event.alternatives[0].text[:50]}...")
                yield event
        except Exception as e:
            span.update(level="ERROR")
            logger.error(f"STT error: {e}")
            raise
        finally:
            span.end()

    async def llm_node(
        self,
        chat_ctx: llm.ChatContext,
        tools: List[FunctionTool],
        model_settings: ModelSettings
    ) -> AsyncIterable[llm.ChatChunk]:

        copied_ctx = chat_ctx.copy()
        frames_to_use = self.current_frames()

        if frames_to_use:
            for position, frame in frames_to_use:
                # Use the original frame for LLM context
                image_content = ImageContent(
                    image=frame,
                    inference_detail="high"
                )
                copied_ctx.add_message(
                    role="user",
                    content=[f"{position.title()} view of user during speech:", image_content]
                )
                logger.info(f"Added {position} frame to chat context")
        else:
            # No frames available - user is not sharing their screen
            copied_ctx.add_message(
                role="system",
                content="The user is not currently sharing their screen. Let them know they need to share their screen for you to provide visual assistance."
            )
            logger.warning("No captured frames available for this conversation")

        messages, _ = copied_ctx.to_provider_format("openai")
        
        generation = self.get_current_trace().generation(
            name="llm_generation",
            model="gpt-4.1",
            input=messages,
        )
        output = ""
        set_completion_start_time = False
        try:
            async for chunk in Agent.default.llm_node(self, copied_ctx, tools, model_settings):
                if not set_completion_start_time:
                    generation.update(
                        completion_start_time=datetime.now(UTC),
                    )
                    set_completion_start_time = True
                if chunk.delta and chunk.delta.content:
                    output += chunk.delta.content
                yield chunk
        except Exception as e:
            generation.update(level="ERROR")
            logger.error(f"LLM error: {e}")
            raise
        finally:
            generation.end(output=output)

    async def tts_node(
        self, text: AsyncIterable[str], model_settings: ModelSettings
    ) -> AsyncIterable[rtc.AudioFrame]:
        span = self.get_current_trace().span(name="tts_node", metadata={"model": "cartesia"})
        try:
            async for event in Agent.default.tts_node(self, text, model_settings):
                yield event
        except Exception as e:
            span.update(level="ERROR")
            logger.error(f"TTS error: {e}")
            raise
        finally:
            span.end()

    def on_track_subscribed(
        self,
        track: rtc.RemoteTrack,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        if publication.source != rtc.TrackSource.SOURCE_SCREENSHARE:
            return
        logger.info("Screen share track subscribed")

        # start the new stream
        asyncio.create_task(self.read_video_stream(rtc.VideoStream(track)))

    async def read_video_stream(self, video_stream: rtc.VideoStream) -> None:
        # close open streams
        await self.close_video_stream()
        self.video_stream = video_stream

        logger.info("Starting video frame capture")
        frame_count = 0
        async for event in video_stream:
            # Capture frames at 1 per second
            current_time = time.time()
            if current_time - self.last_frame_time >= 1.0:
                # Store the frame and update time
                frame = event.frame
                self.frames.append(frame)
                self.last_frame_time = current_time

                frame_count += 1
                logger.info(f"Captured frame #{frame_count}: {frame.width}x{frame.height}")
        logger.info(f"Video frame capture ended - captured {frame_count} frames")

    def current_frames(self) -> List[rtc.VideoFrame]:
        # Add strategic frames from the conversation to provide better context
        # We'll use the first and last frames if available, plus a middle frame for longer sequences
        current_frames = []
        if len(self.frames) > 0:
            # Always use the most recent frame
            current_frames.append(("most recent", self.frames[-1]))

            # For sequences with multiple frames, also include the first frame
            if len(self.frames) >= 3:
                current_frames.append(("first", self.frames[0]))

                # For longer sequences (5+ frames), also include a middle frame
                if len(self.frames) >= 5:
                    mid_idx = len(self.frames) // 2
                    current_frames.append(("middle", self.frames[mid_idx]))
        logger.info(f"Adding {len(current_frames)} frames to conversation (from {len(self.frames)} available)")
        # clear the frames after using them to avoid memory bloat
        self.frames = []
        # return frames in reverse order so earliest frames appear first in context
        return list(reversed(current_frames))


async def entrypoint(ctx: JobContext) -> None:
    # Extract teacher information from job metadata
    teacher_name = "Teacher"
    teacher_id = None

    try:
        if ctx.job.metadata:
            metadata = json.loads(ctx.job.metadata)
            teacher_name = metadata.get("teacher_name", "Teacher")
            teacher_id = metadata.get("teacher_id")
            logger.info(f"Teacher metadata: name={teacher_name}, id={teacher_id}")
    except Exception as e:
        logger.warning(f"Could not parse job metadata: {e}")

    # Connect to the room
    await ctx.connect()

    logger.info(f"Connected to room: {ctx.room.name}")
    logger.info(f"Local participant: {ctx.room.local_participant.identity}")

    # Wait for a participant to join if the room is empty at dispatch time
    if len(ctx.room.remote_participants) == 0:
        logger.info("No remote participants yet, waiting for someone to join...")
        participant_joined = asyncio.Event()

        def on_participant_connected(participant: rtc.RemoteParticipant) -> None:
            logger.info(f"Participant joined: {participant.identity}")
            participant_joined.set()

        ctx.room.on("participant_connected", on_participant_connected)
        await participant_joined.wait()
        ctx.room.off("participant_connected", on_participant_connected)

    logger.info(f"Found {len(ctx.room.remote_participants)} remote participant(s), starting session")

    # Create agent session with adaptive interruption handling
    session = AgentSession(
        stt=deepgram.STT(),
        llm=openai.LLM(model="gpt-4.1"),
        tts=cartesia.TTS(
            model="sonic-2",
            speed="fast",
            voice="bf0a246a-8642-498a-9950-80c35e9276b5",
        ),
        vad=silero.VAD.load(),
        turn_handling=TurnHandlingOptions(
            turn_detection=MultilingualModel(),
            interruption={
                "mode": "adaptive",
            },
        ),
    )

    # Store teacher info in session userdata
    session.userdata = {
        'teacher_name': teacher_name,
        'teacher_id': teacher_id
    }

    # Configure agent
    agent = VideoAgent(instructions=INSTRUCTIONS, room=ctx.room, teacher_name=teacher_name)

    # Set up room input/output
    room_input = RoomInputOptions(
        video_enabled=False,  # Not using video for this use case
        audio_enabled=True
    )

    room_output = RoomOutputOptions(
        audio_enabled=True,
        transcription_enabled=True
    )

    # Start the agent
    await session.start(
        agent=agent,
        room=ctx.room,
        room_input_options=room_input,
        room_output_options=room_output,
    )


if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
