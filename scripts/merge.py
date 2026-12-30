"""Preview general rubric merges or legacy Buzzroom Sheets input offline."""
import json
import re
import sys
from decimal import Decimal, InvalidOperation

if __package__:
    from . import rubric
else:
    import rubric


def field(row, index):
    if index >= len(row) or row[index] is None or row[index] == "":
        return None
    return row[index]


def index_rows(rows, label):
    if not isinstance(rows, list):
        raise ValueError(f"{label} 需要二维数组")
    indexed = {}
    for position, row in enumerate(rows, 1):
        if not isinstance(row, list):
            raise ValueError(f"{label} 第 {position} 条不是数组")
        if all(value in (None, "") for value in row):
            continue
        code = str(field(row, 0) or "").strip()
        if not code or code in indexed or code == "匿名编号":
            raise ValueError(f"{label} 第 {position} 条编号缺失、重复或包含表头：{code}")
        indexed[code] = row
    if not indexed:
        raise ValueError(f"{label} 为空，请核对来源及范围")
    return indexed


def score(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation:
        raise ValueError("非数字评分") from None
    if not number.is_finite() or not 0 <= number <= 10:
        raise ValueError("评分超出 0–10")
    return number


def mean(values):
    available = [v for v in values if v is not None]
    return sum(available) / len(available) if available else None


def show(value):
    return format(value.normalize(), "f")


def number_json(value):
    return int(value) if value == int(value) else float(value)


def unique_keys(pairs):
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError(f"Duplicate JSON key: {key}")
        record[key] = value
    return record


def review_state(task, marks):
    count = sum(v is not None for v in marks)
    return task + " " + ("待评", "单评", "双评")[count]


def merge_row(code, row, sources):
    a_marks = [score(field(src, 7)) for src in sources]
    b_marks = [score(field(src, 8)) for src in sources]
    a, b = mean(a_marks), mean(b_marks)
    comments = [field(src, 10) for src in sources]
    if any(c is not None and not isinstance(c, str) for c in comments):
        raise ValueError("K 列评语格式异常")
    missing_a = field(row, 3) == "待补" or any(
        field(src, 9) == "待补 A" for src in sources
    )
    no_b = field(row, 4) == "未提交"
    problems = []
    for i, src in enumerate(sources):
        if field(src, 4) and field(row, 4) and field(src, 4) != field(row, 4):
            problems.append(f"来源 {i+1} 与汇总表的 B 提交信息不一致")
        if "待评" in str(field(src, 9)) and (a_marks[i] is not None or b_marks[i] is not None):
            problems.append(f"来源 {i+1} 有实分，状态仍待评，已按实分计算")
    if missing_a and a is not None:
        problems.append("A 待补标记与有效分并存，核对后再发布")
    if no_b and b is not None:
        problems.append("B 标为未提交却有分，核对后再发布")
    if not no_b and b is None:
        problems.append("核对 B 提交和评分，暂缓发布最终分")
    if not any(c and c.strip() for c in comments) and a is not None:
        problems.append("无正式评语，不能推断评分理由")

    bonus = b * Decimal("0.30") if b is not None else Decimal(0)
    final = comparison = announcement = None
    state = review_state("A", a_marks)
    if a is None:
        if missing_a:
            state = "待补 A"
        else:
            problems.append("A 尚无有效分，不能据此认定缺交")
    elif (no_b and b is None) or (not no_b and b is not None):
        final = a + bonus
        comparison = max(a, b) if b is not None else a
        announcement = f"你本次 Buzzroom 作业的最终成绩是 {show(final)} 分（满分 13 分）。"
        if b is None:
            announcement += f"我们按必做作业 A 的得分计分。你在 A 中得了 {show(a)} 分（满分 10 分）。"
        else:
            announcement += (
                f"必做作业 A 得 {show(a)} 分，选做作业 B 得 {show(b)} 分，"
                f"两项各按 10 分制评分。我们将 B 的得分按 30% 折算，加了 {show(bonus)} 分。"
            )
    if not no_b or b is not None:
        state += " · " + review_state("B", b_marks)
    outputs = [a_marks[0], b_marks[0], a_marks[1], b_marks[1],
               a, b, final, comparison, *comments]
    changes = []
    for i, expected in enumerate(outputs, 6):
        existing = field(row, i)
        if isinstance(expected, Decimal) and existing is not None:
            try:
                if abs(Decimal(str(existing)) - expected) < Decimal("1e-10"):
                    continue
            except InvalidOperation:
                pass
        if existing != expected:
            changes.append(chr(65 + i))
            if existing is not None and expected is None:
                problems.append(f"{chr(65+i)} 列原有内容将变空，核实后再覆盖")
    if field(row, 17) != state:
        changes.append("R")
    old_mail = field(row, 16) or ""
    if not isinstance(old_mail, str):
        raise ValueError("Q 列不是文本")
    mail_review = any(column != "N" for column in changes) or not old_mail
    if re.search(r"老师|另一位评阅|两种合分|取高标准|标准\s*[12]", old_mail):
        mail_review = True
    if final is not None and not re.search(
        r"最终成绩[为是约\s]*" + re.escape(show(final)) + r"(?:\.0+)?\s*分", old_mail
    ):
        mail_review = True
    if final is not None and re.findall(r"(?m)^([1-5])、", old_mail) != list("12345"):
        mail_review = True
    return {"id": code, "G_to_P": outputs, "R": state, "changed": changes,
            "review_Q": mail_review, "score_paragraph": announcement, "checks": problems}


def plan(data):
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    if "rubric" in data or "reviewers" in data:
        return rubric.plan(data)
    summary = index_rows(data["summary"], "评分汇总")
    sources = [index_rows(data[key], key) for key in ("teacher1", "teacher2")]
    result = {"rows": [], "blocked": {}, "unmatched": {}}
    for i, src in enumerate(sources, 1):
        result["unmatched"][f"teacher{i}"] = sorted(src.keys() - summary.keys())
    for code, row in summary.items():
        missing = [str(i) for i, src in enumerate(sources, 1) if code not in src]
        if missing:
            result["blocked"][code] = "缺少来源行，核对来源 " + "、".join(missing)
            continue
        try:
            result["rows"].append(merge_row(code, row, [src[code] for src in sources]))
        except ValueError as error:
            result["blocked"][code] = str(error)
    return result


if __name__ == "__main__":
    try:
        output = plan(json.load(sys.stdin, object_pairs_hook=unique_keys))
        print(json.dumps(output, ensure_ascii=False, default=number_json, allow_nan=False))
    except (KeyError, ValueError, TypeError) as error:
        sys.exit(f"请核对输入：{error}")
