#!/usr/bin/env python3
"""
Run all forum scrapers and generate trending topics.
This script is designed to be run twice daily via Windows Task Scheduler.
"""

import subprocess
import sys
import logging
from datetime import datetime
import time

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('scraper_runs.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# List of scrapers to run
SCRAPERS = [
    {
        'name': 'Microchip Forum',
        'script': 'microchip_forum_scraper.py',
        'args': ['--pages', '1', '--headless']  # Collect comments for better insights
    },
    {
        'name': 'AVR Freaks',
        'script': 'avrfreaks_selenium_scraper.py',
        'args': ['--pages', '1', '--headless']  # Collect comments for better insights
    },
    {
        'name': 'EEVblog Forum',
        'script': 'eevblog_selenium_scraper.py',
        'args': ['--pages', '1', '--headless']  # Collect comments for better insights
    },
    {
        'name': 'All About Circuits',
        'script': 'allaboutcircuits_scraper.py',
        'args': ['--headless']  # Collect comments for better insights
    }
]

def run_scraper(scraper_info):
    """Run a single scraper."""
    logger.info(f"Starting {scraper_info['name']} scraper...")
    
    try:
        cmd = [sys.executable, scraper_info['script']] + scraper_info.get('args', [])
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=600  # 10 minutes timeout per scraper (with comments)
        )
        
        if result.returncode == 0:
            logger.info(f"{scraper_info['name']} completed successfully")
            return True
        else:
            # Loguru goes to stdout, not stderr — include both, and last lines only.
            tail_stdout = "\n".join((result.stdout or "").splitlines()[-20:])
            tail_stderr = "\n".join((result.stderr or "").splitlines()[-20:])
            logger.error(
                f"{scraper_info['name']} failed (exit={result.returncode})\n"
                f"--- last stdout ---\n{tail_stdout}\n"
                f"--- last stderr ---\n{tail_stderr}"
            )
            return False

    except subprocess.TimeoutExpired:
        logger.error(f"{scraper_info['name']} timed out after 5 minutes")
        return False
    except Exception as e:
        logger.error(f"{scraper_info['name']} failed with exception: {e}")
        return False

def run_sentiment_analysis():
    """Run sentiment analysis on new posts."""
    logger.info("Running sentiment analysis on new posts...")

    try:
        result = subprocess.run(
            [sys.executable, 'reanalyze_posts.py'],
            capture_output=True,
            text=True,
            timeout=600  # 10 minutes timeout
        )

        if result.returncode == 0:
            logger.info("Sentiment analysis completed")
            return True
        else:
            tail_stdout = "\n".join((result.stdout or "").splitlines()[-20:])
            tail_stderr = "\n".join((result.stderr or "").splitlines()[-20:])
            logger.error(
                f"Sentiment analysis failed (exit={result.returncode})\n"
                f"--- last stdout ---\n{tail_stdout}\n"
                f"--- last stderr ---\n{tail_stderr}"
            )
            return False
            
    except Exception as e:
        logger.error(f"Sentiment analysis failed: {e}")
        return False

def generate_trending_topics():
    """Generate trending topics from collected posts."""
    logger.info("Generating trending topics...")
    
    try:
        result = subprocess.run(
            [sys.executable, 'generate_trending_topics.py', '7'],  # Last 7 days
            capture_output=True,
            text=True,
            timeout=300
        )
        
        if result.returncode == 0:
            logger.info("Trending topics generated")
            return True
        else:
            tail_stdout = "\n".join((result.stdout or "").splitlines()[-20:])
            tail_stderr = "\n".join((result.stderr or "").splitlines()[-20:])
            logger.error(
                f"Trending topics generation failed (exit={result.returncode})\n"
                f"--- last stdout ---\n{tail_stdout}\n"
                f"--- last stderr ---\n{tail_stderr}"
            )
            return False
            
    except Exception as e:
        logger.error(f"Trending topics generation failed: {e}")
        return False

def main():
    """Main function to orchestrate all scrapers."""
    logger.info("=" * 60)
    logger.info(f"Starting scheduled scraper run at {datetime.now()}")
    logger.info("=" * 60)
    
    successful = 0
    failed = 0
    
    # Run each scraper
    for scraper in SCRAPERS:
        if run_scraper(scraper):
            successful += 1
        else:
            failed += 1
        
        # Small delay between scrapers to avoid overwhelming the system
        time.sleep(5)
    
    logger.info(f"\nScraper Results: {successful} successful, {failed} failed")
    
    # Run sentiment analysis on new posts
    if successful > 0:
        logger.info("\nProcessing collected posts...")
        run_sentiment_analysis()
        generate_trending_topics()
    
    logger.info("\n" + "=" * 60)
    logger.info(f"Scheduled run completed at {datetime.now()}")
    logger.info("=" * 60 + "\n")
    
    return 0 if failed == 0 else 1

if __name__ == "__main__":
    sys.exit(main())