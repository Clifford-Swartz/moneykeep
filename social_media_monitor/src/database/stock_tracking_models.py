#!/usr/bin/env python3
"""
Database models for competitor stock tracking over time.
Stores historical inventory data to track demand patterns.
"""

from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, Text, Index
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

Base = declarative_base()

class CompetitorPart(Base):
    """Master list of competitor parts we're tracking."""
    __tablename__ = 'competitor_parts'
    
    id = Column(Integer, primary_key=True)
    part_number = Column(String(100), unique=True, nullable=False)
    manufacturer = Column(String(100))
    description = Column(Text)
    category = Column(String(50))  # MCU, Wireless, etc.
    competitor_company = Column(String(100))  # STMicro, Espressif, etc.
    tracking_enabled = Column(Boolean, default=True)
    tracking_frequency = Column(String(20), default='weekly')  # daily, weekly, monthly
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Microchip equivalent if known
    microchip_equivalent = Column(String(100))
    
    __table_args__ = (
        Index('idx_part_number', 'part_number'),
        Index('idx_manufacturer', 'manufacturer'),
    )


class StockSnapshot(Base):
    """Historical stock level snapshots from distributor APIs."""
    __tablename__ = 'stock_snapshots'
    
    id = Column(Integer, primary_key=True)
    part_number = Column(String(100), nullable=False)
    snapshot_time = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Aggregate data
    total_stock = Column(Integer, default=0)
    num_distributors = Column(Integer, default=0)
    best_price = Column(Float)
    currency = Column(String(3), default='USD')
    
    # Tracking metadata
    api_source = Column(String(50))  # nexar, mouser, digikey, etc.
    api_call_used = Column(Boolean, default=True)  # False if from cache
    
    __table_args__ = (
        Index('idx_part_snapshot', 'part_number', 'snapshot_time'),
        Index('idx_snapshot_time', 'snapshot_time'),
    )


class DistributorStock(Base):
    """Detailed stock levels per distributor per snapshot."""
    __tablename__ = 'distributor_stocks'
    
    id = Column(Integer, primary_key=True)
    snapshot_id = Column(Integer, nullable=False)  # Links to StockSnapshot
    part_number = Column(String(100), nullable=False)
    distributor = Column(String(100), nullable=False)
    
    stock_quantity = Column(Integer, default=0)
    lead_time_days = Column(Integer)
    moq = Column(Integer, default=1)  # Minimum order quantity
    packaging = Column(String(50))
    
    # Price breaks
    price_qty1 = Column(Float)
    price_qty10 = Column(Float)
    price_qty100 = Column(Float)
    price_qty1000 = Column(Float)
    
    snapshot_time = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index('idx_distributor_part', 'part_number', 'distributor', 'snapshot_time'),
    )


class StockAnalytics(Base):
    """Calculated analytics and trends for parts."""
    __tablename__ = 'stock_analytics'
    
    id = Column(Integer, primary_key=True)
    part_number = Column(String(100), unique=True, nullable=False)
    last_updated = Column(DateTime, default=datetime.utcnow)
    
    # Demand indicators (calculated from historical data)
    avg_daily_depletion = Column(Float)  # Average units/day consumed
    max_daily_depletion = Column(Float)  # Peak demand day
    volatility_score = Column(Float)  # 0-100, how volatile is demand
    
    # Supply indicators
    avg_restock_time = Column(Float)  # Days between restocks
    avg_restock_quantity = Column(Integer)  # Typical restock amount
    stockout_frequency = Column(Integer)  # Times gone to 0 stock
    
    # Trends (last 30 days)
    trend_direction = Column(String(20))  # increasing, decreasing, stable
    trend_percentage = Column(Float)  # % change in stock levels
    
    # Competition insights
    market_share_estimate = Column(Float)  # Based on stock movement
    price_competitiveness = Column(Float)  # vs Microchip equivalent
    
    __table_args__ = (
        Index('idx_analytics_part', 'part_number'),
    )


class AlertConfig(Base):
    """Configuration for stock level alerts."""
    __tablename__ = 'alert_configs'
    
    id = Column(Integer, primary_key=True)
    part_number = Column(String(100), nullable=False)
    alert_type = Column(String(50))  # low_stock, high_demand, price_drop
    
    # Alert thresholds
    stock_threshold = Column(Integer)  # Alert when stock below this
    depletion_threshold = Column(Float)  # Alert when depletion rate exceeds
    price_threshold = Column(Float)  # Alert when price drops below
    
    enabled = Column(Boolean, default=True)
    last_triggered = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)


def create_initial_parts_list():
    """Return initial list of high-priority competitor parts to track."""
    return [
        # STMicroelectronics - Direct competition to PIC/AVR
        CompetitorPart(
            part_number="STM32F103C8T6",
            manufacturer="STMicroelectronics",
            description="ARM Cortex-M3 72MHz, competes with PIC32MX",
            category="MCU",
            competitor_company="STMicroelectronics",
            microchip_equivalent="PIC32MX220F032B"
        ),
        CompetitorPart(
            part_number="STM32F407VGT6",
            manufacturer="STMicroelectronics", 
            description="ARM Cortex-M4 168MHz, competes with PIC32MZ",
            category="MCU",
            competitor_company="STMicroelectronics",
            microchip_equivalent="PIC32MZ2048EFM144"
        ),
        
        # Espressif - Wireless competition
        CompetitorPart(
            part_number="ESP32-WROOM-32",
            manufacturer="Espressif",
            description="WiFi+BT module, competes with ATWINC1500",
            category="Wireless",
            competitor_company="Espressif",
            microchip_equivalent="ATWINC1500-MR210PB"
        ),
        CompetitorPart(
            part_number="ESP32-C3-MINI-1",
            manufacturer="Espressif",
            description="Low-cost WiFi+BT RISC-V",
            category="Wireless",
            competitor_company="Espressif"
        ),
        
        # Nordic - BLE competition  
        CompetitorPart(
            part_number="NRF52840",
            manufacturer="Nordic Semiconductor",
            description="BLE 5.0 SoC, competes with ATSAMR34",
            category="Wireless",
            competitor_company="Nordic",
            microchip_equivalent="ATSAMR34J18B"
        ),
        
        # NXP - High-performance MCU competition
        CompetitorPart(
            part_number="MIMXRT1062DVL6A",
            manufacturer="NXP",
            description="i.MX RT1062 600MHz Cortex-M7",
            category="MCU",
            competitor_company="NXP",
            microchip_equivalent="ATSAME70Q21B"
        ),
        
        # TI - Mixed signal competition
        CompetitorPart(
            part_number="MSP430FR5969IRGZR",
            manufacturer="Texas Instruments",
            description="Ultra-low power FRAM MCU",
            category="MCU",
            competitor_company="Texas Instruments",
            microchip_equivalent="PIC24F16KA102"
        ),
        
        # Raspberry Pi - Maker market
        CompetitorPart(
            part_number="RP2040",
            manufacturer="Raspberry Pi",
            description="Dual-core Cortex-M0+, maker market",
            category="MCU",
            competitor_company="Raspberry Pi",
            microchip_equivalent="ATSAMD21G18A"
        ),
        
        # Silicon Labs - IoT competition
        CompetitorPart(
            part_number="EFR32MG21A020F1024IM32",
            manufacturer="Silicon Labs",
            description="Zigbee/Thread/BLE SoC",
            category="Wireless",
            competitor_company="Silicon Labs"
        )
    ]