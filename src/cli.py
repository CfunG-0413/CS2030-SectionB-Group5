"""Command-line interface for Ethiopian Market Price Monitor (Section B, Group 5)."""

from __future__ import annotations

import argparse
from pathlib import Path
from tabulate import tabulate

from src.import_data import import_snapshot
from src.reports import (
    resolve_series_id,
    run_changes_to_review,
    run_coverage,
    run_market_comparison_and_group5,
    run_price_history,
)
from src.workflow import (
    get_review_history,
    list_review_queue,
    open_review_case,
    resolve_review_case,
)


def parse_flags(raw: str) -> list[str]:
    return [f.strip() for f in raw.split("|") if f.strip()]


def cmd_import(args: argparse.Namespace) -> None:
    summary = import_snapshot(
        Path(args.markets), Path(args.prices), notes=args.notes
    )
    print(f"Import Batch ID  : {summary.batch_id}")
    print(f"Markets          : {summary.markets_loaded} loaded, {summary.markets_skipped} skipped, {summary.markets_rejected} rejected")
    print(f"Price Observations: {summary.prices_loaded} loaded, {summary.prices_skipped} skipped, {summary.prices_rejected} rejected")
    if summary.rejections:
        print("\nRejected rows:")
        print(tabulate(summary.rejections, headers=["File", "Line", "Reason"], tablefmt="github"))


def cmd_price_history(args: argparse.Namespace) -> None:
    flags = parse_flags(args.flags)
    sid = resolve_series_id(args.commodity_id, args.unit, args.pricetype, args.currency)
    cols, rows = run_price_history(args.market_id, sid, args.start, args.end, flags)
    print(f"Price History | series_id={sid} | market_id={args.market_id} | flags={flags}")
    print(tabulate(rows, headers=cols, tablefmt="github", missingval="MISSING"))


def cmd_group5_compare(args: argparse.Namespace) -> None:
    flags = parse_flags(args.flags)
    sid = resolve_series_id(args.commodity_id, args.unit, args.pricetype, args.currency)
    res = run_market_comparison_and_group5(
        args.market1_id, args.market2_id, sid, args.start, args.end, flags
    )
    print(f"Market Comparison + Group 5 Rule | series_id={sid} | flags={res['flags']}")
    print(f"Matched months : {res['matched_count']}")
    print(f"Excluded months: {[str(m) for m in res['excluded_months']]}")
    print()
    print(tabulate(res["rows"], headers=res["columns"], tablefmt="github", missingval="-"))
    print(f"\nGroup 5 Rule Hits ({len(res['group5_hits'])}):")
    if res["group5_hits"]:
        print(tabulate(res["group5_hits"], headers=res["columns"], tablefmt="github", missingval="-"))


def cmd_changes(args: argparse.Namespace) -> None:
    flags = parse_flags(args.flags)
    sid = resolve_series_id(args.commodity_id, args.unit, args.pricetype, args.currency)
    cols, rows = run_changes_to_review(
        args.market_id, sid, args.start, args.end, flags, pct_threshold=args.threshold
    )
    print(f"Changes to Review | threshold >= {args.threshold}% | flags={flags}")
    print(tabulate(rows, headers=cols, tablefmt="github"))


def cmd_coverage(args: argparse.Namespace) -> None:
    flags = parse_flags(args.flags)
    cols, rows = run_coverage(
        args.admin1, args.commodity_id, args.unit, args.pricetype,
        args.currency, args.start, args.end, flags
    )
    print(f"Coverage Report | admin1={args.admin1} | flags={flags}")
    print(tabulate(rows, headers=cols, tablefmt="github"))


def cmd_open_case(args: argparse.Namespace) -> None:
    case_id, created = open_review_case(
        args.observation_id, args.reason, args.priority, args.reviewer
    )
    if created:
        print(f"Opened NEW review case #{case_id} for observation {args.observation_id} (priority={args.priority}).")
    else:
        print(f"Open case ALREADY EXISTS (#{case_id}) for observation {args.observation_id}; no duplicate created.")


def cmd_queue(args: argparse.Namespace) -> None:
    cols, rows = list_review_queue()
    print(f"Open Review Queue ({len(rows)} cases):")
    print(tabulate(rows, headers=cols, tablefmt="github"))


def cmd_resolve_case(args: argparse.Namespace) -> None:
    res = resolve_review_case(args.case_id, args.decision, args.reason, args.reviewer)
    print(
        f"Resolved case #{res['case_id']} -> decision='{res['decision']}' "
        f"by {res['resolved_by']} at {res['resolved_at']} (audit record committed)."
    )


def cmd_history(args: argparse.Namespace) -> None:
    cols, rows = get_review_history()
    print(tabulate(rows, headers=cols, tablefmt="github", missingval="-"))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="eth-price-monitor", description="Ethiopian Market Price Monitor CLI")
    sub = p.add_subparsers(dest="command", required=True)

    # import
    pi = sub.add_parser("import", help="Import WFP markets & prices CSV snapshot")
    pi.add_argument("--markets", default="data/wfp_markets_eth.csv")
    pi.add_argument("--prices", default="data/wfp_food_prices_eth.csv")
    pi.add_argument("--notes", default="Course snapshot import")
    pi.set_defaults(func=cmd_import)

    # price-history
    ph = sub.add_parser("price-history", help="Report 1: Calendar-month price history (recursive CTE)")
    ph.add_argument("--market-id", type=int, default=9129)
    ph.add_argument("--commodity-id", type=int, default=97)
    ph.add_argument("--unit", default="KG")
    ph.add_argument("--pricetype", default="Retail")
    ph.add_argument("--currency", default="ETB")
    ph.add_argument("--start", default="2025-01-01")
    ph.add_argument("--end", default="2025-12-01")
    ph.add_argument("--flags", default="actual", help="Pipe-separated flags, e.g. 'actual|actual,aggregate'")
    ph.set_defaults(func=cmd_price_history)

    # market-compare (includes Group 5 rule)
    pm = sub.add_parser("market-compare", help="Report 2: Market comparison + Group 5 Rule (defaults to Sec B Group 5)")
    pm.add_argument("--market1-id", type=int, default=9129, help="Default: 9129 (Shahigubi)")
    pm.add_argument("--market2-id", type=int, default=3669, help="Default: 3669 (Dalifagi)")
    pm.add_argument("--commodity-id", type=int, default=97, help="Default: 97 (Sugar)")
    pm.add_argument("--unit", default="KG")
    pm.add_argument("--pricetype", default="Retail")
    pm.add_argument("--currency", default="ETB")
    pm.add_argument("--start", default="2025-01-01")
    pm.add_argument("--end", default="2025-12-01")
    pm.add_argument("--flags", default="actual")
    pm.set_defaults(func=cmd_group5_compare)

    # changes
    pc = sub.add_parser("changes", help="Report 3: Consecutive-month changes above threshold (LAG)")
    pc.add_argument("--market-id", type=int, default=9129)
    pc.add_argument("--commodity-id", type=int, default=97)
    pc.add_argument("--unit", default="KG")
    pc.add_argument("--pricetype", default="Retail")
    pc.add_argument("--currency", default="ETB")
    pc.add_argument("--start", default="2025-01-01")
    pc.add_argument("--end", default="2025-12-01")
    pc.add_argument("--flags", default="actual")
    pc.add_argument("--threshold", type=float, default=10.0)
    pc.set_defaults(func=cmd_changes)

    # coverage
    pv = sub.add_parser("coverage", help="Report 4: Regional coverage counts including 0-month markets")
    pv.add_argument("--admin1", default="Afar")
    pv.add_argument("--commodity-id", type=int, default=97)
    pv.add_argument("--unit", default="KG")
    pv.add_argument("--pricetype", default="Retail")
    pv.add_argument("--currency", default="ETB")
    pv.add_argument("--start", default="2025-01-01")
    pv.add_argument("--end", default="2025-12-01")
    pv.add_argument("--flags", default="actual")
    pv.set_defaults(func=cmd_coverage)

    # open-case
    po = sub.add_parser("open-case", help="Reviewer: open a review case on an observation")
    po.add_argument("--observation-id", type=int, required=True)
    po.add_argument("--reason", required=True)
    po.add_argument("--priority", choices=["normal", "high"], default="high")
    po.add_argument("--reviewer", default="reviewer_1")
    po.set_defaults(func=cmd_open_case)

    # queue
    pq = sub.add_parser("queue", help="Reviewer: view open review queue (high priority, oldest first)")
    pq.set_defaults(func=cmd_queue)

    # resolve-case
    pr = sub.add_parser("resolve-case", help="Reviewer: atomically resolve an open review case")
    pr.add_argument("--case-id", type=int, required=True)
    pr.add_argument("--decision", choices=["Keep", "Follow up", "Insufficient evidence"], required=True)
    pr.add_argument("--reason", required=True)
    pr.add_argument("--reviewer", default="reviewer_1")
    pr.set_defaults(func=cmd_resolve_case)

    # review-history
    prh = sub.add_parser("review-history", help="View review cases and trigger-generated audit log")
    prh.set_defaults(func=cmd_history)

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
