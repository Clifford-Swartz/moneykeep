#!/usr/bin/env python3
"""Run the YouTube scraper to fetch and store videos."""

import sys
from pathlib import Path

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent))

from src.scrapers.youtube_scraper import YouTubeScraper
from src.utils.logger import get_logger

logger = get_logger(__name__)

def main():
    """Main function to run YouTube scraper."""
    print("\n" + "="*60)
    print("YouTube Electronics Channel Monitor")
    print("="*60)
    
    try:
        # Initialize scraper
        print("\nInitializing YouTube scraper...")
        scraper = YouTubeScraper()
        
        print("\nMonitoring these channels:")
        for handle, channel_id in scraper.channel_ids.items():
            if channel_id:
                print(f"  - {handle}")
        
        # Scrape channels
        print("\nStarting to scrape channels (this may take a minute)...")
        print("Fetching 5 recent videos per channel...\n")
        
        total_videos = scraper.scrape_channels(max_videos_per_channel=5)
        
        print(f"\n" + "="*60)
        print(f"Scraping Complete!")
        print(f"Total videos saved to database: {total_videos}")
        print(f"="*60)
        
        # Show sample of what was found
        if total_videos > 0:
            print("\nYou can now:")
            print("1. Run 'python web_app.py' to view videos in the web interface")
            print("2. Check the 'data/social_media_monitor.db' database")
            print("3. Run analysis on the collected videos")
        
    except Exception as e:
        print(f"\n[ERROR] {e}")
        import traceback
        traceback.print_exc()
        return False
    
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)