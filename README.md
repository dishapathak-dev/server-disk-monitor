# Server Disk Capacity Monitor

## 1. Project Overview
A Python command-line application that monitors server disk capacity using daily CSV snapshots and configurable JSON alert rules. It detects high disk utilization, consecutive daily growth, estimated time to disk full, and inode/disk utilization divergence.

## 2. Project Files
- `alert.py` – Main application and alert detection logic.
- `disk_usage.csv` – Server disk usage input data.
- `rules.json` – Configurable alert rules.
- `test_alerts.py` – Automated unit tests.

## 3. Requirements
- Python 3
- No external Python packages required.

## 4. How to Run

Open the terminal in the project directory and execute:

```bash
python alert.py disk_usage.csv rules.json
```

The application prints alerts sorted by date and rule ID.

To run the automated tests:

```bash
python -m unittest -v
```

## 5. Testing
The project includes 11 unit tests covering:
- Utilization thresholds and hysteresis.
- Consecutive daily growth.
- Days-to-full calculations.
- Zero-growth handling.
- Inode divergence.
- CSV date sorting.
- Alert sorting.
- Invalid CSV values.
- Duplicate host/date records.
- Missing dates in growth streaks.
- Prevention of repeated inode alerts.

All 11 tests passed during the latest test run.

## 6. AI Assistance and Learning
AI tools were used as development assistance to understand Python concepts, review logic, identify errors, and improve test coverage.

Example prompts used:
- "Help me implement disk utilization alerts with hysteresis."
- "Explain how to calculate daily growth over consecutive days."
- "Help me debug errors in my Python code."
- "Suggest edge-case unit tests for CSV validation and alert detection."

AI-generated suggestions required review and correction. During development, issues included inconsistent alert return formats, indentation errors, and incorrect variable references. These were corrected by reviewing the code, making changes, and rerunning the tests.

The final implementation and its logic were reviewed and tested to improve understanding of the solution.