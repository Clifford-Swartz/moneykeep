#!/usr/bin/env python3
"""
Enhanced Microchip Forum scraper with auto-mode.
Continues scraping until finding mostly duplicate posts and updates comments on existing posts.
"""

import sys
import time
import re
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from urllib.parse import urljoin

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
from src.database.models import Platform, Author, Post, Comment as CommentModel, ScrapingLog
from src.utils.logger import get_logger

logger = get_logger(__name__)

class MicrochipForumScraperAuto:
    """Enhanced Selenium-based scraper for Microchip Forum with auto-mode."""

    MAIN_URL = "https://forum.microchip.com/s/"
    FORUM_SECTIONS = [
        "?selectedlist=section1",  # Main technical discussions
    ]

    def __init__(self, headless: bool = True):
        """Initialize Selenium scraper."""
        self.driver = None
        self.headless = headless
        self.platform_id = None
        self._setup_driver()
        self._initialize_database()

    def _setup_driver(self):
        """Set up Chrome WebDriver with stealth settings."""
        options = Options()

        if self.headless:
            options.add_argument('--headless')

        # Stealth mode settings
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)
        options.add_argument('--disable-gpu')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--window-size=1920,1080')
        options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')

        try:
            driver_path = ChromeDriverManager().install()

            # Fix path for Windows
            if '/' in driver_path and sys.platform == 'win32':
                driver_path = driver_path.replace('/', '\\')
                if 'chromedriver-win32' in driver_path:
                    driver_path = driver_path.replace('\\THIRD_PARTY_NOTICES.chromedriver', '\\chromedriver.exe')

            logger.info(f"Using ChromeDriver at: {driver_path}")
            service = Service(driver_path)
            self.driver = webdriver.Chrome(service=service, options=options)

            # Execute stealth scripts
            self.driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
                'source': '''
                    Object.defineProperty(navigator, 'webdriver', {
                        get: () => undefined
                    })
                '''
            })

            logger.info("Chrome WebDriver initialized successfully for Microchip Forum Auto")

        except Exception as e:
            logger.error(f"Failed to initialize WebDriver: {e}")
            raise

    def _initialize_database(self):
        """Initialize database platform."""
        with get_session() as session:
            platform = session.query(Platform).filter_by(name='Microchip Forum').first()
            if not platform:
                platform = Platform(
                    name='Microchip Forum',
                    base_url=self.MAIN_URL,
                    type='forum'
                )
                session.add(platform)
                session.commit()
            self.platform_id = platform.id
            logger.info(f"Platform initialized: Microchip Forum (ID: {self.platform_id})")

    def navigate_to_page(self, url: str) -> bool:
        """Navigate to URL with retry logic."""
        max_retries = 3

        for attempt in range(max_retries):
            try:
                logger.info(f"Navigating to: {url}")
                self.driver.get(url)

                # Wait for page to load
                WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body"))
                )
                time.sleep(3)
                return True

            except TimeoutException:
                logger.warning(f"Timeout on attempt {attempt + 1}")
                if attempt < max_retries - 1:
                    time.sleep(5)
            except Exception as e:
                logger.error(f"Navigation error: {e}")
                return False

        return False

    def scrape_forum_section(self, section_filter: str = "", max_pages: int = 0, auto_mode: bool = False) -> List[Dict]:
        """
        Scrape a forum section with auto-mode support.

        Args:
            section_filter: Query string filter
            max_pages: Maximum pages to scrape (0 for unlimited)
            auto_mode: Continue until finding mostly duplicates

        Returns:
            List of topic dictionaries
        """
        topics = []
        duplicate_threshold = 0.75  # Stop if 75% of posts on a page are duplicates
        consecutive_duplicate_pages = 0
        page = 1

        while max_pages == 0 or page <= max_pages:
            offset = (page - 1) * 25
            url = f"{self.MAIN_URL}{section_filter}&page={page}&offset={offset}"

            if not self.navigate_to_page(url):
                logger.warning(f"Failed to load page {page}")
                if page == 1:
                    break
                else:
                    # Try one more page
                    page += 1
                    continue

            time.sleep(5)

            # Find post elements
            post_elements = []
            try:
                title_elements = self.driver.find_elements(By.XPATH, "//div[contains(@class, 'post-title')]")
                if title_elements:
                    logger.info(f"Found {len(title_elements)} posts on page {page}")
                    post_elements = title_elements
                else:
                    logger.warning(f"No posts found on page {page}")
                    break
            except Exception as e:
                logger.error(f"Error finding posts: {e}")
                break

            # Track duplicates on this page
            page_topics = []
            duplicates_on_page = 0

            # Extract data from each post
            for element in post_elements:
                topic = self._extract_topic_data(element)
                if topic:
                    page_topics.append(topic)
                    topics.append(topic)

                    # Check if this is a duplicate when in auto mode
                    if auto_mode:
                        with get_session() as session:
                            existing = session.query(Post).filter_by(
                                platform_id=self.platform_id,
                                url=topic['url']
                            ).first()
                            if existing:
                                duplicates_on_page += 1
                                # Check if post was updated recently
                                hours_since_update = (datetime.utcnow() - existing.updated_at).total_seconds() / 3600
                                if hours_since_update < 24:
                                    logger.info(f"Found recent post (updated {hours_since_update:.1f}h ago): {topic.get('title', '')[:50]}...")
                                else:
                                    logger.info(f"Found old post (needs update): {topic.get('title', '')[:50]}...")
                            else:
                                logger.info(f"Found NEW topic: {topic.get('title', '')[:50]}...")
                    else:
                        logger.info(f"Found topic: {topic.get('title', '')[:60]}...")

            # Check if we should stop due to duplicates (auto mode)
            if auto_mode and page_topics:
                duplicate_ratio = duplicates_on_page / len(page_topics)
                logger.info(f"Page {page} summary: {duplicates_on_page}/{len(page_topics)} duplicates ({duplicate_ratio:.1%})")

                if duplicate_ratio >= duplicate_threshold:
                    consecutive_duplicate_pages += 1
                    if consecutive_duplicate_pages >= 2:
                        logger.info(f"Auto-stop: Found {consecutive_duplicate_pages} consecutive pages with {duplicate_threshold:.0%}+ duplicates")
                        break
                else:
                    consecutive_duplicate_pages = 0

            # Rate limiting
            time.sleep(2)
            page += 1

        return topics

    def _extract_topic_data(self, element) -> Optional[Dict]:
        """Extract topic data from a post element."""
        try:
            topic_data = {}

            # Get the parent article element for more context
            parent = element.find_element(By.XPATH, "./ancestor::article")

            # Find the link
            try:
                link = parent.find_element(By.XPATH, ".//a[@data-type='feedItemTitle']")
                topic_data['url'] = link.get_attribute('href')
                topic_data['title'] = link.text.strip()
            except:
                return None

            if not topic_data.get('url'):
                return None

            # Extract author
            try:
                author_elem = parent.find_element(By.XPATH, ".//a[@data-type='feedItemAuthor']")
                topic_data['author'] = author_elem.text.strip()
            except:
                topic_data['author'] = 'Unknown'

            # Extract statistics
            try:
                stats_div = parent.find_element(By.XPATH, ".//div[@class='post-stats']")

                # Views
                try:
                    views = stats_div.find_element(By.XPATH, ".//span[@data-type='viewCount']").text.strip()
                    topic_data['views'] = int(re.sub(r'[^\d]', '', views))
                except:
                    topic_data['views'] = 0

                # Replies
                try:
                    replies = stats_div.find_element(By.XPATH, ".//span[@data-type='replyCount']").text.strip()
                    topic_data['replies'] = int(re.sub(r'[^\d]', '', replies))
                except:
                    topic_data['replies'] = 0
            except:
                topic_data['views'] = 0
                topic_data['replies'] = 0

            # Extract date
            try:
                date_elem = parent.find_element(By.XPATH, ".//lightning-formatted-date-time")
                date_str = date_elem.get_attribute('value')
                if date_str:
                    topic_data['posted_at'] = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                else:
                    topic_data['posted_at'] = datetime.utcnow()
            except:
                topic_data['posted_at'] = datetime.utcnow()

            # Check for solution indicator
            topic_data['has_solution'] = False
            try:
                # Look for common solution indicators
                solution_indicators = [
                    ".//span[contains(@class, 'solved')]",
                    ".//span[contains(@class, 'solution')]",
                    ".//span[contains(text(), 'Solved')]",
                    ".//span[contains(text(), 'Solution')]",
                    ".//span[contains(@class, 'answered')]",
                    ".//div[contains(@class, 'best-answer')]"
                ]

                for indicator in solution_indicators:
                    try:
                        parent.find_element(By.XPATH, indicator)
                        topic_data['has_solution'] = True
                        logger.debug(f"Found solution indicator for: {topic_data.get('title', '')[:50]}")
                        break
                    except:
                        continue
            except Exception as e:
                logger.debug(f"Error checking for solution: {e}")

            return topic_data

        except Exception as e:
            logger.error(f"Error extracting topic data: {e}")
            return None

    def save_topic_to_database(self, topic_data: Dict) -> Optional[int]:
        """Save topic to database, returning ID whether new or existing."""
        with get_session() as session:
            try:
                # Check if already exists
                existing = session.query(Post).filter_by(
                    platform_id=self.platform_id,
                    url=topic_data['url']
                ).first()

                if existing:
                    # Update stats for existing post
                    existing.view_count = topic_data.get('views', 0)
                    existing.comment_count = topic_data.get('replies', 0)
                    existing.has_solution = topic_data.get('has_solution', False)
                    existing.updated_at = datetime.utcnow()
                    session.commit()

                    # Log that we're updating an existing post
                    hours_since = (datetime.utcnow() - existing.scraped_at).total_seconds() / 3600
                    logger.info(f"Updating post (first seen {hours_since:.1f}h ago): {topic_data['title'][:50]}...")
                    return existing.id

                # Create new post
                author = session.query(Author).filter_by(
                    platform_id=self.platform_id,
                    username=topic_data.get('author', 'Unknown')
                ).first()

                if not author:
                    author = Author(
                        username=topic_data.get('author', 'Unknown'),
                        platform_id=self.platform_id
                    )
                    session.add(author)
                    session.flush()

                post = Post(
                    platform_id=self.platform_id,
                    author_id=author.id,
                    platform_post_id=topic_data['url'].split('/')[-1],
                    title=topic_data['title'],
                    url=topic_data['url'],
                    view_count=topic_data.get('views', 0),
                    comment_count=topic_data.get('replies', 0),
                    posted_at=topic_data.get('posted_at', datetime.utcnow()),
                    scraped_at=datetime.utcnow(),
                    dashboard_category='microchip',
                    has_solution=topic_data.get('has_solution', False)
                )

                session.add(post)
                session.commit()

                logger.info(f"Saved NEW topic: {topic_data['title'][:60]}...")
                return post.id

            except Exception as e:
                logger.error(f"Error saving topic: {e}")
                session.rollback()
                return None

    def fetch_post_comments(self, post_url: str, post_id: int) -> int:
        """Fetch comments and check for solutions in individual post pages."""
        try:
            logger.info(f"Fetching content and comments for: {post_url}")

            if not self.navigate_to_page(post_url):
                logger.warning(f"Failed to navigate to post: {post_url}")
                return 0

            time.sleep(3)

            # Check for solution indicator on the page itself
            has_solution = False
            solution_comment_elem = None

            try:
                # Check various solution indicators on the page
                solution_selectors = [
                    "//div[contains(@class, 'best-answer')]",
                    "//div[contains(@class, 'accepted-answer')]",
                    "//div[contains(@class, 'solution')]",
                    "//article[contains(@class, 'solution')]",
                    "//div[@data-type='solution']",
                    "//span[contains(text(), 'Best Answer')]",
                    "//span[contains(text(), 'Accepted Solution')]"
                ]

                for selector in solution_selectors:
                    try:
                        elements = self.driver.find_elements(By.XPATH, selector)
                        if elements:
                            has_solution = True
                            solution_comment_elem = elements[0]
                            logger.info(f"Found solution indicator on post page with selector: {selector}")
                            break
                    except:
                        continue

            except Exception as e:
                logger.debug(f"Error checking for solution on page: {e}")

            # Update post if solution found
            if has_solution:
                with get_session() as session:
                    post = session.query(Post).filter_by(id=post_id).first()
                    if post and not post.has_solution:
                        post.has_solution = True
                        session.commit()
                        logger.info(f"Marked post {post_id} as having solution")

            # Extract comments (simplified for now)
            comments_saved = 0

            # TODO: Implement full comment extraction with solution detection
            # This would involve:
            # 1. Finding all comment elements
            # 2. Checking if any are marked as the solution
            # 3. Saving comments with is_solution flag

            return comments_saved

        except Exception as e:
            logger.error(f"Error fetching comments: {e}")
            return 0

    def run_scraper(self, max_pages: int = 0, fetch_comments: bool = True, auto_mode: bool = True):
        """
        Main scraping method with auto-mode.

        Args:
            max_pages: Max pages per section (0 for unlimited)
            fetch_comments: Whether to fetch comments
            auto_mode: Continue until mostly duplicates found
        """
        mode_desc = "auto-mode" if auto_mode else f"max {max_pages} pages"
        logger.info(f"Starting Microchip Forum scraper in {mode_desc}...")

        total_topics = 0
        new_topics = 0
        updated_topics = 0
        total_comments = 0

        try:
            for section_filter in self.FORUM_SECTIONS:
                logger.info(f"Scraping section: {section_filter}")

                topics = self.scrape_forum_section(section_filter, max_pages, auto_mode)
                total_topics += len(topics)

                for i, topic in enumerate(topics):
                    post_id = self.save_topic_to_database(topic)
                    if post_id:
                        with get_session() as session:
                            post = session.query(Post).filter_by(id=post_id).first()
                            if post and (datetime.utcnow() - post.scraped_at).total_seconds() < 60:
                                new_topics += 1
                            else:
                                updated_topics += 1

                        # Fetch comments for both new and existing posts
                        if fetch_comments:
                            comments = self.fetch_post_comments(topic['url'], post_id)
                            total_comments += comments
                            time.sleep(2)

                time.sleep(3)

            # Log scraping session
            with get_session() as session:
                log_entry = ScrapingLog(
                    platform_id=self.platform_id,
                    items_scraped=total_topics,
                    items_new=new_topics,
                    status='completed'
                )
                session.add(log_entry)
                session.commit()

            logger.info(f"Scraping completed. Found {total_topics} topics: {new_topics} new, {updated_topics} updated")

        except Exception as e:
            logger.error(f"Scraping failed: {e}")

        finally:
            self.cleanup()

    def cleanup(self):
        """Clean up resources."""
        if self.driver:
            self.driver.quit()
            logger.info("WebDriver closed")

def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description='Enhanced Microchip Forum Scraper')
    parser.add_argument('--headless', action='store_true', help='Run in headless mode')
    parser.add_argument('--pages', type=int, default=0, help='Max pages (0 for auto-mode)')
    parser.add_argument('--no-comments', action='store_true', help='Skip fetching comments')
    parser.add_argument('--no-auto', action='store_true', help='Disable auto-mode')
    args = parser.parse_args()

    try:
        scraper = MicrochipForumScraperAuto(headless=args.headless)
        scraper.run_scraper(
            max_pages=args.pages,
            fetch_comments=not args.no_comments,
            auto_mode=not args.no_auto and args.pages == 0
        )
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()