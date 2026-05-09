"""
Sentiment Email Digest Generator
Sends daily/weekly email summaries of sentiment analysis and competitive intelligence.
"""

import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from jinja2 import Template
from sqlalchemy import func, desc
from sqlalchemy.orm import Session

from ..database.database import get_session
from ..database.models import Post, Comment, Platform, AnalysisResult, Author
from ..utils.logger import get_logger
from ..utils.config import get_config

logger = get_logger(__name__)


class SentimentDigest:
    """Generate and send email digests of sentiment analysis."""
    
    def __init__(self):
        """Initialize the digest generator."""
        self.config = get_config()
        self.email_config = self.config.get_email_config() if hasattr(self.config, 'get_email_config') else {}
        
    def get_sentiment_summary(self, days: int = 7) -> Dict:
        """
        Get sentiment summary for the specified period.
        
        Args:
            days: Number of days to look back
            
        Returns:
            Dictionary with sentiment statistics
        """
        with get_session() as session:
            since_date = datetime.utcnow() - timedelta(days=days)
            
            # Overall sentiment stats
            sentiment_stats = session.query(
                func.avg(Post.sentiment_score).label('avg_sentiment'),
                func.count(Post.id).label('total_posts')
            ).filter(
                Post.created_at >= since_date,
                Post.sentiment_score.isnot(None)
            ).first()
            
            # Sentiment by platform
            platform_sentiment = session.query(
                Platform.name,
                func.avg(Post.sentiment_score).label('avg_sentiment'),
                func.count(Post.id).label('post_count')
            ).join(
                Platform, Post.platform_id == Platform.id
            ).filter(
                Post.created_at >= since_date,
                Post.sentiment_score.isnot(None)
            ).group_by(Platform.name).all()
            
            # Top positive posts
            top_positive = session.query(Post).filter(
                Post.created_at >= since_date,
                Post.sentiment_score.isnot(None)
            ).order_by(desc(Post.sentiment_score)).limit(5).all()
            
            # Top negative posts (potential issues)
            top_negative = session.query(Post).filter(
                Post.created_at >= since_date,
                Post.sentiment_score.isnot(None)
            ).order_by(Post.sentiment_score).limit(5).all()
            
            # Competitor mentions
            competitor_keywords = {
                'ESP32/ESP8266': ['esp32', 'esp8266', 'espressif'],
                'STM32': ['stm32', 'stmicroelectronics', 'nucleo'],
                'Nordic': ['nrf52', 'nrf53', 'nordic'],
                'NXP': ['lpc', 'imx', 'kinetis', 'nxp'],
                'TI': ['msp430', 'tm4c', 'tiva'],
                'Raspberry Pi': ['rp2040', 'raspberry pi pico']
            }
            
            competitor_stats = {}
            for competitor, keywords in competitor_keywords.items():
                keyword_filter = Post.content.ilike(f'%{keywords[0]}%')
                for kw in keywords[1:]:
                    keyword_filter = keyword_filter | Post.content.ilike(f'%{kw}%')
                
                stats = session.query(
                    func.avg(Post.sentiment_score).label('avg_sentiment'),
                    func.count(Post.id).label('mention_count')
                ).filter(
                    Post.created_at >= since_date,
                    keyword_filter
                ).first()
                
                competitor_stats[competitor] = {
                    'avg_sentiment': stats.avg_sentiment or 0,
                    'mention_count': stats.mention_count or 0
                }
            
            # Trending topics (most mentioned keywords)
            # This is simplified - in production you'd want proper keyword extraction
            trending_topics = []
            
            return {
                'period_days': days,
                'generated_at': datetime.utcnow(),
                'overall': {
                    'avg_sentiment': float(sentiment_stats.avg_sentiment or 0),
                    'total_posts': sentiment_stats.total_posts or 0
                },
                'by_platform': [
                    {
                        'name': p.name,
                        'avg_sentiment': float(p.avg_sentiment or 0),
                        'post_count': p.post_count
                    }
                    for p in platform_sentiment
                ],
                'top_positive': [
                    {
                        'title': p.title,
                        'url': p.url,
                        'platform': p.platform.name if p.platform else 'Unknown',
                        'sentiment_score': p.sentiment_score,
                        'posted_at': p.posted_at
                    }
                    for p in top_positive
                ],
                'top_negative': [
                    {
                        'title': p.title,
                        'url': p.url,
                        'platform': p.platform.name if p.platform else 'Unknown',
                        'sentiment_score': p.sentiment_score,
                        'posted_at': p.posted_at
                    }
                    for p in top_negative
                ],
                'competitor_sentiment': competitor_stats
            }
    
    def generate_html_email(self, data: Dict) -> str:
        """
        Generate HTML email content from sentiment data.
        
        Args:
            data: Sentiment summary data
            
        Returns:
            HTML email content
        """
        template = Template("""
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 800px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f4f4f4;
        }
        .container {
            background-color: white;
            border-radius: 10px;
            padding: 30px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }
        h1 {
            color: #0066cc;
            border-bottom: 3px solid #0066cc;
            padding-bottom: 10px;
        }
        h2 {
            color: #333;
            margin-top: 30px;
            border-bottom: 1px solid #ddd;
            padding-bottom: 5px;
        }
        .metric-card {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            border-radius: 8px;
            margin: 10px 0;
            display: inline-block;
            min-width: 200px;
        }
        .metric-value {
            font-size: 2em;
            font-weight: bold;
        }
        .metric-label {
            font-size: 0.9em;
            opacity: 0.9;
        }
        .sentiment-positive {
            color: #28a745;
            font-weight: bold;
        }
        .sentiment-negative {
            color: #dc3545;
            font-weight: bold;
        }
        .sentiment-neutral {
            color: #ffc107;
            font-weight: bold;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
        }
        th {
            background-color: #f8f9fa;
            padding: 12px;
            text-align: left;
            border-bottom: 2px solid #dee2e6;
        }
        td {
            padding: 10px;
            border-bottom: 1px solid #dee2e6;
        }
        .post-link {
            color: #0066cc;
            text-decoration: none;
        }
        .post-link:hover {
            text-decoration: underline;
        }
        .competitor-card {
            background-color: #f8f9fa;
            padding: 15px;
            margin: 10px 0;
            border-radius: 5px;
            border-left: 4px solid #0066cc;
        }
        .footer {
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #ddd;
            color: #666;
            font-size: 0.9em;
            text-align: center;
        }
        .alert {
            background-color: #fff3cd;
            border: 1px solid #ffc107;
            color: #856404;
            padding: 12px;
            border-radius: 5px;
            margin: 20px 0;
        }
        .alert-danger {
            background-color: #f8d7da;
            border-color: #dc3545;
            color: #721c24;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>Microchip Sentiment Intelligence Report</h1>
        <p style="color: #666;">Generated: {{ data.generated_at.strftime('%B %d, %Y at %I:%M %p UTC') }}</p>
        <p style="color: #666;">Period: Last {{ data.period_days }} days</p>
        
        <!-- Overall Metrics -->
        <h2>Overall Sentiment Metrics</h2>
        <div style="text-align: center;">
            <div class="metric-card">
                <div class="metric-value">{{ "%.1f"|format(data.overall.avg_sentiment) }}%</div>
                <div class="metric-label">Average Sentiment</div>
            </div>
            <div class="metric-card" style="background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);">
                <div class="metric-value">{{ data.overall.total_posts }}</div>
                <div class="metric-label">Total Posts Analyzed</div>
            </div>
        </div>
        
        <!-- Platform Breakdown -->
        <h2>Sentiment by Platform</h2>
        <table>
            <thead>
                <tr>
                    <th>Platform</th>
                    <th>Avg Sentiment</th>
                    <th>Posts</th>
                    <th>Status</th>
                </tr>
            </thead>
            <tbody>
                {% for platform in data.by_platform %}
                <tr>
                    <td><strong>{{ platform.name }}</strong></td>
                    <td>
                        <span class="{% if platform.avg_sentiment >= 60 %}sentiment-positive{% elif platform.avg_sentiment >= 40 %}sentiment-neutral{% else %}sentiment-negative{% endif %}">
                            {{ "%.1f"|format(platform.avg_sentiment) }}%
                        </span>
                    </td>
                    <td>{{ platform.post_count }}</td>
                    <td>
                        {% if platform.avg_sentiment >= 60 %}
                            ✅ Positive
                        {% elif platform.avg_sentiment >= 40 %}
                            ⚠️ Neutral
                        {% else %}
                            ❌ Needs Attention
                        {% endif %}
                    </td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
        
        <!-- Competitor Analysis -->
        <h2>Competitor Sentiment Analysis</h2>
        {% for competitor, stats in data.competitor_sentiment.items() %}
            {% if stats.mention_count > 0 %}
            <div class="competitor-card">
                <strong>{{ competitor }}</strong>
                <div style="margin-top: 10px;">
                    <span>Mentions: {{ stats.mention_count }}</span> | 
                    <span>Avg Sentiment: 
                        <span class="{% if stats.avg_sentiment >= 60 %}sentiment-positive{% elif stats.avg_sentiment >= 40 %}sentiment-neutral{% else %}sentiment-negative{% endif %}">
                            {{ "%.1f"|format(stats.avg_sentiment) }}%
                        </span>
                    </span>
                </div>
            </div>
            {% endif %}
        {% endfor %}
        
        <!-- Alerts Section -->
        {% set negative_competitors = [] %}
        {% for competitor, stats in data.competitor_sentiment.items() %}
            {% if stats.mention_count > 5 and stats.avg_sentiment < 40 %}
                {% set _ = negative_competitors.append(competitor) %}
            {% endif %}
        {% endfor %}
        
        {% if negative_competitors %}
        <div class="alert alert-danger">
            <strong>⚠️ Opportunity Alert:</strong> Negative sentiment detected for competitors: {{ negative_competitors|join(', ') }}. 
            Consider targeted outreach to dissatisfied users.
        </div>
        {% endif %}
        
        <!-- Top Positive Posts -->
        <h2>Top Positive Discussions</h2>
        <table>
            <thead>
                <tr>
                    <th>Title</th>
                    <th>Platform</th>
                    <th>Sentiment</th>
                </tr>
            </thead>
            <tbody>
                {% for post in data.top_positive[:3] %}
                <tr>
                    <td>
                        <a href="{{ post.url }}" class="post-link" target="_blank">
                            {{ post.title[:80] }}{% if post.title|length > 80 %}...{% endif %}
                        </a>
                    </td>
                    <td>{{ post.platform }}</td>
                    <td class="sentiment-positive">{{ "%.1f"|format(post.sentiment_score) }}%</td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
        
        <!-- Issues Requiring Attention -->
        <h2>Issues Requiring Attention</h2>
        {% if data.top_negative %}
        <table>
            <thead>
                <tr>
                    <th>Title</th>
                    <th>Platform</th>
                    <th>Sentiment</th>
                </tr>
            </thead>
            <tbody>
                {% for post in data.top_negative[:3] %}
                <tr>
                    <td>
                        <a href="{{ post.url }}" class="post-link" target="_blank">
                            {{ post.title[:80] }}{% if post.title|length > 80 %}...{% endif %}
                        </a>
                    </td>
                    <td>{{ post.platform }}</td>
                    <td class="sentiment-negative">{{ "%.1f"|format(post.sentiment_score) }}%</td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
        {% else %}
        <p style="color: #28a745;">✅ No significant negative discussions detected.</p>
        {% endif %}
        
        <!-- Footer -->
        <div class="footer">
            <p>
                This report was automatically generated by the Microchip Sentiment Monitor.<br>
                <a href="http://localhost:8000" style="color: #0066cc;">View Full Dashboard</a> | 
                <a href="http://localhost:8000/competitor" style="color: #0066cc;">Competitor Analysis</a>
            </p>
            <p style="font-size: 0.8em; color: #999;">
                To unsubscribe or modify your digest preferences, please contact your administrator.
            </p>
        </div>
    </div>
</body>
</html>
        """)
        
        return template.render(data=data)
    
    def send_email(self, recipients: List[str], subject: str, html_content: str) -> bool:
        """
        Send email to recipients.
        
        Args:
            recipients: List of email addresses
            subject: Email subject
            html_content: HTML email content
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Get email configuration
            smtp_server = self.email_config.get('smtp_server', 'smtp.gmail.com')
            smtp_port = self.email_config.get('smtp_port', 587)
            sender_email = self.email_config.get('sender_email')
            sender_password = self.email_config.get('sender_password')
            
            if not sender_email or not sender_password:
                logger.error("Email credentials not configured")
                return False
            
            # Create message
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = sender_email
            msg['To'] = ', '.join(recipients)
            
            # Attach HTML content
            html_part = MIMEText(html_content, 'html')
            msg.attach(html_part)
            
            # Send email
            with smtplib.SMTP(smtp_server, smtp_port) as server:
                server.starttls()
                server.login(sender_email, sender_password)
                server.send_message(msg)
                
            logger.info(f"Email sent successfully to {len(recipients)} recipients")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send email: {e}")
            return False
    
    def generate_and_send_digest(
        self, 
        recipients: List[str], 
        period: str = 'daily'
    ) -> bool:
        """
        Generate and send the sentiment digest.
        
        Args:
            recipients: List of email addresses
            period: 'daily' or 'weekly'
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Determine period
            days = 1 if period == 'daily' else 7
            
            # Get sentiment data
            data = self.get_sentiment_summary(days=days)
            
            # Generate HTML email
            html_content = self.generate_html_email(data)
            
            # Create subject
            subject = f"Microchip Sentiment Report - {period.capitalize()} Digest"
            if data['overall']['avg_sentiment'] < 40:
                subject = "⚠️ " + subject + " - Attention Required"
            
            # Send email
            return self.send_email(recipients, subject, html_content)
            
        except Exception as e:
            logger.error(f"Failed to generate and send digest: {e}")
            return False