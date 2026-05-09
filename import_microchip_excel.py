#!/usr/bin/env python3
"""
Import Microchip microcontroller parts from Excel file downloaded from Microchip website.
Handles Microchip-specific column naming and formatting.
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
    try:
        # Handle cases like "256" or "256.0"
        return float(memory_str)
    except:
        # Extract number from string
        numbers = re.findall(r'\d+\.?\d*', memory_str)
        if numbers:
            return float(numbers[0])

    return None

def parse_speed(speed_str):
    """Parse speed strings to MHz value."""
    if pd.isna(speed_str) or speed_str == '-':
        return None

    speed_str = str(speed_str).strip()

    # Extract number
    try:
        return float(speed_str)
    except:
        match = re.search(r'(\d+\.?\d*)', speed_str)
        if match:
            return float(match.group(1))

    return None

def import_microchip_excel(filepath='Microchip Params.xlsx', db_url='sqlite:///social_media_monitor/data/social_media_monitor.db'):
    """Import Microchip parts from Excel file."""

    print(f"Reading Microchip Excel file: {filepath}")

    # Read Excel file directly - Microchip format has headers in first row
    df = pd.read_excel(filepath, sheet_name=0)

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
            # Extract part number from 'Product' column
            part_number = row.get('Product')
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
                'manufacturer': 'Microchip',
                'part_number': part_number
            }

            # Extract family from part number (e.g., PIC32CM -> PIC32, ATmega328 -> ATmega)
            family_patterns = [
                r'^(PIC\d+[A-Z]+)',   # PIC32CM, PIC18F, etc.
                r'^(dsPIC\d+[A-Z]+)',  # dsPIC33
                r'^(AT[a-z]+\d*)',     # ATmega, ATtiny, ATxmega
                r'^(AVR\d+[A-Z]+)',    # AVR64DD
                r'^(SAM[A-Z]\d+)',     # SAMD21, SAME70
            ]

            for pattern in family_patterns:
                match = re.match(pattern, part_number, re.IGNORECASE)
                if match:
                    part_data['family'] = match.group(1)
                    break

            # Extract pin count - prefer I/O Pins Max, fallback to Pincount
            io_pins = row.get('I/O Pins Max')
            pincount = row.get('Pincount')

            if pd.notna(io_pins):
                try:
                    part_data['pin_count'] = int(float(str(io_pins).replace(',', '')))
                except:
                    pass

            # Fallback to Pincount if I/O Pins Max is not available
            if 'pin_count' not in part_data and pd.notna(pincount):
                try:
                    part_data['pin_count'] = int(float(str(pincount).replace(',', '')))
                except:
                    pass

            # Extract memory values
            # Program Memory (Flash)
            program_mem = row.get('Program Memory size (KB)')
            if pd.notna(program_mem):
                flash_kb = parse_memory(program_mem)
                if flash_kb:
                    part_data['flash_kb'] = flash_kb

            # Auxiliary Flash (additional flash)
            aux_flash = row.get('Auxiliary Flash (KB)')
            if pd.notna(aux_flash):
                aux_flash_kb = parse_memory(aux_flash)
                if aux_flash_kb and 'flash_kb' in part_data:
                    # Add auxiliary flash to main flash
                    part_data['flash_kb'] += aux_flash_kb
                elif aux_flash_kb:
                    part_data['flash_kb'] = aux_flash_kb

            # RAM
            ram = row.get('RAM KB (kilobyte)')
            if pd.notna(ram):
                ram_kb = parse_memory(ram)
                if ram_kb:
                    part_data['ram_kb'] = ram_kb

            # Calculate total memory (Flash + RAM)
            if 'flash_kb' in part_data and 'ram_kb' in part_data:
                part_data['memory_kb'] = part_data['flash_kb'] + part_data['ram_kb']
            elif 'flash_kb' in part_data:
                part_data['memory_kb'] = part_data['flash_kb']
            elif 'ram_kb' in part_data:
                part_data['memory_kb'] = part_data['ram_kb']

            # Extract CPU speed
            speed = row.get('CPU Speed Max MHz (megahertz)')
            if pd.notna(speed):
                speed_mhz = parse_speed(speed)
                if speed_mhz:
                    part_data['cpu_speed_mhz'] = speed_mhz

            # Extract CPU/Core type
            cpu = row.get('CPU')
            if pd.notna(cpu):
                part_data['core_type'] = str(cpu).strip()

            # Extract package info
            packages = row.get('Packages')
            if pd.notna(packages):
                part_data['package_type'] = str(packages).strip()

            # Extract peripheral counts
            # I2C
            i2c = row.get('I2C')
            if pd.notna(i2c):
                try:
                    part_data['i2c_count'] = int(float(str(i2c).replace(',', '')))
                except:
                    pass

            # SPI
            spi = row.get('SPI')
            if pd.notna(spi):
                try:
                    part_data['spi_count'] = int(float(str(spi).replace(',', '')))
                except:
                    pass

            # UART
            uart = row.get('U(S)ART')
            if pd.notna(uart):
                try:
                    part_data['uart_count'] = int(float(str(uart).replace(',', '')))
                except:
                    pass

            # ADC
            adc = row.get('Number of ADCs')
            if pd.notna(adc):
                try:
                    part_data['adc_channels'] = int(float(str(adc).replace(',', '')))
                except:
                    pass

            # Timers
            timers = row.get('16-bit Timers')
            if pd.notna(timers):
                try:
                    part_data['timers'] = int(float(str(timers).replace(',', '')))
                except:
                    pass

            # Pricing (5k quantity)
            price = row.get('5k Pricing')
            if pd.notna(price):
                try:
                    # Remove $ sign and parse
                    price_str = str(price).replace('$', '').strip()
                    part_data['unit_price_usd'] = float(price_str)
                except:
                    pass

            # Skip if we don't have minimum required fields
            if 'pin_count' not in part_data:
                print(f"Row {index}: Missing pin count for {part_number}, skipping")
                skipped += 1
                continue

            if 'memory_kb' not in part_data:
                print(f"Row {index}: Missing memory for {part_number}, skipping")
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

    filepath = 'Microchip Params.xlsx'
    if len(sys.argv) > 1:
        filepath = sys.argv[1]

    import_microchip_excel(filepath)