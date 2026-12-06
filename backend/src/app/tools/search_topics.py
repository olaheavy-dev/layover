"""The fixed list of web-search topics (design 2026-12-04, "Building the query").

A topic is an ID and the exact words sent to the search. The owner approved this list on
4 Dec 2026; a wording change needs the owner. Weather, public holidays, prices, entry rules,
visas, vaccinations, medicines and safety are left out on purpose: Layover answers those from
its own sourced data or the FCDO, never a web search. `tap_water` says "drinking tap water", so
no search ever uses the word "safe".
"""

from __future__ import annotations

from typing import Literal

TopicId = Literal[
    "plugs",
    "money",
    "tipping",
    "airport_transfer",
    "public_transport",
    "taxis",
    "tap_water",
    "mobile_data",
    "customs",
    "dress_code",
    "language",
    "accessibility",
    "food",
    "vegetarian",
    "areas",
    "free_things",
    "with_children",
    "nightlife",
    "beaches",
    "driving",
    "opening_hours",
]

TOPICS: dict[str, str] = {
    "plugs": "plug sockets and voltage",
    "money": "currency and paying by card",
    "tipping": "tipping customs",
    "airport_transfer": "getting from the airport to the city centre",
    "public_transport": "public transport",
    "taxis": "taxis and ride apps",
    "tap_water": "drinking tap water",
    "mobile_data": "mobile data and eSIMs for visitors",
    "customs": "local customs and etiquette for visitors",
    "dress_code": "dress code for religious sites",
    "language": "useful phrases for visitors",
    "accessibility": "accessibility for wheelchair users",
    "food": "local food specialities",
    "vegetarian": "vegetarian and vegan food",
    "areas": "best areas to stay for visitors",
    "free_things": "free things to do",
    "with_children": "things to do with children",
    "nightlife": "nightlife",
    "beaches": "best beaches",
    "driving": "driving rules and car hire for visitors",
    "opening_hours": "shop opening hours and Sunday closing",
}
