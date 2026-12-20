"""eBay Browse API MCP server. Exposes two tools: search_ebay, get_item_details.

Works with any MCP-compatible host (Claude Desktop, Cursor, VS Code Copilot,
Cline, Continue, Zed, Windsurf, LM Studio, Goose, etc).
"""
from html.parser import HTMLParser
from typing import Optional

from mcp.server.fastmcp import FastMCP

from ebay_client import ENV, MARKETPLACE, get_item, search_items

mcp = FastMCP("ebay-browse")

# Elements that start a new line of text. Table cells stay on the row's
# line but must not run into each other.
_LINE_TAGS = frozenset({
    "address", "article", "aside", "blockquote", "br", "caption", "center",
    "dd", "div", "dl", "dt", "figcaption", "figure", "footer", "form", "h1",
    "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol",
    "p", "pre", "section", "table", "tr", "ul",
})
_CELL_TAGS = frozenset({"td", "th"})
_UNRENDERED_TAGS = frozenset({"script", "style", "title"})


class _TextExtractor(HTMLParser):
    """Collects the text of an HTML document as lines of chunks.

    Markup, comments, scripts, style sheets and the title are left out.
    """

    def __init__(self):
        super().__init__()
        self.lines = [[]]
        self._unrendered = False

    def handle_starttag(self, tag, attrs):
        if tag in _UNRENDERED_TAGS:
            self._unrendered = True
        self._separate(tag)

    def handle_startendtag(self, tag, attrs):
        # Browsers ignore the slash in <script/>, so what follows it stays
        # unrendered until the closing tag.
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in _UNRENDERED_TAGS:
            self._unrendered = False
        self._separate(tag)

    def handle_data(self, data):
        if not self._unrendered:
            self.lines[-1].append(data)

    def _separate(self, tag):
        if tag in _LINE_TAGS:
            self.lines.append([])
        elif tag in _CELL_TAGS:
            self.lines[-1].append(" ")


def _html_to_text(markup: str) -> str:
    """Reduce seller HTML to plain text, one line per block element."""
    parser = _TextExtractor()
    try:
        parser.feed(markup)
        parser.close()
    except AssertionError:
        # Older Python patch releases raise on some malformed markup. The
        # text read up to that point is still worth returning.
        pass
    # Whitespace in the source, line breaks included, is insignificant in HTML.
    lines = (" ".join("".join(chunks).split()) for chunks in parser.lines)
    return "\n".join(line for line in lines if line)


@mcp.tool()
def search_ebay(
    query: str,
    limit: int = 10,
    filter_expr: Optional[str] = None,
    sort: Optional[str] = None,
) -> dict:
    """Search eBay listings via the Browse API.

    Args:
        query: Search keywords. Examples: "macbook pro m3 64gb",
            "tesla model 3 floor mats", "vintage rolex".
        limit: Maximum results to return (1-200, default 10).
        filter_expr: Browse API filter syntax. Examples:
            - "price:[100..500],priceCurrency:GBP"   (price range)
            - "conditions:{NEW}"                      (new items only)
            - "buyingOptions:{FIXED_PRICE}"           (Buy It Now only)
            - "itemLocationCountry:GB"                (UK sellers only)
            Combine with commas.
        sort: "price" (ascending), "-price" (descending),
            "newlyListed", "endingSoonest". Default is Best Match.

    Returns:
        Simplified dict with: environment, marketplace, query, total,
        returned, and items list. Each item includes "item_id" which can
        be passed to get_item_details for the full record.
    """
    raw = search_items(query=query, limit=limit, filter_expr=filter_expr, sort=sort)

    items = []
    for it in raw.get("itemSummaries", []):
        price = it.get("price") or {}
        seller = it.get("seller") or {}
        items.append({
            "item_id": it.get("itemId"),
            "title": it.get("title"),
            "price": price.get("value"),
            "currency": price.get("currency"),
            "condition": it.get("condition"),
            "seller_username": seller.get("username"),
            "seller_feedback_pct": seller.get("feedbackPercentage"),
            "seller_feedback_score": seller.get("feedbackScore"),
            "item_location": (it.get("itemLocation") or {}).get("country"),
            "url": it.get("itemWebUrl"),
            "image": (it.get("image") or {}).get("imageUrl"),
        })

    return {
        "environment": ENV,
        "marketplace": MARKETPLACE,
        "query": query,
        "total": raw.get("total", 0),
        "returned": len(items),
        "items": items,
    }


@mcp.tool()
def get_item_details(
    item_id: str,
    fieldgroups: Optional[str] = None,
    max_description_chars: int = 2000,
) -> dict:
    """Retrieve full details of a specific eBay item.

    Use this when search_ebay has surfaced an item and you need richer
    information: the seller's description, item specifics (aspects),
    shipping options, return policy, all images, seller details, etc.

    Args:
        item_id: REST item identifier from search_ebay's "item_id" field
            (format: "v1|<numeric>|0"). Legacy numeric IDs alone are not
            accepted by this endpoint.
        fieldgroups: Optional response shaping.
            - None (default): full item details
            - "COMPACT": small subset for change detection (price,
              availability, revision id, top-rated status)
            - "PRODUCT": default plus product catalogue info
        max_description_chars: Longest description to return (default
            2000). Use 0 to leave the description out.

    Returns:
        Simplified dict with the most useful fields: title, price,
        condition, description, item specifics, images, shipping options,
        return policy, seller, location, and url. The description is the
        seller's own text with the HTML removed; "description_truncated"
        is true when it was cut to max_description_chars.
    """
    raw = get_item(item_id=item_id, fieldgroups=fieldgroups)

    # Seller descriptions are arbitrary HTML with no useful size limit, so
    # the model is given bounded plain text rather than the markup.
    description = raw.get("description")
    description_truncated = False
    if description is not None:
        description = _html_to_text(description)
        limit = max(0, max_description_chars)
        description_truncated = len(description) > limit
        description = description[:limit]

    price = raw.get("price") or {}
    seller = raw.get("seller") or {}
    location = raw.get("itemLocation") or {}
    primary_image = (raw.get("image") or {}).get("imageUrl")
    additional_images = [
        img.get("imageUrl")
        for img in (raw.get("additionalImages") or [])
        if img.get("imageUrl")
    ]

    # Item specifics (aspects) are returned as a list of {name, value} dicts
    aspects = {}
    for aspect in raw.get("localizedAspects") or []:
        name = aspect.get("name")
        value = aspect.get("value")
        if name and value is not None:
            aspects[name] = value

    shipping_options = []
    for opt in raw.get("shippingOptions") or []:
        cost = opt.get("shippingCost") or {}
        shipping_options.append({
            "type": opt.get("type"),
            "cost": cost.get("value"),
            "currency": cost.get("currency"),
            "min_estimated_delivery": opt.get("minEstimatedDeliveryDate"),
            "max_estimated_delivery": opt.get("maxEstimatedDeliveryDate"),
        })

    return_terms = raw.get("returnTerms") or {}

    return {
        "environment": ENV,
        "marketplace": MARKETPLACE,
        "item_id": raw.get("itemId"),
        "legacy_item_id": raw.get("legacyItemId"),
        "title": raw.get("title"),
        "subtitle": raw.get("subtitle"),
        "short_description": raw.get("shortDescription"),
        "description": description,
        "description_truncated": description_truncated,
        "price": price.get("value"),
        "currency": price.get("currency"),
        "condition": raw.get("condition"),
        "condition_id": raw.get("conditionId"),
        "brand": raw.get("brand"),
        "mpn": raw.get("mpn"),
        "category_path": raw.get("categoryPath"),
        "buying_options": raw.get("buyingOptions"),
        "estimated_availabilities": raw.get("estimatedAvailabilities"),
        "aspects": aspects,
        "images": ([primary_image] if primary_image else []) + additional_images,
        "seller": {
            "username": seller.get("username"),
            "feedback_pct": seller.get("feedbackPercentage"),
            "feedback_score": seller.get("feedbackScore"),
        },
        "item_location": {
            "country": location.get("country"),
            "city": location.get("city"),
            "postal_code": location.get("postalCode"),
        },
        "shipping_options": shipping_options,
        "return_terms": {
            "returns_accepted": return_terms.get("returnsAccepted"),
            "return_period": (return_terms.get("returnPeriod") or {}).get("value"),
            "refund_method": return_terms.get("refundMethod"),
            "return_shipping_cost_payer": return_terms.get("returnShippingCostPayer"),
        },
        "url": raw.get("itemWebUrl"),
    }


if __name__ == "__main__":
    mcp.run()
