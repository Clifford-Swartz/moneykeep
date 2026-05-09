#!/usr/bin/env python3
"""
Import STM microcontroller parts from Excel file downloaded from STM website.
Handles STM-specific column naming and formatting.
"""

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from social_media_monitor.src.database.models import Base, MicrocontrollerPart
from datetime import datetime
import re

def parse_memory(memory_str):
    """Parse memory strings to KB value."""
    if pd.isna(memory_str) or memory_str == '-':
        return None

    memory_str = str(memory_str).strip()

    # Try to extract just numbers
    numbers = re.findall(r'\d+', memory_str)
    if numbers:
        return float(numbers[0])

    return None

def parse_speed(speed_str):
    """Parse speed strings to MHz value."""
    if pd.isna(speed_str) or speed_str == '-':
        return None

    speed_str = str(speed_str).strip()

    # Extract number
    match = re.search(r'(\d+\.?\d*)', speed_str)
    if match:
        return float(match.group(1))

    return None

def import_stm_excel(filepath='STM Params.xlsx', db_url='sqlite:///social_media_monitor/data/social_media_monitor.db'):
    """Import STM parts from Excel file."""

    print(f"Reading STM Excel file: {filepath}")

    # Read the raw Excel file first
    df_raw = pd.read_excel(filepath, sheet_name=0)

    # Headers are in row 8 (0-indexed)
    headers = df_raw.iloc[8].tolist()

    # Data starts from row 9
    df = df_raw.iloc[9:].reset_index(drop=True)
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
            # Extract part number
            part_number = row.get('Part Number')
            if pd.isna(part_number) or not str(part_number).strip():
                skipped += 1
                continue

            part_number = str(part_number).strip()

            # Check if part already exists
            existing_part = session.query(MicrocontrollerPart).filter_by(
                part_number=part_number
            ).first()

            # Extract data from row
            part_data = {
                'manufacturer': 'STMicroelectronics',
                'part_number': part_number
            }

            # Extract family from part number (e.g., STM32F103 -> STM32F1)
            family_match = re.match(r'(STM\d+[A-Z]\d)', part_number)
            if family_match:
                part_data['family'] = family_match.group(1)

            # Extract pin count from "Package Pin Count" column
            pin_count = row.get('Package Pin Count')
            if pd.notna(pin_count):
                try:
                    part_data['pin_count'] = int(float(str(pin_count).replace(',', '')))
                except:
                    pass

            # Extract memory values
            flash = row.get('Flash Size (kB) (Prog)')
            if pd.notna(flash):
                flash_kb = parse_memory(flash)
                if flash_kb:
                    part_data['flash_kb'] = flash_kb

            ram = row.get('RAM Size (kB)')
            if pd.notna(ram):
                ram_kb = parse_memory(ram)
                if ram_kb:
                    part_data['ram_kb'] = ram_kb

            # Calculate total memory
            if 'flash_kb' in part_data and 'ram_kb' in part_data:
                part_data['memory_kb'] = part_data['flash_kb'] + part_data['ram_kb']
            elif 'flash_kb' in part_data:
                part_data['memory_kb'] = part_data['flash_kb']
            elif 'ram_kb' in part_data:
                part_data['memory_kb'] = part_data['ram_kb']

            # Extract CPU speed
            speed = row.get('Operating Frequency (MHz)')
            if pd.notna(speed):
                speed_mhz = parse_speed(speed)
                if speed_mhz:
                    part_data['cpu_speed_mhz'] = speed_mhz

            # Extract core type
            core = row.get('Core')
            if pd.notna(core):
                part_data['core_type'] = str(core).strip()

            # Extract package type
            package = row.get('Package')
            if pd.notna(package):
                part_data['package_type'] = str(package).strip()

            # Extract I/O count (similar to GPIO for NXP)
            ios = row.get('I/Os (High Current)')
            if pd.notna(ios):
                try:
                    # Sometimes this field has format like "140 (140)"
                    ios_str = str(ios)
                    ios_match = re.search(r'(\d+)', ios_str)
                    if ios_match:
                        part_data['pin_count'] = int(ios_match.group(1))
                except:
                    pass

            # Extract ADC info
            adc = row.get('A/D Converters: Total Number of A/D Converters')
            if pd.notna(adc):
                try:
                    adc_count = int(float(str(adc).replace(',', '')))
                    part_data['adc_channels'] = adc_count
                except:
                    pass

            # Extract timer info
            timers = row.get('GP Timers Total')
            if pd.notna(timers):
                try:
                    timer_count = int(float(str(timers).replace(',', '')))
                    part_data['timers'] = timer_count
                except:
                    pass

            # Marketing status
            status = row.get('Marketing Status')
            if pd.notna(status):
                status_str = str(status).strip().lower()
                if 'active' in status_str:
                    part_data['status'] = 'active'
                elif 'nrnd' in status_str or 'not recommended' in status_str:
                    part_data['status'] = 'discontinued'
                else:
                    part_data['status'] = status_str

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
                print(f"Imported: {part_number} - {part_data.get('pin_count')} I/Os, {part_data.get('memory_kb')} KB")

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

    filepath = 'STM Params.xlsx'
    if len(sys.argv) > 1:
        filepath = sys.argv[1]

    import_stm_excel(filepath)