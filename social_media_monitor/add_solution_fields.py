#!/usr/bin/env python3
"""
Add solution tracking fields to the database.
This script adds has_solution and solution_comment_id to posts table,
and is_solution to comments table.
"""

import sqlite3
import sys
from pathlib import Path

def add_solution_fields():
    """Add solution tracking fields to existing database."""

    # Database path
    db_path = Path(__file__).parent / 'data' / 'social_media_monitor.db'

    if not db_path.exists():
        print(f"Database not found at {db_path}")
        return False

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Check if columns already exist
        cursor.execute("PRAGMA table_info(posts)")
        post_columns = [col[1] for col in cursor.fetchall()]

        cursor.execute("PRAGMA table_info(comments)")
        comment_columns = [col[1] for col in cursor.fetchall()]

        # Add has_solution to posts table if it doesn't exist
        if 'has_solution' not in post_columns:
            print("Adding 'has_solution' column to posts table...")
            cursor.execute("""
                ALTER TABLE posts
                ADD COLUMN has_solution BOOLEAN DEFAULT 0
            """)
            print("  [SUCCESS] Added 'has_solution' column")
        else:
            print("  'has_solution' column already exists in posts table")

        # Add solution_comment_id to posts table if it doesn't exist
        if 'solution_comment_id' not in post_columns:
            print("Adding 'solution_comment_id' column to posts table...")
            cursor.execute("""
                ALTER TABLE posts
                ADD COLUMN solution_comment_id INTEGER
                REFERENCES comments(id)
            """)
            print("  [SUCCESS]Added 'solution_comment_id' column")
        else:
            print("  'solution_comment_id' column already exists in posts table")

        # Add is_solution to comments table if it doesn't exist
        if 'is_solution' not in comment_columns:
            print("Adding 'is_solution' column to comments table...")
            cursor.execute("""
                ALTER TABLE comments
                ADD COLUMN is_solution BOOLEAN DEFAULT 0
            """)
            print("  [SUCCESS]Added 'is_solution' column")
        else:
            print("  'is_solution' column already exists in comments table")

        conn.commit()

        # Verify the changes
        print("\nVerifying schema changes:")

        cursor.execute("PRAGMA table_info(posts)")
        post_columns = cursor.fetchall()
        solution_cols = [col for col in post_columns if 'solution' in col[1]]
        print(f"  Posts table solution columns: {[col[1] for col in solution_cols]}")

        cursor.execute("PRAGMA table_info(comments)")
        comment_columns = cursor.fetchall()
        solution_cols = [col for col in comment_columns if 'solution' in col[1]]
        print(f"  Comments table solution columns: {[col[1] for col in solution_cols]}")

        conn.close()

        print("\n[SUCCESS]Database schema updated successfully!")
        return True

    except Exception as e:
        print(f"\n[ERROR]Error updating database: {e}")
        return False

if __name__ == "__main__":
    success = add_solution_fields()
    sys.exit(0 if success else 1)