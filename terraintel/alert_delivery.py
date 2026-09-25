"""Multi-channel alert delivery system."""

import json
import logging
import smtplib
import subprocess
import platform
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Dict, List, Optional
from datetime import datetime

import requests

from .database import Article


class AlertDelivery:
    """Handles delivery of alerts through multiple channels."""

    def __init__(self):
        """Initialize alert delivery system."""
        self.logger = logging.getLogger(__name__)

    def deliver(self, alert_name: str, trigger_reason: str, articles: List[Article],
                delivery_method: str, delivery_config: Optional[str] = None) -> tuple[bool, Optional[str]]:
        """
        Deliver an alert through the specified channel.

        Args:
            alert_name: Name of the alert
            trigger_reason: Reason the alert triggered
            articles: List of matching Article objects
            delivery_method: Delivery channel ('cli', 'email', 'webhook', 'slack', 'discord')
            delivery_config: JSON configuration for the delivery method

        Returns:
            Tuple of (success: bool, error_message: Optional[str])
        """
        try:
            config = json.loads(delivery_config) if delivery_config else {}
        except json.JSONDecodeError:
            return False, "Invalid delivery configuration JSON"

        try:
            if delivery_method == 'cli':
                return self._deliver_cli(alert_name, trigger_reason, articles)
            elif delivery_method == 'email':
                return self._deliver_email(alert_name, trigger_reason, articles, config)
            elif delivery_method == 'webhook':
                return self._deliver_webhook(alert_name, trigger_reason, articles, config)
            elif delivery_method == 'slack':
                return self._deliver_slack(alert_name, trigger_reason, articles, config)
            elif delivery_method == 'discord':
                return self._deliver_discord(alert_name, trigger_reason, articles, config)
            else:
                return False, f"Unknown delivery method: {delivery_method}"
        except Exception as e:
            self.logger.error(f"Alert delivery failed: {e}")
            return False, str(e)

    def _deliver_cli(self, alert_name: str, trigger_reason: str, articles: List[Article]) -> tuple[bool, Optional[str]]:
        """Deliver alert via CLI notification."""
        title = f"TerraIntel Alert: {alert_name}"
        message = f"{trigger_reason}\n\nFound {len(articles)} matching articles"

        system = platform.system()

        try:
            if system == 'Darwin':  # macOS
                # Use osascript for native notifications
                script = f'display notification "{message}" with title "{title}" sound name "default"'
                subprocess.run(['osascript', '-e', script], check=True)
            elif system == 'Linux':
                # Use notify-send on Linux
                subprocess.run(['notify-send', title, message], check=True)
            elif system == 'Windows':
                # Use Windows toast notifications
                try:
                    from win10toast import ToastNotifier
                    toaster = ToastNotifier()
                    toaster.show_toast(title, message, duration=10)
                except ImportError:
                    # Fallback to print if win10toast not available
                    print(f"\n🚨 {title}\n{message}\n")
            else:
                # Fallback for unknown systems
                print(f"\n🚨 {title}\n{message}\n")

            return True, None

        except subprocess.CalledProcessError as e:
            # Fallback to print if notification fails
            print(f"\n🚨 {title}\n{message}\n")
            return True, None
        except Exception as e:
            return False, f"CLI notification failed: {str(e)}"

    def _deliver_email(self, alert_name: str, trigger_reason: str, articles: List[Article],
                      config: Dict) -> tuple[bool, Optional[str]]:
        """Deliver alert via email."""
        smtp_server = config.get('smtp_server', 'smtp.gmail.com')
        smtp_port = config.get('smtp_port', 587)
        smtp_user = config.get('smtp_user')
        smtp_password = config.get('smtp_password')
        from_email = config.get('from_email', smtp_user)
        to_email = config.get('to_email')

        if not all([smtp_user, smtp_password, to_email]):
            return False, "Missing email configuration (smtp_user, smtp_password, or to_email)"

        # Create email
        msg = MIMEMultipart('alternative')
        msg['Subject'] = f"TerraIntel Alert: {alert_name}"
        msg['From'] = from_email
        msg['To'] = to_email

        # Create plain text version
        text_body = f"{trigger_reason}\n\nMatching Articles ({len(articles)}):\n\n"
        for i, article in enumerate(articles[:10], 1):
            text_body += f"{i}. {article.title}\n"
            text_body += f"   Source: {article.source_name} | Published: {article.published_at}\n"
            if article.url:
                text_body += f"   URL: {article.url}\n"
            text_body += "\n"

        if len(articles) > 10:
            text_body += f"... and {len(articles) - 10} more articles\n"

        # Create HTML version
        html_body = f"""
        <html>
          <body>
            <h2>TerraIntel Alert: {alert_name}</h2>
            <p><strong>{trigger_reason}</strong></p>
            <h3>Matching Articles ({len(articles)})</h3>
            <ul>
        """

        for article in articles[:10]:
            html_body += f"""
            <li>
              <strong><a href="{article.url if article.url else '#'}">{article.title}</a></strong><br/>
              <small>Source: {article.source_name} | Published: {article.published_at}</small>
            </li>
            """

        if len(articles) > 10:
            html_body += f"<li><em>... and {len(articles) - 10} more articles</em></li>"

        html_body += """
            </ul>
          </body>
        </html>
        """

        # Attach parts
        part1 = MIMEText(text_body, 'plain')
        part2 = MIMEText(html_body, 'html')
        msg.attach(part1)
        msg.attach(part2)

        # Send email
        try:
            with smtplib.SMTP(smtp_server, smtp_port) as server:
                server.starttls()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
            return True, None
        except Exception as e:
            return False, f"Email delivery failed: {str(e)}"

    def _deliver_webhook(self, alert_name: str, trigger_reason: str, articles: List[Article],
                        config: Dict) -> tuple[bool, Optional[str]]:
        """Deliver alert via generic webhook."""
        url = config.get('url')
        if not url:
            return False, "Missing webhook URL in configuration"

        # Prepare payload
        payload = {
            'alert_name': alert_name,
            'trigger_reason': trigger_reason,
            'article_count': len(articles),
            'triggered_at': datetime.utcnow().isoformat(),
            'articles': [
                {
                    'id': article.id,
                    'title': article.title,
                    'source': article.source_name,
                    'url': article.url,
                    'published_at': article.published_at.isoformat() if article.published_at else None
                }
                for article in articles[:20]  # Limit to 20 articles
            ]
        }

        # Send webhook
        try:
            headers = config.get('headers', {})
            headers.setdefault('Content-Type', 'application/json')

            response = requests.post(url, json=payload, headers=headers, timeout=10)
            response.raise_for_status()
            return True, None
        except Exception as e:
            return False, f"Webhook delivery failed: {str(e)}"

    def _deliver_slack(self, alert_name: str, trigger_reason: str, articles: List[Article],
                      config: Dict) -> tuple[bool, Optional[str]]:
        """Deliver alert via Slack webhook."""
        webhook_url = config.get('webhook_url')
        if not webhook_url:
            return False, "Missing Slack webhook URL in configuration"

        # Build Slack message
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"🚨 {alert_name}",
                    "emoji": True
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*{trigger_reason}*"
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"Found *{len(articles)} matching articles*"
                }
            },
            {"type": "divider"}
        ]

        # Add article list (up to 5)
        for article in articles[:5]:
            article_text = f"*<{article.url if article.url else '#'}|{article.title}>*\n"
            article_text += f"_{article.source_name}_ • {article.published_at.strftime('%Y-%m-%d %H:%M') if article.published_at else 'Unknown date'}"

            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": article_text
                }
            })

        if len(articles) > 5:
            blocks.append({
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"_... and {len(articles) - 5} more articles_"
                    }
                ]
            })

        payload = {"blocks": blocks}

        # Send to Slack
        try:
            response = requests.post(webhook_url, json=payload, timeout=10)
            response.raise_for_status()
            return True, None
        except Exception as e:
            return False, f"Slack delivery failed: {str(e)}"

    def _deliver_discord(self, alert_name: str, trigger_reason: str, articles: List[Article],
                        config: Dict) -> tuple[bool, Optional[str]]:
        """Deliver alert via Discord webhook."""
        webhook_url = config.get('webhook_url')
        if not webhook_url:
            return False, "Missing Discord webhook URL in configuration"

        # Build Discord embed
        embed = {
            "title": f"🚨 {alert_name}",
            "description": trigger_reason,
            "color": 15158332,  # Red color
            "fields": [
                {
                    "name": "Matching Articles",
                    "value": str(len(articles)),
                    "inline": True
                }
            ],
            "timestamp": datetime.utcnow().isoformat()
        }

        # Add articles (up to 5)
        articles_text = ""
        for i, article in enumerate(articles[:5], 1):
            url = article.url if article.url else "#"
            articles_text += f"{i}. [{article.title}]({url})\n"
            articles_text += f"   _{article.source_name}_ • {article.published_at.strftime('%Y-%m-%d %H:%M') if article.published_at else 'Unknown'}\n\n"

        if len(articles) > 5:
            articles_text += f"_... and {len(articles) - 5} more articles_"

        if articles_text:
            embed["fields"].append({
                "name": "Articles",
                "value": articles_text[:1024],  # Discord field value limit
                "inline": False
            })

        payload = {"embeds": [embed]}

        # Send to Discord
        try:
            response = requests.post(webhook_url, json=payload, timeout=10)
            response.raise_for_status()
            return True, None
        except Exception as e:
            return False, f"Discord delivery failed: {str(e)}"
