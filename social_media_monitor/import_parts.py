#!/usr/bin/env python3
"""
Import microcontroller parts data from CSV or JSON files.

Usage:
    python import_parts.py --csv parts.csv
    python import_parts.py --json parts.json
"""

import argparse
import csv
import json
from pathlib import Path
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.database.models import Base, MicrocontrollerPart
from src.utils.logger import get_logger

logger = get_logger(__name__)

def import_from_csv(filepath, session):
    """Import parts from CSV file."""
    imported = 0
    updated = 0

    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)

        for row in reader:
            try:
                # Check if part already exists
                part = session.query(MicrocontrollerPart).filter_by(
                    part_number=row['part_number']
                ).first()

                if part:
                    # Update existing part
                    for key, value in row.items():
                        if hasattr(part, key) and value:
                            # Convert boolean fields
                            if key.startswith('has_'):
                                value = value.lower() in ('true', '1', 'yes')
                            # Convert numeric fields
                            elif key in ['pin_count', 'adc_channels', 'dac_channels', 'uart_count',
                                       'spi_count', 'i2c_count', 'timers', 'bit_width']:
                                value = int(value) if value else None
                            elif key in ['memory_kb', 'flash_kb', 'ram_kb', 'eeprom_kb',
                                       'cpu_speed_mhz', 'unit_price_usd']:
                                value = float(value) if value else None

                            setattr(part, key, value)

                    part.updated_at = datetime.utcnow()
                    updated += 1
                    logger.info(f"Updated part: {row['part_number']}")

                else:
                    # Create new part
                    part_data = {}

                    for key, value in row.items():
                        if value:  # Skip empty values
                            # Convert boolean fields
                            if key.startswith('has_'):
                                part_data[key] = value.lower() in ('true', '1', 'yes')
                            # Convert numeric fields
                            elif key in ['pin_count', 'adc_channels', 'dac_channels', 'uart_count',
                                       'spi_count', 'i2c_count', 'timers', 'bit_width']:
                                part_data[key] = int(value)
                            elif key in ['memory_kb', 'flash_kb', 'ram_kb', 'eeprom_kb',
                                       'cpu_speed_mhz', 'unit_price_usd']:
                                part_data[key] = float(value)
                            else:
                                part_data[key] = value

                    part = MicrocontrollerPart(**part_data)
                    session.add(part)
                    imported += 1
                    logger.info(f"Imported new part: {row['part_number']}")

            except Exception as e:
                logger.error(f"Error processing row {row}: {e}")
                continue

        session.commit()

    return imported, updated

def import_from_json(filepath, session):
    """Import parts from JSON file."""
    imported = 0
    updated = 0

    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)

        # Handle both array and object with 'parts' key
        parts = data if isinstance(data, list) else data.get('parts', [])

        for part_data in parts:
            try:
                # Check if part already exists
                part = session.query(MicrocontrollerPart).filter_by(
                    part_number=part_data['part_number']
                ).first()

                if part:
                    # Update existing part
                    for key, value in part_data.items():
                        if hasattr(part, key) and value is not None:
                            setattr(part, key, value)

                    part.updated_at = datetime.utcnow()
                    updated += 1
                    logger.info(f"Updated part: {part_data['part_number']}")

                else:
                    # Create new part
                    part = MicrocontrollerPart(**part_data)
                    session.add(part)
                    imported += 1
                    logger.info(f"Imported new part: {part_data['part_number']}")

            except Exception as e:
                logger.error(f"Error processing part {part_data}: {e}")
                continue

        session.commit()

    return imported, updated

def create_sample_csv(filepath='sample_parts.csv'):
    """Create a sample CSV file with microcontroller parts."""
    sample_data = [
        {
            'manufacturer': 'Microchip',
            'part_number': 'ATMEGA328P-PU',
            'family': 'AVR',
            'pin_count': '28',
            'memory_kb': '32',
            'flash_kb': '32',
            'ram_kb': '2',
            'eeprom_kb': '1',
            'cpu_speed_mhz': '20',
            'core_type': 'AVR',
            'bit_width': '8',
            'has_wifi': 'false',
            'has_bluetooth': 'false',
            'has_usb': 'false',
            'adc_channels': '6',
            'uart_count': '1',
            'spi_count': '1',
            'i2c_count': '1',
            'package_type': 'DIP-28',
            'unit_price_usd': '2.50'
        },
        {
            'manufacturer': 'STMicroelectronics',
            'part_number': 'STM32F103C8T6',
            'family': 'STM32F1',
            'pin_count': '48',
            'memory_kb': '64',
            'flash_kb': '64',
            'ram_kb': '20',
            'cpu_speed_mhz': '72',
            'core_type': 'ARM Cortex-M3',
            'bit_width': '32',
            'has_wifi': 'false',
            'has_bluetooth': 'false',
            'has_usb': 'true',
            'adc_channels': '10',
            'uart_count': '3',
            'spi_count': '2',
            'i2c_count': '2',
            'package_type': 'LQFP-48',
            'unit_price_usd': '2.00'
        },
        {
            'manufacturer': 'Espressif',
            'part_number': 'ESP32-WROOM-32',
            'family': 'ESP32',
            'pin_count': '38',
            'memory_kb': '520',
            'flash_kb': '4096',
            'ram_kb': '520',
            'cpu_speed_mhz': '240',
            'core_type': 'Xtensa LX6',
            'bit_width': '32',
            'has_wifi': 'true',
            'has_bluetooth': 'true',
            'has_usb': 'false',
            'adc_channels': '18',
            'uart_count': '3',
            'spi_count': '4',
            'i2c_count': '2',
            'package_type': 'Module',
            'unit_price_usd': '3.50'
        }
    ]

    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        if sample_data:
            writer = csv.DictWriter(f, fieldnames=sample_data[0].keys())
            writer.writeheader()
            writer.writerows(sample_data)

    logger.info(f"Created sample CSV file: {filepath}")

def main():
    parser = argparse.ArgumentParser(description='Import microcontroller parts data')
    parser.add_argument('--csv', help='Path to CSV file to import')
    parser.add_argument('--json', help='Path to JSON file to import')
    parser.add_argument('--create-sample', action='store_true',
                       help='Create a sample CSV file')
    parser.add_argument('--db', default='sqlite:///data/social_media_monitor.db',
                       help='Database URL')

    args = parser.parse_args()

    if args.create_sample:
        create_sample_csv()
        return

    if not args.csv and not args.json:
        parser.error('Please specify either --csv or --json file to import')

    # Connect to database
    engine = create_engine(args.db)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    try:
        if args.csv:
            filepath = Path(args.csv)
            if not filepath.exists():
                logger.error(f"File not found: {filepath}")
                return

            imported, updated = import_from_csv(filepath, session)
            logger.info(f"CSV import complete: {imported} new parts, {updated} updated")

        elif args.json:
            filepath = Path(args.json)
            if not filepath.exists():
                logger.error(f"File not found: {filepath}")
                return

            imported, updated = import_from_json(filepath, session)
            logger.info(f"JSON import complete: {imported} new parts, {updated} updated")

    except Exception as e:
        logger.error(f"Import failed: {e}")
        session.rollback()
        raise
    finally:
        session.close()

if __name__ == '__main__':
    main()