import requests
import json
import csv
import time
import os
import sys
from datetime import datetime
from typing import Optional, List, Dict, Any
from urllib.parse import quote, urljoin
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


class DarazAPIError(Exception):
    """Custom exception for Daraz API errors."""
    pass


class DarazScraper:
    BASE_URL = "https://www.daraz.pk/catalog/"
    
    DEFAULT_HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Referer": "https://www.daraz.pk/",
        "Origin": "https://www.daraz.pk",
        "Connection": "keep-alive",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    
    def __init__(
        self,
        timeout: int = 30,
        delay: float = 1.5,
        max_retries: int = 3,
        proxy: Optional[str] = None
    ):

        self.session = requests.Session()
        self.session.headers.update(self.DEFAULT_HEADERS)
        
        self.timeout = timeout
        self.delay = delay
        self.max_retries = max_retries
        
        # Configure proxy if provided
        if proxy:
            self.session.proxies = {
                'http': proxy,
                'https': proxy
            }
            logger.info(f"Proxy configured: {proxy}")
        
        # Statistics tracking
        self.stats = {
            'requests_made': 0,
            'successful_requests': 0,
            'failed_requests': 0,
            'products_scraped': 0
        }
    
    def _build_params(self, query: str, page: int = 1) -> Dict[str, str]:
        """Build query parameters for the Daraz catalog API."""
        return {
            "_keyori": "ss",
            "ajax": "true",
            "from": "search_history",
            "isFirstRequest": "true" if page == 1 else "false",
            "page": str(page),
            "q": query,
            "spm": "a2a0e.tm80335142.search.2.8f9f4076ZO0lF2",
            "sugg": f"{query}_0_1"
        }
    
    def _make_request(self, params: Dict[str, str]) -> Dict[str, Any]:

        last_exception = None
        
        for attempt in range(self.max_retries):
            try:
                self.stats['requests_made'] += 1
                
                response = self.session.get(
                    self.BASE_URL,
                    params=params,
                    timeout=self.timeout
                )
                
                # Check for rate limiting
                if response.status_code == 429:
                    wait_time = int(response.headers.get('Retry-After', 60))
                    logger.warning(f"Rate limited. Waiting {wait_time} seconds...")
                    time.sleep(wait_time)
                    continue
                
                response.raise_for_status()
                self.stats['successful_requests'] += 1
                return response.json()
                
            except requests.exceptions.RequestException as e:
                last_exception = e
                self.stats['failed_requests'] += 1
                
                if attempt < self.max_retries - 1:
                    wait_time = (2 ** attempt) * 1.5  # Exponential backoff
                    logger.warning(
                        f"Request failed (attempt {attempt + 1}/{self.max_retries}): {e}. "
                        f"Retrying in {wait_time:.1f}s..."
                    )
                    time.sleep(wait_time)
                    
            except json.JSONDecodeError as e:
                last_exception = e
                logger.error(f"Failed to parse JSON response: {e}")
                break
        
        raise DarazAPIError(f"All {self.max_retries} attempts failed: {last_exception}")
    
    def search_products(self, query: str, page: int = 1) -> Optional[Dict[str, Any]]:

        params = self._build_params(query, page)
        
        try:
            return self._make_request(params)
        except DarazAPIError as e:
            logger.error(f"Failed to fetch page {page}: {e}")
            return None
    
    def extract_product_data(self, raw_data: Dict[str, Any]) -> List[Dict[str, Any]]:

        products = []
        
        try:
            mods = raw_data.get("mods", {})
            listing_items = mods.get("listItems", [])
            
            for item in listing_items:
                product = {
                    # Basic Information
                    "item_id": item.get("itemId", ""),
                    "nid": item.get("nid", ""),
                    "name": self._clean_text(item.get("name", "")),
                    "brand": item.get("brandName", ""),
                    
                    # Pricing
                    "price": item.get("price", ""),
                    "price_numeric": self._extract_numeric_price(item.get("price", "")),
                    "original_price": item.get("originalPrice", ""),
                    "discount": item.get("discount", ""),
                    
                    # Ratings & Reviews
                    "rating": item.get("ratingScore", ""),
                    "review_count": item.get("review", ""),
                    "sold_count": item.get("itemSoldCntShow", ""),
                    
                    # Seller Information
                    "seller_name": item.get("sellerName", ""),
                    "seller_id": item.get("sellerId", ""),
                    "location": item.get("location", ""),
                    
                    # URLs & Media
                    "image_url": item.get("image", ""),
                    "product_url": self._build_product_url(item.get("itemUrl", "")),
                    
                    # Flags
                    "is_free_shipping": item.get("isFreeShipping", False),
                    "is_daraz_mall": item.get("inDarazMall", False),
                    "is_best_seller": item.get("isBestSeller", False),
                    
                    # Categories
                    "categories": item.get("categories", []),
                    "category_id": item.get("categoryId", ""),
                    
                    # Additional Info
                    "sku": item.get("sku", ""),
                    "badges": item.get("badges", []),
                }
                products.append(product)
                
        except (KeyError, TypeError) as e:
            logger.warning(f"Error extracting product data: {e}")
        
        self.stats['products_scraped'] += len(products)
        return products
    
    def _clean_text(self, text: str) -> str:
        """Clean and normalize text strings."""
        if not text:
            return ""
        return " ".join(text.split())
    
    def _extract_numeric_price(self, price_str: str) -> Optional[float]:
        """Extract numeric value from price string."""
        if not price_str:
            return None
        try:
            # Remove currency symbols and commas
            cleaned = ''.join(c for c in price_str if c.isdigit() or c == '.')
            return float(cleaned) if cleaned else None
        except ValueError:
            return None
    
    def _build_product_url(self, item_url: str) -> str:
        """Build full product URL from relative path."""
        if not item_url:
            return ""
        if item_url.startswith("http"):
            return item_url
        return f"https://www.daraz.pk{item_url}"
    
    def scrape_products(
        self,
        query: str,
        max_pages: int = 5,
        progress_callback: callable = None
    ) -> List[Dict[str, Any]]:
        all_products = []
        
        logger.info(f"Starting scrape for '{query}' (max {max_pages} pages)")
        
        for page in range(1, max_pages + 1):
            logger.info(f"Fetching page {page}/{max_pages}...")
            
            raw_data = self.search_products(query, page)
            
            if raw_data is None:
                logger.warning(f"Failed to fetch page {page}, stopping.")
                break
            
            products = self.extract_product_data(raw_data)
            
            if not products:
                logger.info(f"No products found on page {page}, stopping.")
                break
            
            all_products.extend(products)
            
            if progress_callback:
                progress_callback(page, max_pages, len(all_products))
            
            logger.info(f"Page {page}: Found {len(products)} products (Total: {len(all_products)})")
            
            # Respectful delay between requests
            if page < max_pages:
                time.sleep(self.delay)
        
        return all_products
    
    def get_stats(self) -> Dict[str, int]:
        """Return scraping statistics."""
        return self.stats.copy()
    
    def close(self):
        """Close the HTTP session."""
        self.session.close()
        logger.info("Session closed")


class DataExporter:
    """Handle exporting scraped data to various formats."""
    
    @staticmethod
    def to_json(
        data: List[Dict[str, Any]],
        filepath: str,
        query: str,
        include_metadata: bool = True
    ) -> str:

        output = {
            "products": data
        }
        
        if include_metadata:
            output = {
                "metadata": {
                    "search_query": query,
                    "total_products": len(data),
                    "scraped_at": datetime.now().isoformat(),
                    "source": "daraz.pk",
                    "version": "2.0"
                },
                "products": data
            }
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Data exported to JSON: {filepath}")
        return filepath
    
    @staticmethod
    def to_csv(
        data: List[Dict[str, Any]],
        filepath: str
    ) -> str:

        if not data:
            logger.warning("No data to export to CSV")
            return filepath
        
        # Define columns for CSV export
        columns = [
            'item_id', 'name', 'brand', 'price', 'price_numeric',
            'original_price', 'discount', 'rating', 'review_count',
            'sold_count', 'seller_name', 'location', 'product_url',
            'is_free_shipping', 'is_daraz_mall', 'image_url'
        ]
        
        with open(filepath, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=columns, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(data)
        
        logger.info(f"Data exported to CSV: {filepath}")
        return filepath


def print_banner():
   
    banner = """
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║             🛒  DARAZ.PK PRODUCT SCRAPER v2.0  🛒            ║
║                                                              ║
║           Professional Python Web Scraping Tool              ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
"""
    print(banner)


def get_user_input() -> Dict[str, Any]:

    config = {}
    
    # Search query
    while True:
        query = input("\n📦 Enter product to search: ").strip()
        if query:
            config['query'] = query
            break
        print("❌ Search query cannot be empty.")
    
    # Number of pages
    while True:
        pages = input("📄 Number of pages to scrape (1-20) [default: 5]: ").strip()
        if not pages:
            config['max_pages'] = 5
            break
        try:
            pages = int(pages)
            if 1 <= pages <= 20:
                config['max_pages'] = pages
                break
            print("❌ Please enter a number between 1 and 20.")
        except ValueError:
            print("❌ Invalid input. Please enter a number.")
    
    # Export format
    while True:
        format_choice = input("💾 Export format (json/csv/both) [default: json]: ").strip().lower()
        if not format_choice:
            config['export_format'] = 'json'
            break
        if format_choice in ['json', 'csv', 'both']:
            config['export_format'] = format_choice
            break
        print("❌ Please enter 'json', 'csv', or 'both'.")
    
    return config


def main():
    """Main entry point for the scraper."""
    
    print_banner()
    
    # Get user configuration
    config = get_user_input()
    
    print("\n" + "─" * 62)
    print(f"  🔍 Search Query: {config['query']}")
    print(f"  📑 Max Pages: {config['max_pages']}")
    print(f"  💾 Export Format: {config['export_format']}")
    print("─" * 62 + "\n")
    
    # Initialize scraper
    scraper = DarazScraper(
        timeout=30,
        delay=1.5,
        max_retries=3
    )
    
    try:
        # Progress callback
        def on_progress(page, total, count):
            progress = "█" * page + "░" * (total - page)
            print(f"\r  Progress: [{progress}] {page}/{total} pages | {count} products", end="")
        
        # Scrape products
        products = scraper.scrape_products(
            query=config['query'],
            max_pages=config['max_pages'],
            progress_callback=on_progress
        )
        
        print("\n")  # New line after progress
        
        if not products:
            print("⚠️  No products found. Try a different search query.")
            return
        
        # Generate filenames
        safe_query = "".join(c if c.isalnum() else "_" for c in config['query'])
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_filename = f"daraz_{safe_query}_{timestamp}"
        
        # Export data
        exporter = DataExporter()
        exported_files = []
        
        if config['export_format'] in ['json', 'both']:
            json_path = exporter.to_json(
                products,
                f"{base_filename}.json",
                config['query']
            )
            exported_files.append(json_path)
        
        if config['export_format'] in ['csv', 'both']:
            csv_path = exporter.to_csv(
                products,
                f"{base_filename}.csv"
            )
            exported_files.append(csv_path)
        
        # Print summary
        stats = scraper.get_stats()
        
        print("\n" + "═" * 62)
        print("                    ✅ SCRAPE COMPLETE")
        print("═" * 62)
        print(f"\n  📊 Statistics:")
        print(f"     • Total Products: {len(products)}")
        print(f"     • Requests Made: {stats['requests_made']}")
        print(f"     • Successful: {stats['successful_requests']}")
        print(f"     • Failed: {stats['failed_requests']}")
        print(f"\n  📁 Exported Files:")
        for filepath in exported_files:
            print(f"     • {filepath}")
        
        # Sample preview
        print(f"\n  👀 Sample Products (First 3):")
        print("  " + "─" * 58)
        
        for i, product in enumerate(products[:3], 1):
            name = product['name'][:45] + "..." if len(product['name']) > 45 else product['name']
            print(f"\n  [{i}] {name}")
            print(f"      💰 {product['price']} ({product['discount'] or 'No discount'})")
            print(f"      ⭐ Rating: {product['rating'] or 'N/A'} | 🏪 {product['seller_name'] or 'Unknown'}")
        
        print("\n" + "═" * 62 + "\n")
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Scrape cancelled by user.")
        sys.exit(0)
        
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        sys.exit(1)
        
    finally:
        scraper.close()


if __name__ == "__main__":
    main()