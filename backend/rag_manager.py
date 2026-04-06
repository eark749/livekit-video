"""
Pinecone RAG Manager for CBSE Teaching Assistant
Handles vector storage and semantic search for circulars
"""
import os
import logging
from typing import List, Dict, Optional
from datetime import datetime
from pinecone import Pinecone, ServerlessSpec
from openai import AsyncOpenAI
import hashlib

logger = logging.getLogger("rag-manager")


class RAGManager:
    """Manages Pinecone vector database for circular embeddings"""

    def __init__(self):
        # Initialize Pinecone
        self.pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))
        self.index_name = os.getenv("PINECONE_INDEX_NAME", "cbse-circulars")
        self.dimension = 1536  # OpenAI text-embedding-3-small dimension

        # Initialize OpenAI for embeddings
        self.openai_client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.embedding_model = "text-embedding-3-small"

        # Initialize or connect to index
        self._init_index()

    def _init_index(self):
        """Initialize Pinecone index if it doesn't exist"""
        try:
            # Check if index exists
            existing_indexes = [index.name for index in self.pc.list_indexes()]

            if self.index_name not in existing_indexes:
                logger.info(f"Creating new Pinecone index: {self.index_name}")

                # Create index with serverless spec
                self.pc.create_index(
                    name=self.index_name,
                    dimension=self.dimension,
                    metric="cosine",
                    spec=ServerlessSpec(
                        cloud=os.getenv("PINECONE_CLOUD", "aws"),
                        region=os.getenv("PINECONE_REGION", "us-east-1")
                    )
                )
                logger.info("Index created successfully")
            else:
                logger.info(f"Using existing index: {self.index_name}")

            # Connect to index
            self.index = self.pc.Index(self.index_name)

        except Exception as e:
            logger.error(f"Error initializing Pinecone index: {e}")
            raise

    async def generate_embedding(self, text: str) -> List[float]:
        """Generate embedding for text using OpenAI"""
        try:
            response = await self.openai_client.embeddings.create(
                model=self.embedding_model,
                input=text
            )
            return response.data[0].embedding
        except Exception as e:
            logger.error(f"Error generating embedding: {e}")
            raise

    async def add_circular_chunks(
        self,
        circular_id: str,
        chunks: List[Dict[str, str]],
        metadata: Dict
    ) -> int:
        """
        Add circular chunks to Pinecone

        Args:
            circular_id: Unique circular ID
            chunks: List of text chunks with metadata
            metadata: Circular-level metadata (title, date, category, etc.)

        Returns:
            Number of chunks added
        """
        try:
            vectors = []

            for idx, chunk in enumerate(chunks):
                # Generate unique ID for chunk
                chunk_id = f"{circular_id}_chunk_{idx}"

                # Generate embedding
                embedding = await self.generate_embedding(chunk['text'])

                # Prepare metadata
                chunk_metadata = {
                    'circular_id': circular_id,
                    'chunk_index': idx,
                    'text': chunk['text'][:1000],  # Store first 1000 chars for reference
                    'title': metadata.get('title', ''),
                    'date': metadata.get('date', ''),
                    'category': metadata.get('category', ''),
                    'document_type': chunk.get('document_type', 'main'),
                    'url': metadata.get('url', ''),
                }

                vectors.append({
                    'id': chunk_id,
                    'values': embedding,
                    'metadata': chunk_metadata
                })

            # Upsert in batches of 100
            batch_size = 100
            for i in range(0, len(vectors), batch_size):
                batch = vectors[i:i + batch_size]
                self.index.upsert(vectors=batch)

            logger.info(f"Added {len(vectors)} chunks for circular {circular_id}")
            return len(vectors)

        except Exception as e:
            logger.error(f"Error adding chunks to Pinecone: {e}")
            raise

    async def search_circulars(
        self,
        query: str,
        top_k: int = 5,
        filter_dict: Optional[Dict] = None
    ) -> List[Dict]:
        """
        Search circulars using semantic search

        Args:
            query: Search query
            top_k: Number of results to return
            filter_dict: Optional metadata filters (e.g., {'category': 'Assessment'})

        Returns:
            List of matching chunks with metadata
        """
        try:
            # Generate query embedding
            query_embedding = await self.generate_embedding(query)

            # Search in Pinecone
            results = self.index.query(
                vector=query_embedding,
                top_k=top_k,
                include_metadata=True,
                filter=filter_dict
            )

            # Format results
            matches = []
            for match in results['matches']:
                matches.append({
                    'score': match['score'],
                    'text': match['metadata'].get('text', ''),
                    'circular_id': match['metadata'].get('circular_id', ''),
                    'title': match['metadata'].get('title', ''),
                    'date': match['metadata'].get('date', ''),
                    'category': match['metadata'].get('category', ''),
                    'document_type': match['metadata'].get('document_type', ''),
                    'url': match['metadata'].get('url', ''),
                })

            return matches

        except Exception as e:
            logger.error(f"Error searching circulars: {e}")
            return []

    async def get_circular_summary(self, circular_id: str) -> Optional[str]:
        """Get a summary of a circular by fetching its first few chunks"""
        try:
            # Search for chunks of this circular
            filter_dict = {'circular_id': circular_id}

            results = self.index.query(
                vector=[0] * self.dimension,  # Dummy vector
                top_k=3,
                include_metadata=True,
                filter=filter_dict
            )

            if not results['matches']:
                return None

            # Combine first few chunks
            texts = [match['metadata'].get('text', '') for match in results['matches']]
            summary = '\n\n'.join(texts)

            return summary[:1000]  # Return first 1000 characters

        except Exception as e:
            logger.error(f"Error getting circular summary: {e}")
            return None

    def delete_circular(self, circular_id: str) -> bool:
        """Delete all chunks for a circular"""
        try:
            # Delete by filtering on circular_id
            self.index.delete(filter={'circular_id': circular_id})
            logger.info(f"Deleted circular {circular_id} from Pinecone")
            return True
        except Exception as e:
            logger.error(f"Error deleting circular: {e}")
            return False

    def get_index_stats(self) -> Dict:
        """Get Pinecone index statistics"""
        try:
            stats = self.index.describe_index_stats()
            return {
                'total_vectors': stats.get('total_vector_count', 0),
                'dimension': stats.get('dimension', 0),
                'index_fullness': stats.get('index_fullness', 0),
            }
        except Exception as e:
            logger.error(f"Error getting index stats: {e}")
            return {}

    async def deduplicate_check(self, text: str) -> Optional[str]:
        """
        Check if similar content already exists
        Returns circular_id if duplicate found, None otherwise
        """
        try:
            # Generate hash for exact match
            text_hash = hashlib.md5(text.encode()).hexdigest()

            # Search for very similar content (score > 0.95)
            results = await self.search_circulars(query=text, top_k=1)

            if results and results[0]['score'] > 0.95:
                return results[0]['circular_id']

            return None

        except Exception as e:
            logger.error(f"Error checking for duplicates: {e}")
            return None
