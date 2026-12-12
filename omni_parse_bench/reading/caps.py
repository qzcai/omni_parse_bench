# ruff: noqa: E501
"""The named resource and reading caps of the scorer (stated by name in the paper): each is a bound, not a rule of
the text, and each has a rationale here."""

# `heading_levels` tries at most this many ways to pair the gold's headings with the page's candidate headings
# (a product of per-heading candidate lists): a page with a decoy copy of every heading would otherwise cost
# the product of their counts; no faithful page comes near it.
MAX_COMBOS = 20_000

# `verbatim` reads the line-end hyphens of a region kept or joined, one reading per choice (two to the power of
# the number of hyphens): past this many hyphens it reads only all kept and all joined, so a region of hundreds
# of hyphens costs two readings and not two to the n.
MAX_WRAP_CHOICES = 8

# A raised run of at most this many characters is a footnote or affiliation mark (free to leave out); a longer
# one (`10<sup>12</sup>`, a raised word) is content. Three covers `a,b`, `1,2` and `*†‡`.
MARK_CHARS = 3
