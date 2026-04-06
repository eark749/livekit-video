"""
Document Processor for CBSE Teaching Assistant
Handles PDF parsing, text extraction, and chunking
"""
import logging
import os
from typing import List, Dict, Optional
import PyPDF2
import pdfplumber
from langchain_text_splitters import RecursiveCharacterTextSplitter
import re

logger = logging.getLogger("document-processor")


class DocumentProcessor:
    """Processes PDF documents and prepares them for RAG"""

    def __init__(self):
        # Initialize text splitter
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,  # Characters per chunk
            chunk_overlap=200,  # Overlap between chunks
            length_function=len,
            separators=["\n\n", "\n", ". ", " ", ""]
        )

    def extract_text_from_pdf(self, pdf_path: str, method: str = "auto") -> str:
        """
        Extract text from PDF using multiple methods

        Args:
            pdf_path: Path to PDF file
            method: 'pypdf2', 'pdfplumber', or 'auto' (tries both)

        Returns:
            Extracted text
        """
        text = ""

        if method in ["auto", "pdfplumber"]:
            text = self._extract_with_pdfplumber(pdf_path)

        # Fallback to PyPDF2 if pdfplumber fails or method specified
        if (not text or method == "pypdf2") and method != "pdfplumber":
            text = self._extract_with_pypdf2(pdf_path)

        return text

    def _extract_with_pypdf2(self, pdf_path: str) -> str:
        """Extract text using PyPDF2"""
        try:
            text = ""
            with open(pdf_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                for page_num, page in enumerate(pdf_reader.pages):
                    try:
                        page_text = page.extract_text()
                        if page_text:
                            text += page_text + "\n\n"
                    except Exception as e:
                        logger.warning(f"Error extracting page {page_num} from {pdf_path}: {e}")

            logger.info(f"Extracted {len(text)} characters from {pdf_path} using PyPDF2")
            return text

        except Exception as e:
            logger.error(f"Error extracting text with PyPDF2 from {pdf_path}: {e}")
            return ""

    def _extract_with_pdfplumber(self, pdf_path: str) -> str:
        """Extract text using pdfplumber (better for complex layouts)"""
        try:
            text = ""
            with pdfplumber.open(pdf_path) as pdf:
                for page_num, page in enumerate(pdf.pages):
                    try:
                        page_text = page.extract_text()
                        if page_text:
                            text += page_text + "\n\n"
                    except Exception as e:
                        logger.warning(f"Error extracting page {page_num} from {pdf_path}: {e}")

            logger.info(f"Extracted {len(text)} characters from {pdf_path} using pdfplumber")
            return text

        except Exception as e:
            logger.error(f"Error extracting text with pdfplumber from {pdf_path}: {e}")
            return ""

    def extract_pdf_hyperlinks(self, pdf_path: str) -> List[str]:
        """Extract embedded hyperlinks from PDF annotations"""
        links = []

        try:
            with open(pdf_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)

                for page in pdf_reader.pages:
                    # Extract annotations (links)
                    if '/Annots' in page:
                        annotations = page['/Annots']

                        for annotation in annotations:
                            try:
                                annotation_obj = annotation.get_object()

                                # Check if it's a link annotation
                                if annotation_obj.get('/Subtype') == '/Link':
                                    # Extract the URI
                                    if '/A' in annotation_obj:
                                        action = annotation_obj['/A']
                                        if '/URI' in action:
                                            uri = action['/URI']
                                            links.append(str(uri))
                            except Exception as e:
                                logger.warning(f"Error extracting annotation: {e}")

        except Exception as e:
            logger.error(f"Error extracting hyperlinks from {pdf_path}: {e}")

        return list(set(links))  # Remove duplicates

    def extract_links_from_text(self, text: str, base_url: str = "https://cbseacademic.nic.in") -> List[str]:
        """
        Extract URLs and circular references from text

        Args:
            text: Text content
            base_url: Base URL for relative links

        Returns:
            List of URLs
        """
        urls = []

        # Pattern 1: Direct URLs
        url_pattern = r'https?://[^\s<>"{}|\\^`\[\]]+'
        found_urls = re.findall(url_pattern, text)
        urls.extend(found_urls)

        # Pattern 2: Circular references (e.g., "Circular No. 45/2025")
        circular_ref_pattern = r'Circular\s+No\.?\s*(\d+/\d{4})'
        circular_refs = re.findall(circular_ref_pattern, text, re.IGNORECASE)

        # Convert circular references to potential URLs
        for ref in circular_refs:
            # You may need to adjust this based on actual CBSE URL structure
            circular_url = f"{base_url}/circular/{ref.replace('/', '-')}.pdf"
            urls.append(circular_url)

        # Pattern 3: PDF filenames mentioned in text
        pdf_pattern = r'([a-zA-Z0-9_-]+\.pdf)'
        pdf_files = re.findall(pdf_pattern, text, re.IGNORECASE)

        for pdf_file in pdf_files:
            pdf_url = f"{base_url}/documents/{pdf_file}"
            urls.append(pdf_url)

        return list(set(urls))  # Remove duplicates

    def chunk_text(self, text: str, document_type: str = "main") -> List[Dict[str, str]]:
        """
        Split text into chunks for embedding

        Args:
            text: Text to chunk
            document_type: Type of document (main, annexure, notice)

        Returns:
            List of chunks with metadata
        """
        if not text or not text.strip():
            logger.warning("Empty text provided for chunking")
            return []

        # Clean text
        text = self.clean_text(text)

        # Split into chunks
        chunks = self.text_splitter.split_text(text)

        # Prepare chunks with metadata
        chunk_dicts = []
        for idx, chunk in enumerate(chunks):
            chunk_dicts.append({
                'text': chunk,
                'chunk_index': idx,
                'document_type': document_type,
                'char_count': len(chunk)
            })

        logger.info(f"Created {len(chunk_dicts)} chunks from text")
        return chunk_dicts

    def clean_text(self, text: str) -> str:
        """Clean and normalize text"""
        # Remove excessive whitespace
        text = re.sub(r'\s+', ' ', text)

        # Remove page numbers (common patterns)
        text = re.sub(r'Page\s+\d+\s+of\s+\d+', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\d+\s*$', '', text)  # Numbers at end of line

        # Remove special characters but keep important punctuation
        # text = re.sub(r'[^\w\s.,!?;:()\-\[\]{}]', '', text)

        # Normalize line breaks
        text = re.sub(r'\n{3,}', '\n\n', text)

        return text.strip()

    def extract_metadata_from_text(self, text: str) -> Dict[str, str]:
        """
        Extract metadata from circular text (title, date, circular number)

        Args:
            text: Text content

        Returns:
            Dictionary with extracted metadata
        """
        metadata = {}

        # Extract circular number
        circular_pattern = r'Circular\s+No\.?\s*:?\s*([A-Z0-9\-/]+)'
        circular_match = re.search(circular_pattern, text, re.IGNORECASE)
        if circular_match:
            metadata['circular_number'] = circular_match.group(1)

        # Extract date (various formats)
        date_patterns = [
            r'Date\s*:?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
            r'Dated\s*:?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
            r'(\d{1,2}\s+[A-Za-z]+\s+\d{4})',
        ]

        for pattern in date_patterns:
            date_match = re.search(pattern, text, re.IGNORECASE)
            if date_match:
                metadata['date_string'] = date_match.group(1)
                break

        # Extract subject/title (usually first line or after "Subject:")
        subject_pattern = r'Subject\s*:?\s*(.+?)(?:\n|$)'
        subject_match = re.search(subject_pattern, text, re.IGNORECASE)
        if subject_match:
            metadata['subject'] = subject_match.group(1).strip()

        return metadata

    async def process_pdf(
        self,
        pdf_path: str,
        document_type: str = "main"
    ) -> Dict:
        """
        Process a PDF file completely

        Args:
            pdf_path: Path to PDF
            document_type: Type of document

        Returns:
            Dictionary with processed data
        """
        logger.info(f"Processing PDF: {pdf_path}")

        # Extract text
        text = self.extract_text_from_pdf(pdf_path)

        if not text:
            logger.error(f"No text extracted from {pdf_path}")
            return {
                'text': '',
                'chunks': [],
                'links': [],
                'metadata': {},
                'error': 'No text extracted'
            }

        # Chunk text
        chunks = self.chunk_text(text, document_type)

        # Extract links
        hyperlinks = self.extract_pdf_hyperlinks(pdf_path)
        text_links = self.extract_links_from_text(text)
        all_links = list(set(hyperlinks + text_links))

        # Extract metadata
        metadata = self.extract_metadata_from_text(text)

        result = {
            'text': text,
            'chunks': chunks,
            'links': all_links,
            'metadata': metadata,
            'char_count': len(text),
            'chunk_count': len(chunks),
        }

        logger.info(f"Processed {pdf_path}: {len(chunks)} chunks, {len(all_links)} links")

        return result
