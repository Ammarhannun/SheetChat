"""Turn a typed question into a v1 plan using fixed word rules. This is NOT an AI model.

The rules only propose a plan. The interface shows it back as an editable sentence,
the person must confirm it, and engine.py does every calculation. Anything the rules
cannot express in plan schema v1 is refused instead of guessed.
"""

import calendar
import re

from data_explorer.contracts import AnalysisPlan

# Questions that v1 plans cannot answer. Refused rather than approximated.
UNSUPPORTED = {
    "predict": "predictions",
    "forecast": "forecasts",
    "future": "predictions",
    "next month": "predictions",
    "next year": "predictions",
    "why": "explanations",
    "median": "medians",
    "percent": "percentages",
    "percentage": "percentages",
    "%": "percentages",
    "proportion": "percentages",
    "ratio": "ratios",
    "correlat": "correlations",
    "trend": "trends",
    "growth": "growth rates",
}

# Everyday words for common column names. Only used when that column exists.
SYNONYMS = {
    "store": ["shop", "branch", "outlet"],
    "product": ["item"],
    "site": ["location", "place"],
    "sales": ["revenue", "money", "dollars", "income", "earned", "takings"],
    "units": ["quantity", "qty", "pieces", "sold"],
    "date": ["day"],
}

GROUP_WORDS = r"(?:by|each|per|every|which|what|across|between)"
MEAN_WORDS = ("average", "mean", "typical", "avg")
COUNT_WORDS = ("how many", "count", "number of")
SUM_WORDS = ("total", "sum", "add up", "most", "least", "highest", "lowest", "top", "best")

MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
MONTHS.update({name.lower(): i for i, name in enumerate(calendar.month_abbr) if name})
MONTHS.pop("may", None)
MONTHS["may"] = 5


def pattern(phrase):
    """Whole-word match that also accepts a simple plural."""
    words = re.escape(phrase.lower().strip())
    return re.compile(rf"(?<![a-z0-9]){words}(?:s|es)?(?![a-z0-9])")


def single(word):
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def column_names(column):
    name = column.name.lower().replace("_", " ")
    names = {name, single(name)}
    for key, extra in SYNONYMS.items():
        if single(name) == key or name == key:
            names.update(extra)
    return sorted(names, key=len, reverse=True)


def interpret(request, dataset, values, default_measure, date_ranges):
    """Return {"plan", "notes"} or raise ValueError with a plain message."""
    text = " " + re.sub(r"\s+", " ", request.lower()) + " "
    for word, label in UNSUPPORTED.items():
        if (word in text) if not word.isalpha() else pattern(word).search(text):
            raise ValueError(label)

    columns = dataset.profile.columns
    used = []  # character spans already explained by a value or date

    def free(match):
        return all(match.end() <= a or match.start() >= b for a, b in used)

    def find(phrase):
        for match in pattern(phrase).finditer(text):
            if free(match):
                return match
        return None

    notes = []
    filters = []

    # 1. Values from the file, e.g. "pens" -> Product is "Pen". Longest first.
    candidates = sorted(
        ((column, value) for column, items in values.items() for value in items),
        key=lambda pair: len(pair[1]),
        reverse=True,
    )
    found = []
    for column, value in candidates:
        if len(value.strip()) < 2:
            continue
        match = find(value)
        if match:
            used.append(match.span())
            found.append((match.start(), column, value))
    chosen = {}
    for _, column, value in sorted(found):
        if column in chosen:
            notes.append(
                f"I can only match one {column} at a time, so I used “{chosen[column]}” "
                f"and left out “{value}”."
            )
            continue
        chosen[column] = value
        filters.append({"column": column, "operator": "eq", "value": value})

    # 2. Months and years, e.g. "in November" or "during 2026".
    date_column = next((c.name for c in columns if c.kind == "date"), None)
    if date_column and date_column in date_ranges:
        first_year = int(date_ranges[date_column]["start"][:4])
        month_match = re.search(
            r"(?<![a-z])(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")(?![a-z])"
            r"(?:\s+(\d{4}))?",
            text,
        )
        year_match = re.search(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)", text)
        if month_match:
            month = MONTHS[month_match.group(1)]
            year = int(month_match.group(2) or first_year)
            end = (year + 1, 1) if month == 12 else (year, month + 1)
            filters += [
                {"column": date_column, "operator": "gte", "value": f"{year}-{month:02d}-01"},
                {"column": date_column, "operator": "lt", "value": f"{end[0]}-{end[1]:02d}-01"},
            ]
            used.append(month_match.span())
            if not month_match.group(2):
                notes.append(f"You didn’t say a year, so I used {year}.")
        elif year_match:
            year = int(year_match.group(1))
            filters += [
                {"column": date_column, "operator": "gte", "value": f"{year}-01-01"},
                {"column": date_column, "operator": "lt", "value": f"{year + 1}-01-01"},
            ]
            used.append(year_match.span())

    # 3. Columns named in the question (or an everyday word for them).
    numbers, groups, explicit = [], [], []
    for column in columns:
        for name in column_names(column):
            match = find(name)
            if not match:
                continue
            if column.kind == "number":
                numbers.append((match.start(), column.name))
            else:
                groups.append((match.start(), column.name))
                before = text[: match.start()].split()[-2:]
                if any(re.fullmatch(GROUP_WORDS, w) for w in before):
                    explicit.append(column.name)
            break
    numbers = [name for _, name in sorted(numbers)]
    groups = [name for _, name in sorted(groups)]

    # 4. What to calculate.
    has = lambda words: any(pattern(w).search(text) for w in words)  # noqa: E731
    if has(MEAN_WORDS):
        metric = "mean"
    elif has(COUNT_WORDS) and not numbers:
        metric = "count_rows"
    elif numbers or has(SUM_WORDS) or has(COUNT_WORDS):
        metric = "sum"
    else:
        metric = "count_rows"

    measure = None
    if metric != "count_rows":
        if numbers:
            measure = numbers[0]
            if len(numbers) > 1:
                notes.append(f"I can work with one number column at a time, so I used {measure}.")
        elif default_measure:
            measure = default_measure
            notes.append(f"You didn’t say which numbers to use, so I picked {measure}.")
        else:
            metric = "count_rows"

    # 5. What to split by. Columns already used as a value filter are skipped
    # unless the question says "by/each/which <column>".
    filtered = {f["column"] for f in filters}
    options = [g for g in groups if g in explicit or g not in filtered]
    group_by = next((g for g in options if g in explicit), options[0] if options else None)
    if group_by and len(options) > 1:
        notes.append(f"I can split by one column at a time, so I used {group_by}.")

    if not (filters or numbers or groups or has(MEAN_WORDS + COUNT_WORDS + SUM_WORDS)):
        raise ValueError(None)

    plan = AnalysisPlan(
        schema_version="1",
        dataset_id=dataset.profile.dataset_id,
        filters=filters,
        group_by=group_by,
        metric=metric,
        measure=measure,
        chart="bar" if group_by else "table",
    )
    return {"plan": plan.model_dump(), "notes": notes}
