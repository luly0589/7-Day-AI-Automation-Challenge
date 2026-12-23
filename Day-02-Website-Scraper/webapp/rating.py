"""Conservative extraction of a single explicit HTML rating without host rules."""
import re
from html.parser import HTMLParser

WORDS = {word: index for index, word in enumerate(("zero", "one", "two", "three", "four", "five"))}


class RatingParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = []
        self.text_tag = None
        self.scale_valid = True

    def add(self, value):
        if re.fullmatch(r"[0-5](?:\.\d+)?", value.strip()) and float(value) <= 5:
            self.values.append(float(value))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "bestRating" in attrs.get("itemprop", "").split():
            self.scale_valid = attrs.get("content") in {"5", "5.0"}
            return
        if "ratingValue" in attrs.get("itemprop", "").split():
            if "content" in attrs:
                self.add(attrs["content"])
            elif tag not in {"meta", "link", "input"}:
                self.text_tag = tag
            return
        if "data-rating" in attrs:
            scale = attrs.get("data-rating-max", attrs.get("data-max-rating", "5"))
            if scale in {"5", "5.0"}:
                self.add(attrs["data-rating"])
            return
        label = re.fullmatch(r"\s*([0-5](?:\.\d+)?)\s*(?:out of|/)\s*5(?:\s+stars?)?\s*", attrs.get("aria-label", ""), re.I)
        if label:
            self.add(label[1])
            return
        tokens = set(attrs.get("class", "").lower().split())
        if tokens & {"rating", "star-rating", "rating-stars"}:
            values = [str(WORDS[token]) for token in tokens if token in WORDS]
            if len(values) == 1:
                self.add(values[0])

    def handle_data(self, data):
        if self.text_tag:
            self.add(data)

    def handle_endtag(self, tag):
        if tag == self.text_tag:
            self.text_tag = None


def html_rating(html):
    """Use one explicit rating only; competing/recommended ratings remain unknown."""
    if not isinstance(html, str):
        return None
    parser = RatingParser()
    parser.feed(html)
    return parser.values[0] if len(parser.values) == 1 and parser.scale_valid else None
