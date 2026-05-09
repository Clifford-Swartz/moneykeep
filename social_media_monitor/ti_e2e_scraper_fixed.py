#!/usr/bin/env python3
"""
TI E2E Community forum scraper - fixed version based on actual HTML structure.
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
import re

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class TIE2EScraper:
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
        """Scrape posts from TI E2E forum based on actual HTML structure."""
        posts_saved = 0

        try:
            logger.info(f"Navigating to: {url}")
            self.driver.get(url)

            # Wait longer for dynamic content to load
            logger.info("Waiting for page to load...")
            time.sleep(10)

            # Debug: Print page title to confirm we're on the right page
            logger.info(f"Page title: {self.driver.title}")

            # Based on the actual HTML, posts are in li.content-item elements
            # inside a ul.content-list
            try:
                # Wait for content list
                self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "ul.content-list")))
                logger.info("Content list found")
            except:
                logger.warning("Content list not found, looking for content items directly")

            # Find all post items - they have class "content-item"
            post_elements = self.driver.find_elements(By.CSS_SELECTOR, "li.content-item")

            if not post_elements:
                # Try alternate selector
                post_elements = self.driver.find_elements(By.CSS_SELECTOR, "div.content.forum.forum-thread")

            logger.info(f"Found {len(post_elements)} post elements")

            if not post_elements:
                logger.error("No posts found on the page")
                # Keep browser open for inspection if not headless
                if not hasattr(self, 'headless') or not self.headless:
                    logger.info("Keeping browser open for 30 seconds for inspection...")
                    time.sleep(30)
                return posts_saved

            for i, post_elem in enumerate(post_elements[:max_posts]):
                try:
                    logger.info(f"Processing post {i+1}/{min(len(post_elements), max_posts)}")

                    # Extract title - it's in h3.name a
                    title = None
                    post_url = None
                    try:
                        title_elem = post_elem.find_element(By.CSS_SELECTOR, "h3.name a")
                        title = title_elem.text.strip()
                        post_url = title_elem.get_attribute('href')
                        # Remove the query parameters from title if present
                        if "?" in title:
                            title = title.split("?")[0].strip()
                    except Exception as e:
                        logger.warning(f"Could not find title for post {i+1}: {str(e)}")
                        continue

                    if not title:
                        continue

                    # Extract author - it's in div.author span.username a
                    author = "Unknown"
                    try:
                        author_elem = post_elem.find_element(By.CSS_SELECTOR, "div.author span.username a")
                        author = author_elem.text.strip()
                    except:
                        # Alternative selector
                        try:
                            author_elem = post_elem.find_element(By.CSS_SELECTOR, "a.view-user-profile")
                            author = author_elem.text.strip()
                        except:
                            pass

                    # Extract date - it's in li.attribute-item.date time
                    post_date = datetime.utcnow()  # Default to now
                    try:
                        date_elem = post_elem.find_element(By.CSS_SELECTOR, "li.attribute-item.date time")
                        date_text = date_elem.get_attribute('datetime')
                        if date_text:
                            # Parse ISO format datetime
                            post_date = datetime.fromisoformat(date_text.replace('Z', '+00:00'))
                        else:
                            date_text = date_elem.text.strip()
                            post_date = self._parse_relative_date(date_text)
                    except:
                        pass

                    # Extract content preview - it's in div.content (first one, not the answer)
                    content = ""
                    try:
                        content_elem = post_elem.find_element(By.CSS_SELECTOR, "div.summary div.content")
                        content = content_elem.text.strip()[:500]  # Get first 500 chars
                    except:
                        pass

                    # Extract stats (replies/views might not be directly available)
                    replies = 0
                    views = 0

                    logger.info(f"  Title: {title[:80]}...")
                    logger.info(f"  Author: {author}")
                    logger.info(f"  Date: {post_date}")
                    logger.info(f"  Content preview: {content[:100]}...")

                    # Save to database
                    if self._save_post(title, author, post_url, post_date, content, replies, views):
                        posts_saved += 1

                except Exception as e:
                    logger.error(f"Error processing post {i+1}: {str(e)}")
                    continue

            logger.info(f"Successfully saved {posts_saved} posts")

        except Exception as e:
            logger.error(f"Error scraping forum: {str(e)}")

        return posts_saved

    def _parse_relative_date(self, date_text):
        """Parse relative date strings like 'over 1 year ago'."""
        try:
            now = datetime.utcnow()

            # Clean up the text
            date_text = date_text.lower().strip()

            if "year" in date_text:
                # Extract number of years
                match = re.search(r'(\d+)\s*year', date_text)
                if match:
                    years = int(match.group(1))
                else:
                    years = 1
                return now.replace(year=now.year - years)
            elif "month" in date_text:
                match = re.search(r'(\d+)\s*month', date_text)
                if match:
                    months = int(match.group(1))
                else:
                    months = 1
                # Rough approximation
                return now.replace(month=max(1, now.month - months))
            elif "day" in date_text:
                match = re.search(r'(\d+)\s*day', date_text)
                if match:
                    days = int(match.group(1))
                else:
                    days = 1
                from datetime import timedelta
                return now - timedelta(days=days)
            else:
                return now
        except:
            return datetime.utcnow()

    def _save_post(self, title, author, url, posted_at, content, replies, views):
        """Save post to database."""
        try:
            with get_session() as session:
                # Create unique ID from URL
                post_id = hashlib.md5(f"{url}".encode()).hexdigest()

                # Check if post exists
                existing = session.query(Post).filter_by(
                    platform_id=self.platform_id,
                    platform_post_id=post_id
                ).first()

                if existing:
                    # Update stats
                    existing.engagement_count = replies
                    existing.view_count = views
                    if content and not existing.content:
                        existing.content = content
                    session.commit()
                    logger.info(f"Updated existing post: {title[:50]}...")
                    return False
                else:
                    # Create new post
                    post = Post(
                        platform_id=self.platform_id,
                        platform_post_id=post_id,
                        title=title,
                        content=content,
                        author=author,
                        posted_at=posted_at,
                        url=url,
                        engagement_count=replies,
                        view_count=views,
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
    parser.add_argument('--url', type=str,
                      default="https://e2e.ti.com/support/microcontrollers/msp-low-power-microcontrollers-group/msp430/f/msp-low-power-microcontroller-forum",
                      help='Forum URL to scrape')
    args = parser.parse_args()

    scraper = TIE2EScraper(headless=args.headless)
    scraper.headless = args.headless  # Store for later reference

    try:
        posts_saved = scraper.scrape_forum(args.url, max_posts=args.posts)
        logger.info(f"\nScraping complete! Saved {posts_saved} new posts.")

    finally:
        scraper.close()

if __name__ == "__main__":
    main()