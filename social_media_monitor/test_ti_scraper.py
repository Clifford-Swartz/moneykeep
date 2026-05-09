#!/usr/bin/env python3
"""
Test script for TI E2E forum scraping to verify selectors work
"""

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service
import time
import sys
from pathlib import Path

def test_ti_forum():
    """Test TI E2E forum scraping"""

    # Setup Chrome driver
    options = Options()
    # Don't use headless for debugging
    # options.add_argument('--headless')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--disable-gpu')
    options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')

    # Windows specific path handling
    if sys.platform == 'win32':
        driver_path = ChromeDriverManager().install()
        if '/' in driver_path:
            driver_dir = driver_path.replace('/', '\\')
            driver_path = str(Path(driver_dir).parent / 'chromedriver.exe')
        service = Service(driver_path)
    else:
        service = Service(ChromeDriverManager().install())

    driver = webdriver.Chrome(service=service, options=options)
    wait = WebDriverWait(driver, 15)

    try:
        # Navigate to MSP430 forum
        url = "https://e2e.ti.com/support/microcontrollers/msp-low-power-microcontrollers-group/msp430/f/msp-low-power-microcontroller-forum"
        print(f"Navigating to: {url}")
        driver.get(url)

        # Wait for the page to load
        time.sleep(5)

        # Debug: Print page title to verify we're on the right page
        print(f"Page title: {driver.title}")

        # Debug: Check what elements are present
        print("Checking for various elements...")

        # Try different selectors to see what works
        selectors_to_try = [
            "table.lia-list-wide",
            "div.lia-message-list",
            "div.MessageList",
            "tr.lia-list-row",
            ".lia-component-messages-widget",
            "div[id*='message-list']"
        ]

        for selector in selectors_to_try:
            try:
                elements = driver.find_elements(By.CSS_SELECTOR, selector)
                if elements:
                    print(f"  Found {len(elements)} elements matching '{selector}'")
            except:
                print(f"  No elements found for '{selector}'")

        # Wait for the forum table to be present
        print("Waiting for forum content to load...")
        try:
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "table.lia-list-wide")))
        except:
            print("Table not found, trying alternative selector...")
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "tr.lia-list-row")))

        # Find post rows - they are tr elements with class lia-list-row
        print("Looking for post rows...")
        post_rows = driver.find_elements(By.CSS_SELECTOR, "tr.lia-list-row")
        print(f"Found {len(post_rows)} post rows")

        # Extract data from first few posts
        for i, row in enumerate(post_rows[:3]):
            print(f"\nPost {i+1}:")

            # Find title
            try:
                title_elem = row.find_element(By.CSS_SELECTOR, "a.page-link.lia-link-navigation")
                title = title_elem.text.strip()
                url = title_elem.get_attribute('href')
                print(f"  Title: {title}")
                print(f"  URL: {url}")
            except Exception as e:
                print(f"  Title error: {str(e)}")

            # Find author
            try:
                author_elem = row.find_element(By.CSS_SELECTOR, "a.lia-user-name-link")
                author = author_elem.text.strip()
                print(f"  Author: {author}")
            except Exception as e:
                print(f"  Author error: {str(e)}")

            # Find date
            try:
                date_elem = row.find_element(By.CSS_SELECTOR, "span.local-date")
                date = date_elem.text.strip()
                print(f"  Date: {date}")
            except Exception as e:
                print(f"  Date error: {str(e)}")

            # Find replies/views
            try:
                info_area = row.find_element(By.CSS_SELECTOR, ".lia-info-area")
                info_text = info_area.text
                print(f"  Info: {info_text}")
            except Exception as e:
                print(f"  Info error: {str(e)}")

        print("\nTest completed successfully!")

    except Exception as e:
        print(f"Error during test: {str(e)}")

    finally:
        driver.quit()

if __name__ == "__main__":
    test_ti_forum()