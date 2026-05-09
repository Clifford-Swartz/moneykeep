#!/usr/bin/env python3
"""
Import TI (Texas Instruments) microcontroller parts from Excel file.
Handles TI-specific format with:
- Headers at row 11
- Comma-separated pin counts
- Memory values embedded in Description text
"""

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from social_media_monitor.src.database.models import Base, MicrocontrollerPart
from datetime import datetime
import re

def extract_memory_from_description(desc_str):
    """Extract flash and RAM values from TI description text."""
    if pd.isna(desc_str):
        return None, None

    desc_str = str(desc_str).upper()

    # Extract Flash memory
    # Look for patterns like "256KB FLASH", "1MB FLASH", "512-KB Flash"
    flash_patterns = [
        r'(\d+(?:\.\d+)?)\s*-?\s*KB\s+FLASH',
        r'(\d+(?:\.\d+)?)\s*-?\s*MB\s+FLASH',
        r'(\d+)K\s+FLASH',
        r'FLASH\s*[:=]\s*(\d+)\s*KB',
        r'(\d+)\s*KB\s+PROGRAM',
    ]

    flash_kb = None
    for pattern in flash_patterns:
        match = re.search(pattern, desc_str)
        if match:
            value = float(match.group(1))
            if 'MB' in pattern:
                flash_kb = value * 1024
            elif 'K FLASH' in pattern:
                flash_kb = value
            else:
                flash_kb = value
            break

    # Extract RAM/SRAM memory
    # Look for patterns like "32KB RAM", "64KB SRAM", "128-KB SRAM"
    ram_patterns = [
        r'(\d+(?:\.\d+)?)\s*-?\s*KB\s+(?:S?RAM|MEMORY)',
        r'(\d+(?:\.\d+)?)\s*-?\s*MB\s+(?:S?RAM|MEMORY)',
        r'(\d+)K\s+(?:S?RAM)',
        r'(?:S?RAM)\s*[:=]\s*(\d+)\s*KB',
    ]

    ram_kb = None
    for pattern in ram_patterns:
        match = re.search(pattern, desc_str)
        if match:
            value = float(match.group(1))
            if 'MB' in pattern:
                ram_kb = value * 1024
            elif 'K ' in pattern:
                ram_kb = value
            else:
                ram_kb = value
            break

    return flash_kb, ram_kb

def parse_speed_from_description(desc_str):
    """Extract CPU speed from description."""
    if pd.isna(desc_str):
        return None

    desc_str = str(desc_str).upper()

    # Look for patterns like "48MHz", "120 MHz", "80-MHz"
    speed_patterns = [
        r'(\d+)\s*-?\s*MHZ',
        r'UP\s+TO\s+(\d+)\s*MHZ',
        r'(\d+)\s*MHZ\s+(?:CPU|PROCESSOR|CORE)',
    ]

    for pattern in speed_patterns:
        match = re.search(pattern, desc_str)
        if match:
            return float(match.group(1))

    return None

def import_ti_excel(filepath='TI Params.xlsx', db_url='sqlite:///social_media_monitor/data/social_media_monitor.db'):
    """Import TI parts from Excel file."""

    print(f"Reading TI Excel file: {filepath}")

    # Read the raw Excel file
    df_raw = pd.read_excel(filepath, sheet_name=0)

    # Headers are at row 10 (0-indexed would be row 9)
    headers = df_raw.iloc[9].tolist()

    # Data starts from row 11 (0-indexed row 10)
    df = df_raw.iloc[10:].reset_index(drop=True)
    df.columns = headers

    print(f"Found {len(df)} rows")
    print(f"Columns: {list(df.columns[:10])}")

    # Connect to database
    engine = create_engine(db_url)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    imported = 0
    updated = 0
    skipped = 0

    for index, row in df.iterrows():
        try:
            # Extract part number - TI uses 'Product or Part number' column
            part_number = row.get('Product or Part number')
            if pd.isna(part_number) or not str(part_number).strip():
                skipped += 1
                continue

            part_number = str(part_number).strip()

            # Extract description for memory parsing
            description = row.get('Description')

            # Extract pin counts - handle comma-separated values or single integers
            pin_counts_raw = row.get('Pin count')  # Column name is lowercase
            if pd.isna(pin_counts_raw):
                print(f"Row {index}: No pin count for {part_number}, skipping")
                skipped += 1
                continue

            # Parse pin counts (could be integer like 32 or string like "48, 64, 80")
            pin_counts = []

            if isinstance(pin_counts_raw, (int, float)):
                # Single pin count as number
                pin_counts.append(int(pin_counts_raw))
            else:
                # Multiple pin counts as comma-separated string
                pin_counts_str = str(pin_counts_raw).replace(' ', '')
                for pin_str in pin_counts_str.split(','):
                    try:
                        pin_count = int(float(pin_str))
                        pin_counts.append(pin_count)
                    except ValueError:
                        continue

            if not pin_counts:
                print(f"Row {index}: Could not parse pin counts for {part_number}, skipping")
                skipped += 1
                continue

            # Extract memory from description
            flash_kb, ram_kb = extract_memory_from_description(description)

            # Calculate total memory
            memory_kb = None
            if flash_kb and ram_kb:
                memory_kb = flash_kb + ram_kb
            elif flash_kb:
                memory_kb = flash_kb
            elif ram_kb:
                memory_kb = ram_kb

            if not memory_kb:
                print(f"Row {index}: Could not extract memory for {part_number} from description, skipping")
                skipped += 1
                continue

            # Extract CPU speed from description
            cpu_speed = parse_speed_from_description(description)

            # Extract family from part number (e.g., MSP430, CC2652, TM4C)
            family_patterns = [
                r'^(MSP\d+)',      # MSP430, MSP432
                r'^(CC\d+)',       # CC2652, CC1352
                r'^(TM4C\d+)',     # TM4C123, TM4C129
                r'^(TMS\d+)',      # TMS320
                r'^(SM\d+)',       # SM320
                r'^(LM\d+)',       # LM3S, LM4F
            ]

            family = None
            for pattern in family_patterns:
                match = re.match(pattern, part_number, re.IGNORECASE)
                if match:
                    family = match.group(1)
                    break

            # Process each pin count variant as a separate part entry
            for pin_count in pin_counts:
                # Create unique part number with pin count suffix if multiple variants
                if len(pin_counts) > 1:
                    unique_part_number = f"{part_number}_{pin_count}PIN"
                else:
                    unique_part_number = part_number

                # Check if part already exists
                existing_part = session.query(MicrocontrollerPart).filter_by(
                    part_number=unique_part_number
                ).first()

                # Build part data
                part_data = {
                    'manufacturer': 'Texas Instruments',
                    'part_number': unique_part_number,
                    'pin_count': pin_count,
                    'memory_kb': memory_kb
                }

                if family:
                    part_data['family'] = family

                if flash_kb:
                    part_data['flash_kb'] = flash_kb

                if ram_kb:
                    part_data['ram_kb'] = ram_kb

                if cpu_speed:
                    part_data['cpu_speed_mhz'] = cpu_speed

                # Extract package type if available
                package = row.get('Package')
                if pd.notna(package):
                    part_data['package_type'] = str(package).strip()

                # Extract core type from description
                if pd.notna(description):
                    desc_upper = str(description).upper()
                    if 'CORTEX-M4' in desc_upper:
                        part_data['core_type'] = 'Cortex-M4'
                    elif 'CORTEX-M3' in desc_upper:
                        part_data['core_type'] = 'Cortex-M3'
                    elif 'CORTEX-M0+' in desc_upper:
                        part_data['core_type'] = 'Cortex-M0+'
                    elif 'CORTEX-M0' in desc_upper:
                        part_data['core_type'] = 'Cortex-M0'
                    elif 'ARM926' in desc_upper:
                        part_data['core_type'] = 'ARM926'
                    elif 'MSP430' in desc_upper:
                        part_data['core_type'] = 'MSP430'
                    elif 'C28X' in desc_upper or 'C2000' in desc_upper:
                        part_data['core_type'] = 'C28x'

                # Check for wireless features
                if pd.notna(description):
                    desc_lower = str(description).lower()
                    if 'wi-fi' in desc_lower or 'wifi' in desc_lower or '802.11' in desc_lower:
                        part_data['has_wifi'] = True
                    if 'bluetooth' in desc_lower or 'ble' in desc_lower or 'bt5' in desc_lower:
                        part_data['has_bluetooth'] = True
                    if 'usb' in desc_lower:
                        part_data['has_usb'] = True

                if existing_part:
                    # Update existing part
                    for key, value in part_data.items():
                        if value is not None:
                            setattr(existing_part, key, value)
                    existing_part.updated_at = datetime.utcnow()
                    updated += 1
                    print(f"Updated: {unique_part_number}")
                else:
                    # Create new part
                    new_part = MicrocontrollerPart(**part_data)
                    session.add(new_part)
                    imported += 1
                    print(f"Imported: {unique_part_number} - {pin_count} pins, {memory_kb:.1f} KB")

        except Exception as e:
            print(f"Error processing row {index}: {e}")
            skipped += 1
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

    filepath = 'TI Params.xlsx'
    if len(sys.argv) > 1:
        filepath = sys.argv[1]

    import_ti_excel(filepath)