"""
CBSE Circular Crawler
Multi-level recursive crawler for CBSE website
"""
import asyncio
import logging
import os
import hashlib
from typing import List, Dict, Set, Optional
from datetime import datetime
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
import aiohttp
from uuid import uuid4

from database import SessionLocal, Circular, CircularDocument, CrawlerLog
from document_processor import DocumentProcessor
from rag_manager import RAGManager
from notification_service import NotificationService

logger = logging.getLogger("cbse-crawler")
logging.basicConfig(level=logging.INFO)


class CBSECrawler:
    """Crawls CBSE website for circulars and processes them"""

    def __init__(self):
        self.base_url = os.getenv("CBSE_BASE_URL", "https://cbseacademic.nic.in")
        self.listing_url = f"{self.base_url}/circulars.html"

        # Tracking
        self.visited_urls: Set[str] = set()
        self.downloaded_files: Set[str] = set()

        # Configuration
        self.max_depth = int(os.getenv("CRAWLER_MAX_DEPTH", "3"))
        self.max_pdfs_per_circular = int(os.getenv("CRAWLER_MAX_PDFS", "20"))
        self.request_timeout = int(os.getenv("CRAWLER_TIMEOUT", "30"))
        self.max_retries = int(os.getenv("CRAWLER_MAX_RETRIES", "3"))

        # Rate limiting
        self.rate_limit_delay = 1  # seconds between requests

        # Download directory
        self.download_dir = os.getenv("DOWNLOAD_DIR", "./downloads/circulars")
        os.makedirs(self.download_dir, exist_ok=True)

        # Services
        self.doc_processor = DocumentProcessor()
        self.rag_manager = RAGManager()
        self.notification_service = NotificationService()

    async def run_daily_check(self) -> Dict:
        """
        Main entry point - runs daily crawler check
        Returns statistics about the run
        """
        log_id = str(uuid4())
        db = SessionLocal()

        # Create crawler log
        crawler_log = CrawlerLog(
            id=log_id,
            status="started",
            run_at=datetime.utcnow()
        )
        db.add(crawler_log)
        db.commit()

        logger.info(f"Starting crawler run: {log_id}")
        start_time = datetime.utcnow()

        try:
            # Clear tracking sets for this run
            self.visited_urls.clear()
            self.downloaded_files.clear()

            # Crawl circulars
            new_circulars = await self.crawl_all_levels()

            # Process each new circular
            stats = {
                'circulars_found': len(new_circulars),
                'new_circulars': 0,
                'pdfs_downloaded': 0,
                'notifications_sent': 0
            }

            for circular_data in new_circulars:
                is_new = await self.process_new_circular(circular_data, db)
                if is_new:
                    stats['new_circulars'] += 1
                    stats['pdfs_downloaded'] += len(circular_data['documents'])

                    # Send notifications
                    notifications_count = await self.notification_service.notify_new_circular(
                        circular_data, db
                    )
                    stats['notifications_sent'] += notifications_count

            # Update crawler log
            duration = (datetime.utcnow() - start_time).total_seconds()
            crawler_log.status = "completed"
            crawler_log.circulars_found = stats['circulars_found']
            crawler_log.new_circulars = stats['new_circulars']
            crawler_log.pdfs_downloaded = stats['pdfs_downloaded']
            crawler_log.notifications_sent = stats['notifications_sent']
            crawler_log.duration_seconds = int(duration)
            db.commit()

            logger.info(f"Crawler run completed: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Crawler run failed: {e}", exc_info=True)

            # Update log with error
            crawler_log.status = "failed"
            crawler_log.error_message = str(e)
            db.commit()

            raise

        finally:
            db.close()

    async def crawl_all_levels(self) -> List[Dict]:
        """Crawl circular listing page and follow to detail pages"""
        logger.info(f"Crawling main listing page: {self.listing_url}")

        async with aiohttp.ClientSession() as session:
            # Fetch main listing page
            html = await self.fetch_page(session, self.listing_url)
            if not html:
                logger.error("Failed to fetch main listing page")
                return []

            soup = BeautifulSoup(html, 'html.parser')

            # Extract circular links
            circular_links = self.extract_circular_links(soup)
            logger.info(f"Found {len(circular_links)} circular links")

            # Process each circular detail page
            circulars = []
            for link in circular_links[:50]:  # Limit to 50 most recent
                await asyncio.sleep(self.rate_limit_delay)  # Rate limiting

                circular_data = await self.crawl_circular_detail_page(session, link)
                if circular_data:
                    circulars.append(circular_data)

            return circulars

    def extract_circular_links(self, soup: BeautifulSoup) -> List[str]:
        """Extract circular detail page links from listing"""
        links = []

        # Strategy 1: Find links with "circular" or "notification" in href
        for link in soup.find_all('a', href=True):
            href = link['href']

            # Match circular detail pages
            if any(pattern in href.lower() for pattern in [
                'circular', 'notification', 'notice', 'detail', 'view'
            ]):
                full_url = urljoin(self.base_url, href)
                if full_url not in self.visited_urls:
                    links.append(full_url)

        # Strategy 2: Find links in specific containers (adjust based on actual HTML structure)
        # Example: <div class="circular-list"> <a href="...">
        circular_containers = soup.find_all(['div', 'table', 'ul'], class_=lambda x: x and 'circular' in x.lower())
        for container in circular_containers:
            for link in container.find_all('a', href=True):
                full_url = urljoin(self.base_url, link['href'])
                if full_url not in self.visited_urls:
                    links.append(full_url)

        return list(set(links))  # Remove duplicates

    async def crawl_circular_detail_page(
        self,
        session: aiohttp.ClientSession,
        url: str
    ) -> Optional[Dict]:
        """Crawl individual circular detail page"""

        if url in self.visited_urls:
            return None

        self.visited_urls.add(url)
        logger.info(f"Crawling detail page: {url}")

        html = await self.fetch_page(session, url)
        if not html:
            return None

        soup = BeautifulSoup(html, 'html.parser')

        # Extract metadata
        circular_data = {
            'id': str(uuid4()),
            'circular_id': self.extract_circular_id(url, soup),
            'title': self.extract_title(soup),
            'date': self.extract_date(soup),
            'category': self.extract_category(soup),
            'url': url,
            'detail_page_url': url,
            'pdf_urls': [],
            'documents': []
        }

        # Extract all PDF links
        pdf_links = self.extract_pdf_links(soup, url)
        circular_data['pdf_urls'] = pdf_links[:self.max_pdfs_per_circular]

        logger.info(f"Found {len(pdf_links)} PDFs for circular {circular_data['circular_id']}")

        # Download and process each PDF
        for pdf_url in circular_data['pdf_urls']:
            await asyncio.sleep(self.rate_limit_delay)  # Rate limiting

            document = await self.download_and_process_pdf(session, pdf_url, circular_data['id'])
            if document:
                circular_data['documents'].append(document)

        return circular_data

    def extract_circular_id(self, url: str, soup: BeautifulSoup) -> str:
        """Extract official circular ID from page"""
        # Try to find circular number in page
        text = soup.get_text()

        # Pattern: Circular No. 45/2025 or Acad-45/2025
        patterns = [
            r'Circular\s+No\.?\s*:?\s*([A-Z0-9\-/]+)',
            r'Notification\s+No\.?\s*:?\s*([A-Z0-9\-/]+)',
        ]

        for pattern in patterns:
            import re
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1)

        # Fallback: extract from URL
        return url.split('/')[-1].replace('.html', '').replace('.aspx', '')

    def extract_title(self, soup: BeautifulSoup) -> str:
        """Extract circular title"""
        # Try multiple strategies
        # 1. Look for <title> tag
        title_tag = soup.find('title')
        if title_tag:
            return title_tag.get_text().strip()

        # 2. Look for heading tags
        for heading in ['h1', 'h2', 'h3']:
            heading_tag = soup.find(heading)
            if heading_tag:
                return heading_tag.get_text().strip()

        # 3. Look for subject line
        text = soup.get_text()
        import re
        subject_match = re.search(r'Subject\s*:?\s*(.+?)(?:\n|$)', text, re.IGNORECASE)
        if subject_match:
            return subject_match.group(1).strip()

        return "Untitled Circular"

    def extract_date(self, soup: BeautifulSoup) -> datetime:
        """Extract circular date"""
        text = soup.get_text()

        # Try multiple date patterns
        date_patterns = [
            (r'Date\s*:?\s*(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})', '%d-%m-%Y'),
            (r'Dated\s*:?\s*(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})', '%d-%m-%Y'),
            (r'(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})', '%d %B %Y'),
        ]

        import re
        for pattern, fmt in date_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    date_str = match.group(0).split(':')[-1].strip()
                    return datetime.strptime(date_str, fmt)
                except:
                    pass

        # Default to today
        return datetime.utcnow()

    def extract_category(self, soup: BeautifulSoup) -> str:
        """Extract circular category"""
        text = soup.get_text().lower()

        # Common categories
        categories = {
            'assessment': ['assessment', 'evaluation', 'exam', 'test'],
            'curriculum': ['curriculum', 'syllabus', 'course'],
            'admissions': ['admission', 'registration', 'enrollment'],
            'examinations': ['examination', 'board exam', 'practical'],
            'results': ['result', 'marks', 'grade'],
            'general': []
        }

        for category, keywords in categories.items():
            if any(keyword in text for keyword in keywords):
                return category

        return 'general'

    def extract_pdf_links(self, soup: BeautifulSoup, base_url: str) -> List[str]:
        """Extract all PDF links from page"""
        pdf_urls = set()

        # 1. Direct PDF links
        for link in soup.find_all('a', href=True):
            href = link['href']
            if href.lower().endswith('.pdf'):
                full_url = urljoin(base_url, href)
                pdf_urls.add(full_url)

        # 2. JavaScript/onclick links
        for element in soup.find_all(onclick=True):
            onclick = element['onclick']
            import re
            pdf_match = re.search(r'["\']([^"\']*\.pdf)["\']', onclick)
            if pdf_match:
                pdf_url = urljoin(base_url, pdf_match.group(1))
                pdf_urls.add(pdf_url)

        # 3. Embedded viewers
        for tag in ['iframe', 'embed', 'object']:
            for element in soup.find_all(tag, src=True):
                src = element['src']
                if src.lower().endswith('.pdf'):
                    pdf_urls.add(urljoin(base_url, src))

        return list(pdf_urls)

    async def download_and_process_pdf(
        self,
        session: aiohttp.ClientSession,
        pdf_url: str,
        circular_id: str
    ) -> Optional[Dict]:
        """Download PDF and process it"""

        if pdf_url in self.visited_urls:
            return None

        self.visited_urls.add(pdf_url)

        logger.info(f"Downloading PDF: {pdf_url}")

        # Download PDF
        pdf_content = await self.fetch_binary(session, pdf_url)
        if not pdf_content:
            return None

        # Check for duplicates by content hash
        content_hash = hashlib.md5(pdf_content).hexdigest()
        if content_hash in self.downloaded_files:
            logger.info(f"Duplicate PDF detected: {pdf_url}")
            return None

        self.downloaded_files.add(content_hash)

        # Save PDF
        filename = self.generate_filename(pdf_url, content_hash)
        pdf_path = os.path.join(self.download_dir, filename)

        with open(pdf_path, 'wb') as f:
            f.write(pdf_content)

        # Process PDF
        processed_data = await self.doc_processor.process_pdf(pdf_path)

        return {
            'id': str(uuid4()),
            'circular_id': circular_id,
            'url': pdf_url,
            'file_path': pdf_path,
            'content_hash': content_hash,
            'text_content': processed_data['text'],
            'chunks': processed_data['chunks'],
            'embedded_links': processed_data['links'],
            'file_size_bytes': len(pdf_content),
            'document_type': self.infer_document_type(pdf_url)
        }

    def infer_document_type(self, url: str) -> str:
        """Infer document type from URL/filename"""
        url_lower = url.lower()

        if 'annexure' in url_lower or 'annex' in url_lower:
            return 'annexure'
        elif 'notice' in url_lower:
            return 'notice'
        elif 'form' in url_lower:
            return 'form'
        else:
            return 'main'

    async def fetch_page(self, session: aiohttp.ClientSession, url: str) -> Optional[str]:
        """Fetch HTML page with retry logic"""
        for attempt in range(self.max_retries):
            try:
                async with session.get(url, timeout=self.request_timeout) as response:
                    if response.status == 200:
                        return await response.text()
                    else:
                        logger.warning(f"HTTP {response.status} for {url}")
            except Exception as e:
                logger.warning(f"Attempt {attempt + 1} failed for {url}: {e}")
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(2 ** attempt)  # Exponential backoff

        return None

    async def fetch_binary(self, session: aiohttp.ClientSession, url: str) -> Optional[bytes]:
        """Fetch binary content (PDF) with retry logic"""
        for attempt in range(self.max_retries):
            try:
                async with session.get(url, timeout=self.request_timeout) as response:
                    if response.status == 200:
                        return await response.read()
                    else:
                        logger.warning(f"HTTP {response.status} for {url}")
            except Exception as e:
                logger.warning(f"Attempt {attempt + 1} failed for {url}: {e}")
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(2 ** attempt)

        return None

    def generate_filename(self, url: str, content_hash: str) -> str:
        """Generate unique filename for PDF"""
        parsed = urlparse(url)
        filename = parsed.path.split('/')[-1]

        if not filename or not filename.endswith('.pdf'):
            filename = f"circular_{content_hash[:8]}.pdf"

        return filename

    async def process_new_circular(self, circular_data: Dict, db) -> bool:
        """Process and store new circular"""

        # Check if circular already exists
        existing = db.query(Circular).filter_by(
            circular_id=circular_data['circular_id']
        ).first()

        if existing:
            logger.info(f"Circular {circular_data['circular_id']} already exists")
            return False

        logger.info(f"Processing new circular: {circular_data['circular_id']}")

        # Create circular record
        circular = Circular(
            id=circular_data['id'],
            circular_id=circular_data['circular_id'],
            title=circular_data['title'],
            date=circular_data['date'],
            category=circular_data['category'],
            url=circular_data['url'],
            detail_page_url=circular_data['detail_page_url'],
            processed=False,
            notified=False
        )
        db.add(circular)

        # Create document records and add to Pinecone
        all_chunks = []
        for doc_data in circular_data['documents']:
            document = CircularDocument(
                id=doc_data['id'],
                circular_id=circular_data['id'],
                document_type=doc_data['document_type'],
                url=doc_data['url'],
                file_path=doc_data['file_path'],
                content_hash=doc_data['content_hash'],
                text_content=doc_data['text_content'],
                embedded_links=doc_data['embedded_links'],
                file_size_bytes=doc_data['file_size_bytes'],
                downloaded=True,
                processed=True,
                embedded=False
            )
            db.add(document)

            # Collect chunks for embedding
            all_chunks.extend(doc_data['chunks'])

        # Add to Pinecone
        if all_chunks:
            try:
                await self.rag_manager.add_circular_chunks(
                    circular_id=circular_data['id'],
                    chunks=all_chunks,
                    metadata={
                        'title': circular_data['title'],
                        'date': circular_data['date'].isoformat(),
                        'category': circular_data['category'],
                        'url': circular_data['url']
                    }
                )

                # Mark as embedded
                circular.processed = True
                for doc in circular_data['documents']:
                    db.query(CircularDocument).filter_by(id=doc['id']).update({'embedded': True})

            except Exception as e:
                logger.error(f"Error adding to Pinecone: {e}")

        db.commit()
        logger.info(f"Successfully processed circular: {circular_data['circular_id']}")

        return True
