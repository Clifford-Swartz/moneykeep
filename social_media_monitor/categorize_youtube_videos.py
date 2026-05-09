"""
Categorize YouTube videos based on their channel/author
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post, Platform

def categorize_youtube_videos():
    """
    Categorize YouTube videos as microchip, competitor, both, or none
    based on the channel/author
    """

    # Define channel categorizations
    microchip_channels = [
        'Microchip Technology',
        'Microchip Makes',
        '@MicrochipTechnology'
    ]

    competitor_channels = {
        'stm': ['STMicroelectronics', '@STMicroelectronics'],
        'espressif': ['Espressif Systems', '@EspressifSystems'],
        'nordic': ['Nordic Semiconductor', '@NordicSemi'],
        'ti': ['Texas Instruments', '@TexasInstruments'],
        'nxp': ['NXP Semiconductors', '@NXPSemi'],
        'infineon': ['Infineon Technologies', '@InfineonTech'],
        'renesas': ['Renesas Electronics', '@RenesasElectronics'],
        'analog': ['Analog Devices', '@AnalogDevices'],
        'silicon_labs': ['Silicon Labs', '@SiliconLabs'],
        'raspberry': ['Raspberry Pi', '@RaspberryPi']
    }

    # Electronics content creators (could discuss any brand)
    general_creators = [
        'Andreas Spiess', 'ElectroBOOM', 'Ben Eater', 'EEVblog',
        'GreatScott!', 'Adafruit Industries', 'SparkFun Electronics',
        "Phil's Lab", 'Electronoobs', 'DroneBot Workshop', 'Robert Feranec',
        'DigiKey', 'element14', 'ControllersTech', 'Rui Santos',
        'TechSplicit', 'MicroType Engineering', 'mitxela', 'Marco Reps',
        'atomic14', 'Altium Academy'
    ]

    with get_session() as session:
        # Get YouTube platform
        youtube = session.query(Platform).filter_by(name='YouTube').first()

        if not youtube:
            print("YouTube platform not found!")
            return

        # Get all YouTube videos
        videos = session.query(Post).filter_by(platform_id=youtube.id).all()

        print(f"Found {len(videos)} YouTube videos to categorize")

        microchip_count = 0
        competitor_count = 0
        both_count = 0
        general_count = 0

        for video in videos:
            # Handle Author object or string
            if hasattr(video.author, 'name'):
                author = video.author.name if video.author.name else ''
            else:
                author = str(video.author) if video.author else ''

            title = video.title if video.title else ''
            content = video.content if video.content else ''

            # Check if it's from Microchip channel
            is_microchip = any(channel.lower() in author.lower() for channel in microchip_channels)

            # Check if it's from a competitor channel
            is_competitor = False
            competitor_name = None
            for comp, channels in competitor_channels.items():
                if any(channel.lower() in author.lower() for channel in channels):
                    is_competitor = True
                    competitor_name = comp
                    break

            # Check if it's from general electronics creators
            is_general = any(creator.lower() in author.lower() for creator in general_creators)

            # Determine category
            if is_microchip:
                video.dashboard_category = 'microchip'
                microchip_count += 1
            elif is_competitor:
                video.dashboard_category = 'competitor'
                competitor_count += 1
            elif is_general:
                # For general creators, check content for mentions
                combined = (title + ' ' + content).lower()

                # Check for Microchip products in content
                microchip_keywords = ['pic', 'avr', 'atmega', 'attiny', 'atmel', 'mplab', 'microchip']
                has_microchip = any(kw in combined for kw in microchip_keywords)

                # Check for competitor products
                competitor_keywords = ['stm32', 'esp32', 'esp8266', 'nrf52', 'msp430', 'raspberry pi', 'rp2040']
                has_competitor = any(kw in combined for kw in competitor_keywords)

                if has_microchip and has_competitor:
                    video.dashboard_category = 'both'
                    both_count += 1
                elif has_microchip:
                    video.dashboard_category = 'microchip'
                    microchip_count += 1
                elif has_competitor:
                    video.dashboard_category = 'competitor'
                    competitor_count += 1
                else:
                    video.dashboard_category = 'both'  # General electronics content
                    general_count += 1
            else:
                video.dashboard_category = 'none'

        session.commit()

        print(f"\nCategorization complete:")
        print(f"  Microchip: {microchip_count}")
        print(f"  Competitor: {competitor_count}")
        print(f"  Both: {both_count}")
        print(f"  General/Both: {general_count}")
        print(f"\nTotal categorized: {microchip_count + competitor_count + both_count + general_count}")

if __name__ == "__main__":
    categorize_youtube_videos()