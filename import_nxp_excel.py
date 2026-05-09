#!/usr/bin/env python3
"""
Import NXP microcontroller parts from Excel file downloaded from NXP website.
"""

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from social_media_monitor.src.database.models import Base, MicrocontrollerPart
from datetime import datetime
import re

def parse_memory(memory_str):
    """Parse memory strings like '512 KB' or '1 MB' to KB value."""
    if pd.isna(memory_str) or memory_str == '-':
        return None

    memory_str = str(memory_str).strip().upper()

    # Extract number and unit
    match = re.match(r'(\d+\.?\d*)\s*([KMG]?B?)', memory_str)
    if match:
        value = float(match.group(1))
        unit = match.group(2)

        if 'M' in unit:
            return value * 1024
        elif 'G' in unit:
            return value * 1024 * 1024
        else:
            return value

    # Try to extract just numbers
    numbers = re.findall(r'\d+', memory_str)
    if numbers:
        return float(numbers[0])

    return None

def parse_speed(speed_str):
    """Parse speed strings like '180 MHz' to MHz value."""
    if pd.isna(speed_str) or speed_str == '-':
        return None

    speed_str = str(speed_str).strip()

    # Extract number
    match = re.search(r'(\d+\.?\d*)', speed_str)
    if match:
        return float(match.group(1))

    return None

def parse_pin_count(pin_str):
    """Extract pin count from package string like 'LQFP100' or '100-pin'."""
    if pd.isna(pin_str) or pin_str == '-':
        return None

    pin_str = str(pin_str)

    # Look for patterns like "100-pin" or "100 pin"
    match = re.search(r'(\d+)[\s-]?pins?', pin_str, re.IGNORECASE)
    if match:
        return int(match.group(1))

    # Look for number at the end of package type (e.g., LQFP100)
    match = re.search(r'[A-Z]+(\d+)', pin_str)
    if match:
        return int(match.group(1))

    # Just find any number
    numbers = re.findall(r'\d+', pin_str)
    if numbers:
        # Take the largest number (usually the pin count)
        return max([int(n) for n in numbers])

    return None

def import_nxp_excel(filepath, db_url='sqlite:///social_media_monitor/data/social_media_monitor.db'):
    """Import NXP parts from Excel file."""

    print(f"Reading Excel file: {filepath}")

    # Read Excel file - NXP files have headers in row 5 (after metadata)
    # First read to find headers
    df_temp = pd.read_excel(filepath, skiprows=4, nrows=1)

    # The headers are in the first data row, use them
    headers = df_temp.iloc[0].tolist()

    # Now read the actual data starting from row 6
    df = pd.read_excel(filepath, skiprows=6, names=headers)

    print(f"Using headers from row 5")

    print(f"Found {len(df)} data rows")
    print(f"Columns: {list(df.columns)[:10]}...")  # Show first 10 columns

    # Display first few rows to understand structure
    print("\nFirst 3 data rows:")
    print(df.head(3))

    # Connect to database
    engine = create_engine(db_url)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    imported = 0
    updated = 0
    skipped = 0

    # Common column name mappings (adjust based on actual Excel columns)
    column_mappings = {
        'Part Number': 'part_number',
        'Part': 'part_number',
        'Device': 'part_number',
        'Product': 'part_number',
        'Family': 'family',
        'Series': 'family',
        'Core': 'core_type',
        'Core Type': 'core_type',
        'CPU Core': 'core_type',
        'Package': 'package_type',
        'Package Type': 'package_type',
        'Pin Count': 'pin_count',
        'Pins': 'pin_count',
        'Flash': 'flash_kb',
        'Flash Memory': 'flash_kb',
        'Flash (KB)': 'flash_kb',
        'RAM': 'ram_kb',
        'RAM (KB)': 'ram_kb',
        'SRAM': 'ram_kb',
        'Memory': 'memory_kb',
        'Total Memory': 'memory_kb',
        'Speed': 'cpu_speed_mhz',
        'Frequency': 'cpu_speed_mhz',
        'Max Frequency': 'cpu_speed_mhz',
        'Max Speed': 'cpu_speed_mhz',
        'Operating Frequency': 'cpu_speed_mhz'
    }

    for index, row in df.iterrows():
        try:
            # Find part number column
            part_number = None
            for col in ['Part Number', 'Part', 'Device', 'Product']:
                if col in row and pd.notna(row[col]):
                    part_number = str(row[col]).strip()
                    break

            if not part_number:
                print(f"Row {index}: No part number found, skipping")
                skipped += 1
                continue

            # Check if part already exists
            existing_part = session.query(MicrocontrollerPart).filter_by(
                part_number=part_number
            ).first()

            # Extract data from row
            part_data = {
                'manufacturer': 'NXP',
                'part_number': part_number
            }

            # Extract family/series
            for col in ['Family', 'Series', 'Product Family']:
                if col in row and pd.notna(row[col]):
                    part_data['family'] = str(row[col]).strip()
                    break

            # Extract pin count from GPIO column
            pin_count = None
            if 'GPIO' in row and pd.notna(row['GPIO']):
                try:
                    # GPIO column should contain a number
                    pin_count = int(float(str(row['GPIO']).replace(',', '')))
                    part_data['pin_count'] = pin_count
                except:
                    pass

            # Fallback to other columns if GPIO not found
            if not pin_count:
                for col in ['Pin Count', 'Pins', 'Pin']:
                    if col in row and pd.notna(row[col]):
                        try:
                            pin_count = int(float(str(row[col]).replace(',', '')))
                            if pin_count:
                                part_data['pin_count'] = pin_count
                                break
                        except:
                            pass

            # Extract memory values
            for col in df.columns:
                col_lower = col.lower()

                if 'flash' in col_lower and pd.notna(row[col]):
                    flash = parse_memory(row[col])
                    if flash:
                        part_data['flash_kb'] = flash

                elif ('ram' in col_lower or 'sram' in col_lower) and pd.notna(row[col]):
                    ram = parse_memory(row[col])
                    if ram:
                        part_data['ram_kb'] = ram

                elif ('speed' in col_lower or 'freq' in col_lower or 'mhz' in col_lower) and pd.notna(row[col]):
                    speed = parse_speed(row[col])
                    if speed:
                        part_data['cpu_speed_mhz'] = speed

                elif 'core' in col_lower and pd.notna(row[col]):
                    part_data['core_type'] = str(row[col]).strip()

                elif 'package' in col_lower and pd.notna(row[col]):
                    part_data['package_type'] = str(row[col]).strip()
                    # Also try to extract pin count from package if not found yet
                    if 'pin_count' not in part_data:
                        pins = parse_pin_count(row[col])
                        if pins:
                            part_data['pin_count'] = pins

            # Calculate total memory if we have flash and ram
            if 'flash_kb' in part_data and 'ram_kb' in part_data:
                part_data['memory_kb'] = part_data['flash_kb'] + part_data['ram_kb']
            elif 'flash_kb' in part_data:
                part_data['memory_kb'] = part_data['flash_kb']
            elif 'ram_kb' in part_data:
                part_data['memory_kb'] = part_data['ram_kb']

            # Skip if we don't have minimum required fields
            if 'pin_count' not in part_data or 'memory_kb' not in part_data:
                print(f"Row {index}: Missing pin count or memory for {part_number}, skipping")
                skipped += 1
                continue

            if existing_part:
                # Update existing part
                for key, value in part_data.items():
                    if value is not None:
                        setattr(existing_part, key, value)
                existing_part.updated_at = datetime.utcnow()
                updated += 1
                print(f"Updated: {part_number}")
            else:
                # Create new part
                new_part = MicrocontrollerPart(**part_data)
                session.add(new_part)
                imported += 1
                print(f"Imported: {part_number} - {part_data.get('pin_count')} pins, {part_data.get('memory_kb')} KB")

        except Exception as e:
            print(f"Error processing row {index}: {e}")
            continue

    # Commit changes
    session.commit()
    session.close()

    print(f"\n=== Import Summary ===")
    print(f"Imported: {imported} new parts")
    print(f"Updated: {updated} existing parts")
    print(f"Skipped: {skipped} rows")

    return imported, updated, skipped

if __name__ == '__main__':
    import sys

    filepath = 'NXPProductSelectorResults.xls'
    if len(sys.argv) > 1:
        filepath = sys.argv[1]

    import_nxp_excel(filepath)