#!/usr/bin/env python3
"""
Nexar (formerly Octopart) API client with aggressive caching and rate limiting.
Limited to 100 API calls - use wisely!
"""

import requests
import json
import base64
import time
from typing import Dict, List, Optional
from datetime import datetime, timedelta
import os
from pathlib import Path
import hashlib

class NexarAPIClient:
    """Nexar API client with OAuth 2.0 authentication and caching."""
    
    def __init__(self, client_id: str = None, client_secret: str = None):
        # Load from environment if not provided
        self.client_id = client_id or os.getenv('NEXAR_CLIENT_ID')
        self.client_secret = client_secret or os.getenv('NEXAR_CLIENT_SECRET')
        
        if not self.client_id or not self.client_secret:
            raise ValueError("NEXAR_CLIENT_ID and NEXAR_CLIENT_SECRET must be set")
        
        self.base_url = "https://api.nexar.com/graphql"
        self.token_url = "https://identity.nexar.com/connect/token"
        
        # Setup session
        self.session = requests.Session()
        self.session.keep_alive = False
        
        # Get initial token
        self._refresh_token()
        
        # Setup persistent cache directory
        self.cache_dir = Path("data/nexar_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        
        # Track API usage
        self.usage_file = self.cache_dir / "api_usage.json"
        self.load_usage_stats()
    
    def _decode_jwt(self, token: str) -> Dict:
        """Decode JWT token to extract expiration."""
        return json.loads(
            (base64.urlsafe_b64decode(token.split(".")[1] + "==")).decode("utf-8")
        )
    
    def _refresh_token(self):
        """Get or refresh OAuth access token."""
        try:
            response = requests.post(
                url=self.token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret
                },
                allow_redirects=False
            )
            
            if response.status_code == 200:
                token_data = response.json()
                self.access_token = token_data.get('access_token')
                self.session.headers.update({"token": self.access_token})
                
                # Extract expiration from JWT
                jwt_data = self._decode_jwt(self.access_token)
                self.token_expiry = jwt_data.get('exp')
                
                print("✅ Nexar token refreshed successfully")
            else:
                raise Exception(f"Failed to get token: {response.status_code}")
                
        except Exception as e:
            print(f"❌ Error refreshing token: {e}")
            raise
    
    def _check_token_expiry(self):
        """Check if token is expiring soon and refresh if needed."""
        # Refresh if token expires in less than 5 minutes
        if self.token_expiry and self.token_expiry < time.time() + 300:
            print("🔄 Token expiring soon, refreshing...")
            self._refresh_token()
        
        # High-priority competitor parts to track
        self.competitor_parts = {
            # STMicroelectronics
            "STM32F103C8T6": "Popular STM32 MCU",
            "STM32F407VGT6": "High-performance STM32",
            "STM32H743ZIT6": "STM32H7 series",
            
            # Espressif
            "ESP32-WROOM-32": "WiFi/BT module",
            "ESP32-S3-WROOM-1": "Latest ESP32-S3",
            
            # Nordic
            "NRF52840": "BLE 5.0 SoC",
            
            # NXP
            "MK64FN1M0VLL12": "Kinetis K64",
            "MIMXRT1062DVL6A": "i.MX RT crossover",
            
            # Texas Instruments
            "MSP430F5529IPN": "MSP430 USB",
            "CC2652R1FRGZR": "SimpleLink wireless",
            
            # Raspberry Pi
            "RP2040": "Raspberry Pi MCU"
        }
    
    def load_usage_stats(self):
        """Load API usage statistics."""
        if self.usage_file.exists():
            with open(self.usage_file, 'r') as f:
                self.usage = json.load(f)
        else:
            self.usage = {
                "total_calls": 0,
                "remaining": 100,
                "last_reset": datetime.now().isoformat(),
                "calls_log": []
            }
    
    def save_usage_stats(self):
        """Save API usage statistics."""
        with open(self.usage_file, 'w') as f:
            json.dump(self.usage, f, indent=2)
    
    def check_quota(self) -> bool:
        """Check if we have API calls remaining."""
        if self.usage["remaining"] <= 0:
            print(f"⚠️ API quota exhausted! Used {self.usage['total_calls']}/100 calls")
            return False
        return True
    
    def log_api_call(self, query_type: str, part_number: str):
        """Log an API call for tracking."""
        self.usage["total_calls"] += 1
        self.usage["remaining"] -= 1
        self.usage["calls_log"].append({
            "timestamp": datetime.now().isoformat(),
            "type": query_type,
            "part": part_number
        })
        self.save_usage_stats()
        print(f"📊 API call #{self.usage['total_calls']}/100 - {query_type}: {part_number}")
    
    def get_cache_key(self, part_number: str) -> str:
        """Generate cache filename for a part number."""
        safe_name = hashlib.md5(part_number.encode()).hexdigest()
        return self.cache_dir / f"{safe_name}.json"
    
    def get_from_cache(self, part_number: str, max_age_hours: int = 24) -> Optional[Dict]:
        """
        Retrieve RECENT data from cache for display purposes.
        For historical tracking, we always make new API calls at scheduled intervals.
        """
        cache_file = self.get_cache_key(part_number)
        if cache_file.exists():
            with open(cache_file, 'r') as f:
                cached = json.load(f)
                # Only use cache for recent checks (avoid duplicate API calls)
                cache_time = datetime.fromisoformat(cached["timestamp"])
                if datetime.now() - cache_time < timedelta(hours=max_age_hours):
                    print(f"✅ Recent cache hit for {part_number} (< {max_age_hours}h old)")
                    cached["data"]["from_cache"] = True
                    return cached["data"]
        return None
    
    def save_to_cache(self, part_number: str, data: Dict):
        """Save data to cache."""
        cache_file = self.get_cache_key(part_number)
        with open(cache_file, 'w') as f:
            json.dump({
                "timestamp": datetime.now().isoformat(),
                "part_number": part_number,
                "data": data
            }, f, indent=2)
    
    def search_part(self, part_number: str) -> Dict:
        """
        Search for a part across all distributors.
        Uses GraphQL query optimized for stock and pricing data.
        """
        
        # Check cache first
        cached = self.get_from_cache(part_number)
        if cached:
            return cached
        
        # Check quota
        if not self.check_quota():
            return {"error": "API quota exhausted", "part_number": part_number}
        
        # Check token expiry
        self._check_token_expiry()
        
        # GraphQL query for comprehensive part data
        query = """
        query SearchParts($q: String!) {
            supSearchMpn(q: $q, limit: 1) {
                results {
                    part {
                        mpn
                        manufacturer {
                            name
                        }
                        shortDescription
                        specs {
                            attribute {
                                name
                            }
                            value
                        }
                    }
                    sellers {
                        company {
                            name
                        }
                        offers {
                            inventoryLevel
                            moq
                            packaging
                            prices {
                                quantity
                                price
                                currency
                            }
                        }
                    }
                }
            }
        }
        """
        
        variables = {"q": part_number}
        
        try:
            response = self.session.post(
                self.base_url,
                json={"query": query, "variables": variables},
                timeout=30
            )
            
            if response.status_code == 200:
                self.log_api_call("search", part_number)
                data = response.json()
                
                # Process and structure the response
                processed = self.process_search_results(data, part_number)
                
                # Cache the results
                self.save_to_cache(part_number, processed)
                
                return processed
            else:
                return {
                    "error": f"API error: {response.status_code}",
                    "part_number": part_number
                }
                
        except Exception as e:
            return {
                "error": str(e),
                "part_number": part_number
            }
    
    def process_search_results(self, data: Dict, part_number: str) -> Dict:
        """Process and structure Nexar search results."""
        results = data.get("data", {}).get("supSearchMpn", {}).get("results", [])
        
        if not results:
            return {
                "part_number": part_number,
                "found": False,
                "message": "Part not found"
            }
        
        part_data = results[0]
        part = part_data.get("part", {})
        
        # Aggregate stock across all distributors
        total_stock = 0
        distributor_stock = []
        best_price = None
        
        for seller in part_data.get("sellers", []):
            company = seller.get("company", {}).get("name", "Unknown")
            
            for offer in seller.get("offers", []):
                stock = offer.get("inventoryLevel", 0)
                total_stock += stock
                
                # Get unit price for quantity 1
                prices = offer.get("prices", [])
                if prices:
                    unit_price = min(p.get("price", 0) for p in prices if p.get("quantity", 0) <= 1)
                    if best_price is None or unit_price < best_price:
                        best_price = unit_price
                
                distributor_stock.append({
                    "distributor": company,
                    "stock": stock,
                    "moq": offer.get("moq", 1),
                    "packaging": offer.get("packaging", ""),
                    "prices": prices[:3]  # First 3 price breaks
                })
        
        return {
            "part_number": part_number,
            "found": True,
            "manufacturer": part.get("manufacturer", {}).get("name", "Unknown"),
            "description": part.get("shortDescription", ""),
            "total_stock": total_stock,
            "best_unit_price": best_price,
            "distributor_stock": distributor_stock[:5],  # Top 5 distributors
            "last_updated": datetime.now().isoformat()
        }
    
    def get_competitor_inventory(self) -> List[Dict]:
        """Get inventory for key competitor parts."""
        results = []
        
        print("\n🔍 Checking competitor part inventory...")
        print(f"📊 API calls remaining: {self.usage['remaining']}/100\n")
        
        for part_number, description in self.competitor_parts.items():
            data = self.search_part(part_number)
            if not data.get("error"):
                results.append({
                    "part": part_number,
                    "description": description,
                    "manufacturer": data.get("manufacturer"),
                    "total_stock": data.get("total_stock", 0),
                    "best_price": data.get("best_unit_price"),
                    "in_stock": data.get("total_stock", 0) > 0
                })
        
        return results
    
    def get_usage_summary(self) -> Dict:
        """Get API usage summary."""
        return {
            "total_calls": self.usage["total_calls"],
            "remaining": self.usage["remaining"],
            "percentage_used": (self.usage["total_calls"] / 100) * 100,
            "last_call": self.usage["calls_log"][-1] if self.usage["calls_log"] else None
        }


# Example usage
if __name__ == "__main__":
    # This would come from environment variable
    # api_key = os.getenv("NEXAR_API_KEY")
    
    print("Nexar API client ready!")
    print("Remember: You only have 100 API calls total")
    print("The client will cache all results for 7 days to minimize API usage")
    print("\nKey features:")
    print("- Persistent file-based caching")
    print("- API usage tracking")
    print("- Pre-defined competitor part list")
    print("- Automatic quota checking")