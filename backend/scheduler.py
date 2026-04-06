"""
Cron Job Scheduler for CBSE Teaching Assistant
Runs daily crawler checks and notifications
"""
import asyncio
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime
import os

from cbse_crawler import CBSECrawler

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("scheduler")


class CBSEScheduler:
    """Manages scheduled tasks for CBSE Teaching Assistant"""

    def __init__(self):
        self.scheduler = AsyncIOScheduler()
        self.crawler = CBSECrawler()

        # Configuration
        self.crawler_hour = int(os.getenv("CRAWLER_HOUR", "2"))  # 2 AM by default
        self.crawler_minute = int(os.getenv("CRAWLER_MINUTE", "0"))

    async def daily_crawler_job(self):
        """Daily crawler job - runs every 24 hours"""
        logger.info("=== Starting daily CBSE crawler job ===")
        start_time = datetime.utcnow()

        try:
            # Run crawler
            stats = await self.crawler.run_daily_check()

            duration = (datetime.utcnow() - start_time).total_seconds()

            logger.info(f"""
=== Daily crawler job completed ===
Duration: {duration:.2f}s
Circulars found: {stats['circulars_found']}
New circulars: {stats['new_circulars']}
PDFs downloaded: {stats['pdfs_downloaded']}
Notifications sent: {stats['notifications_sent']}
            """)

        except Exception as e:
            logger.error(f"Daily crawler job failed: {e}", exc_info=True)

    def start(self):
        """Start the scheduler"""
        logger.info(f"Starting scheduler - Daily crawler at {self.crawler_hour}:{self.crawler_minute:02d}")

        # Add daily crawler job
        self.scheduler.add_job(
            self.daily_crawler_job,
            trigger=CronTrigger(
                hour=self.crawler_hour,
                minute=self.crawler_minute
            ),
            id='daily_crawler',
            name='Daily CBSE Crawler',
            replace_existing=True
        )

        # Start scheduler
        self.scheduler.start()
        logger.info("Scheduler started successfully")

    def stop(self):
        """Stop the scheduler"""
        logger.info("Stopping scheduler...")
        self.scheduler.shutdown()
        logger.info("Scheduler stopped")

    async def run_crawler_now(self):
        """Manually trigger crawler (for testing)"""
        logger.info("Manually triggering crawler...")
        await self.daily_crawler_job()


async def main():
    """Run scheduler as standalone service"""
    logger.info("CBSE Teaching Assistant Scheduler Starting...")

    scheduler = CBSEScheduler()

    # Check if we should run immediately
    run_now = os.getenv("RUN_CRAWLER_NOW", "false").lower() == "true"

    if run_now:
        logger.info("Running crawler immediately before starting schedule...")
        await scheduler.run_crawler_now()

    # Start scheduler
    scheduler.start()

    # Keep running
    try:
        logger.info("Scheduler is running. Press Ctrl+C to stop.")
        while True:
            await asyncio.sleep(60)  # Check every minute
    except (KeyboardInterrupt, SystemExit):
        logger.info("Received shutdown signal")
        scheduler.stop()


if __name__ == "__main__":
    asyncio.run(main())
