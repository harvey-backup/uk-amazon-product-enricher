"""
Amazon UK Affiliate Product Enricher — Apify Actor
Given ASINs or Amazon UK URLs, returns enriched product data.
Uses curl_cffi for TLS fingerprint bypass + Apify SDK for input/output.
"""
import json
import re
import time
import asyncio

from curl_cffi import requests as curl_requests
from apify import Actor

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept-Language': 'en-GB,en;q=0.9',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
}

AMAZON_UK = 'https://www.amazon.co.uk'


def extract_asin(text):
    text = text.strip()
    if re.match(r'^[A-Z0-9]{10}$', text):
        return text
    for pattern in [r'/dp/([A-Z0-9]{10})', r'/product/([A-Z0-9]{10})', r'/gp/product/([A-Z0-9]{10})']:
        m = re.search(pattern, text)
        if m:
            return m.group(1)
    return None


def parse_price(html):
    patterns = [
        r'£([0-9,]+\.\d{2})</span><span[^>]*class="a-price-symbol"',
        r'"price":\s*"([^"]+)"',
        r'<span[^>]*class="a-price"[^>]*>.*?<span[^>]*class="a-offscreen"[^>]*>([^<]+)',
        r'id="priceblock_ourprice"[^>]*>([^<]+)',
        r'class="a-price-whole"[^>]*>([^<]+)',
    ]
    for pat in patterns:
        m = re.search(pat, html, re.DOTALL)
        if m:
            price = m.group(1).strip()
            if not price.startswith('£'):
                price = f'£{price}'
            return price
    return None


def parse_rating(html):
    rating = None
    m = re.search(r'<span[^>]*class="a-icon-alt"[^>]*>([0-9.]+)\s*out of\s*5', html, re.DOTALL)
    if m:
        rating = float(m.group(1))
    reviews = None
    m = re.search(r'acrCustomerReviewText"[^>]*>\(?([0-9,]+)\)?', html)
    if m:
        reviews = int(m.group(1).replace(',', ''))
    return rating, reviews


def parse_availability(html):
    m = re.search(r'id="availability"[^>]*>\s*<span[^>]*class="[^"]*a-color-success[^"]*"[^>]*>\s*([^<]+?)\s*<', html, re.DOTALL)
    if m:
        text = m.group(1).strip().lower()
        if 'in stock' in text:
            return True, m.group(1).strip()
        return False, m.group(1).strip()
    if 'Currently unavailable' in html or 'outOfStock' in html:
        return False, 'Currently unavailable'
    m = re.search(r'primary-availability-message[^>]*>\s*([^<]+?)\s*<', html)
    if m:
        text = m.group(1).strip().lower()
        if 'in stock' in text:
            return True, m.group(1).strip()
        return False, m.group(1).strip()
    return True, 'In Stock (assumed)'


def parse_images(html):
    images = []
    m = re.search(r'data-a-dynamic-image="({[^"]+})', html)
    if m:
        try:
            dynamic = json.loads(m.group(1).replace('&quot;', '"'))
            images = list(dynamic.keys())
        except json.JSONDecodeError:
            pass
    if not images:
        m = re.search(r'id="landingImage"[^>]+src="([^"]+)"', html)
        if m:
            images.append(m.group(1))
    return images[:5]


def parse_title(html):
    m = re.search(r'id="productTitle"[^>]*>\s*([^<]+?)\s*<', html)
    if m:
        return m.group(1).strip()
    m = re.search(r'<title>([^<]+)</title>', html)
    if m:
        title = m.group(1)
        title = re.sub(r'\s*:\s*Amazon\.co\.uk.*$', '', title)
        title = re.sub(r'\s*\|\s*Amazon\.co\.uk.*$', '', title)
        return title.strip()
    return None


def enrich_product(asin, affiliate_tag=None):
    result = {
        'asin': asin,
        'url': f'{AMAZON_UK}/dp/{asin}',
        'valid': False,
        'status_code': None,
        'title': None,
        'price': None,
        'rating': None,
        'review_count': None,
        'in_stock': None,
        'availability': None,
        'images': [],
        'error': None,
    }
    if affiliate_tag:
        result['url'] += f'?tag={affiliate_tag}'

    try:
        resp = curl_requests.get(
            f'{AMAZON_UK}/dp/{asin}',
            headers=HEADERS,
            impersonate='chrome120',
            timeout=20,
        )
        result['status_code'] = resp.status_code
        html = resp.text

        if 'validateCaptcha' in html:
            result['error'] = 'CAPTCHA challenge'
            return result

        if resp.status_code == 200:
            result['valid'] = True
            result['title'] = parse_title(html)
            result['price'] = parse_price(html)
            rating, reviews = parse_rating(html)
            result['rating'] = rating
            result['review_count'] = reviews
            in_stock, avail_text = parse_availability(html)
            result['in_stock'] = in_stock
            result['availability'] = avail_text
            result['images'] = parse_images(html)
        elif resp.status_code == 404:
            result['error'] = 'Not found (404)'
        else:
            result['error'] = f'HTTP {resp.status_code}'
    except Exception as e:
        result['error'] = str(e)

    return result


async def main():
    """Async entry point — Apify SDK pattern."""
    async with Actor:
        Actor.log.info('Actor started')
        input_data = await Actor.get_input() or {}
        Actor.log.info(f'Input received: {json.dumps(input_data)[:200]}')

        raw_asins = input_data.get('asins', [])
        raw_urls = input_data.get('urls', [])
        affiliate_tag = input_data.get('affiliate_tag', '')
        delay = float(input_data.get('delay_seconds', 0.5))

        all_asins = []
        seen = set()

        for item in raw_asins:
            asin = extract_asin(item)
            if asin and asin not in seen:
                seen.add(asin)
                all_asins.append(asin)
            elif not asin:
                await Actor.push_data({
                    'asin': str(item), 'valid': False,
                    'error': 'Could not parse ASIN from input'
                })

        for item in raw_urls:
            asin = extract_asin(item)
            if asin and asin not in seen:
                seen.add(asin)
                all_asins.append(asin)

        Actor.log.info(f'Processing {len(all_asins)} ASINs')

        for i, asin in enumerate(all_asins):
            Actor.log.info(f'[{i+1}/{len(all_asins)}] Fetching {asin}')
            result = enrich_product(asin, affiliate_tag)
            await Actor.push_data(result)
            if i < len(all_asins) - 1:
                time.sleep(delay)

        Actor.log.info('Done')
