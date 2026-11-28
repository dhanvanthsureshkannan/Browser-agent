# tree_extractor.py

import json
from playwright.async_api import Page
from browser import BrowserPage, safe_goto


# ─────────────────────────────────────────
# Roles to skip — noisy, no semantic value
# ─────────────────────────────────────────
SKIP_ROLES = {
    "none", "presentation", "generic",
    "group", "img", "figure", "separator"
}

# Roles that carry actual content
CONTENT_ROLES = {
    "heading", "text", "paragraph",
    "link", "button", "listitem",
    "article", "section", "main",
    "navigation", "banner", "contentinfo"
}


# ─────────────────────────────────────────
# Core: flatten accessibility tree → text
# ─────────────────────────────────────────

def flatten_tree(node: dict, depth: int = 0, max_depth: int = 6) -> str:
    """
    Recursively flattens the accessibility tree JSON
    into clean readable text for LLM consumption.
    """
    if not node:
        return ""

    if depth > max_depth:
        return ""

    role = node.get("role", "")
    name = str(node.get("name", "")).strip()

    # Skip empty or noisy nodes
    if role in SKIP_ROLES:
        result = ""
    elif not name and role not in CONTENT_ROLES:
        result = ""
    else:
        indent = "  " * depth
        result = f"{indent}[{role}] {name}\n" if name else ""

    # Recurse into children
    for child in node.get("children", []):
        result += flatten_tree(child, depth + 1, max_depth)

    return result


def extract_links_from_tree(node: dict, base_url: str) -> list[dict]:
    """
    Walks the accessibility tree and extracts all links
    with their name and href.

    Returns list of:
    {
        "name": "Services",
        "url": "https://jamaru.ai/services"
    }
    """
    links = []

    if not node:
        return links

    role = node.get("role", "")
    name = str(node.get("name", "")).strip()
    url  = str(node.get("url", "")).strip()

    if role == "link" and url and name:
        # Only keep internal links
        if url.startswith("/"):
            url = base_url.rstrip("/") + url

        if base_url in url:
            links.append({"name": name, "url": url})

    for child in node.get("children", []):
        links.extend(extract_links_from_tree(child, base_url))

    return links


def deduplicate_links(links: list[dict]) -> list[dict]:
    """
    Remove duplicate URLs keeping first occurrence.
    """
    seen = set()
    unique = []
    for link in links:
        if link["url"] not in seen:
            seen.add(link["url"])
            unique.append(link)
    return unique


# ─────────────────────────────────────────
# Next.js: extract __NEXT_DATA__ directly
# ─────────────────────────────────────────

async def extract_next_data(page: Page) -> str | None:
    """
    Tries to pull data from Next.js __NEXT_DATA__ script tag.
    Returns flattened text if found, None if not a Next.js site.
    """
    try:
        next_data = await page.evaluate("""
            () => {
                const el = document.getElementById('__NEXT_DATA__')
                return el ? el.textContent : null
            }
        """)

        if not next_data:
            return None

        data = json.loads(next_data)

        # Flatten the JSON into readable text
        def flatten_json(obj, depth=0) -> str:
            text = ""
            indent = "  " * depth
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if isinstance(v, (dict, list)):
                        text += f"{indent}{k}:\n"
                        text += flatten_json(v, depth + 1)
                    elif v and str(v).strip():
                        text += f"{indent}{k}: {v}\n"
            elif isinstance(obj, list):
                for item in obj:
                    text += flatten_json(item, depth)
            return text

        flattened = flatten_json(data)
        print(f"✅ __NEXT_DATA__ extracted ({len(flattened)} chars)")
        return flattened

    except Exception as e:
        print(f"⚠️ __NEXT_DATA__ extraction failed: {e}")
        return None



async def extract_rendered_text(page: Page) -> str:
    """
    Pull visible rendered text from the DOM.
    This catches card titles/descriptions that are not always present in
    __NEXT_DATA__ or the accessibility snapshot.
    """
    try:
        raw = await page.inner_text("body")
        lines = []
        seen = set()
        for line in str(raw).splitlines():
            clean = " ".join(line.split())
            if not clean or clean in seen:
                continue
            seen.add(clean)
            lines.append(clean)
        text = "\n".join(lines)
        print(f"Rendered DOM text extracted ({len(text)} chars)")
        return text
    except Exception as e:
        print(f"Rendered DOM text failed: {e}")
        return ""


def combine_text_parts(*parts: str, max_chars: int = 12000) -> str:
    """
    Combine extractor outputs while removing duplicate lines.
    Rendered text is kept first because it best reflects what users see.
    """
    combined = []
    seen = set()

    for part in parts:
        if not part:
            continue
        for line in str(part).splitlines():
            clean = line.strip()
            compact = " ".join(clean.split())
            if not compact or compact in seen:
                continue
            seen.add(compact)
            combined.append(clean)

    return "\n".join(combined)[:max_chars]

# ─────────────────────────────────────────
# Main extractor — tries all strategies
# ─────────────────────────────────────────

async def extract_tree(url: str) -> dict:
    """
    Opens a page and extracts content + links.
    """
    from config import TARGET_URL

    async with BrowserPage() as page:
        success = await safe_goto(page, url)

        if not success:
            return _empty_result(url)

        title = await page.title()
        print(f"📄 Extracting: {url} — '{title}'")

        # ── Always extract links from DOM directly ──
        # More reliable than accessibility tree for Next.js
        links = await _extract_links_from_page(page, TARGET_URL)
        print(f"   Found {len(links)} links via DOM")

        rendered_text = await extract_rendered_text(page)
        next_text = await extract_next_data(page)

        accessibility_text = ""
        try:
            if hasattr(page, "accessibility"):
                snapshot = await page.accessibility.snapshot()
                if snapshot:
                    accessibility_text = flatten_tree(snapshot)
                    if accessibility_text:
                        print(f"Accessibility tree extracted ({len(accessibility_text)} chars)")
        except Exception as e:
            print(f"Accessibility tree failed: {e}")

        text = combine_text_parts(rendered_text, accessibility_text, next_text)
        if len(text) > 200:
            return {
                "url":      url,
                "title":    title,
                "text":     text,
                "links":    links,
                "strategy": "combined_dom"
            }

        # Final fallback: Raw inner text
        try:
            text = await page.inner_text("body")
            text = " ".join(text.split())
            print(f"⚠️ Fallback to raw text ({len(text)} chars)")
            return {
                "url":      url,
                "title":    title,
                "text":     text[:5000],
                "links":    links,
                "strategy": "raw_text"
            }
        except Exception as e:
            print(f"❌ Raw text failed: {e}")

        return _empty_result(url)
        
async def _extract_links_from_page(page: Page, base_url: str) -> list[dict]:
    """
    Extracts all internal anchor tags directly from DOM.
    """
    try:
        base_clean = base_url.rstrip("/")

        links = await page.evaluate(f"""
            () => {{
                const anchors = document.querySelectorAll('a[href]')
                const base    = "{base_clean}"
                const results = []
                const seen    = new Set()

                anchors.forEach(a => {{
                    let href = a.getAttribute('href') || ''
                    const name = (
                        a.innerText ||
                        a.textContent ||
                        ''
                    ).trim().split('\\n')[0].trim()

                    // Skip empty href
                    if (!href) return

                    // Skip anchor links
                    if (href.startsWith('#')) return

                    // Skip external links
                    if (href.startsWith('http') && !href.startsWith(base)) return

                    // Skip files
                    if (/\\.(png|jpg|jpeg|pdf|svg|ico|gif|webp)$/i.test(href)) return

                    // Build full URL from relative
                    if (href.startsWith('/')) {{
                        href = base + href
                    }}

                    // Skip if still not internal
                    if (!href.startsWith(base)) return

                    // Skip duplicates
                    if (seen.has(href)) return
                    seen.add(href)

                    // Use path as name fallback
                    const finalName = name || href.replace(base, '') || href

                    results.push({{
                        name: finalName,
                        url:  href
                    }})
                }})

                return results
            }}
        """)

        print(f"   DOM links found: {len(links)}")
        for l in links[:5]:
            print(f"     → {l['url']} ({l['name'][:30]})")

        return links

    except Exception as e:
        print(f"⚠️ Link extraction failed: {e}")
        return []


def _empty_result(url: str) -> dict:
    return {
        "url":      url,
        "title":    "",
        "text":     "",
        "links":    [],
        "strategy": "failed"
    }
# ─────────────────────────────────────────
# TEMP DEBUG — run this file directly
# python tree_extractor.py
# ─────────────────────────────────────────

async def debug_test():
    from browser import start_browser, stop_browser

    await start_browser()

    async with BrowserPage() as page:
        from browser import safe_goto
        await safe_goto(page, "https://jamaru.ai")

        # Test 1 — raw link count from DOM
        links = await page.evaluate("""
            () => {
                const all = document.querySelectorAll('a')
                return all.length
            }
        """)
        print(f"Total <a> tags found: {links}")

        # Test 2 — links with href
        links_href = await page.evaluate("""
            () => {
                const all = document.querySelectorAll('a[href]')
                return Array.from(all).slice(0, 10).map(a => ({
                    href: a.getAttribute('href'),
                    text: a.innerText.trim().slice(0, 30)
                }))
            }
        """)
        print(f"First 10 links with href:")
        for l in links_href:
            print(f"   {l}")

        # Test 3 — page title and content length
        title = await page.title()
        body  = await page.inner_text("body")
        print(f"Title: {title}")
        print(f"Body length: {len(body)}")
        print(f"Body preview: {body[:300]}")

        # Test 4 — Next.js data
        next_data = await page.evaluate("""
            () => {
                const el = document.getElementById('__NEXT_DATA__')
                return el ? el.textContent.slice(0, 500) : 'NOT FOUND'
            }
        """)
        print(f"__NEXT_DATA__ preview: {next_data}")

    await stop_browser()


if __name__ == "__main__":
    import asyncio
    asyncio.run(debug_test())

def extract_section(text: str, scope: list[str]) -> str:
    """
    From full homepage text, extract only the
    section relevant to the scope.

    scope = ["services"] → extract services section only
    scope = ["industries"] → extract industries section only
    """
    if not scope or not text:
        return text

    lines      = text.split("\n")
    result     = []
    in_section = False
    scope_lower = [s.lower() for s in scope]

    for line in lines:
        line_lower = line.lower()

        # Check if entering relevant section
        for s in scope_lower:
            if s in line_lower and (
                "[heading]" in line_lower or
                "[text]" in line_lower
            ):
                in_section = True
                break

        if in_section:
            result.append(line)

            # Stop at next major unrelated section
            # (another heading not in scope)
            if (
                len(result) > 5 and
                "[heading]" in line_lower and
                not any(s in line_lower for s in scope_lower)
            ):
                break

    extracted = "\n".join(result)

    # If extraction too short, return full text
    if len(extracted) < 200:
        return text

    print(f"   📌 Section extracted: {len(extracted)} chars")
    return extracted
