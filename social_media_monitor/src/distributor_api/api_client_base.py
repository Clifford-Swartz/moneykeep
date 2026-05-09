#!/usr/bin/env python3
"""
Base class for distributor API clients.
Personal project for market intelligence and supply chain visibility.
"""

import requests
from typing import Dict, List, Optional
from datetime import datetime, timedelta
import json
from abc import ABC, abstractmethod

class DistributorAPIClient(ABC):
    """Base class for distributor API implementations."""
    
    def __init__(self, api_key: str, distributor_name: str):
        self.api_key = api_key
        self.distributor_name = distributor_name
        self.cache = {}
        self.cache_duration = timedelta(hours=1)  # Default 1 hour cache
        
    @abstractmethod
    def search_product(self, part_number: str) -> Dict:
        """Search for a product by part number."""
        pass
    
    @abstractmethod
    def get_stock_level(self, part_number: str) -> Dict:
        """Get current stock level for a part."""
        pass
    
    @abstractmethod
    def get_pricing(self, part_number: str, quantity: int = 1) -> Dict:
        """Get pricing information for a part."""
        pass
    
    def _is_cache_valid(self, cache_key: str) -> bool:
        """Check if cached data is still valid."""
        if cache_key not in self.cache:
            return False
        
        cached_time = self.cache[cache_key].get('timestamp')
        if not cached_time:
            return False
            
        return datetime.now() - cached_time < self.cache_duration
    
    def _get_from_cache(self, cache_key: str) -> Optional[Dict]:
        """Retrieve data from cache if valid."""
        if self._is_cache_valid(cache_key):
            return self.cache[cache_key].get('data')
        return None
    
    def _save_to_cache(self, cache_key: str, data: Dict):
        """Save data to cache with timestamp."""
        self.cache[cache_key] = {
            'data': data,
            'timestamp': datetime.now()
        }


class MouserAPIClient(DistributorAPIClient):
    """Mouser Electronics API client implementation."""
    
    def __init__(self, api_key: str):
        super().__init__(api_key, "Mouser")
        self.base_url = "https://api.mouser.com/api/v1"
        
    def search_product(self, part_number: str) -> Dict:
        """Search for products using Mouser's search API."""
        cache_key = f"mouser_search_{part_number}"
        cached = self._get_from_cache(cache_key)
        if cached:
            return cached
            
        url = f"{self.base_url}/search/partnumber"
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json"
        }
        
        payload = {
            "SearchByPartRequest": {
                "mouserPartNumber": part_number,
                "partSearchOptions": "exact"
            }
        }
        
        params = {"apiKey": self.api_key}
        
        try:
            response = requests.post(url, headers=headers, json=payload, params=params)
            response.raise_for_status()
            data = response.json()
            self._save_to_cache(cache_key, data)
            return data
        except requests.exceptions.RequestException as e:
            return {"error": str(e), "distributor": self.distributor_name}
    
    def get_stock_level(self, part_number: str) -> Dict:
        """Get stock level from search results."""
        search_results = self.search_product(part_number)
        
        if "error" in search_results:
            return search_results
            
        # Extract stock info from search results
        parts = search_results.get("SearchResults", {}).get("Parts", [])
        if parts:
            part = parts[0]  # Get first matching part
            return {
                "distributor": self.distributor_name,
                "part_number": part.get("ManufacturerPartNumber"),
                "manufacturer": part.get("Manufacturer"),
                "stock_quantity": part.get("Availability"),
                "lead_time": part.get("LeadTime"),
                "data_sheet_url": part.get("DataSheetUrl")
            }
        
        return {"error": "Part not found", "distributor": self.distributor_name}
    
    def get_pricing(self, part_number: str, quantity: int = 1) -> Dict:
        """Get pricing information from search results."""
        search_results = self.search_product(part_number)
        
        if "error" in search_results:
            return search_results
            
        parts = search_results.get("SearchResults", {}).get("Parts", [])
        if parts:
            part = parts[0]
            price_breaks = part.get("PriceBreaks", [])
            
            # Find applicable price for requested quantity
            unit_price = None
            for price_break in price_breaks:
                if quantity >= price_break.get("Quantity", 0):
                    unit_price = price_break.get("Price", "").replace("$", "")
            
            return {
                "distributor": self.distributor_name,
                "part_number": part.get("ManufacturerPartNumber"),
                "quantity": quantity,
                "unit_price": unit_price,
                "currency": "USD",
                "price_breaks": price_breaks
            }
        
        return {"error": "Part not found", "distributor": self.distributor_name}


class OctopartAPIClient(DistributorAPIClient):
    """Octopart API client implementation - aggregates multiple distributors."""
    
    def __init__(self, api_key: str):
        super().__init__(api_key, "Octopart")
        self.base_url = "https://octopart.com/api/v4/endpoint"
        
    def search_product(self, part_number: str) -> Dict:
        """Search across all distributors via Octopart."""
        # Implementation would go here
        # Octopart uses GraphQL, so this would be more complex
        pass
    
    def get_stock_level(self, part_number: str) -> Dict:
        """Get aggregated stock levels from all distributors."""
        pass
    
    def get_pricing(self, part_number: str, quantity: int = 1) -> Dict:
        """Get pricing comparison across distributors."""
        pass


# Example usage for testing
if __name__ == "__main__":
    # These would come from environment variables or secure storage
    # api_key = "your-mouser-api-key"
    # client = MouserAPIClient(api_key)
    # 
    # # Search for an STM32 part (competitor)
    # result = client.get_stock_level("STM32F103C8T6")
    # print(json.dumps(result, indent=2))
    
    print("API client base ready for implementation")
    print("Remember to store API keys securely (environment variables or secrets manager)")