import requests
from bs4 import BeautifulSoup
import re

def get_article_content(url):
    """Scrapes the title and main content from a news URL."""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Try to find title
        title = ""
        if soup.title:
            title = soup.title.string
        elif soup.find('h1'):
            title = soup.find('h1').get_text()
            
        # Try to find main content
        # Common news article containers
        content_selectors = ['article', '.article-body', '.entry-content', '.main-content', '#article-body']
        content = ""
        
        for selector in content_selectors:
            element = soup.select_one(selector)
            if element:
                # Remove script and style elements
                for script in element(["script", "style"]):
                    script.decompose()
                content = element.get_text(separator=' ', strip=True)
                break
        
        if not content:
            # Fallback: get all paragraph text
            paragraphs = soup.find_all('p')
            content = " ".join([p.get_text(strip=True) for p in paragraphs if len(p.get_text()) > 20])
            
        return {
            "title": title.strip() if title else "No Title Found",
            "content": content[:5000].strip(), # Limit to 5000 chars for LLM
            "url": url,
            "success": True
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

def run_heuristics(title, content):
    """Performs basic NLP-based heuristic checks for red flags."""
    red_flags = []
    score_reduction = 0
    
    # 1. Clickbait check (all caps, excessive punctuation)
    if title.isupper():
        red_flags.append("Title is in ALL CAPS (Typical of clickbait)")
        score_reduction += 15
        
    if re.search(r'[!?]{2,}', title):
        red_flags.append("Excessive punctuation in title (!!! or ???)")
        score_reduction += 10
        
    # 2. Sensationalist keywords
    sensational_words = ['shocking', 'unbelievable', 'you won\'t believe', 'miracle', 'conspiracy', 'exposed']
    found_words = [w for w in sensational_words if w in title.lower() or w in content.lower()[:500]]
    if found_words:
        red_flags.append(f"Sensationalist language detected: {', '.join(found_words)}")
        score_reduction += len(found_words) * 5
        
    # 3. Bias/Emotion check (Simulated - real NLP would use sentiment analysis)
    # This is a placeholder for more advanced checks
    
    return red_flags, score_reduction

def get_trending_news():
    """Fetches top headlines from a major news aggregator and analyzes them."""
    try:
        # Example: Scrape BBC or a similar aggregator
        url = "https://www.bbc.com/news"
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(response.text, 'html.parser')
        
        headlines = []
        # BBC headlines are often in h2 or h3 with specific classes
        for item in soup.find_all(['h2', 'h3'], limit=10):
            title = item.get_text(strip=True)
            if len(title) > 20:
                headlines.append({
                    "title": title,
                    "url": url, # Placeholder for the specific article URL
                })
        
        return headlines
    except Exception as e:
        print(f"Error fetching trending news: {e}")
        return []

if __name__ == "__main__":
    # Quick test
    test_url = "https://www.bbc.com/news/world-654321" # Dummy URL
    # print(get_article_content(test_url))
