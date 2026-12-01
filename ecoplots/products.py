"""The products the app knows about, grouped into categories.

To add a product or a category, edit CATEGORIES. Each product has the full DataWeb
description (shown on hover) and, optionally, a short plain-English label in `labels`
(shown in the product list; the full description is used when there's no label). The web form, the CLI's --category option,
the chart titles and the order of the charts all follow this list. Every code must be an
HTS-10 code reported in kilograms (the price-per-ton math assumes it).

Codes typed in by hand that aren't listed here still work; they go under "Other".
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Category:
    slug: str           # short name for the CLI: --category chainlink
    name: str           # shown in the app and on charts
    products: dict      # HTS-10 int -> full description
    labels: dict = field(default_factory=dict)  # HTS-10 int -> short plain-English label


CATEGORIES = [
    Category("tube", "Steel tube", {
        7306301090: "Other tubes, pipes and hollow profiles, nesoi, of circular cross section, "
                    "welded, of iron or nonalloy steel, wall thickness less than 1.65 mm, nesoi",
        7306305031: "Other tubes, pipes etc nesoi, welded, circ crs sec, iron or nonalloy steel, "
                    "galvanized, outside diameter not exceeding 50.8 mm, w/o coupling or lining",
        7306305032: "Other tubes, pipes etc nesoi, welded, circ crs sec, iron or nonalloy steel, "
                    "galvanized, outside diameter nov 114.3 mm, without coupling or lining",
        7306305033: "Othr tubes/pipes/etc nesoi, welded, circ crs sec, iron/na steel, glvnizd, "
                    "w outside diameter exceeding 50.8 mm not ex 114.3 mm, w/out coupling or lining",
        7306305056: "Other tubes, pipes etc, welded, circ cs, iron or nonaly steel, nt galvanzd, "
                    "outsd diam not over 50.8 mm, nesoi",
        7306305057: "Other tubes, pipes etc, welded, circ cs, iron or nonaly steel, nt galvanzd, "
                    "outsd diam over 50.8 mm not over 114.3 mm",
    }, labels={
        7306301090: "Other finish, 16 gauge or thinner",
        7306305031: 'Galvanized, 2" or smaller OD, 15 gauge or thicker',
        7306305032: 'Galvanized, 4.5" or smaller OD, 15 gauge or thicker',
        7306305033: 'Galvanized, over 2" up to 4.5" OD, 15 gauge or thicker',
        7306305056: 'Other finish, 2" or smaller OD, 15 gauge or thicker',
        7306305057: 'Other finish, over 2" up to 4.5" OD, 15 gauge or thicker',
    }),
    Category("chainlink", "Chain link", {
        7314410030: "Chain link fencing, woven, of iron or steel wire, plated or coated with zinc",
        7314420030: "Chain link fencing, woven, of iron or steel wire, coated with plastics",
    }, labels={
        7314410030: "Galvanized",
        7314420030: "Plastic coated",
    }),
    Category("wire", "Wire and coils", {
        7213913093: "Bars and rods, hot-rolled, in irregularly wound coils, of iron or nonalloy "
                    "steel, circular cross section under 14 mm, not tempered or treated, other",
    }),
]

OTHER = "Other"
_BY_CODE = {h: c for c in CATEGORIES for h in c.products}
_BY_SLUG = {c.slug: c for c in CATEGORIES}


def all_codes():
    return [h for c in CATEGORIES for h in c.products]


DEFAULT_HTS = all_codes()


def category_of(hts) -> str:
    c = _BY_CODE.get(int(hts))
    return c.name if c else OTHER


def description(hts) -> str | None:
    c = _BY_CODE.get(int(hts))
    return c.products[int(hts)] if c else None


def label(hts) -> str | None:
    """Short plain-English label, or the full description if there's no label."""
    c = _BY_CODE.get(int(hts))
    return (c.labels.get(int(hts)) or c.products[int(hts)]) if c else None


def codes_for(slugs):
    """HTS codes for a list of category slugs, e.g. ["chainlink", "wire"]."""
    return [h for s in slugs for h in _BY_SLUG[s].products]


def sort_key(hts):
    """Category order first, then the order within the category; unknown codes last."""
    hts = int(hts)
    if hts in _BY_CODE:
        cat = _BY_CODE[hts]
        return (CATEGORIES.index(cat), list(cat.products).index(hts), hts)
    return (len(CATEGORIES), 0, hts)


def hts_code(hts) -> str:
    """7306305031 -> 7306.30.5031"""
    hts = int(hts)
    return f"{hts // 10**6}.{hts // 10**4 % 100:02d}.{hts % 10**4:04d}"
