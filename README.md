# Last.fm to SQLite Exporter

Export your Last.fm listening history to a SQLite database.

## Features

- Incremental exports (only fetches new scrobbles)
- Historical recovery mode for missing old data
- Resumable exports with progress persistence
- Robust retry logic with exponential backoff

## Setup

```bash
./setup.sh
cp .env.example .env
# Edit .env with your API key and username
```

Get your API key at: https://www.last.fm/api/account/create

## Usage

```bash
source venv/bin/activate

# Normal export (incremental)
python lastfm_export.py

# Recover missing historical scrobbles
python lastfm_export.py --recover

# Full re-export
python lastfm_export.py --full
```

## Cron Setup

```bash
crontab -e

# Daily at 2 AM
0 2 * * * /path/to/run_lastfm_export.sh

# Every 6 hours
0 */6 * * * /path/to/run_lastfm_export.sh
```

## Query Examples

```sql
sqlite3 lastfm_data.db

-- Top 10 artists
SELECT artist, COUNT(*) as plays FROM scrobbles GROUP BY artist ORDER BY plays DESC LIMIT 10;

-- Scrobbles by year
SELECT strftime('%Y', datetime(timestamp, 'unixepoch')) as year, COUNT(*) FROM scrobbles GROUP BY year;
```

## License

This project is licensed under the GNU Affero General Public License v3.0 (AGPL-3.0-or-later).
See the full license text in the [`LICENSE`](LICENSE) file or at https://www.gnu.org/licenses/agpl-3.0.html.

For commercial licensing inquiries or special agreements, contact the project owner.


