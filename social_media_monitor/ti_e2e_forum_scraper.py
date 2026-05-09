#!/usr/bin/env python3
"""
Texas Instruments E2E Community forum scraper using Selenium.
Scrapes posts from e2e.ti.com to monitor competitor discussions.
"""

import sys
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
from src.database.models import Platform, Author, Post, Comment as CommentModel, ScrapingLog
from src.utils.logger import get_logger

logger = get_logger(__name__)

class TIE2EForumScraper:
    """Selenium-based scraper for Texas Instruments E2E Community forum."""

    BASE_URL = "https://e2e.ti.com"

    # Main forum sections for microcontroller discussions
    FORUM_SECTIONS = [
        "/support/microcontrollers/msp-low-power-microcontrollers-group/msp430/f/msp-low-power-microcontroller-forum",  # MSP430 forum
        "/support/microcontrollers/c2000-microcontrollers-group/c2000/f/c2000-microcontrollers-forum",  # C2000 forum
        "/support/microcontrollers/arm-based-microcontrollers-group/tiva-arm-cortex-m4-microcontrollers/f/tiva-c-series-arm-cortex-m4-microcontrollers-forum",  # Tiva/ARM forum
    ]

    def __init__(self, headless: bool = True):
        """
        Initialize Selenium scraper.

        Args:
            headless: Run browser in headless mode
        """
        self.driver = None
        self.wait = None
        self.headless = headless
        self.session = None
        self.platform = None
        self._initialize_driver()
        self._initialize_database()

    def _initialize_driver(self):
        """Setup Chrome driver with options."""
        try:
            options = Options()
            if self.headless:
                options.add_argument('--headless')

            # Common options
            options.add_argument('--no-sandbox')
            options.add_argument('--disable-dev-shm-usage')
            options.add_argument('--disable-gpu')
            options.add_argument('--disable-blink-features=AutomationControlled')
            options.add_experimental_option('excludeSwitches', ['enable-automation'])
            options.add_experimental_option('useAutomationExtension', False)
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
            logger.info("Chrome WebDriver initialized for TI E2E")
        except Exception as e:
            logger.error(f"Failed to initialize Chrome driver: {str(e)}")
            raise

    def _initialize_database(self):
        """Initialize database connection and platform."""
        # Get session from context manager
        session_context = get_session()
        self.session = session_context.__enter__()

        # Get or create TI E2E platform
        self.platform = self.session.query(Platform).filter_by(name='TI E2E').first()
        if not self.platform:
            self.platform = Platform(name='TI E2E')
            self.session.add(self.platform)
            self.session.commit()
            logger.info("Created TI E2E platform in database")

    def scrape_forum_posts(self, section_url: str, pages: int = 1) -> List[Dict]:
        """
        Scrape posts from a forum section.

        Args:
            section_url: URL of the forum section
            pages: Number of pages to scrape

        Returns:
            List of scraped posts
        """
        posts = []
        full_url = urljoin(self.BASE_URL, section_url)

        for page in range(1, pages + 1):
            try:
                # TI E2E uses query parameters for pagination
                page_url = f"{full_url}?page={page}" if page > 1 else full_url
                logger.info(f"Scraping page {page}: {page_url}")

                self.driver.get(page_url)
                time.sleep(3)  # Wait for page to load

                # Find post elements - TI E2E uses table rows for posts
                post_elements = self.driver.find_elements(By.CSS_SELECTOR, "tr.lia-list-row")

                if not post_elements:
                    # Try alternative selectors for different forum layouts
                    post_elements = self.driver.find_elements(By.CSS_SELECTOR, "div.lia-linear-display-message-view")

                if not post_elements:
                    # Try another alternative
                    post_elements = self.driver.find_elements(By.CSS_SELECTOR, "article.lia-message")

                logger.info(f"Found {len(post_elements)} post elements on page {page}")

                for post_elem in post_elements:
                    try:
                        post_data = self._extract_post_data(post_elem)
                        if post_data:
                            posts.append(post_data)
                    except Exception as e:
                        logger.warning(f"Error extracting post data: {str(e)}")
                        continue

                # Small delay between pages
                if page < pages:
                    time.sleep(2)

            except Exception as e:
                logger.error(f"Error scraping page {page}: {str(e)}")
                continue

        return posts

    def _extract_post_data(self, post_elem) -> Optional[Dict]:
        """
        Extract post data from a post element.

        Args:
            post_elem: Selenium WebElement for the post

        Returns:
            Dictionary with post data or None if extraction fails
        """
        try:
            # Try to find title
            title = None
            title_selectors = [
                "h3.message-subject a",
                "h2.message-subject a",
                "a.page-link",
                ".lia-message-subject a"
            ]

            for selector in title_selectors:
                try:
                    title_elem = post_elem.find_element(By.CSS_SELECTOR, selector)
                    title = title_elem.text.strip()
                    url = title_elem.get_attribute('href')
                    if title:
                        break
                except:
                    continue

            if not title:
                return None

            # Extract author
            author = "Unknown"
            author_selectors = [
                ".lia-user-name-link",
                ".username",
                "span.author-name"
            ]

            for selector in author_selectors:
                try:
                    author_elem = post_elem.find_element(By.CSS_SELECTOR, selector)
                    author = author_elem.text.strip()
                    if author:
                        break
                except:
                    continue

            # Extract date
            post_date = None
            date_selectors = [
                ".local-date",
                ".lia-message-posted-on",
                "time"
            ]

            for selector in date_selectors:
                try:
                    date_elem = post_elem.find_element(By.CSS_SELECTOR, selector)
                    date_text = date_elem.get_attribute('datetime') or date_elem.text
                    post_date = self._parse_date(date_text)
                    if post_date:
                        break
                except:
                    continue

            # Extract content preview
            content = ""
            content_selectors = [
                ".lia-message-body-content",
                ".message-body",
                ".truncate-body"
            ]

            for selector in content_selectors:
                try:
                    content_elem = post_elem.find_element(By.CSS_SELECTOR, selector)
                    content = content_elem.text.strip()[:500]  # Get first 500 chars
                    if content:
                        break
                except:
                    continue

            # Extract view/reply counts
            views = 0
            replies = 0

            try:
                stats_elem = post_elem.find_element(By.CSS_SELECTOR, ".lia-message-stats")
                stats_text = stats_elem.text

                # Parse views
                views_match = re.search(r'(\d+)\s*views?', stats_text, re.I)
                if views_match:
                    views = int(views_match.group(1))

                # Parse replies
                replies_match = re.search(r'(\d+)\s*repl(?:y|ies)', stats_text, re.I)
                if replies_match:
                    replies = int(replies_match.group(1))
            except:
                pass

            return {
                'title': title,
                'url': url,
                'author': author,
                'date': post_date or datetime.now(),
                'content': content,
                'views': views,
                'replies': replies,
                'platform': 'TI E2E'
            }

        except Exception as e:
            logger.warning(f"Error extracting post data: {str(e)}")
            return None

    def _parse_date(self, date_text: str) -> Optional[datetime]:
        """
        Parse date from various formats.

        Args:
            date_text: Date string to parse

        Returns:
            datetime object or None
        """
        try:
            # Try ISO format first (common in datetime attributes)
            if 'T' in date_text:
                return datetime.fromisoformat(date_text.replace('Z', '+00:00'))

            # Try common formats
            formats = [
                '%m-%d-%Y',
                '%Y-%m-%d',
                '%b %d, %Y',
                '%B %d, %Y'
            ]

            for fmt in formats:
                try:
                    return datetime.strptime(date_text.strip(), fmt)
                except:
                    continue

            # Handle relative dates
            date_lower = date_text.lower()
            if 'yesterday' in date_lower:
                return datetime.now() - timedelta(days=1)
            elif 'hour' in date_lower:
                hours = int(re.search(r'(\d+)', date_text).group(1))
                return datetime.now() - timedelta(hours=hours)
            elif 'minute' in date_lower:
                minutes = int(re.search(r'(\d+)', date_text).group(1))
                return datetime.now() - timedelta(minutes=minutes)

        except Exception as e:
            logger.debug(f"Could not parse date '{date_text}': {str(e)}")

        return None

    def fetch_post_details(self, post_url: str) -> Optional[Dict]:
        """
        Fetch full details and comments for a post.

        Args:
            post_url: URL of the post

        Returns:
            Dictionary with full post data including comments
        """
        try:
            self.driver.get(post_url)
            time.sleep(3)  # Wait for page to load

            # Extract full content
            content = ""
            content_selectors = [
                ".lia-message-body-content",
                ".lia-quilt-column-main-content",
                ".message-content"
            ]

            for selector in content_selectors:
                try:
                    content_elem = self.driver.find_element(By.CSS_SELECTOR, selector)
                    content = content_elem.text.strip()
                    if content:
                        break
                except:
                    continue

            # Extract comments/replies
            comments = []
            comment_elements = self.driver.find_elements(By.CSS_SELECTOR, ".reply-item, .lia-message-reply")

            for comment_elem in comment_elements:
                try:
                    comment_data = self._extract_comment_data(comment_elem)
                    if comment_data:
                        comments.append(comment_data)
                except Exception as e:
                    logger.debug(f"Error extracting comment: {str(e)}")
                    continue

            return {
                'content': content,
                'comments': comments
            }

        except Exception as e:
            logger.error(f"Error fetching post details from {post_url}: {str(e)}")
            return None

    def _extract_comment_data(self, comment_elem) -> Optional[Dict]:
        """Extract comment data from a comment element."""
        try:
            # Extract comment author
            author = "Unknown"
            try:
                author_elem = comment_elem.find_element(By.CSS_SELECTOR, ".lia-user-name-link, .username")
                author = author_elem.text.strip()
            except:
                pass

            # Extract comment content
            content = ""
            try:
                content_elem = comment_elem.find_element(By.CSS_SELECTOR, ".lia-message-body-content")
                content = content_elem.text.strip()
            except:
                pass

            # Extract comment date
            comment_date = None
            try:
                date_elem = comment_elem.find_element(By.CSS_SELECTOR, ".local-date, time")
                date_text = date_elem.get_attribute('datetime') or date_elem.text
                comment_date = self._parse_date(date_text)
            except:
                pass

            if content:
                return {
                    'author': author,
                    'content': content,
                    'date': comment_date or datetime.now()
                }

        except Exception as e:
            logger.debug(f"Error extracting comment data: {str(e)}")

        return None

    def save_posts_to_database(self, posts: List[Dict]):
        """Save scraped posts to database."""
        saved_count = 0

        for post_data in posts:
            try:
                # Get or create author
                author = self.session.query(Author).filter_by(
                    username=post_data['author'],
                    platform_id=self.platform.id
                ).first()

                if not author:
                    author = Author(
                        username=post_data['author'],
                        platform_id=self.platform.id
                    )
                    self.session.add(author)

                # Check if post already exists
                existing_post = self.session.query(Post).filter_by(
                    url=post_data['url'],
                    platform_id=self.platform.id
                ).first()

                if existing_post:
                    logger.debug(f"Post already exists: {post_data['title']}")
                    continue

                # Create new post
                new_post = Post(
                    title=post_data['title'],
                    content=post_data.get('content', ''),
                    url=post_data['url'],
                    platform_id=self.platform.id,
                    author_id=author.id,
                    published_at=post_data['date'],
                    scraped_at=datetime.now(),
                    views=post_data.get('views', 0),
                    comments_count=post_data.get('replies', 0),
                    dashboard_category='competitor'  # TI is a competitor
                )

                self.session.add(new_post)
                self.session.commit()
                saved_count += 1
                logger.info(f"Saved post: {post_data['title']}")

                # Save comments if available
                if 'comments' in post_data:
                    self._save_comments(new_post, post_data['comments'])

            except Exception as e:
                logger.error(f"Error saving post to database: {str(e)}")
                self.session.rollback()
                continue

        logger.info(f"Saved {saved_count} new posts to database")

    def _save_comments(self, post: Post, comments: List[Dict]):
        """Save comments for a post."""
        for comment_data in comments:
            try:
                # Get or create comment author
                author = self.session.query(Author).filter_by(
                    username=comment_data['author'],
                    platform_id=self.platform.id
                ).first()

                if not author:
                    author = Author(
                        username=comment_data['author'],
                        platform_id=self.platform.id
                    )
                    self.session.add(author)

                # Create comment
                comment = CommentModel(
                    post_id=post.id,
                    author_id=author.id,
                    content=comment_data['content'],
                    published_at=comment_data.get('date', datetime.now()),
                    scraped_at=datetime.now()
                )

                self.session.add(comment)

            except Exception as e:
                logger.debug(f"Error saving comment: {str(e)}")
                continue

        self.session.commit()

    def run_scraper(self, pages: int = 1, fetch_details: bool = False):
        """
        Main scraper execution method.

        Args:
            pages: Number of pages to scrape per section
            fetch_details: Whether to fetch full post details and comments
        """
        try:
            all_posts = []

            for section in self.FORUM_SECTIONS:
                logger.info(f"Scraping section: {section}")
                posts = self.scrape_forum_posts(section, pages)

                if fetch_details:
                    for post in posts:
                        details = self.fetch_post_details(post['url'])
                        if details:
                            post.update(details)

                all_posts.extend(posts)

            logger.info(f"Scraped {len(all_posts)} posts total")

            # Save to database
            self.save_posts_to_database(all_posts)

            # Log scraping activity
            log_entry = ScrapingLog(
                platform_id=self.platform.id,
                posts_scraped=len(all_posts),
                success=True,
                scraped_at=datetime.now()
            )
            self.session.add(log_entry)
            self.session.commit()

        except Exception as e:
            logger.error(f"Scraper execution failed: {str(e)}")

            # Log failure
            log_entry = ScrapingLog(
                platform_id=self.platform.id,
                posts_scraped=0,
                success=False,
                error_message=str(e),
                scraped_at=datetime.now()
            )
            self.session.add(log_entry)
            self.session.commit()

        finally:
            self.cleanup()

    def cleanup(self):
        """Clean up resources."""
        if self.driver:
            self.driver.quit()
            logger.info("Driver closed")
        if self.session:
            self.session.close()
            logger.info("Database session closed")


def main():
    """Main execution function."""
    import argparse

    parser = argparse.ArgumentParser(description='Scrape TI E2E Community forum')
    parser.add_argument('--pages', type=int, default=1, help='Number of pages to scrape per section')
    parser.add_argument('--headless', action='store_true', help='Run in headless mode')
    parser.add_argument('--details', action='store_true', help='Fetch full post details and comments')

    args = parser.parse_args()

    logger.info("Starting TI E2E forum scraper...")
    logger.info(f"Pages: {args.pages}, Headless: {args.headless}, Fetch details: {args.details}")

    scraper = TIE2EForumScraper(headless=args.headless)
    scraper.run_scraper(pages=args.pages, fetch_details=args.details)

    logger.info("TI E2E scraper completed")


if __name__ == "__main__":
    main()