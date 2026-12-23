#!/usr/bin/env python
"""iconstyle-drift — 从现有图标集抽出风格契约，再拿它判新画出来的图标有没有漂。

上游 skill 说的是「先匹配现有图标风格再画新集」，但「匹配」停在人眼。这里把匹配做成
从样本集量出来的数值边界：viewBox、线宽、线帽、调色板、圆角、path 命令集、精度。
边界是相对的，不由任何固定参考线给出 —— 换一套图标，契约跟着换。

    python iconstyle.py sample fixtures/corpus -o style.json
    python iconstyle.py check  style.json new-icon.svg --json
"""

import argparse
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
VERBS = set("MmLlHhVvCcSsQqTtAaZz")
NUM_ATTRS = ("stroke-width", "rx", "ry")
ENUM_ATTRS = ("stroke-linecap", "stroke-linejoin", "stroke")
WEIGHT = {
    "S001": 25,
    "S002": 12,
    "S003": 15,
    "S004": 15,
    "S005": 8,
    "S006": 8,
    "S007": 6,
    "S008": 4,
    "S009": 6,
    "S010": 5,
    "S011": 20,
    "S012": 40,
}


class Usage(Exception):
    pass


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower()


def _num(v):
    return float(v.strip().rstrip("px"))


def _sorted_uniq(vals):
    out = []
    for v in vals:
        if v not in out:
            out.append(v)
    return sorted(out, key=lambda x: (isinstance(x, str), x))


def _decimals(text):
    best = 0
    for m in re.finditer(r"-?\d+\.(\d+)", text):
        best = max(best, len(m.group(1)))
    return best


def _sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _fill_policy(fills):
    solid = [f for f in fills if f and f.lower() not in ("none", "transparent")]
    hollow = [f for f in fills if f and f.lower() in ("none", "transparent")]
    if solid and hollow:
        return "mixed"
    if solid:
        return "solid"
    if hollow:
        return "outline"
    return "absent"


def tokens(path):
    """读一个 SVG，抽出可比对的风格 token。解析失败抛 ValueError。"""
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as e:
        raise ValueError(f"{path}: {e}") from e
    if _local(root.tag) != "svg":
        raise ValueError(f"{path}: 根节点不是 svg")

    vb = (root.get("viewBox") or "").replace(",", " ").split()
    # 真实图标集把 stroke/fill/cap 写在根 <svg> 上靠继承传下去，得先收根上那层
    inherit = {
        a: (root.get(a) or "").strip().lower()
        for a in NUM_ATTRS + ENUM_ATTRS + ("fill",)
    }
    tok = {
        "path": path,
        "viewBox": [_num(x) for x in vb[2:4]] if len(vb) >= 4 else None,
        "shapes": 0,
        "strokeWidths": [],
        "caps": [],
        "joins": [],
        "colors": [],
        "radii": [],
        "verbs": [],
        "decimals": 0,
        "fill": [],
        "transform": False,
    }
    for el in root.iter():
        name = _local(el.tag)
        if el.get("transform"):
            tok["transform"] = True
        if name not in SHAPES:
            continue
        tok["shapes"] += 1
        for attr in NUM_ATTRS:
            val = el.get(attr) or inherit.get(attr)
            if not val:
                continue
            try:
                num = _num(val)
            except ValueError:
                continue
            tok["strokeWidths" if attr == "stroke-width" else "radii"].append(num)
            tok["decimals"] = max(tok["decimals"], _decimals(val))
        for attr, slot in (
            ("stroke-linecap", "caps"),
            ("stroke-linejoin", "joins"),
            ("stroke", "colors"),
            ("fill", "fill"),
        ):
            val = (el.get(attr) or inherit.get(attr) or "").strip().lower()
            if val:
                tok[slot].append(val)
        if name == "path" and el.get("d"):
            tok["verbs"].extend(re.findall(r"[MmLlHhVvCcSsQqTtAaZz]", el.get("d")))
            tok["decimals"] = max(tok["decimals"], _decimals(el.get("d")))
    return tok


def sample(ref_dir):
    """把一个参考目录变成契约。样本少于 2 个不给做，单张定不出范围。"""
    files = (
        sorted(
            os.path.join(ref_dir, n)
            for n in os.listdir(ref_dir)
            if n.lower().endswith(".svg")
        )
        if os.path.isdir(ref_dir)
        else []
    )
    if len(files) < 2:
        raise Usage(f"{ref_dir}: 参考样本至少要 2 个 svg，现在 {len(files)} 个")

    toks = [tokens(f) for f in files]
    no_vb = [t["path"] for t in toks if not t["viewBox"]]
    if no_vb:
        raise Usage(f"参考样本缺 viewBox: {no_vb[0]}")

    def span(key):
        raw = [t[key] for t in toks]
        vals = [v for r in raw for v in (r if isinstance(r, list) else [r])]
        return {"min": min(vals), "max": max(vals)} if vals else None

    return {
        "version": 1,
        "source": os.path.basename(os.path.normpath(ref_dir)),
        "samples": [{"sha256": _sha256(f), "name": os.path.basename(f)} for f in files],
        "viewBox": span("viewBox"),
        "strokeWidths": _sorted_uniq([v for t in toks for v in t["strokeWidths"]]),
        "radii": _sorted_uniq([v for t in toks for v in t["radii"]]),
        "caps": _sorted_uniq([v for t in toks for v in t["caps"]]),
        "joins": _sorted_uniq([v for t in toks for v in t["joins"]]),
        "colors": _sorted_uniq([v for t in toks for v in t["colors"]]),
        "verbs": _sorted_uniq([v for t in toks for v in t["verbs"]]),
        "fills": _sorted_uniq([_fill_policy(t["fill"]) for t in toks]),
        "shapes": span("shapes"),
        "maxDecimals": max([t["decimals"] for t in toks] + [0]),
        "transformAllowed": any(t["transform"] for t in toks),
    }


def _emit(findings, code, where, detail):
    findings.append({"code": code, "at": where, "detail": detail})


def check(contract, target):
    """拿契约判一张图。返回 (findings, 扣分)。"""
    findings = []
    try:
        tok = tokens(target)
    except ValueError as e:
        return [{"code": "S012", "at": "-", "detail": str(e)}], WEIGHT["S012"]

    if not tok["viewBox"]:
        _emit(findings, "S011", "-", "缺 viewBox")
    else:
        vb = contract.get("viewBox")
        if vb and not all(vb["min"] <= v <= vb["max"] for v in tok["viewBox"]):
            _emit(
                findings,
                "S001",
                "svg",
                f"viewBox {tok['viewBox']} 越界 {vb['min']}-{vb['max']}",
            )
    if tok["transform"] and not contract.get("transformAllowed"):
        _emit(findings, "S010", "svg", "用了 transform，样本里没有")

    allowed = {
        k: set(contract.get(k) or [])
        for k in ("strokeWidths", "radii", "caps", "joins", "colors", "verbs")
    }

    for i, w in enumerate(tok["strokeWidths"]):
        if allowed["strokeWidths"] and w not in allowed["strokeWidths"]:
            _emit(findings, "S002", f"shape[{i}]", f"stroke-width {w} 不在样本集合")
    for i, r in enumerate(tok["radii"]):
        if r and allowed["radii"] and r not in allowed["radii"]:
            _emit(findings, "S006", f"shape[{i}]", f"圆角 {r} 不在样本集合")
    for i, c in enumerate(tok["caps"]):
        if allowed["caps"] and c not in allowed["caps"]:
            _emit(findings, "S005", f"shape[{i}]", f"linecap {c} 不在样本集合")
    for i, j in enumerate(tok["joins"]):
        if allowed["joins"] and j not in allowed["joins"]:
            _emit(findings, "S005", f"shape[{i}]", f"linejoin {j} 不在样本集合")
    for i, c in enumerate(tok["colors"]):
        if allowed["colors"] and c not in allowed["colors"]:
            _emit(findings, "S003", f"shape[{i}]", f"颜色 {c} 不在调色板")

    policy = _fill_policy(tok["fill"])
    if contract.get("fills") and policy not in contract["fills"]:
        _emit(findings, "S004", "svg", f"填充策略 {policy} 不在样本形态")

    stray = [v for v in tok["verbs"] if v not in allowed["verbs"]]
    if stray and allowed["verbs"]:
        _emit(findings, "S007", "-", f"path 命令越界: {''.join(sorted(set(stray)))}")

    if "maxDecimals" in contract and tok["decimals"] > contract["maxDecimals"]:
        _emit(
            findings,
            "S008",
            "-",
            f"坐标精度 {tok['decimals']} 位，样本最多 {contract.get('maxDecimals')} 位",
        )

    sp = contract.get("shapes")
    if sp and not sp["min"] <= tok["shapes"] <= sp["max"]:
        _emit(
            findings,
            "S009",
            "svg",
            f"{tok['shapes']} 个图形元素，样本 {sp['min']}-{sp['max']}",
        )

    penalty = sum(WEIGHT.get(f["code"], 5) for f in findings)
    return findings, penalty


def score_of(penalty):
    return max(0, 100 - penalty)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="iconstyle")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp_s = sub.add_parser("sample", help="从参考目录生成风格契约")
    sp_s.add_argument("ref")
    sp_s.add_argument("-o", "--out", default="-")

    sp_c = sub.add_parser("check", help="拿契约判目标图")
    sp_c.add_argument("contract")
    sp_c.add_argument("target", nargs="+")
    sp_c.add_argument("--threshold", type=int, default=80)
    sp_c.add_argument("--json", action="store_true")
    sp_c.add_argument("-o", "--out", default="-")

    args = ap.parse_args(argv)
    try:
        if args.cmd == "sample":
            data = sample(args.ref)
            body = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
            if args.out == "-":
                sys.stdout.write(body)
            else:
                with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(body)
            return 0

        with open(args.contract, encoding="utf-8") as fh:
            contract = json.load(fh)
    except (OSError, Usage, ValueError, json.JSONDecodeError) as e:
        print(f"错误: {e}", file=sys.stderr)
        return 2

    targets = []
    for t in args.target:
        if os.path.isdir(t):
            targets.extend(
                sorted(
                    os.path.join(t, n)
                    for n in os.listdir(t)
                    if n.lower().endswith(".svg")
                )
            )
        else:
            targets.append(t)
    if not targets:
        print("错误: 目标里没有 svg", file=sys.stderr)
        return 2

    worst, report = 100, []
    for target in targets:
        findings, penalty = check(contract, target)
        s = score_of(penalty)
        worst = min(worst, s)
        report.append(
            {
                "target": target,
                "score": s,
                "verdict": "pass" if s >= args.threshold else "drift",
                "findings": findings,
            }
        )
        if not args.json:
            print(f"{target}: score={s} {report[-1]['verdict']}")
            for f in findings:
                print(f"  {f['code']} @{f['at']}: {f['detail']}")

    if args.json or args.out != "-":
        body = (
            json.dumps(
                {"threshold": args.threshold, "results": report},
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
        if args.out == "-":
            sys.stdout.write(body)
        else:
            with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(body)
    return 0 if worst >= args.threshold else 1


if __name__ == "__main__":
    sys.exit(main())
