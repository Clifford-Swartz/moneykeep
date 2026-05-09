#!/usr/bin/env python3
"""
Simple TI E2E Community forum scraper based on actual HTML structure.
"""

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service
import time
import logging
from datetime import datetime
import argparse
import sys
from pathlib import Path
from src.database.models import Post, Platform
from src.database.database import get_session
import hashlib

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class TIForumScraper:
    def __init__(self, headless=False):
        """Initialize the TI E2E forum scraper."""

        # Setup Chrome options
        options = Options()
        if headless:
            options.add_argument('--headless')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-gpu')
        options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')

        # Windows specific path handling
        if sys.platform == 'win32':
            driver_path = ChromeDriverManager().install()
            if '/' in driver_path:
                driver_dir = driver_path.replace('/', '\\')
                driver_path = str(Path(driver_dir).parent / 'chromedriver.exe')
            service = Service(driver_path)
        else:
            service = Service(ChromeDriverManager().install())

        self.driver = webdriver.Chrome(service=service, options=options)
        self.wait = WebDriverWait(self.driver, 15)

        # Database session
        with get_session() as session:
            # Get or create platform
            platform = session.query(Platform).filter_by(name="TI E2E Community").first()
            if not platform:
                platform = Platform(
                    name="TI E2E Community"
                )
                session.add(platform)
                session.commit()
            self.platform_id = platform.id

    def scrape_forum(self, url, max_posts=25):
        """Scrape posts from TI E2E forum."""
        posts_saved = 0

        try:
            logger.info(f"Navigating to: {url}")
            self.driver.get(url)
            time.sleep(10)  # Wait longer for page to load

            # Debug: Print page title to confirm we're on the right page
            logger.info(f"Page title: {self.driver.title}")

            # Try multiple selectors to find content
            selectors_to_try = [
                ("table.lia-list-wide", "Table with class 'lia-list-wide'"),
                ("tr.lia-list-row", "Table rows with class 'lia-list-row'"),
                ("div.lia-message-list", "Message list div"),
                ("article.lia-message", "Article messages"),
                ("div[id*='message-list']", "Div with message-list in ID"),
                ("a.page-link.lia-link-navigation", "Page link navigation elements"),
                ("a.lia-user-name-link", "User name links"),
                ("div.lia-component-messages-column", "Messages column div"),
                ("div.MessageList", "MessageList div")
            ]

            for selector, description in selectors_to_try:
                elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                if elements:
                    logger.info(f"Found {len(elements)} elements for: {description}")

            # Wait for the table to be present
            try:
                self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "table.lia-list-wide")))
                logger.info("Forum table found")
            except:
                logger.warning("Table not found, looking for post rows directly")

            # Find all post rows
            post_rows = self.driver.find_elements(By.CSS_SELECTOR, "tr.lia-list-row")
            logger.info(f"Found {len(post_rows)} post rows")

            if not post_rows:
                logger.error("No posts found on the page")
                logger.info("Keeping browser open for 30 seconds for inspection...")
                time.sleep(30)  # Keep browser open for inspection
                return posts_saved

            for i, row in enumerate(post_rows[:max_posts]):
                try:
                    logger.info(f"Processing post {i+1}/{min(len(post_rows), max_posts)}")

                    # Extract title and URL
                    title = None
                    post_url = None
                    try:
                        title_elem = row.find_element(By.CSS_SELECTOR, "a.page-link.lia-link-navigation")
                        title = title_elem.text.strip()
                        post_url = title_elem.get_attribute('href')
                    except:
                        try:
                            title_elem = row.find_element(By.CSS_SELECTOR, "a.page-link")
                            title = title_elem.text.strip()
                            post_url = title_elem.get_attribute('href')
                        except:
                            logger.warning(f"Could not find title for post {i+1}")
                            continue

                    if not title:
                        continue

                    # Extract author
                    author = "Unknown"
                    try:
                        author_elem = row.find_element(By.CSS_SELECTOR, "a.lia-user-name-link")
                        author = author_elem.text.strip()
                    except:
                        pass

                    # Extract date
                    post_date = datetime.utcnow()  # Default to now
                    try:
                        date_elem = row.find_element(By.CSS_SELECTOR, "span.local-date")
                        date_text = date_elem.text.strip()
                        # Parse date (format: "‎12-27-2024 08:31 AM")
                        post_date = self._parse_date(date_text)
                    except:
                        pass

                    # Extract stats from info area
                    replies = 0
                    views = 0
                    try:
                        info_elem = row.find_element(By.CSS_SELECTOR, ".lia-info-area")
                        info_text = info_elem.text

                        # Look for replies
                        import re
                        replies_match = re.search(r'(\d+)\s*repl', info_text, re.I)
                        if replies_match:
                            replies = int(replies_match.group(1))

                        # Look for views
                        views_match = re.search(r'(\d+)\s*views?', info_text, re.I)
                        if views_match:
                            views = int(views_match.group(1))
                    except:
                        pass

                    logger.info(f"  Title: {title}")
                    logger.info(f"  Author: {author}")
                    logger.info(f"  Date: {post_date}")
                    logger.info(f"  Replies: {replies}, Views: {views}")

                    # Save to database
                    if self._save_post(title, author, post_url, post_date, replies, views):
                        posts_saved += 1

                except Exception as e:
                    logger.error(f"Error processing post {i+1}: {str(e)}")
                    continue

            logger.info(f"Successfully saved {posts_saved} posts")

        except Exception as e:
            logger.error(f"Error scraping forum: {str(e)}")

        return posts_saved

    def _parse_date(self, date_text):
        """Parse date from TI E2E format."""
        try:
            # Remove non-breaking spaces and other special characters
            date_text = date_text.strip().replace('\u200e', '').replace('\u200f', '')

            # Try common formats
            formats = [
                "%m-%d-%Y %I:%M %p",  # "12-27-2024 08:31 AM"
                "%m-%d-%Y",            # "12-27-2024"
                "%Y-%m-%d",            # "2024-12-27"
            ]

            for fmt in formats:
                try:
                    return datetime.strptime(date_text, fmt)
                except:
                    continue

            # If all fails, return current time
            return datetime.utcnow()

        except:
            return datetime.utcnow()

    def _save_post(self, title, author, url, posted_at, replies, views):
        """Save post to database."""
        try:
            with get_session() as session:
                # Create unique ID
                post_id = hashlib.md5(f"{url}".encode()).hexdigest()

                # Check if post exists
                existing = session.query(Post).filter_by(
                    platform_id=self.platform_id,
                    external_id=post_id
                ).first()

                if existing:
                    # Update stats
                    existing.engagement_count = replies
                    existing.views = views
                    session.commit()
                    logger.info(f"Updated existing post: {title[:50]}...")
                    return False
                else:
                    # Create new post
                    post = Post(
                        platform_id=self.platform_id,
                        external_id=post_id,
                        title=title,
                        content="",  # Content would need to be fetched from detail page
                        author=author,
                        posted_at=posted_at,
                        url=url,
                        engagement_count=replies,
                        views=views,
                        dashboard_category='competitor'  # TI is a competitor
                    )
                    session.add(post)
                    session.commit()
                    logger.info(f"Saved new post: {title[:50]}...")
                    return True
        except Exception as e:
            logger.error(f"Error saving post: {str(e)}")
            return False

    def close(self):
        """Close the browser."""
        if self.driver:
            self.driver.quit()

def main():
    parser = argparse.ArgumentParser(description='Scrape TI E2E Community forum')
    parser.add_argument('--posts', type=int, default=25, help='Number of posts to scrape')
    parser.add_argument('--headless', action='store_true', help='Run in headless mode')
    args = parser.parse_args()

    scraper = TIForumScraper(headless=args.headless)

    try:
        # MSP430 forum URL
        url = "https://e2e.ti.com/support/microcontrollers/msp-low-power-microcontrollers-group/msp430/f/msp-low-power-microcontroller-forum"

        posts_saved = scraper.scrape_forum(url, max_posts=args.posts)

        logger.info(f"\nScraping complete! Saved {posts_saved} new posts.")

    finally:
        scraper.close()

if __name__ == "__main__":
    main()