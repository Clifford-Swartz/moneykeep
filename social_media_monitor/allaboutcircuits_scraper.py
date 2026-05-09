#!/usr/bin/env python3
"""
All About Circuits forum scraper using Selenium.
Scrapes posts from www.allaboutcircuits.com/forums/
"""

import sys
import os
import time
import re
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from urllib.parse import urljoin, urlparse

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service

# Add src to path for database access
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Platform, Author, Post, Comment as CommentModel
from src.utils.logger import get_logger

logger = get_logger(__name__)

class AllAboutCircuitsScraper:
    """Selenium-based scraper for All About Circuits forum."""

    BASE_URL = "https://www.allaboutcircuits.com"
    FORUM_URL = "https://www.allaboutcircuits.com/forums/"

    # Forum sections to scrape - focusing on microcontroller relevant sections
    FORUM_SECTIONS = [
        "microcontrollers.9/",
        "embedded-systems-and-microcontrollers.11/",
        "general-electronics-chat.5/",
        "homework-help.4/",
        "projects.10/"
    ]

    def __init__(self, headless: bool = True):
        """
        Initialize Selenium scraper.

        Args:
            headless: Run Chrome in headless mode if True
        """
        self.headless = headless
        self.driver = None
        self.wait = None

    def _setup_driver(self):
        """Setup Chrome driver with appropriate options."""
        options = Options()
        if self.headless:
            options.add_argument("--headless")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

        # Disable images for faster loading
        prefs = {"profile.managed_default_content_settings.images": 2}
        options.add_experimental_option("prefs", prefs)

        # Initialize driver with automatic driver management
        driver_path = ChromeDriverManager().install()
        # Fix path issue on Windows
        if '/' in driver_path and sys.platform == 'win32':
            # On Windows, ChromeDriverManager sometimes returns a path with forward slashes
            # which causes issues. Also ensure we get the .exe file
            driver_dir = driver_path.replace('/', '\\')
            driver_path = os.path.join(os.path.dirname(driver_dir), 'chromedriver.exe')

        logger.info(f"Using ChromeDriver at: {driver_path}")
        service = Service(driver_path)
        self.driver = webdriver.Chrome(service=service, options=options)
        self.wait = WebDriverWait(self.driver, 15)
        logger.info("Chrome WebDriver initialized for All About Circuits")

    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Parse various date formats from All About Circuits."""
        if not date_str:
            return None

        try:
            # Clean up date string
            date_str = date_str.strip()

            # Handle relative dates
            if "minute" in date_str.lower():
                minutes = int(re.search(r'(\d+)', date_str).group(1))
                return datetime.now() - timedelta(minutes=minutes)
            elif "hour" in date_str.lower():
                hours = int(re.search(r'(\d+)', date_str).group(1))
                return datetime.now() - timedelta(hours=hours)
            elif "yesterday" in date_str.lower():
                return datetime.now() - timedelta(days=1)
            elif "today" in date_str.lower():
                return datetime.now()
            elif any(month in date_str for month in ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]):
                # Try various date formats
                for fmt in ["%b %d, %Y", "%B %d, %Y", "%b %d, %Y at %I:%M %p"]:
                    try:
                        return datetime.strptime(date_str, fmt)
                    except ValueError:
                        continue

        except Exception as e:
            logger.warning(f"Could not parse date '{date_str}': {e}")

        return None

    def scrape_forum_section(self, section_url: str, max_posts: int = 25) -> List[Dict]:
        """Scrape posts from a specific forum section."""
        posts = []

        try:
            full_url = urljoin(self.FORUM_URL, section_url)
            logger.info(f"Scraping section: {full_url}")
            self.driver.get(full_url)

            # Wait for thread list to load
            try:
                self.wait.until(EC.presence_of_element_located((By.CLASS_NAME, "structItem")))
            except TimeoutException:
                logger.warning(f"Timeout waiting for threads in {section_url}")
                return posts

            # Get all thread items
            thread_elements = self.driver.find_elements(By.CLASS_NAME, "structItem")[:max_posts]
            logger.info(f"Found {len(thread_elements)} threads")

            for thread_elem in thread_elements:
                try:
                    # Get thread title and URL
                    title_elem = thread_elem.find_element(By.CSS_SELECTOR, ".structItem-title a")
                    title = title_elem.text.strip()
                    thread_url = title_elem.get_attribute("href")

                    # Get author
                    try:
                        author_elem = thread_elem.find_element(By.CSS_SELECTOR, ".structItem-minor .username")
                        author = author_elem.text.strip()
                    except NoSuchElementException:
                        author = "Unknown"

                    # Get date
                    try:
                        date_elem = thread_elem.find_element(By.CSS_SELECTOR, ".structItem-startDate time")
                        date_str = date_elem.get_attribute("title") or date_elem.text
                        posted_at = self._parse_date(date_str)
                    except NoSuchElementException:
                        posted_at = None

                    # Get post preview if available
                    preview = ""
                    try:
                        preview_elem = thread_elem.find_element(By.CLASS_NAME, "structItem-minor--description")
                        preview = preview_elem.text.strip()
                    except NoSuchElementException:
                        pass

                    # Get stats
                    replies = 0
                    views = 0
                    try:
                        meta_elem = thread_elem.find_element(By.CLASS_NAME, "structItem-cell--meta")
                        stats_text = meta_elem.text

                        # Parse replies and views
                        if "Replies:" in stats_text:
                            replies_match = re.search(r'Replies:\s*(\d+)', stats_text)
                            if replies_match:
                                replies = int(replies_match.group(1))
                        if "Views:" in stats_text:
                            views_match = re.search(r'Views:\s*(\d+)', stats_text)
                            if views_match:
                                views = int(views_match.group(1))
                    except NoSuchElementException:
                        pass

                    post_data = {
                        'title': title,
                        'url': thread_url,
                        'author': author,
                        'posted_at': posted_at,
                        'content': preview,
                        'replies': replies,
                        'views': views,
                        'section': section_url.replace("/", "")
                    }

                    posts.append(post_data)
                    logger.info(f"Scraped thread: {title[:50]}...")

                except Exception as e:
                    logger.error(f"Error scraping thread: {e}")
                    continue

        except Exception as e:
            logger.error(f"Error scraping section {section_url}: {e}")

        return posts

    def fetch_post_content(self, post_url: str) -> Optional[str]:
        """Fetch the full content of a post."""
        try:
            self.driver.get(post_url)

            # Wait for post content to load
            try:
                self.wait.until(EC.presence_of_element_located((By.CLASS_NAME, "message-body")))
            except TimeoutException:
                logger.warning(f"Timeout waiting for post content at {post_url}")
                return None

            # Get the first post content
            try:
                content_elem = self.driver.find_element(By.CSS_SELECTOR, ".message-body .bbWrapper")
                content = content_elem.text.strip()
                return content
            except NoSuchElementException:
                logger.warning(f"Could not find post content at {post_url}")
                return None

        except Exception as e:
            logger.error(f"Error fetching post content from {post_url}: {e}")
            return None

    def fetch_post_comments(self, post_url: str, max_comments: int = 20) -> List[Dict]:
        """Fetch comments for a specific post."""
        comments = []

        try:
            # Navigate to post if not already there
            if self.driver.current_url != post_url:
                self.driver.get(post_url)
                time.sleep(2)

            # Get all message articles (skip first one as it's the original post)
            message_elements = self.driver.find_elements(By.CSS_SELECTOR, "article.message")[1:max_comments+1]

            for msg_elem in message_elements:
                try:
                    # Get author
                    try:
                        author_elem = msg_elem.find_element(By.CSS_SELECTOR, ".message-name .username")
                        author = author_elem.text.strip()
                    except NoSuchElementException:
                        author = "Unknown"

                    # Get content
                    try:
                        content_elem = msg_elem.find_element(By.CSS_SELECTOR, ".message-body .bbWrapper")
                        content = content_elem.text.strip()
                    except NoSuchElementException:
                        content = ""

                    # Get date
                    try:
                        date_elem = msg_elem.find_element(By.CSS_SELECTOR, ".message-date time")
                        date_str = date_elem.get_attribute("title") or date_elem.text
                        posted_at = self._parse_date(date_str)
                    except NoSuchElementException:
                        posted_at = None

                    comment_data = {
                        'author': author,
                        'content': content,
                        'posted_at': posted_at
                    }

                    comments.append(comment_data)

                except Exception as e:
                    logger.error(f"Error extracting comment: {e}")
                    continue

        except Exception as e:
            logger.error(f"Error fetching comments from {post_url}: {e}")

        return comments

    def save_to_database(self, posts: List[Dict]):
        """Save scraped posts to database."""
        with get_session() as session:
            # Get or create platform
            platform = session.query(Platform).filter_by(name="All About Circuits").first()
            if not platform:
                platform = Platform(
                    name="All About Circuits",
                    base_url="https://www.allaboutcircuits.com",
                    platform_type="forum"
                )
                session.add(platform)
                session.commit()

            saved_count = 0
            for post_data in posts:
                try:
                    # Check if post already exists
                    existing_post = session.query(Post).filter_by(
                        platform_id=platform.id,
                        url=post_data['url']
                    ).first()

                    if existing_post:
                        logger.info(f"Post already exists: {post_data['title'][:50]}...")
                        continue

                    # Get or create author
                    author = None
                    if post_data.get('author') and post_data['author'] != "Unknown":
                        author = session.query(Author).filter_by(
                            username=post_data['author'],
                            platform_id=platform.id
                        ).first()

                        if not author:
                            author = Author(
                                username=post_data['author'],
                                platform_id=platform.id
                            )
                            session.add(author)

                    # Create post
                    new_post = Post(
                        platform_id=platform.id,
                        author_id=author.id if author else None,
                        title=post_data['title'],
                        content=post_data.get('content', ''),
                        url=post_data['url'],
                        posted_at=post_data.get('posted_at'),
                        views=post_data.get('views', 0),
                        dashboard_category='competitor',  # All About Circuits is competitor
                        scraped_at=datetime.now()
                    )

                    session.add(new_post)
                    session.commit()
                    saved_count += 1
                    logger.info(f"Saved post: {post_data['title'][:50]}...")

                    # Fetch and save comments
                    if post_data.get('replies', 0) > 0:
                        comments = self.fetch_post_comments(post_data['url'])
                        for comment_data in comments:
                            # Get or create comment author
                            comment_author = None
                            if comment_data.get('author') and comment_data['author'] != "Unknown":
                                comment_author = session.query(Author).filter_by(
                                    username=comment_data['author'],
                                    platform_id=platform.id
                                ).first()

                                if not comment_author:
                                    comment_author = Author(
                                        username=comment_data['author'],
                                        platform_id=platform.id
                                    )
                                    session.add(comment_author)

                            # Create comment
                            new_comment = CommentModel(
                                post_id=new_post.id,
                                author_id=comment_author.id if comment_author else None,
                                content=comment_data['content'],
                                posted_at=comment_data.get('posted_at'),
                                scraped_at=datetime.now()
                            )
                            session.add(new_comment)

                        session.commit()
                        logger.info(f"Saved {len(comments)} comments for post")

                except Exception as e:
                    logger.error(f"Error saving post to database: {e}")
                    session.rollback()
                    continue

            logger.info(f"Saved {saved_count} new posts to database")

    def run_scraper(self, max_posts_per_section: int = 10):
        """Run the scraper for all forum sections."""
        try:
            self._setup_driver()
            all_posts = []

            for section in self.FORUM_SECTIONS:
                logger.info(f"Scraping section: {section}")
                posts = self.scrape_forum_section(section, max_posts_per_section)

                # Fetch full content for each post
                for post in posts:
                    if not post.get('content'):
                        content = self.fetch_post_content(post['url'])
                        if content:
                            post['content'] = content
                    time.sleep(1)  # Be polite

                all_posts.extend(posts)
                time.sleep(2)  # Delay between sections

            logger.info(f"Total posts scraped: {len(all_posts)}")

            # Save to database
            if all_posts:
                self.save_to_database(all_posts)

            return all_posts

        except Exception as e:
            logger.error(f"Error running scraper: {e}")
            raise
        finally:
            self.cleanup()

    def cleanup(self):
        """Clean up resources."""
        if self.driver:
            try:
                self.driver.quit()
                logger.info("Driver closed")
            except Exception as e:
                logger.error(f"Error closing driver: {e}")

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="All About Circuits Forum Scraper")
    parser.add_argument("--posts", type=int, default=10, help="Max posts per section")
    parser.add_argument("--headless", action="store_true", help="Run in headless mode")

    args = parser.parse_args()

    scraper = AllAboutCircuitsScraper(headless=args.headless)

    try:
        posts = scraper.run_scraper(max_posts_per_section=args.posts)
        print(f"\n[SUCCESS] Scraping completed. Total posts: {len(posts)}")
    except Exception as e:
        print(f"\n[ERROR] Scraping failed: {e}")
        sys.exit(1)