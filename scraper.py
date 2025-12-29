
from playwright.async_api import async_playwright
import google.generativeai as genai
import json
import os
import re

# Configure Gemini
# NOTE: In Render, set GEMINI_API_KEY as an env var.
# For local generic fallback, we might accept it in the request.

async def scrape_property_data(url: str, api_key: str, browser):
    print(f"[INFO] Scraping {url} with Playwright...")
    
    # Use the existing browser instance to create a new context (tab/session)
    # This is much lighter than launching a full browser every time
    context = await browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        viewport={"width": 1920, "height": 1080}
    )
    page = await context.new_page()
    
    try:
        # Navigate and wait
        await page.goto(url, wait_until="networkidle", timeout=60000)
            
        # Scroll to trigger lazy loading
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(2000) # Wait for images
        await page.evaluate("window.scrollTo(0, 0)") # Scroll back up
            
        # 1. Extract HTML
        content = await page.content()
            
        # 2. Extract specific JSON data blocks (common in React/Next.js)
        # This is critical for RE/MAX and modern SPAs
        json_scripts = await page.evaluate('''() => {
            const scripts = Array.from(document.querySelectorAll('script[type="application/json"], script#__NEXT_DATA__'));
            return scripts.map(s => s.innerText);
        }''')
            
        # 3. Clean and prepare context for Gemini
        cleaned_html = re.sub(r'<script\b[^>]*>([\s\S]*?)<\/script>', '', content)
        cleaned_html = re.sub(r'<style\b[^>]*>([\s\S]*?)<\/style>', '', cleaned_html)
        cleaned_html = re.sub(r'<svg\b[^>]*>([\s\S]*?)<\/svg>', '', cleaned_html)
            
        context_text = cleaned_html[:100000] # Limit size
            
        # Append JSON data if found (high value)
        if json_scripts:
            context_text += "\n\nJSON DATA FOUND:\n" + "\n".join(json_scripts)[:50000]

        # 4. Gemini Analysis
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel('gemini-2.5-flash')
            
        prompt = f"""
        You are a strict Real Estate Data Extractor.
            
        URL: {url}
            
        CONTEXT:
        {context_text}
            
        INSTRUCTIONS:
        1. Extract ALL REAL image URLs. Look especially inside the JSON DATA section or 'src' attributes.
        2. Look for 'cloudfront', 'remax', 'cdn'.
        3. IGNORE icons/thumbnails.
        4. RETURN STRICT JSON (no markdown).
            
        Required Format:
        {{
            "titulo": "...",
            "precio": "...",
            "descripcion": "...",
            "fotos": ["url1", "url2", ...],
            "caracteristicas": {{
                "dormitorios": 0,
                "baños": 0,
                "m2": 0,
                "ubicacion": "..."
            }}
        }}
        """
            
        response = await model.generate_content_async(prompt)
        text_response = response.text.replace('```json', '').replace('```', '')
        data = json.loads(text_response)
            
        # Post-process: Add original source
        data['fuenteOriginal'] = url.split('/')[2].replace('www.', '')
            
        return data

    except Exception as e:
        safe_msg = str(e).encode('ascii', 'ignore').decode('ascii')
        print(f"[ERROR] Error scraping: {safe_msg}")
        raise e
    finally:
        await context.close()
