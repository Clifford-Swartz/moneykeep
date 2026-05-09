#!/usr/bin/env python3
"""
Historical stock tracking system for competitor parts.
Builds time-series data to analyze demand patterns and supply chain trends.
"""

import json
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import pandas as pd
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker

from src.database.stock_tracking_models import (
    Base, CompetitorPart, StockSnapshot, DistributorStock, 
    StockAnalytics, create_initial_parts_list
)
from src.distributor_api.nexar_client import NexarAPIClient


class StockTracker:
    """Manages historical tracking of competitor part inventory."""
    
    def __init__(self, db_path: str = "data/stock_tracking.db"):
        # Initialize database
        self.engine = create_engine(f'sqlite:///{db_path}')
        Base.metadata.create_all(self.engine)
        Session = sessionmaker(bind=self.engine)
        self.session = Session()
        
        # Initialize parts list if empty
        if self.session.query(CompetitorPart).count() == 0:
            self.initialize_parts_list()
        
        # Historical data directory
        self.history_dir = Path("data/stock_history")
        self.history_dir.mkdir(parents=True, exist_ok=True)
    
    def initialize_parts_list(self):
        """Add initial competitor parts to track."""
        parts = create_initial_parts_list()
        for part in parts:
            self.session.add(part)
        self.session.commit()
        print(f"✅ Initialized tracking for {len(parts)} competitor parts")
    
    def record_snapshot(self, part_number: str, nexar_data: Dict, api_call_used: bool = True):
        """Record a stock snapshot to the database."""
        
        # Create main snapshot record
        snapshot = StockSnapshot(
            part_number=part_number,
            snapshot_time=datetime.utcnow(),
            total_stock=nexar_data.get('total_stock', 0),
            num_distributors=len(nexar_data.get('distributor_stock', [])),
            best_price=nexar_data.get('best_unit_price'),
            api_source='nexar',
            api_call_used=api_call_used
        )
        self.session.add(snapshot)
        self.session.flush()  # Get snapshot ID
        
        # Record distributor details
        for dist in nexar_data.get('distributor_stock', []):
            dist_stock = DistributorStock(
                snapshot_id=snapshot.id,
                part_number=part_number,
                distributor=dist['distributor'],
                stock_quantity=dist.get('stock', 0),
                moq=dist.get('moq', 1),
                packaging=dist.get('packaging', ''),
                snapshot_time=snapshot.snapshot_time
            )
            
            # Extract price breaks if available
            prices = dist.get('prices', [])
            for price in prices:
                qty = price.get('quantity', 0)
                unit_price = price.get('price', 0)
                if qty <= 1:
                    dist_stock.price_qty1 = unit_price
                elif qty <= 10:
                    dist_stock.price_qty10 = unit_price
                elif qty <= 100:
                    dist_stock.price_qty100 = unit_price
                elif qty <= 1000:
                    dist_stock.price_qty1000 = unit_price
            
            self.session.add(dist_stock)
        
        self.session.commit()
        
        # Also save to JSON for easy access
        self.save_to_history_file(part_number, nexar_data)
        
        return snapshot.id
    
    def save_to_history_file(self, part_number: str, data: Dict):
        """Save snapshot to JSON file for easy access and visualization."""
        history_file = self.history_dir / f"{part_number}_history.json"
        
        # Load existing history or create new
        if history_file.exists():
            with open(history_file, 'r') as f:
                history = json.load(f)
        else:
            history = {
                "part_number": part_number,
                "snapshots": []
            }
        
        # Append new snapshot
        history["snapshots"].append({
            "timestamp": datetime.utcnow().isoformat(),
            "total_stock": data.get('total_stock', 0),
            "best_price": data.get('best_unit_price'),
            "distributor_count": len(data.get('distributor_stock', [])),
            "distributors": data.get('distributor_stock', [])
        })
        
        # Save updated history
        with open(history_file, 'w') as f:
            json.dump(history, f, indent=2)
    
    def get_stock_history(self, part_number: str, days: int = 30) -> pd.DataFrame:
        """Get stock history for a part as a pandas DataFrame."""
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        snapshots = self.session.query(StockSnapshot).filter(
            StockSnapshot.part_number == part_number,
            StockSnapshot.snapshot_time >= cutoff_date
        ).order_by(StockSnapshot.snapshot_time).all()
        
        if not snapshots:
            return pd.DataFrame()
        
        data = []
        for snap in snapshots:
            data.append({
                'timestamp': snap.snapshot_time,
                'total_stock': snap.total_stock,
                'best_price': snap.best_price,
                'num_distributors': snap.num_distributors
            })
        
        return pd.DataFrame(data)
    
    def calculate_analytics(self, part_number: str) -> Dict:
        """Calculate demand and supply analytics for a part."""
        
        # Get recent history (30 days)
        df = self.get_stock_history(part_number, days=30)
        
        if df.empty:
            return {"error": "No historical data available"}
        
        # Calculate depletion rate (negative change in stock)
        df['stock_change'] = df['total_stock'].diff()
        depletions = df[df['stock_change'] < 0]['stock_change'].abs()
        
        # Calculate restocking events (positive change in stock)
        restocks = df[df['stock_change'] > 0]
        
        analytics = {
            'part_number': part_number,
            'data_points': len(df),
            'date_range': {
                'start': df['timestamp'].min().isoformat(),
                'end': df['timestamp'].max().isoformat()
            },
            'stock_levels': {
                'current': int(df['total_stock'].iloc[-1]),
                'average': int(df['total_stock'].mean()),
                'min': int(df['total_stock'].min()),
                'max': int(df['total_stock'].max())
            },
            'demand_indicators': {
                'avg_daily_depletion': float(depletions.mean()) if not depletions.empty else 0,
                'max_depletion': float(depletions.max()) if not depletions.empty else 0,
                'depletion_events': len(depletions)
            },
            'supply_indicators': {
                'restock_events': len(restocks),
                'avg_restock_qty': float(restocks['stock_change'].mean()) if not restocks.empty else 0,
                'days_between_restocks': self._calculate_restock_frequency(restocks)
            },
            'price_trend': {
                'current': float(df['best_price'].iloc[-1]) if df['best_price'].iloc[-1] else None,
                'min': float(df['best_price'].min()) if df['best_price'].min() else None,
                'max': float(df['best_price'].max()) if df['best_price'].max() else None
            },
            'trend': self._calculate_trend(df)
        }
        
        # Save analytics to database
        self.update_analytics_record(analytics)
        
        return analytics
    
    def _calculate_restock_frequency(self, restocks: pd.DataFrame) -> float:
        """Calculate average days between restocking events."""
        if len(restocks) < 2:
            return 0
        
        timestamps = restocks['timestamp'].values
        deltas = [(timestamps[i+1] - timestamps[i]).days for i in range(len(timestamps)-1)]
        return sum(deltas) / len(deltas) if deltas else 0
    
    def _calculate_trend(self, df: pd.DataFrame) -> Dict:
        """Calculate stock level trend."""
        if len(df) < 2:
            return {'direction': 'insufficient_data', 'percentage': 0}
        
        # Compare first half average to second half average
        mid = len(df) // 2
        first_half_avg = df['total_stock'][:mid].mean()
        second_half_avg = df['total_stock'][mid:].mean()
        
        change_pct = ((second_half_avg - first_half_avg) / first_half_avg) * 100 if first_half_avg > 0 else 0
        
        if change_pct > 10:
            direction = 'increasing'
        elif change_pct < -10:
            direction = 'decreasing'
        else:
            direction = 'stable'
        
        return {
            'direction': direction,
            'percentage': round(change_pct, 2)
        }
    
    def update_analytics_record(self, analytics: Dict):
        """Update or create analytics record in database."""
        part_number = analytics['part_number']
        
        record = self.session.query(StockAnalytics).filter_by(
            part_number=part_number
        ).first()
        
        if not record:
            record = StockAnalytics(part_number=part_number)
        
        # Update fields
        record.last_updated = datetime.utcnow()
        record.avg_daily_depletion = analytics['demand_indicators']['avg_daily_depletion']
        record.max_daily_depletion = analytics['demand_indicators']['max_depletion']
        record.avg_restock_time = analytics['supply_indicators']['days_between_restocks']
        record.avg_restock_quantity = int(analytics['supply_indicators']['avg_restock_qty'])
        record.trend_direction = analytics['trend']['direction']
        record.trend_percentage = analytics['trend']['percentage']
        
        self.session.add(record)
        self.session.commit()
    
    def get_tracking_schedule(self) -> List[Dict]:
        """Get parts due for tracking based on their frequency settings."""
        parts = self.session.query(CompetitorPart).filter_by(
            tracking_enabled=True
        ).all()
        
        schedule = []
        for part in parts:
            # Get last snapshot time
            last_snapshot = self.session.query(
                func.max(StockSnapshot.snapshot_time)
            ).filter_by(part_number=part.part_number).scalar()
            
            # Determine if due for update
            if last_snapshot:
                hours_since = (datetime.utcnow() - last_snapshot).total_seconds() / 3600
                
                if part.tracking_frequency == 'daily' and hours_since >= 24:
                    due = True
                elif part.tracking_frequency == 'weekly' and hours_since >= 168:
                    due = True
                elif part.tracking_frequency == 'monthly' and hours_since >= 720:
                    due = True
                else:
                    due = False
            else:
                due = True  # Never tracked before
            
            schedule.append({
                'part_number': part.part_number,
                'manufacturer': part.manufacturer,
                'frequency': part.tracking_frequency,
                'last_tracked': last_snapshot.isoformat() if last_snapshot else 'Never',
                'due_for_update': due
            })
        
        return schedule


# Example usage
if __name__ == "__main__":
    tracker = StockTracker()
    
    print("📊 Stock Tracking System Initialized")
    print("\nTracking Schedule:")
    schedule = tracker.get_tracking_schedule()
    for item in schedule:
        status = "🔴 DUE" if item['due_for_update'] else "✅ Current"
        print(f"{status} {item['part_number']} - Last: {item['last_tracked']}")
    
    print("\n💡 Strategy for 100 API calls:")
    print("- Track 9 key parts weekly = 9 calls/week")
    print("- This gives you 11 weeks of tracking")
    print("- Or track 3 parts daily for 33 days")
    print("- All historical data is preserved forever")