# LLMDict

A sleek dictionary app built with **CustomTkinter** and **SQLite**.

## Setup

```bash
# Create & activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

## Run

```bash
source venv/bin/activate
python app.py
```

## Project Structure

| File               | Purpose                                  |
|--------------------|------------------------------------------|
| `app.py`           | Main CustomTkinter UI (two-column layout)|
| `db.py`            | SQLite database helpers (CRUD)           |
| `requirements.txt` | Python dependencies                      |
