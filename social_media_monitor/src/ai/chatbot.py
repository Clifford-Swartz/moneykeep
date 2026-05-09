#!/usr/bin/env python3
"""
Chatbot module for interacting with users about the forum data.
Uses Ollama with llama3.2:3b model.
"""

import json
import requests
from typing import Dict, Optional, List
from datetime import datetime, timedelta
import logging
from pathlib import Path

from src.database.database import get_session
from src.database.models import Post, Platform, Author, Comment, AnalysisResult
from sqlalchemy import func, desc

logger = logging.getLogger(__name__)

class ForumChatbot:
    """Chatbot that can answer questions about forum data."""
    
    def __init__(self, model_name: str = "llama3.2:3b"):
        """
        Initialize chatbot with specified model.
        Using llama3.2:3b as it's smaller and won't interfere with analysis.
        """
        self.model_name = model_name
        self.base_url = "http://localhost:11434"
        self.api_url = f"{self.base_url}/api/generate"
        self.available = self._test_connection()
        
    def _test_connection(self) -> bool:
        """Test if Ollama is running."""
        try:
            response = requests.get(f"{self.base_url}/api/tags")
            return response.status_code == 200
        except:
            return False
    
    def _query_ollama(self, prompt: str) -> Optional[str]:
        """Query Ollama API."""
        try:
            payload = {
                "model": self.model_name,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.7,
                    "top_p": 0.9,
                    "max_tokens": 500
                }
            }
            
            response = requests.post(
                self.api_url,
                json=payload,
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                return result.get("response", "")
            
        except Exception as e:
            logger.error(f"Ollama query failed: {e}")
        
        return None
    
    def get_inventory_context(self) -> Dict:
        """Get competitor inventory data for context."""
        try:
            inventory_file = Path("data/stock_snapshots.json")
            if inventory_file.exists():
                with open(inventory_file, 'r') as f:
                    data = json.load(f)
                    
                    # Get latest snapshot for each part
                    latest_inventory = {}
                    for snapshot in data.get("snapshots", []):
                        part_num = snapshot["part_number"]
                        if part_num not in latest_inventory or snapshot["timestamp"] > latest_inventory[part_num]["timestamp"]:
                            latest_inventory[part_num] = snapshot
                    
                    # Format inventory summary
                    inventory_summary = {}
                    for part_num, snapshot in latest_inventory.items():
                        inventory_summary[part_num] = {
                            "total_stock": snapshot.get("total_stock", 0),
                            "avg_price": snapshot.get("best_unit_price", 0),
                            "num_sellers": snapshot.get("num_distributors", 0),
                            "manufacturer": snapshot.get("manufacturer", ""),
                            "description": snapshot.get("description", "")[:100]
                        }
                    
                    return inventory_summary
        except Exception as e:
            logger.error(f"Error getting inventory context: {e}")
        
        return {}
    
    def get_data_context(self) -> Dict:
        """Get current database statistics for context."""
        with get_session() as session:
            try:
                # Get basic stats
                total_posts = session.query(func.count(Post.id)).scalar()
                total_comments = session.query(func.count(Comment.id)).scalar()
                total_authors = session.query(func.count(Author.id)).scalar()
                
                # Get platform distribution
                platforms = session.query(
                    Platform.name,
                    func.count(Post.id).label('count')
                ).join(Post).group_by(Platform.name).all()
                
                # Get recent hot topics
                recent_posts = session.query(Post).filter(
                    Post.posted_at > datetime.now() - timedelta(days=7)
                ).order_by(desc(Post.comment_count)).limit(5).all()
                
                # Get sentiment distribution
                sentiment_dist = session.query(
                    Post.sentiment_label,
                    func.count(Post.id).label('count')
                ).filter(
                    Post.sentiment_label.isnot(None)
                ).group_by(Post.sentiment_label).all()
                
                # Get competitor inventory data
                inventory = self.get_inventory_context()
                
                return {
                    "total_posts": total_posts,
                    "total_comments": total_comments,
                    "total_authors": total_authors,
                    "platforms": {p.name: p.count for p in platforms},
                    "hot_topics": [p.title[:50] for p in recent_posts],
                    "sentiment": {s.sentiment_label: s.count for s in sentiment_dist if s.sentiment_label},
                    "competitor_inventory": inventory
                }
            except Exception as e:
                logger.error(f"Error getting data context: {e}")
                return {}
    
    def chat(self, message: str, context: Optional[List[Dict]] = None) -> str:
        """
        Process a chat message and return a response.
        
        Args:
            message: User's message
            context: Optional conversation history
            
        Returns:
            Bot's response
        """
        if not self.available:
            return "I'm sorry, the AI service is currently unavailable. Please try again later."
        
        # Get current data context
        data_stats = self.get_data_context()
        
        # Build inventory context string
        inventory_info = ""
        if data_stats.get('competitor_inventory'):
            inventory_parts = []
            for part_num, info in data_stats['competitor_inventory'].items():
                inventory_parts.append(f"  - {part_num} ({info['manufacturer']}): {info['total_stock']:,} units at avg ${info['avg_price']:.2f} from {info['num_sellers']} sellers")
            if inventory_parts:
                inventory_info = f"\n\nCompetitor Inventory Tracking:\n" + "\n".join(inventory_parts[:10])  # Limit to 10 parts for context
        
        # Build the prompt
        system_prompt = f"""You are a helpful assistant for a Microchip technology forum monitoring and competitor inventory tracking system.
You have access to data from multiple electronics forums including Arduino, EEVblog, AVR Freaks, and Microchip's official forum.

Current database statistics:
- Total posts: {data_stats.get('total_posts', 0)}
- Total comments: {data_stats.get('total_comments', 0)}
- Total unique authors: {data_stats.get('total_authors', 0)}
- Platforms monitored: {', '.join(data_stats.get('platforms', {}).keys())}
- Recent sentiment: {data_stats.get('sentiment', {})}
{inventory_info}

You can help users understand trends, find specific topics, analyze sentiment around Microchip products, and track competitor part inventory levels.
For inventory questions, you can provide real-time stock levels, pricing information, and availability from multiple distributors.
Be concise and helpful. If asked about specific data, provide concrete numbers when available."""

        # Add conversation context if provided
        if context:
            conversation = "\n".join([
                f"User: {c['user']}\nAssistant: {c['assistant']}" 
                for c in context[-3:]  # Keep last 3 exchanges
            ])
            prompt = f"{system_prompt}\n\nRecent conversation:\n{conversation}\n\nUser: {message}\nAssistant:"
        else:
            prompt = f"{system_prompt}\n\nUser: {message}\nAssistant:"
        
        # Query Ollama
        response = self._query_ollama(prompt)
        
        if response:
            return response
        else:
            return "I'm having trouble processing your request. Please try again."
    
    def search_posts(self, query: str) -> List[Dict]:
        """Search for posts matching a query."""
        with get_session() as session:
            try:
                # Search in titles and content
                posts = session.query(Post).filter(
                    Post.title.contains(query) | 
                    Post.content.contains(query)
                ).limit(10).all()
                
                results = []
                for post in posts:
                    results.append({
                        "id": post.id,
                        "title": post.title,
                        "platform": post.platform.name if post.platform else "Unknown",
                        "url": post.url,
                        "sentiment": post.sentiment_label,
                        "posted_at": post.posted_at.isoformat() if post.posted_at else None
                    })
                
                return results
            except Exception as e:
                logger.error(f"Error searching posts: {e}")
                return []
    
    def search_inventory(self, query: str) -> List[Dict]:
        """Search for inventory data matching a query."""
        try:
            inventory_file = Path("data/stock_snapshots.json")
            if inventory_file.exists():
                with open(inventory_file, 'r') as f:
                    data = json.load(f)
                    
                    # Get latest snapshot for each part
                    latest_inventory = {}
                    for snapshot in data.get("snapshots", []):
                        part_num = snapshot["part_number"]
                        if part_num not in latest_inventory or snapshot["timestamp"] > latest_inventory[part_num]["timestamp"]:
                            latest_inventory[part_num] = snapshot
                    
                    # Search for matching parts
                    results = []
                    query_lower = query.lower()
                    for part_num, snapshot in latest_inventory.items():
                        if (query_lower in part_num.lower() or 
                            query_lower in snapshot.get("manufacturer", "").lower() or
                            query_lower in snapshot.get("description", "").lower()):
                            
                            results.append({
                                "part_number": part_num,
                                "manufacturer": snapshot.get("manufacturer", ""),
                                "description": snapshot.get("description", ""),
                                "total_stock": snapshot.get("total_stock", 0),
                                "avg_price": snapshot.get("best_unit_price", 0),
                                "num_sellers": snapshot.get("num_distributors", 0),
                                "sellers": snapshot.get("top_distributors", [])[:5]  # Top 5 distributors
                            })
                    
                    return results[:10]  # Limit to 10 results
        except Exception as e:
            logger.error(f"Error searching inventory: {e}")
        
        return []