#!/usr/bin/env python3
"""
Fix the categorization of the 'finishing my workshop table' YouTube video.
"""

from src.database.database import get_session
from src.database.models import Post
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def fix_workshop_video():
    """Find and fix the workshop table video categorization."""

    with get_session() as session:
        # Find the post
        posts = session.query(Post).filter(
            Post.title.ilike('%finishing%workshop%')
        ).all()

        logger.info(f"Found {len(posts)} posts matching 'finishing workshop'")

        for post in posts:
            logger.info(f"Post ID: {post.id}")
            logger.info(f"Title: {post.title}")
            logger.info(f"Author: {post.author}")
            logger.info(f"Current category: {post.dashboard_category}")

            # Change from 'microchip' or 'both' to 'none' (general content)
            if post.dashboard_category in ['microchip', 'both']:
                post.dashboard_category = 'none'  # General content, not specific to microchip
                logger.info(f"Updated category to: {post.dashboard_category}")
                session.commit()
                logger.info("Changes saved!")
            else:
                logger.info(f"Category is already: {post.dashboard_category}, no changes needed")

if __name__ == "__main__":
    fix_workshop_video()