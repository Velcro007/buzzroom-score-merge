"""Offline scoring for named columns, using exact arithmetic until JSON export."""
from decimal import Decimal, InvalidOperation
from fractions import Fraction


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(value, label):
    try:
        result = Decimal(str(value).strip())
    except InvalidOperation:
        raise ValueError(f"{label}: expected a number") from None
    require(result.is_finite(), f"{label}: expected a finite number")
    return Fraction(result)


def positive(value, label):
    result = number(value, label)
    require(result > 0, f"{label}: must be positive")
    return result


def as_json(value):
    return int(value) if value.denominator == 1 else float(value)


def index(records, key, label):
    require(isinstance(records, list) and records, f"{label}: expected non-empty rows")
    result = {}
    for i, row in enumerate(records, 1):
        require(isinstance(row, dict), f"{label} row {i}: expected object")
        raw = row.get(key)
        require(type(raw) in (str, int), f"{label} row {i}: missing or invalid ID")
        code = str(raw).strip()
        require(code and code not in result, f"{label} row {i}: empty or duplicate ID {code}")
        result[code] = row
    return result


def parse_rubric(items):
    require(isinstance(items, dict) and items, "rubric: expected named criteria")
    criteria = {}
    for name, spec in items.items():
        require(name.strip() and isinstance(spec, dict), "Invalid criterion")
        require(set(spec) <= {"max", "points", "optional"}, f"{name}: unknown option")
        maximum = positive(spec["max"], name)
        points = positive(spec.get("points", spec["max"]), name)
        optional = spec.get("optional", False)
        require(type(optional) is bool, f"{name}: optional must be boolean")
        criteria[name] = (maximum, points, optional)
    return criteria


def parse_reviewers(reviewers, criteria):
    require(isinstance(reviewers, dict) and reviewers, "reviewers: expected named sources")
    result = {}
    for name, source in reviewers.items():
        require(name.strip() and isinstance(source, dict), "Invalid reviewer")
        require(set(source) <= {"id", "columns", "comment", "weight", "rows"},
                f"{name}: unknown option")
        columns = source["columns"]
        require(isinstance(columns, dict) and set(columns) == set(criteria),
                f"{name}: map every rubric item exactly once")
        fields = [source["id"], *columns.values()]
        if "comment" in source:
            fields.append(source["comment"])
        require(all(isinstance(f, str) and f.strip() for f in fields)
                and len(set(fields)) == len(fields), f"{name}: invalid or repeated column")
        rows = index(source["rows"], source["id"], name)
        weight = positive(source.get("weight", 1), name)
        result[name] = (rows, columns, source.get("comment"), weight)
    return result


def evaluate(code, record, criteria, reviewers, method, minimum, partial):
    omitted = record.get("omitted", [])
    require(isinstance(omitted, list) and all(isinstance(x, str) for x in omitted),
            "omitted must be an array of criterion names")
    require(all(item in criteria and criteria[item][2] for item in omitted),
            "Only optional items may be omitted")
    require(set(omitted) != set(criteria), "All criteria omitted; check eligibility")
    missing = [name for name, (rows, *_) in reviewers.items() if code not in rows]
    require(partial or not missing, f"Missing source rows: {missing}")
    comments = {}
    scores = {item: {} for item in criteria}
    for name, (rows, columns, comment, weight) in reviewers.items():
        if code not in rows:
            continue
        row = rows[code]
        if comment is not None:
            require(comment in row, f"{name}: missing comment column {comment}")
            require(row[comment] is None or isinstance(row[comment], str),
                    f"{name}: expected text feedback")
            comments[name] = row[comment]
        for item, column in columns.items():
            require(column in row, f"{name}: missing score column {column}")
            raw = row[column]
            if raw is None or (isinstance(raw, str) and not raw.strip()):
                continue
            value = number(raw, f"{name}/{item}")
            require(0 <= value <= criteria[item][0], f"{name}/{item}: score out of range")
            require(item not in omitted, f"{item}: scored but marked omitted")
            scores[item][name] = (value, weight)

    contributions = []
    pending = []
    details = {}
    for item, marks in scores.items():
        maximum, points, _ = criteria[item]
        mean = earned = None
        if marks:
            mean = sum(v * w for v, w in marks.values()) / sum(w for _, w in marks.values())
        if item not in omitted:
            if len(marks) < minimum:
                pending.append(item)
            else:
                earned = mean * points / maximum
                contributions.append(earned)
        details[item] = {
            "scores": {name: as_json(v) for name, (v, _) in marks.items()},
            "mean": as_json(mean) if mean is not None else None,
            "earned": as_json(earned) if earned is not None else None,
        }
    total = None
    if contributions and not pending:
        total = as_json(method(contributions))
    return {"id": code, "items": details, "comments": comments, "omitted": omitted,
            "missing_reviewers": missing, "pending": pending, "total": total}


def plan(data):
    require(set(data) <= {"rubric", "reviewers", "roster", "method",
                          "min_reviews", "allow_missing_rows"}, "Unknown input option")
    method_name = data.get("method", "sum")
    require(method_name in ("sum", "best"), "method must be sum or best")
    method = sum if method_name == "sum" else max
    criteria = parse_rubric(data["rubric"])
    reviewers = parse_reviewers(data["reviewers"], criteria)
    roster = index(data["roster"], "id", "roster")
    minimum = data.get("min_reviews", 1)
    require(type(minimum) is int and 1 <= minimum <= len(reviewers), "Invalid min_reviews")
    partial = data.get("allow_missing_rows", False)
    require(type(partial) is bool, "allow_missing_rows must be boolean")
    result = {
        "method": method_name,
        "maximum": as_json(method(points for _, points, _ in criteria.values())),
        "rows": [], "blocked": {},
        "unmatched": {name: sorted(rows.keys() - roster.keys())
                      for name, (rows, *_) in reviewers.items()},
    }
    for code, record in roster.items():
        try:
            row = evaluate(code, record, criteria, reviewers, method, minimum, partial)
            result["rows"].append(row)
        except ValueError as exc:
            result["blocked"][code] = str(exc)
    return result
