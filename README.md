# Daraz Scraper

A Python web scraper for extracting product data from Daraz.pk (Pakistan's largest online marketplace).

## Features

- Scrapes product information from Daraz catalog
- Extracts product details including name, price, ratings, and more
- Supports retry logic with configurable attempts
- Implements delays between requests to avoid overloading servers
- Proxy support for enhanced anonymity
- Exports data to JSON and CSV formats
- Comprehensive logging and error handling

## Prerequisites

- Python 3.7 or higher
- pip (Python package manager)

## Installation

1. Clone or download this repository:
```bash
cd Daraz-scraper
```

2. Install required dependencies:
```bash
pip install -r requirements.txt
```

## Usage

Run the scraper with:
```bash
python main.py
```

### Configuration

The scraper can be configured with the following options:
- **timeout**: Request timeout in seconds (default: 30)
- **delay**: Delay between requests in seconds (default: 1.5)
- **max_retries**: Maximum number of retry attempts (default: 3)
- **proxy**: Optional proxy server URL

## Output

The scraper generates output files in JSON and CSV formats with a timestamp:
- `daraz_Laptops_YYYYMMDD_HHMMSS.json`
- `daraz_Laptops_YYYYMMDD_HHMMSS.csv`

## API Reference

### DarazScraper Class

Main class for scraping Daraz products.

**Parameters:**
- `timeout` (int): HTTP request timeout in seconds
- `delay` (float): Delay between requests in seconds
- `max_retries` (int): Number of retry attempts for failed requests
- `proxy` (str, optional): Proxy server URL

## Error Handling

The scraper implements custom exception handling with `DarazAPIError` for API-related issues and includes comprehensive logging to track execution flow and errors.

## Disclaimer

This scraper is for educational and personal use only. Please respect Daraz's terms of service and robots.txt. Use with appropriate delays and be mindful of server load. The author is not responsible for any misuse or violations of terms of service.

