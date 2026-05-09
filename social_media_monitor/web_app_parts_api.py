# Fixed parts API endpoints - to be inserted into web_app.py

@app.get("/api/parts")
async def get_parts():
    """Get all microcontroller parts."""
    try:
        with get_session() as session:
            parts = session.query(MicrocontrollerPart).order_by(
                MicrocontrollerPart.manufacturer,
                MicrocontrollerPart.part_number
            ).all()

            return [
                {
                    "id": part.id,
                    "manufacturer": part.manufacturer,
                    "part_number": part.part_number,
                    "family": part.family,
                    "pin_count": part.pin_count,
                    "memory_kb": part.memory_kb,
                    "flash_kb": part.flash_kb,
                    "ram_kb": part.ram_kb,
                    "cpu_speed_mhz": part.cpu_speed_mhz,
                    "core_type": part.core_type,
                    "has_wifi": part.has_wifi,
                    "has_bluetooth": part.has_bluetooth,
                    "has_usb": part.has_usb,
                    "package_type": part.package_type
                }
                for part in parts
            ]
    except Exception as e:
        logger.error(f"Error fetching parts: {e}")
        raise HTTPException(status_code=500, detail="Error fetching parts")

@app.post("/api/parts")
async def create_or_update_part(part_data: Dict[str, Any]):
    """Create or update a microcontroller part."""
    try:
        with get_session() as session:
            # Check if part exists
            existing_part = session.query(MicrocontrollerPart).filter_by(
                part_number=part_data.get('part_number')
            ).first()

            if existing_part:
                # Update existing part
                for key, value in part_data.items():
                    if hasattr(existing_part, key):
                        setattr(existing_part, key, value)
                existing_part.updated_at = datetime.utcnow()
            else:
                # Create new part
                new_part = MicrocontrollerPart(**part_data)
                session.add(new_part)

            session.commit()
            return {"status": "success"}

    except Exception as e:
        logger.error(f"Error saving part: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/parts/{part_number}")
async def delete_part(part_number: str):
    """Delete a microcontroller part."""
    try:
        with get_session() as session:
            part = session.query(MicrocontrollerPart).filter_by(
                part_number=part_number
            ).first()

            if not part:
                raise HTTPException(status_code=404, detail="Part not found")

            session.delete(part)
            session.commit()
            return {"status": "success"}

    except Exception as e:
        logger.error(f"Error deleting part: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/parts/stats")
async def get_parts_stats():
    """Get statistics about parts in database."""
    try:
        with get_session() as session:
            total_parts = session.query(MicrocontrollerPart).count()

            # Count by manufacturer
            mfg_counts = session.query(
                MicrocontrollerPart.manufacturer,
                func.count(MicrocontrollerPart.id)
            ).group_by(MicrocontrollerPart.manufacturer).all()

            by_manufacturer = {mfg: count for mfg, count in mfg_counts}

            return {
                "total_parts": total_parts,
                "manufacturers": len(by_manufacturer),
                "by_manufacturer": by_manufacturer
            }

    except Exception as e:
        logger.error(f"Error fetching stats: {e}")
        raise HTTPException(status_code=500, detail="Error fetching stats")

@app.post("/api/parts/import")
async def import_parts(file: UploadFile = File(...)):
    """Import parts from CSV or JSON file."""
    try:
        import csv
        import json
        from io import StringIO

        content = await file.read()
        content_str = content.decode('utf-8')

        imported = 0
        updated = 0

        with get_session() as session:
            if file.filename.endswith('.csv'):
                # Parse CSV
                reader = csv.DictReader(StringIO(content_str))

                for row in reader:
                    # Check if part exists
                    existing = session.query(MicrocontrollerPart).filter_by(
                        part_number=row.get('part_number')
                    ).first()

                    if existing:
                        # Update
                        for key, value in row.items():
                            if hasattr(existing, key) and value:
                                # Convert types
                                if key.startswith('has_'):
                                    value = value.lower() in ('true', '1', 'yes')
                                elif key in ['pin_count', 'bit_width', 'adc_channels', 'dac_channels',
                                           'uart_count', 'spi_count', 'i2c_count', 'timers']:
                                    value = int(value) if value else None
                                elif key in ['memory_kb', 'flash_kb', 'ram_kb', 'eeprom_kb',
                                           'cpu_speed_mhz', 'unit_price_usd']:
                                    value = float(value) if value else None

                                setattr(existing, key, value)
                        updated += 1
                    else:
                        # Create new
                        part_data = {}
                        for key, value in row.items():
                            if value:
                                if key.startswith('has_'):
                                    part_data[key] = value.lower() in ('true', '1', 'yes')
                                elif key in ['pin_count', 'bit_width', 'adc_channels', 'dac_channels',
                                           'uart_count', 'spi_count', 'i2c_count', 'timers']:
                                    part_data[key] = int(value)
                                elif key in ['memory_kb', 'flash_kb', 'ram_kb', 'eeprom_kb',
                                           'cpu_speed_mhz', 'unit_price_usd']:
                                    part_data[key] = float(value)
                                else:
                                    part_data[key] = value

                        new_part = MicrocontrollerPart(**part_data)
                        session.add(new_part)
                        imported += 1

            elif file.filename.endswith('.json'):
                # Parse JSON
                data = json.loads(content_str)
                parts = data if isinstance(data, list) else data.get('parts', [])

                for part_data in parts:
                    existing = session.query(MicrocontrollerPart).filter_by(
                        part_number=part_data.get('part_number')
                    ).first()

                    if existing:
                        for key, value in part_data.items():
                            if hasattr(existing, key) and value is not None:
                                setattr(existing, key, value)
                        updated += 1
                    else:
                        new_part = MicrocontrollerPart(**part_data)
                        session.add(new_part)
                        imported += 1

            session.commit()
            return {"imported": imported, "updated": updated}

    except Exception as e:
        logger.error(f"Import error: {e}")
        raise HTTPException(status_code=500, detail=str(e))