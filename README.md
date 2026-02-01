# Last.fm to SQLite Exporter

Export your Last.fm listening history and statistics to a SQLite database.

## Features

- **Incremental exports** - Only fetches new scrobbles after initial run
- **Historical recovery** - Recover missing scrobbles from early account history
- **Resumable exports** - Progress is saved; interrupted exports can continue
- **Robust retry logic** - Handles API errors with exponential backoff
- **Top stats replacement** - Updates (not appends) top artists/albums/tracks
- **Perfect for automation** - Designed for daily/weekly cron backups

## Quick Start

### 1. Get Your Last.fm API Key

1. Go to https://www.last.fm/api/account/create
2. Fill out the form (application name, description, etc.)
3. Copy your API Key

### 2. Setup

```bash
# Clone/download the project
cd /path/to/audioscrobbler_lastfm_exporter

# Run setup script
./setup.sh

# Create your .env file
cp .env.example .env
nano .env  # Add your API key and username
```

### 3. Configure .env

Edit `.env` with your credentials:

```bash
LASTFM_API_KEY=your_api_key_here
LASTFM_USERNAME=your_lastfm_username
LASTFM_DB_PATH=./lastfm_data.db
```

### 4. Run

```bash
# Activate virtual environment
source venv/bin/activate

# Run export (incremental)
python lastfm_export.py

# Or use the wrapper script
./run_lastfm_export.sh
```

## Command Line Options

```bash
# Normal incremental export (default)
python lastfm_export.py

# Recover missing historical scrobbles
python lastfm_export.py --recover

# Full export (re-fetch everything)
python lastfm_export.py --full

# Skip fetching top stats
python lastfm_export.py --no-stats
```

## Setting Up Cron Job

### 1. Configure the wrapper script

Edit `run_lastfm_export.sh` and update the `PROJECT_DIR` path.

### 2. Add to crontab

```bash
crontab -e
```

Add one of these lines:

```bash
# Run daily at 2:00 AM (recommended)
0 2 * * * /path/to/audioscrobbler_lastfm_exporter/run_lastfm_export.sh

# Run every 6 hours (for heavy scrobblers)
0 */6 * * * /path/to/audioscrobbler_lastfm_exporter/run_lastfm_export.sh

# Run weekly on Sunday at 3:00 AM
0 3 * * 0 /path/to/audioscrobbler_lastfm_exporter/run_lastfm_export.sh
```

## Database Schema

### scrobbles
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| artist | TEXT | Artist name |
| artist_mbid | TEXT | MusicBrainz artist ID |
| album | TEXT | Album name |
| album_mbid | TEXT | MusicBrainz album ID |
| track | TEXT | Track name |
| track_mbid | TEXT | MusicBrainz track ID |
| timestamp | INTEGER | Unix timestamp |
| date_played | TEXT | Human-readable date |

### top_artists, top_albums, top_tracks
- Stores top items by time period (overall, 7day, 1month, etc.)
- Automatically replaced on each run (not appended)

## Querying Your Data

```sql
-- Connect to database
sqlite3 lastfm_data.db

-- Total scrobbles
SELECT COUNT(*) FROM scrobbles;

-- Top 10 artists
SELECT artist, COUNT(*) as plays 
FROM scrobbles 
GROUP BY artist 
ORDER BY plays DESC 
LIMIT 10;

-- Scrobbles by year
SELECT strftime('%Y', datetime(timestamp, 'unixepoch')) as year, COUNT(*) as plays
FROM scrobbles
GROUP BY year
ORDER BY year;

-- Recent scrobbles
SELECT artist, track, date_played
FROM scrobbles
ORDER BY timestamp DESC
LIMIT 20;

-- First scrobble ever
SELECT artist, track, date_played
FROM scrobbles
ORDER BY timestamp ASC
LIMIT 1;
```

## Troubleshooting

### Missing historical scrobbles

If the script reports missing scrobbles compared to your Last.fm profile:

```bash
python lastfm_export.py --recover
```

This will fetch any scrobbles older than your earliest database entry.

### API Rate Limiting

The script includes 0.25 second delays between requests and handles rate limits automatically. If you still hit issues, the script will retry with exponential backoff.

### Database Migration

If you're upgrading from an older version and see errors about missing columns, run:

```bash
python -c "
import sqlite3
conn = sqlite3.connect('lastfm_data.db')
c = conn.cursor()
for table in ['top_artists', 'top_albums', 'top_tracks']:
    try:
        c.execute(f'ALTER TABLE {table} ADD COLUMN period TEXT NOT NULL DEFAULT \"overall\"')
    except:
        pass
conn.commit()
"
```

## Files

| File | Description |
|------|-------------|
| `lastfm_export.py` | Main export script |
| `run_lastfm_export.sh` | Cron wrapper script |
| `setup.sh` | Initial setup script |
| `.env` | Your credentials (not in git) |
| `.env.example` | Template for .env file |
| `requirements.txt` | Python dependencies |

## License

MIT License - Feel free to modify and use as needed.
