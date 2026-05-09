#!/usr/bin/env python3
"""
Send Sentiment Email Digest
Can be run manually or scheduled via Task Scheduler/cron.

Usage:
    python send_digest.py --period daily
    python send_digest.py --period weekly
    python send_digest.py --test email@example.com
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from src.email.sentiment_digest import SentimentDigest
from src.utils.logger import get_logger
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

logger = get_logger(__name__)


def main():
    """Main entry point for digest sender."""
    parser = argparse.ArgumentParser(description='Send sentiment analysis email digest')
    parser.add_argument(
        '--period',
        choices=['daily', 'weekly'],
        default='daily',
        help='Digest period (daily or weekly)'
    )
    parser.add_argument(
        '--test',
        type=str,
        help='Test mode - send to specific email address'
    )
    parser.add_argument(
        '--preview',
        action='store_true',
        help='Preview HTML output without sending'
    )
    parser.add_argument(
        '--recipients',
        type=str,
        help='Override recipients (comma-separated emails)'
    )
    
    args = parser.parse_args()
    
    try:
        logger.info(f"Starting {args.period} digest generation...")
        
        # Initialize digest generator
        digest = SentimentDigest()
        
        # Get recipients
        if args.test:
            recipients = [args.test]
            logger.info(f"Test mode: sending to {args.test}")
        elif args.recipients:
            recipients = [r.strip() for r in args.recipients.split(',')]
            logger.info(f"Sending to specified recipients: {recipients}")
        else:
            # Get from environment variable
            recipients_env = os.getenv('EMAIL_DIGEST_RECIPIENTS', '')
            if not recipients_env:
                logger.error("No recipients configured. Set EMAIL_DIGEST_RECIPIENTS in .env file")
                return 1
            recipients = [r.strip() for r in recipients_env.split(',')]
            logger.info(f"Sending to configured recipients: {len(recipients)} addresses")
        
        # Get digest data
        days = 1 if args.period == 'daily' else 7
        data = digest.get_sentiment_summary(days=days)
        
        # Log summary
        logger.info(f"Digest summary:")
        logger.info(f"  - Period: Last {days} days")
        logger.info(f"  - Total posts: {data['overall']['total_posts']}")
        logger.info(f"  - Average sentiment: {data['overall']['avg_sentiment']:.1f}%")
        logger.info(f"  - Platforms covered: {len(data['by_platform'])}")
        
        # Check for critical issues
        if data['overall']['avg_sentiment'] < 40:
            logger.warning("WARNING: Low overall sentiment detected!")
        
        negative_competitors = []
        for competitor, stats in data['competitor_sentiment'].items():
            if stats['mention_count'] > 5 and stats['avg_sentiment'] < 40:
                negative_competitors.append(competitor)
        
        if negative_competitors:
            logger.info(f"OPPORTUNITY: Negative sentiment for competitors: {', '.join(negative_competitors)}")
        
        # Generate HTML
        html_content = digest.generate_html_email(data)
        
        if args.preview:
            # Save preview to file
            preview_file = f"email_preview_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
            with open(preview_file, 'w', encoding='utf-8') as f:
                f.write(html_content)
            logger.info(f"Preview saved to {preview_file}")
            print(f"\nPreview saved to: {preview_file}")
            print("Open this file in a browser to see the email content.")
            return 0
        
        # Send email
        subject = f"Microchip Sentiment Report - {args.period.capitalize()} Digest"
        if data['overall']['avg_sentiment'] < 40:
            subject = "⚠️ " + subject + " - Attention Required"
        
        success = digest.send_email(recipients, subject, html_content)
        
        if success:
            logger.info(f"✅ Digest sent successfully to {len(recipients)} recipients")
            print(f"\n✅ Success! {args.period.capitalize()} digest sent to {len(recipients)} recipients.")
            
            # Log some highlights
            print("\nHighlights:")
            print(f"  • Overall sentiment: {data['overall']['avg_sentiment']:.1f}%")
            print(f"  • Posts analyzed: {data['overall']['total_posts']}")
            
            if negative_competitors:
                print(f"  • Competitor opportunities: {', '.join(negative_competitors)}")
            
            return 0
        else:
            logger.error("Failed to send digest email")
            print("\n❌ Error: Failed to send email. Check logs for details.")
            print("\nTroubleshooting:")
            print("  1. Check EMAIL_SENDER_ADDRESS and EMAIL_SENDER_PASSWORD in .env")
            print("  2. For Gmail, use an App Password (not your regular password)")
            print("  3. Ensure SMTP settings are correct")
            return 1
            
    except Exception as e:
        logger.error(f"Error generating digest: {e}")
        print(f"\n❌ Error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())