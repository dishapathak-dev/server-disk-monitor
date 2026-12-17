
import csv
import json
import sys
from datetime import datetime, timedelta
from collections import defaultdict


# --------------------------------------------------
# 1. READ CSV FILE
# --------------------------------------------------

def read_disk_data(filename):
    servers = defaultdict(list)

    with open(filename, "r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        required_columns = {
            "date", "host", "used_gb", "total_gb", "inode_pct"
        }

        if not required_columns.issubset(reader.fieldnames or []):
            raise ValueError("CSV is missing required columns.")

        seen = set()

        for row in reader:
            date = datetime.strptime(row["date"].strip(), "%Y-%m-%d").date()
            host = row["host"].strip()

            if not host:
                raise ValueError("Host cannot be empty.")

            used = float(row["used_gb"])
            total = float(row["total_gb"])
            inode = float(row["inode_pct"])

            if total <= 0 or used < 0:
                raise ValueError(f"Invalid disk values for {host}.")

            if not 0 <= inode <= 100:
                raise ValueError(f"Invalid inode percentage for {host}.")

            if not all(map(lambda x: x == x and abs(x) != float("inf"),
                           [used, total, inode])):
                raise ValueError("CSV contains non-finite numbers.")

            if used > total:
                raise ValueError(f"Used disk exceeds total disk for {host}.")

            key = (date, host)

            if key in seen:
                raise ValueError(f"Duplicate record: {date}, {host}")

            seen.add(key)

            servers[host].append({
                "date": date,
                "used": used,
                "total": total,
                "inode": inode
            })

    # Sort records because input dates may be out of order.
    for host in servers:
        servers[host].sort(key=lambda x: x["date"])

    return servers


# --------------------------------------------------
# 2. READ JSON RULES
# --------------------------------------------------

def read_rules(filename):
    with open(filename, "r", encoding="utf-8") as file:
        rules = json.load(file)

    if not isinstance(rules, list):
        raise ValueError("Rules file must contain a JSON list.")

    allowed_types = {
        "utilization_pct",
        "daily_growth_gb",
        "days_to_full",
        "inode_divergence"
    }

    required_fields = {
        "utilization_pct": ["threshold_pct", "hysteresis_pct"],
        "daily_growth_gb": ["min_delta_gb", "streak_days"],
        "days_to_full": ["lookback_days", "max_days_left"],
        "inode_divergence": ["min_gap_pct"]
    }

    seen_ids = set()

    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError("Each rule must be a JSON object.")

        if "id" not in rule or "host" not in rule or "type" not in rule:
            raise ValueError("Every rule needs id, host and type.")

        rule_id = str(rule["id"])
        rule_type = rule["type"]

        if not rule_id or rule_id in seen_ids:
            raise ValueError(f"Missing or duplicate rule ID: {rule_id}")

        seen_ids.add(rule_id)

        if rule_type not in allowed_types:
            raise ValueError(f"Unknown rule type: {rule_type}")

        for field in required_fields[rule_type]:
            if field not in rule:
                raise ValueError(f"Rule {rule_id} is missing {field}.")

        for field in required_fields[rule_type]:
            value = rule[field]

            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"Rule {rule_id}: {field} must be numeric.")

            if value < 0:
                raise ValueError(f"Rule {rule_id}: {field} cannot be negative.")

        if rule_type in ("daily_growth_gb", "days_to_full"):
            field = "streak_days" if rule_type == "daily_growth_gb" else "lookback_days"
            if not isinstance(rule[field], int) or rule[field] < 1:
                raise ValueError(f"Rule {rule_id}: {field} must be a positive integer.")

        if rule_type == "utilization_pct":
            if rule["threshold_pct"] > 100 or rule["hysteresis_pct"] > 100:
                raise ValueError(f"Rule {rule_id}: percentage cannot exceed 100.")

        if rule_type == "inode_divergence" and rule["min_gap_pct"] > 100:
            raise ValueError(f"Rule {rule_id}: min_gap_pct cannot exceed 100.")

    return rules


# --------------------------------------------------
# 3. ALERT OUTPUT FORMAT
# --------------------------------------------------

def format_alert(date, rule, message):
    return (
        f"{date.isoformat()}      "
        f"{rule['id']}   "
        f"{rule['host']}      "
        f"{message}"
    )


# --------------------------------------------------
# 4. UTILIZATION PERCENTAGE ALERT
# --------------------------------------------------

def check_utilization(records, rule):
    alerts = []

    threshold = rule["threshold_pct"]
    hysteresis = rule["hysteresis_pct"]

    armed = True

    for record in records:
        utilization = record["used"] / record["total"] * 100

        if utilization < threshold - hysteresis:
            armed = True

        elif utilization >= threshold and armed:
            alerts.append(format_alert(
                record["date"],
                rule,
                f"utilization_pct >= {threshold}%"
            ))
            armed = False

    return alerts


# --------------------------------------------------
# 5. DAILY GROWTH ALERT
# --------------------------------------------------

def check_daily_growth(records, rule):
    alerts = []

    minimum = rule["min_delta_gb"]
    required_days = rule["streak_days"]

    streak = 0
    active = False
    previous = None

    for record in records:

        if previous is None:
            previous = record
            continue

        day_gap = (record["date"] - previous["date"]).days
        growth = record["used"] - previous["used"]

        if day_gap != 1 or growth < minimum:
            streak = 0
            active = False

        else:
            streak += 1

            if streak >= required_days and not active:
                alerts.append(format_alert(
                    record["date"],
                    rule,
                    f"daily_growth_gb >= {minimum}GB ({required_days}d)"
                ))
                active = True

        previous = record

    return alerts


# --------------------------------------------------
# 6. DAYS TO FULL ALERT
# --------------------------------------------------



def check_days_to_full(records, rule):
    alerts = []
    lookback = rule["lookback_days"]
    max_days = rule["max_days_left"]
    transitions = []
    active = False

    for index in range(1, len(records)):
        previous = records[index - 1]
        current = records[index]

        day_gap = (current["date"] - previous["date"]).days

        if day_gap <= 0:
            continue

        daily_growth = (current["used"] - previous["used"]) / day_gap
        transitions.append(daily_growth)

        if len(transitions) > lookback:
            transitions.pop(0)

        if len(transitions) < lookback:
            active = False
            continue

        average_growth = sum(transitions) / lookback
        remaining = current["total"] - current["used"]

        if average_growth > 0:
            days_left = remaining / average_growth

            if days_left <= max_days and not active:
                alerts.append(format_alert(
                    current["date"],
                    rule,
                    f"days_to_full <= {max_days}d ({days_left:.0f}d)"
                ))
                active = True

            elif days_left > max_days:
                active = False
        else:
            active = False

    return alerts


# --------------------------------------------------
# 7. INODE DIVERGENCE ALERT
# --------------------------------------------------

def check_inode_divergence(records, rule):
    alerts = []

    minimum_gap = rule["min_gap_pct"]

    for index in range(1, len(records)):
        previous = records[index - 1]
        current = records[index]

        # Only compare consecutive calendar days.
        if current["date"] - previous["date"] != timedelta(days=1):
            continue

        current_disk = current["used"] / current["total"] * 100
        previous_disk = previous["used"] / previous["total"] * 100

        current_gap = current["inode"] - current_disk
        previous_gap = previous["inode"] - previous_disk

        if current_gap >= minimum_gap and previous_gap < minimum_gap:
            alerts.append(format_alert(
                current["date"],
                rule,
                f"inode_divergence >= {minimum_gap}%"
            ))

    return alerts


# --------------------------------------------------
# 8. EVALUATE ALL RULES
# --------------------------------------------------


def evaluate_rules(servers, rules):
    all_alerts = []

    check_functions = {
        "utilization_pct": check_utilization,
        "daily_growth_gb": check_daily_growth,
        "days_to_full": check_days_to_full,
        "inode_divergence": check_inode_divergence
    }

    for rule in rules:
        host = rule["host"]

        if host not in servers:
            continue

        check_function = check_functions[rule["type"]]
        alerts = check_function(servers[host], rule)
        all_alerts.extend(alerts)

    # Sort by date, then numeric rule ID
    def sort_key(alert):
        parts = alert.split()
        date = parts[0]
        rule_id = int(parts[1])
        return (date, rule_id)

    all_alerts.sort(key=sort_key)

    return all_alerts


# --------------------------------------------------
# 9. MAIN PROGRAM
# --------------------------------------------------

def main():
    if len(sys.argv) != 3:
        print("Usage: python alerts.py disk_usage.csv rules.json")
        sys.exit(1)

    csv_file = sys.argv[1]
    json_file = sys.argv[2]

    try:
        servers = read_disk_data(csv_file)
        rules = read_rules(json_file)

        alerts = evaluate_rules(servers, rules)

        for alert in alerts:
            print(alert)

    except (ValueError, OSError, csv.Error, json.JSONDecodeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
