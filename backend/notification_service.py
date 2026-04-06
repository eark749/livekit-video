"""
Notification Service for CBSE Teaching Assistant
Sends notifications via email
"""
import os
import logging
from typing import List, Dict
from datetime import datetime
from uuid import uuid4
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail

from database import Teacher, Notification

logger = logging.getLogger("notification-service")


class NotificationService:
    """Handles sending notifications to teachers"""

    def __init__(self):
        # SendGrid (Email)
        self.sendgrid_api_key = os.getenv("SENDGRID_API_KEY")
        self.sendgrid_from_email = os.getenv("SENDGRID_FROM_EMAIL", "cbse-assistant@school.com")

        # Initialize clients
        self.sendgrid_client = None

        if self.sendgrid_api_key:
            self.sendgrid_client = SendGridAPIClient(self.sendgrid_api_key)

        # App URL for action links
        self.app_url = os.getenv("APP_URL", "http://localhost:5173")

    async def notify_new_circular(self, circular_data: Dict, db) -> int:
        """
        Send notifications to all teachers about a new circular

        Args:
            circular_data: Circular data dictionary
            db: Database session

        Returns:
            Number of notifications sent
        """
        # Get all teachers with notifications enabled
        teachers = db.query(Teacher).filter_by(notify_enabled=True).all()

        if not teachers:
            logger.info("No teachers to notify")
            return 0

        # Prepare notification content
        title = f"🔔 New CBSE Circular: {circular_data['title']}"
        message = self._format_notification_message(circular_data)

        notifications_sent = 0

        for teacher in teachers:
            channels = teacher.notification_channels or ["email"]

            # Send via each preferred channel
            for channel in channels:
                try:
                    if channel == 'email' and self.sendgrid_client:
                        success = await self.send_email(teacher, title, message, circular_data)
                    else:
                        logger.warning(f"Channel {channel} is unsupported. Only 'email' is enabled.")
                        continue

                    # Log notification
                    notification = Notification(
                        id=str(uuid4()),
                        teacher_id=teacher.id,
                        circular_id=circular_data['id'],
                        channel=channel,
                        title=title,
                        message=message,
                        status='sent' if success else 'failed',
                        sent_at=datetime.utcnow() if success else None
                    )
                    db.add(notification)

                    if success:
                        notifications_sent += 1

                except Exception as e:
                    logger.error(f"Error sending {channel} notification to {teacher.email}: {e}")

        db.commit()
        logger.info(f"Sent {notifications_sent} notifications for circular {circular_data['circular_id']}")

        return notifications_sent

    def _format_notification_message(self, circular_data: Dict) -> str:
        """Format notification message"""
        message = f"""
New CBSE Circular Detected!

Title: {circular_data['title']}
Circular No: {circular_data['circular_id']}
Date: {circular_data['date'].strftime('%B %d, %Y')}
Category: {circular_data['category'].capitalize()}

{len(circular_data['documents'])} document(s) have been processed and added to the knowledge base.

Join your video assistant to:
• Understand what this circular means for you
• Get practical teaching implementation ideas
• Ask questions about how to apply these changes

Connect now: {self.app_url}
        """.strip()

        return message

    async def send_email(self, teacher: Teacher, title: str, message: str, circular_data: Dict) -> bool:
        """Send email notification"""
        if not self.sendgrid_client:
            logger.warning("SendGrid not configured")
            return False

        try:
            # Create HTML email
            html_message = self._create_email_html(teacher, title, message, circular_data)

            email = Mail(
                from_email=self.sendgrid_from_email,
                to_emails=teacher.email,
                subject=title,
                html_content=html_message
            )

            response = self.sendgrid_client.send(email)

            if response.status_code in [200, 201, 202]:
                logger.info(f"Email sent to {teacher.email}")
                return True
            else:
                logger.warning(f"SendGrid returned status {response.status_code}")
                return False

        except Exception as e:
            logger.error(f"Error sending email: {e}")
            return False

    def _create_email_html(self, teacher: Teacher, title: str, message: str, circular_data: Dict) -> str:
        """Create HTML email content"""
        html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
        .header {{ background: #2563eb; color: white; padding: 20px; border-radius: 8px 8px 0 0; }}
        .content {{ background: #f9fafb; padding: 20px; border: 1px solid #e5e7eb; }}
        .button {{ display: inline-block; padding: 12px 24px; background: #2563eb; color: white;
                   text-decoration: none; border-radius: 6px; margin-top: 20px; }}
        .footer {{ text-align: center; padding: 20px; color: #6b7280; font-size: 12px; }}
        .metadata {{ background: white; padding: 15px; border-radius: 6px; margin: 15px 0; }}
        .metadata-item {{ margin: 8px 0; }}
        .label {{ font-weight: bold; color: #4b5563; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🔔 New CBSE Circular</h1>
        </div>
        <div class="content">
            <p>Hello {teacher.name},</p>
            <p>A new circular has been published on the CBSE website:</p>

            <div class="metadata">
                <div class="metadata-item">
                    <span class="label">Title:</span> {circular_data['title']}
                </div>
                <div class="metadata-item">
                    <span class="label">Circular No:</span> {circular_data['circular_id']}
                </div>
                <div class="metadata-item">
                    <span class="label">Date:</span> {circular_data['date'].strftime('%B %d, %Y')}
                </div>
                <div class="metadata-item">
                    <span class="label">Category:</span> {circular_data['category'].capitalize()}
                </div>
                <div class="metadata-item">
                    <span class="label">Documents:</span> {len(circular_data['documents'])} file(s) processed
                </div>
            </div>

            <p><strong>What you can do:</strong></p>
            <ul>
                <li>Join your CBSE Teaching Assistant video call</li>
                <li>Get a clear explanation of what changed</li>
                <li>Receive practical teaching implementation ideas</li>
                <li>Ask questions about your specific subject/grade</li>
            </ul>

            <a href="{self.app_url}" class="button">Connect with Your Assistant</a>
        </div>
        <div class="footer">
            <p>CBSE Teaching Assistant | Powered by AI</p>
            <p>This is an automated notification. The circular has been added to your assistant's knowledge base.</p>
        </div>
    </div>
</body>
</html>
        """
        return html

    async def send_slack(self, teacher: Teacher, message: str) -> bool:
        """Send Slack notification (placeholder for future implementation)"""
        # TODO: Implement Slack notifications using slack_sdk
        logger.info("Slack notifications not yet implemented")
        return False
